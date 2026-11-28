import asyncio
import logging
import signal
from threading import Event
from time import monotonic

from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import utcnow
from app.core.runtime import Runtime
from app.models import LoginSession
from app.services.cleanup import process_cleanup
from app.services.ingestion import process_document

logger = logging.getLogger("nexusai.worker")


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    app = Runtime(get_settings())
    stopped = Event()
    for event in (signal.SIGINT, signal.SIGTERM):
        signal.signal(event, lambda *_: stopped.set())
    last_maintenance = -3600.0
    logger.info("Document worker started")
    try:
        while not stopped.is_set():
            try:
                if monotonic() - last_maintenance > 3600:
                    with app.sessions.begin() as db:
                        db.execute(delete(LoginSession).where(LoginSession.expires_at <= utcnow()))
                    last_maintenance = monotonic()
                cleanup = process_cleanup(app)
                ingested = process_document(app)
                if not cleanup and not ingested:
                    for _ in range(8):
                        if stopped.wait(0.25) or app.cache.worker_notified():
                            break
            except Exception as exc:
                logger.error("Worker operation failed (%s)", type(exc).__name__)
                stopped.wait(5)
    finally:
        asyncio.run(app.close())


if __name__ == "__main__":
    main()

import logging
from datetime import timedelta

from sqlalchemy import or_, select

from app.core.database import utcnow
from app.core.runtime import Runtime
from app.models import CleanupJob
from app.utils.files import storage_path

logger = logging.getLogger("nexusai.cleanup")


def process_cleanup(app: Runtime, job_id: str | None = None) -> bool:
    with app.sessions.begin() as db:
        query = select(CleanupJob)
        due = CleanupJob.available_at <= utcnow()
        if job_id:
            query = query.where(CleanupJob.id == job_id)
            # MySQL can round a new DATETIME into the next second.
            due = or_(CleanupJob.attempts == 0, due)
        job = db.scalar(
            query.where(due).order_by(CleanupJob.created_at).limit(1).with_for_update(skip_locked=job_id is None)
        )
        if job is None:
            return db.get(CleanupJob, job_id) is None if job_id else False
        try:
            app.vectors.delete(job.user_id, job.knowledge_base_id, job.document_id)
            for name in job.storage_names:
                storage_path(app.upload_dir, name).unlink(missing_ok=True)
        except Exception as exc:
            logger.warning("Cleanup job %s will retry (%s)", job.id, type(exc).__name__)
            job.attempts += 1
            job.available_at = utcnow() + timedelta(seconds=min(15 * job.attempts, 300))
            return False
        db.delete(job)
        return True

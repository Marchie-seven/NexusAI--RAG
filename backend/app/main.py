import hashlib
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.core.errors import AppError, SafeErrors, install_error_handlers
from app.core.runtime import Runtime
from app.core.uploads import RequestLimit
from app.routers import auth, conversations, documents, knowledge, local_models, summary
from app.routers.dependencies import IdentityDep, RuntimeDep
from app.schemas.api import ConfigView, Envelope, HealthView

logger = logging.getLogger("nexusai")
INSTANCE = hashlib.sha256(os.path.normcase(str(Path(__file__).resolve().parents[2])).encode()).hexdigest()[:16]
# Provider HTTP logs can contain deployment URLs or query parameters.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("pypdf").setLevel(logging.CRITICAL)


def create_app(settings: Settings | None = None, runtime: Runtime | None = None) -> FastAPI:
    settings = settings or get_settings()
    resources = runtime or Runtime(settings)

    @asynccontextmanager
    async def lifespan(_app):
        resources.upload_dir.mkdir(parents=True, exist_ok=True)
        try:
            yield
        finally:
            await resources.close()

    app = FastAPI(
        title=settings.app_name, version="1.1.0", lifespan=lifespan,
        docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json",
    )
    app.state.runtime = resources
    install_error_handlers(app)
    app.add_middleware(RequestLimit, max_bytes=settings.max_upload_size_mb * 1024 * 1024 + 64 * 1024)
    app.add_middleware(SafeErrors)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type"],
    )
    api = APIRouter(prefix="/api/v1")

    @api.get("/health", response_model=Envelope[HealthView], tags=["系统"])
    def health(runtime: RuntimeDep):
        try:
            with runtime.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise AppError(503, "database_unavailable", "数据库暂不可用") from exc
        return Envelope(data=HealthView(status="ok", instance=INSTANCE))

    @api.get("/settings", response_model=Envelope[ConfigView], tags=["系统"])
    def model_status(runtime: RuntimeDep, _identity: IdentityDep):
        return Envelope(data=ConfigView(
            llm_model=runtime.settings.llm_model,
            embedding_model=runtime.settings.embedding_model,
            llm_configured=not runtime.providers.missing_llm,
            embedding_configured=not runtime.providers.missing_embedding,
            max_upload_size_mb=runtime.settings.max_upload_size_mb,
        ))

    for router in (auth.router, knowledge.router, documents.router, conversations.router, summary.router, local_models.router):
        api.include_router(router)
    app.include_router(api)
    return app


app = create_app()

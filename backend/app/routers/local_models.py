from fastapi import APIRouter
from sqlalchemy import select

from app.core.errors import AppError
from app.models import Conversation, Message, User
from app.routers.dependencies import IdentityDep, RuntimeDep
from app.schemas.api import (
    Envelope, LocalModelList, LocalModelStatus, ModelPreference, RunningModel,
)
from app.services.ollama import optional_int

router = APIRouter(prefix="/models", tags=["本地模型"])


def catalog(app, owner, refresh):
    with app.sessions() as db:
        preferred = db.scalar(select(User.preferred_model).where(User.id == owner))
    if not app.ollama:
        return LocalModelList(connected=False, default_model=app.settings.llm_model, preferred_model=preferred)
    try:
        models = app.ollama.list_models(refresh)
        return LocalModelList(connected=True, default_model=app.settings.llm_model, preferred_model=preferred, models=models)
    except AppError as exc:
        return LocalModelList(connected=False, default_model=app.settings.llm_model, preferred_model=preferred, error=exc.message)


@router.get("", response_model=Envelope[LocalModelList])
def list_models(app: RuntimeDep, identity: IdentityDep, refresh: bool = False):
    return Envelope(data=catalog(app, identity.user_id, refresh))


@router.patch("/preference", response_model=Envelope[ModelPreference])
def preference(body: ModelPreference, app: RuntimeDep, identity: IdentityDep):
    if not app.ollama:
        raise AppError(503, "ollama_unconfigured", "本地 Ollama 尚未配置")
    app.ollama.chat_model(body.model)
    with app.sessions.begin() as db:
        user = db.get(User, identity.user_id)
        user.preferred_model = body.model
    return Envelope(data=body)


@router.get("/status", response_model=Envelope[LocalModelStatus])
def status(app: RuntimeDep, identity: IdentityDep, refresh: bool = False):
    overview = catalog(app, identity.user_id, refresh)
    with app.sessions() as db:
        last = db.execute(
            select(Message.metrics, Message.updated_at).join(Conversation)
            .where(Conversation.user_id == identity.user_id, Message.metrics.is_not(None))
            .order_by(Message.updated_at.desc(), Message.id.desc()).limit(1)
        ).first()
    version, running = None, None
    if overview.connected and app.ollama:
        try:
            version, active = app.ollama.status()
            running = [
                RunningModel(name=name, memory_bytes=optional_int(entry.get("size")),
                             vram_bytes=optional_int(entry.get("size_vram")),
                             context_tokens=optional_int(entry.get("context_length")))
                for entry in active if (name := entry.get("name") or entry.get("model"))
            ]
        except AppError as exc:
            overview.connected, overview.error = False, exc.message
    return Envelope(data=LocalModelStatus(
        **overview.model_dump(), version=version, running=running,
        last_generation=last[0] if last else None, last_generated_at=last[1] if last else None,
    ))

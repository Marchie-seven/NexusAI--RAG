from fastapi import APIRouter

from app.crud.ownership import owned_document
from app.routers.dependencies import IdentityDep, RuntimeDep
from app.schemas.api import Envelope, ResourceId, SummaryView
from app.services import streaming, summary

router = APIRouter(prefix="/documents", tags=["文件总结"])


@router.get("/{document_id}/summary", response_model=Envelope[SummaryView])
def get_saved_summary(document_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    with app.sessions() as db:
        document = owned_document(db, identity.user_id, document_id)
        return Envelope(data=SummaryView(content=document.summary or "", summarized_at=document.summarized_at))


@router.post(
    "/{document_id}/summary", response_class=streaming.StreamingResponse,
    responses={200: {"description": "start → progress* → error? → done", "content": {"text/event-stream": {}}}},
)
def generate(document_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    text = summary.get_text(app, identity.user_id, document_id)
    app.providers.require(llm=True)
    app.cache.rate_limit("ai", identity.user_id, app.settings.ai_requests_per_minute)
    owner = app.cache.acquire_summary(identity.user_id)
    return streaming.response(summary.summary_events(app, identity.user_id, document_id, text, owner))

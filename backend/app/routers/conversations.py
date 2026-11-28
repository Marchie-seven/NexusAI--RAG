from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.database import utcnow
from app.crud.ownership import owned_conversation, owned_kb
from app.models import Conversation, Message, User
from app.routers.dependencies import IdentityDep, PagingDep, RuntimeDep
from app.schemas.api import (
    ConversationCreate, ConversationUpdate, ConversationView, Envelope, GenerationOptions, MessageView, Page, Question, ResourceId,
)
from app.services import conversations, streaming

router = APIRouter(prefix="/conversations", tags=["对话"])
SSE = {200: {"content": {"text/event-stream": {}}, "description": "start → phase/thinking/delta* → error? → done"}}


@router.post("", response_model=Envelope[ConversationView], status_code=201)
def create(body: ConversationCreate, app: RuntimeDep, identity: IdentityDep):
    choice = body.model
    if not choice and app.ollama:
        with app.sessions() as db:
            choice = db.scalar(select(User.preferred_model).where(User.id == identity.user_id))
    if choice:
        if app.ollama:
            app.ollama.chat_model(choice)
        elif choice != app.settings.llm_model:
            raise conversations.unavailable_model()
    with app.sessions.begin() as db:
        if body.knowledge_base_id:
            owned_kb(db, identity.user_id, body.knowledge_base_id, lock=True)
        conversation = Conversation(
            user_id=identity.user_id, **body.model_dump(exclude={"model"}),
            model=choice or app.settings.llm_model or None,
        )
        db.add(conversation)
        db.flush()
        return Envelope(data=ConversationView.model_validate(conversation))


@router.get("", response_model=Envelope[Page[ConversationView]])
def list_conversations(app: RuntimeDep, identity: IdentityDep, paging: PagingDep):
    with app.sessions() as db:
        query = select(Conversation).where(Conversation.user_id == identity.user_id)
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        items = db.scalars(
            query.order_by(Conversation.updated_at.desc(), Conversation.id.desc()).offset(paging.offset).limit(paging.page_size)
        )
        return Envelope(data=Page[ConversationView](
            items=[ConversationView.model_validate(item) for item in items],
            total=total, page=paging.page, page_size=paging.page_size,
        ))


@router.get("/{conversation_id}", response_model=Envelope[ConversationView])
def detail(conversation_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    with app.sessions() as db:
        conversation = owned_conversation(db, identity.user_id, conversation_id)
        return Envelope(data=ConversationView.model_validate(conversation))


@router.patch("/{conversation_id}", response_model=Envelope[ConversationView])
def rename(conversation_id: ResourceId, body: ConversationUpdate, app: RuntimeDep, identity: IdentityDep):
    with app.sessions.begin() as db:
        conversation = owned_conversation(db, identity.user_id, conversation_id, lock=True)
        conversation.title = body.title
        db.flush()
        return Envelope(data=ConversationView.model_validate(conversation), message="对话标题已保存")


@router.delete("/{conversation_id}", response_model=Envelope[None])
def remove(conversation_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    with app.sessions.begin() as db:
        db.delete(owned_conversation(db, identity.user_id, conversation_id, lock=True))
    return Envelope(data=None, message="对话已删除")


@router.get("/{conversation_id}/messages", response_model=Envelope[Page[MessageView]])
def messages(conversation_id: ResourceId, app: RuntimeDep, identity: IdentityDep, paging: PagingDep):
    with app.sessions.begin() as db:
        owned_conversation(db, identity.user_id, conversation_id)
        query = select(Message).where(Message.conversation_id == conversation_id)
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        items = list(db.scalars(
            query.order_by(Message.sequence.desc()).offset(paging.offset).limit(paging.page_size)
        ))
        for item in items:
            if item.status in conversations.ACTIVE and item.lease_until and item.lease_until <= utcnow():
                # Write expired states with a row lock to avoid overwriting a concurrent finish.
                db.refresh(item, with_for_update=True)
                conversations.fail_expired(item)
        db.flush()
        return Envelope(data=Page[MessageView](
            items=[MessageView.model_validate(item) for item in reversed(items)],
            total=total, page=paging.page, page_size=paging.page_size,
        ))


@router.post("/{conversation_id}/messages/stream", response_class=streaming.StreamingResponse, responses=SSE)
def answer(conversation_id: ResourceId, body: Question, app: RuntimeDep, identity: IdentityDep):
    generation = conversations.begin(app, identity.user_id, conversation_id, body.content, body.thinking)
    return streaming.response(streaming.answer_events(app, generation))


@router.post("/{conversation_id}/regenerate", response_class=streaming.StreamingResponse, responses=SSE)
def regenerate(conversation_id: ResourceId, app: RuntimeDep, identity: IdentityDep, body: GenerationOptions | None = None):
    generation = conversations.begin(app, identity.user_id, conversation_id, None, body.thinking if body else None)
    return streaming.response(streaming.answer_events(app, generation))


@router.post("/{conversation_id}/messages/{message_id}/stop", response_model=Envelope[MessageView])
def stop(conversation_id: ResourceId, message_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    return Envelope(data=conversations.stop(app, identity.user_id, conversation_id, message_id))

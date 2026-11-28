from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select

from app.core.database import utcnow
from app.core.errors import AppError
from app.core.runtime import Runtime
from app.crud.ownership import missing, owned_conversation, owned_kb
from app.models import Conversation, Message
from app.models.entities import new_id
from app.rag.retrieval import MARKER
from app.schemas.api import GenerationMetrics, MessageView

ACTIVE = ("generating", "stopping")
GENERATION_TIMEOUT = 180


@dataclass(frozen=True)
class Generation:
    user_id: str
    conversation_id: str
    kb_id: str | None
    generation_id: str
    question: MessageView
    answer: MessageView
    history: list[dict]
    mode: str
    model: str
    thinking: bool


def unavailable_model():
    return AppError(422, "model_unavailable", "当前服务不支持所选对话模型")


def fail_expired(message: Message):
    if message.status in ACTIVE and message.lease_until and message.lease_until <= utcnow():
        message.status = "cancelled" if message.status == "stopping" else "failed"
        message.error_message = "生成已中断，请重新生成"
        message.lease_until = None


def begin(app: Runtime, user_id: str, conversation_id: str, content: str | None, thinking: bool | None = None) -> Generation:
    app.cache.rate_limit("ai", user_id, app.settings.ai_requests_per_minute)
    with app.sessions.begin() as db:
        conversation = owned_conversation(db, user_id, conversation_id, lock=True)
        kb_id = conversation.knowledge_base_id
        if conversation.mode == "rag":
            if kb_id is None:
                raise AppError(409, "knowledge_deleted", "对话关联的知识库已删除，请创建新对话")
            owned_kb(db, user_id, kb_id)
        latest = db.scalar(
            select(Message).where(Message.conversation_id == conversation.id)
            .order_by(Message.sequence.desc()).limit(1).with_for_update()
        )
        if latest:
            fail_expired(latest)
            if latest.status in ACTIVE:
                raise AppError(409, "generation_active", "此对话已有正在生成的回答")
        model = conversation.model or app.settings.llm_model
        if app.ollama and not model:
            raise AppError(503, "model_unconfigured", "请选择对话模型")
        if not app.ollama and model != app.settings.llm_model:
            raise unavailable_model()
        app.providers.require(llm=not app.ollama, embedding=conversation.mode == "rag")
        if content is None:
            if latest is None or latest.role != "assistant":
                raise AppError(409, "regenerate_unavailable", "当前没有可重新生成的回答")
            question = db.scalar(select(Message).where(
                Message.conversation_id == conversation.id, Message.sequence == latest.sequence - 1,
            ))
            answer = latest
        else:
            sequence = conversation.next_sequence
            question = Message(conversation_id=conversation.id, sequence=sequence, role="user", content=content)
            answer = Message(conversation_id=conversation.id, sequence=sequence + 1, role="assistant")
            db.add_all([question, answer])
            conversation.next_sequence += 2
            if sequence == 0 and conversation.title == "新对话":
                title = " ".join(content.split())
                conversation.title = title[:36] + ("…" if len(title) > 36 else "")
        requested_thinking = bool(answer.thinking_enabled) if thinking is None else thinking
        answer.content, answer.status, answer.citations, answer.error_message = "", "generating", [], None
        answer.model, answer.thinking, answer.thinking_enabled, answer.metrics = None, None, None, None
        answer.generation_id = new_id()
        answer.lease_until = utcnow() + timedelta(seconds=GENERATION_TIMEOUT + 15)
        conversation.updated_at = utcnow()
        conversation.model = model
        db.flush()
        recent = db.scalars(
            select(Message).where(
                Message.conversation_id == conversation.id, Message.sequence < question.sequence,
                Message.status == "completed",
            ).order_by(Message.sequence.desc()).limit(app.settings.rag_history_turns * 2)
        ).all()
        history = [
            {"role": item.role, "content": MARKER.sub("", item.content)[:650]} for item in reversed(recent)
        ]
        return Generation(
            user_id, conversation.id, kb_id, answer.generation_id,
            MessageView.model_validate(question), MessageView.model_validate(answer), history,
            conversation.mode, model, requested_thinking,
        )


def stop(app: Runtime, user_id: str, conversation_id: str, message_id: str) -> MessageView:
    with app.sessions.begin() as db:
        owned_conversation(db, user_id, conversation_id, lock=True)
        item = db.scalar(select(Message).where(
            Message.conversation_id == conversation_id, Message.id == message_id, Message.role == "assistant",
        ).with_for_update())
        if item is None:
            raise missing("回答不存在")
        fail_expired(item)
        if item.status == "generating":
            item.status = "stopping"
        db.flush()
        return MessageView.model_validate(item)


def is_active(app: Runtime, generation: Generation):
    with app.sessions() as db:
        return db.scalar(
            select(Message.id).join(Conversation).where(
                Message.id == generation.answer.id,
                Message.generation_id == generation.generation_id,
                Message.status == "generating",
                Conversation.user_id == generation.user_id,
                Conversation.knowledge_base_id == generation.kb_id,
            )
        ) is not None


def finish(app: Runtime, generation: Generation, status: str, content: str, citations: list, error: str | None,
           model: str | None, thinking: str, thinking_enabled: bool | None, metrics: GenerationMetrics):
    with app.sessions.begin() as db:
        conversation = db.get(Conversation, generation.conversation_id, with_for_update=True)
        if conversation is None or conversation.user_id != generation.user_id:
            return None
        answer = db.get(Message, generation.answer.id, with_for_update=True)
        if answer is None or answer.generation_id != generation.generation_id or answer.status not in ACTIVE:
            return None
        if answer.status == "stopping" or conversation.knowledge_base_id != generation.kb_id:
            status = "cancelled"
            error = None
        answer.status = status
        answer.content = content
        answer.model, answer.thinking = model, thinking or None
        answer.thinking_enabled = thinking_enabled
        answer.metrics = metrics.model_dump() if model or metrics.retrieval_ms is not None else None
        answer.citations = [source.model_dump(mode="json") for source in citations]
        answer.error_message = error
        answer.lease_until = None
        conversation.updated_at = utcnow()
        db.flush()
        return MessageView.model_validate(answer)

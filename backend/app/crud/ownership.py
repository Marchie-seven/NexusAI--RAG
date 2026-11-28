from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Conversation, Document, KnowledgeBase


def missing(message: str):
    return AppError(404, "not_found", message)


def owned_kb(db: Session, user_id: str, resource_id: str, *, lock: bool = False) -> KnowledgeBase:
    query = select(KnowledgeBase).where(KnowledgeBase.id == resource_id, KnowledgeBase.user_id == user_id)
    result = db.scalar(query.with_for_update() if lock else query)
    if result is None:
        raise missing("知识库不存在")
    return result


def owned_document(db: Session, user_id: str, resource_id: str, *, lock: bool = False) -> Document:
    scope = (Document.id == resource_id, KnowledgeBase.user_id == user_id)
    if lock:
        kb_id = db.scalar(select(Document.knowledge_base_id).join(KnowledgeBase).where(*scope))
        if kb_id is None:
            raise missing("文件不存在")
        # Every write locks the parent before the document when both are needed.
        owned_kb(db, user_id, kb_id, lock=True)
        result = db.get(Document, resource_id, with_for_update=True)
    else:
        result = db.scalar(select(Document).join(KnowledgeBase).where(*scope))
    if result is None:
        raise missing("文件不存在")
    return result


def owned_conversation(db: Session, user_id: str, resource_id: str, *, lock: bool = False) -> Conversation:
    query = select(Conversation).where(Conversation.id == resource_id, Conversation.user_id == user_id)
    result = db.scalar(query.with_for_update() if lock else query)
    if result is None:
        raise missing("对话不存在")
    return result

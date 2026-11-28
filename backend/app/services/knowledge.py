from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import Document, KnowledgeBase, User
from app.schemas.api import KnowledgeView


def change_revision(db: Session, user_id: str, kb: KnowledgeBase | None = None):
    if kb is not None:
        kb.updated_at = utcnow()
    db.execute(
        update(User).where(User.id == user_id).values(knowledge_revision=User.knowledge_revision + 1)
    )


def knowledge_views(db: Session, bases: list[KnowledgeBase]) -> list[KnowledgeView]:
    if not bases:
        return []
    rows = db.execute(
        select(
            Document.knowledge_base_id,
            func.count(Document.id),
            func.sum(case((Document.status == "completed", 1), else_=0)),
        )
        .where(Document.knowledge_base_id.in_([kb.id for kb in bases]))
        .group_by(Document.knowledge_base_id)
    )
    counts = {row[0]: (row[1], row[2]) for row in rows}
    return [
        KnowledgeView(
            id=kb.id, name=kb.name, description=kb.description,
            file_count=counts.get(kb.id, (0, 0))[0], completed_count=counts.get(kb.id, (0, 0))[1],
            created_at=kb.created_at, updated_at=kb.updated_at,
        )
        for kb in bases
    ]

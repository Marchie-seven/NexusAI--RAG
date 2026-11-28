import logging
from dataclasses import dataclass
from datetime import timedelta
from itertools import batched
from uuid import UUID, uuid5

from qdrant_client import models
from sqlalchemy import and_, delete, or_, select

from app.core.database import utcnow
from app.core.errors import AppError
from app.core.runtime import Runtime
from app.models import Document, DocumentChunk, KnowledgeBase
from app.models.entities import new_id
from app.rag.parsing import extract, split
from app.services.knowledge import change_revision
from app.utils.files import storage_path

logger = logging.getLogger("nexusai.ingestion")


@dataclass(frozen=True)
class Task:
    document_id: str
    kb_id: str
    user_id: str
    storage_name: str
    extension: str
    attempt: str
    recovered: bool


def lease(app: Runtime):
    return utcnow() + timedelta(seconds=app.settings.worker_lease_seconds)


def claim(app: Runtime) -> Task | None:
    with app.sessions.begin() as db:
        item = db.scalar(
            select(Document)
            .where(or_(Document.status == "pending", and_(Document.status == "processing", Document.lease_until < utcnow())))
            .order_by(Document.created_at, Document.id).limit(1)
            .with_for_update(skip_locked=True)
        )
        if item is None:
            return None
        kb = db.get(KnowledgeBase, item.knowledge_base_id)
        if kb is None:
            return None
        recovered = item.status == "processing"
        item.status, item.attempt, item.lease_until = "processing", new_id(), lease(app)
        return Task(item.id, kb.id, kb.user_id, item.storage_name, item.extension, item.attempt, recovered)


def current(db, task: Task) -> Document | None:
    document = db.get(Document, task.document_id, with_for_update=True)
    if document and document.status == "processing" and document.attempt == task.attempt:
        return document
    return None


def finish(app: Runtime, task: Task, *, text: str | None = None, count=0, error: str | None = None):
    with app.sessions.begin() as db:
        kb = db.get(KnowledgeBase, task.kb_id, with_for_update=True)
        if kb is None or (document := current(db, task)) is None:
            return
        if error:
            db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
            document.status, document.error_message = "failed", error
        else:
            document.status, document.extracted_text, document.chunk_count = "completed", text, count
            document.error_message = None
        document.lease_until = None
        change_revision(db, task.user_id, kb)


def process_document(app: Runtime) -> bool:
    task = claim(app)
    if task is None:
        return False
    wrote_vectors = task.recovered
    try:
        parsed = extract(storage_path(app.upload_dir, task.storage_name), task.extension, app.settings)
        chunks = split(parsed, app.settings)
        provider = app.providers.embedding()
        with app.sessions.begin() as db:
            document = current(db, task)
            if document is None:
                return True
            # Every attempt after the first can have uncommitted or partial remote writes.
            if task.recovered or document.error_message:
                app.vectors.delete(task.user_id, task.kb_id, task.document_id)
                db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == task.document_id))
            document.lease_until = lease(app)
        for batch in batched(enumerate(chunks), 32):
            with app.providers.tracing():
                vectors = provider.embed_documents([text for _, (_, text) in batch])
            if len(vectors) != len(batch):
                raise AppError(503, "invalid_embedding", "Embedding 服务返回的向量数量不匹配")
            points = []
            rows = []
            for (index, (page, text)), vector in zip(batch, vectors, strict=True):
                chunk_id = str(uuid5(UUID(task.document_id), str(index)))
                points.append(models.PointStruct(id=chunk_id, vector=vector, payload={
                    "user_id": task.user_id, "knowledge_base_id": task.kb_id,
                    "document_id": task.document_id, "chunk_id": chunk_id,
                    "chunk_index": index, "page_number": page,
                }))
                rows.append(DocumentChunk(
                    id=chunk_id, document_id=task.document_id, chunk_index=index, page_number=page, content=text,
                ))
            with app.sessions.begin() as db:
                document = current(db, task)
                if document is None:
                    return True
                wrote_vectors = True
                app.vectors.upsert(points)
                db.add_all(rows)
                document.lease_until = lease(app)
        finish(app, task, text="\n\n".join(text for _, text in parsed), count=len(chunks))
    except Exception as exc:
        logger.warning("Document task %s failed (%s)", task.document_id, type(exc).__name__)
        if wrote_vectors:
            try:
                with app.sessions.begin() as db:
                    if current(db, task) is not None:
                        app.vectors.delete(task.user_id, task.kb_id, task.document_id)
            except Exception as cleanup_error:
                logger.warning("Partial vector cleanup %s failed (%s)", task.document_id, type(cleanup_error).__name__)
        error = exc.message if isinstance(exc, AppError) else "处理失败，请检查 Embedding 或 Qdrant 服务后重试"
        finish(app, task, error=error)
    return True

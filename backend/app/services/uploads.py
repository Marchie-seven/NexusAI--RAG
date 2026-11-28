from pathlib import Path
from typing import BinaryIO

from app.core.errors import AppError
from app.core.runtime import Runtime
from app.crud.ownership import owned_document, owned_kb
from app.models import CleanupJob, Document, KnowledgeBase
from app.models.entities import new_id
from app.schemas.api import DocumentView
from app.services.cleanup import process_cleanup
from app.services.knowledge import change_revision
from app.utils.files import display_filename, storage_path

EXTENSIONS = {"pdf": "pdf", "docx": "docx", "txt": "txt", "md": "md", "markdown": "md"}
FILE_LIMIT_ERROR = "文件超过上传大小限制"


def save_upload(app: Runtime, user_id: str, kb_id: str, original_name: str, source: BinaryIO) -> DocumentView:
    filename = display_filename(original_name)
    extension = EXTENSIONS.get(Path(filename).suffix.lower().lstrip("."))
    if not filename or len(filename) > 255:
        raise AppError(422, "filename_invalid", "文件名不能为空且最多 255 个字符")
    if extension is None:
        raise AppError(415, "file_type", "仅支持 PDF、DOCX、TXT 和 Markdown")
    document_id = new_id()
    name = f"{document_id}.{extension}"
    app.upload_dir.mkdir(parents=True, exist_ok=True)
    path = storage_path(app.upload_dir, name)
    max_bytes = app.settings.max_upload_size_mb * 1024 * 1024
    size = 0
    try:
        with path.open("xb") as target:
            while data := source.read(256 * 1024):
                size += len(data)
                if size > max_bytes:
                    raise AppError(413, "file_size", FILE_LIMIT_ERROR)
                target.write(data)
        if size == 0:
            raise AppError(422, "empty_file", "文件为空")
        with app.sessions.begin() as db:
            kb = owned_kb(db, user_id, kb_id, lock=True)
            document = Document(
                id=document_id, knowledge_base_id=kb.id, filename=filename, storage_name=name,
                extension=extension, size_bytes=size,
            )
            db.add(document)
            change_revision(db, user_id, kb)
            db.flush()
            result = DocumentView.model_validate(document)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    app.cache.poke_worker()
    return result


def delete_document(app: Runtime, user_id: str, document_id: str) -> bool:
    with app.sessions.begin() as db:
        doc = owned_document(db, user_id, document_id, lock=True)
        kb = db.get(KnowledgeBase, doc.knowledge_base_id)
        job = CleanupJob(user_id=user_id, knowledge_base_id=kb.id, document_id=doc.id, storage_names=[doc.storage_name])
        db.add(job)
        db.delete(doc)
        change_revision(db, user_id, kb)
        db.flush()
    done = process_cleanup(app, job.id)
    if not done:
        app.cache.poke_worker()
    return done

from fastapi import APIRouter, Request
from sqlalchemy import func, select
from sqlalchemy.orm import load_only
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from app.core.errors import AppError
from app.crud.ownership import owned_document, owned_kb
from app.models import Document
from app.routers.dependencies import IdentityDep, PagingDep, RuntimeDep
from app.schemas.api import DeleteView, DocumentPreview, DocumentView, Envelope, Page, ResourceId
from app.services.uploads import FILE_LIMIT_ERROR, delete_document, save_upload

router = APIRouter(tags=["文件"])
UPLOAD_SCHEMA = {"requestBody": {"required": True, "content": {"multipart/form-data": {
    "schema": {"type": "object", "required": ["file"], "properties": {"file": {"type": "string", "format": "binary"}}}
}}}}


def validate_kb(app, user_id, kb_id):
    with app.sessions() as db:
        owned_kb(db, user_id, kb_id)


@router.post(
    "/knowledge-bases/{kb_id}/documents", response_model=Envelope[DocumentView], status_code=202,
    openapi_extra=UPLOAD_SCHEMA,
)
async def upload(kb_id: ResourceId, request: Request, app: RuntimeDep, identity: IdentityDep):
    await run_in_threadpool(validate_kb, app, identity.user_id, kb_id)
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "multipart/form-data":
        raise AppError(415, "multipart_required", "请使用 multipart/form-data 上传文件")
    try:
        async with request.form(max_files=1, max_fields=0) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise AppError(422, "missing_file", "请提供名为 file 的上传字段")
            doc = await run_in_threadpool(save_upload, app, identity.user_id, kb_id, file.filename or "", file.file)
    except HTTPException as exc:
        if exc.detail == FILE_LIMIT_ERROR:
            raise AppError(413, "file_size", FILE_LIMIT_ERROR) from exc
        raise
    return Envelope(data=doc, message="文件已加入处理队列")


@router.get("/knowledge-bases/{kb_id}/documents", response_model=Envelope[Page[DocumentView]])
def list_documents(kb_id: ResourceId, app: RuntimeDep, identity: IdentityDep, paging: PagingDep):
    with app.sessions() as db:
        owned_kb(db, identity.user_id, kb_id)
        total = db.scalar(select(func.count()).select_from(Document).where(Document.knowledge_base_id == kb_id))
        items = db.scalars(
            select(Document).where(Document.knowledge_base_id == kb_id).options(load_only(
                Document.id, Document.knowledge_base_id, Document.filename, Document.extension, Document.size_bytes,
                Document.status, Document.error_message, Document.chunk_count, Document.summarized_at,
                Document.created_at, Document.updated_at,
            ))
            .order_by(Document.created_at.desc(), Document.id.desc()).offset(paging.offset).limit(paging.page_size)
        )
        return Envelope(data=Page[DocumentView](
            items=[DocumentView.model_validate(item) for item in items], total=total,
            page=paging.page, page_size=paging.page_size,
        ))


@router.get("/documents/{document_id}", response_model=Envelope[DocumentView])
def get_document(document_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    with app.sessions() as db:
        return Envelope(data=DocumentView.model_validate(owned_document(db, identity.user_id, document_id)))


@router.get("/documents/{document_id}/preview", response_model=Envelope[DocumentPreview])
def preview(document_id: ResourceId, app: RuntimeDep, identity: IdentityDep, paging: PagingDep):
    with app.sessions() as db:
        doc = owned_document(db, identity.user_id, document_id)
        if doc.status != "completed":
            raise AppError(409, "document_not_ready", "文件处理完成后才能预览")
        text = doc.extracted_text or ""
        size = paging.page_size * 100
        start = (paging.page - 1) * size
        return Envelope(data=DocumentPreview(text=text[start:start + size], offset=start, total_characters=len(text)))


@router.post("/documents/{document_id}/retry", response_model=Envelope[DocumentView], status_code=202)
def retry(document_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    with app.sessions.begin() as db:
        doc = owned_document(db, identity.user_id, document_id, lock=True)
        if doc.status != "failed":
            raise AppError(409, "retry_unavailable", "仅处理失败的文件可以重新解析")
        doc.status = "pending"
        db.flush()
        result = DocumentView.model_validate(doc)
    app.cache.poke_worker()
    return Envelope(data=result, message="已重新加入处理队列")


@router.delete("/documents/{document_id}", response_model=Envelope[DeleteView])
def remove(document_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    complete = delete_document(app, identity.user_id, document_id)
    message = "文件及向量已删除" if complete else "文件已移除，后台将继续清理关联数据"
    return Envelope(data=DeleteView(cleanup_pending=not complete), message=message)

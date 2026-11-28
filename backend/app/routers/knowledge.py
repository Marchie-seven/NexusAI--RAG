from fastapi import APIRouter
from sqlalchemy import func, select

from app.crud.ownership import owned_kb
from app.models import CleanupJob, Document, KnowledgeBase, User
from app.routers.dependencies import IdentityDep, PagingDep, RuntimeDep
from app.schemas.api import DeleteView, Envelope, KnowledgeView, KnowledgeWrite, Page, ResourceId
from app.services.cleanup import process_cleanup
from app.services.knowledge import change_revision, knowledge_views

router = APIRouter(prefix="/knowledge-bases", tags=["知识库"])


@router.get("", response_model=Envelope[Page[KnowledgeView]])
def list_knowledge(app: RuntimeDep, identity: IdentityDep, paging: PagingDep):
    user_id = identity.user_id
    with app.sessions() as db:
        revision = db.scalar(select(User.knowledge_revision).where(User.id == user_id))
    key = f"nexusai:knowledge:v1:{user_id}:{revision}:{paging.page}:{paging.page_size}"
    cached = app.cache.get(key)
    if cached is not None:
        return Envelope(data=Page[KnowledgeView].model_validate(cached))
    with app.sessions() as db:
        query = select(KnowledgeBase).where(KnowledgeBase.user_id == user_id)
        total = db.scalar(select(func.count()).select_from(query.subquery()))
        bases = db.scalars(
            query.order_by(KnowledgeBase.updated_at.desc(), KnowledgeBase.id.desc())
            .offset(paging.offset).limit(paging.page_size)
        ).all()
        page = Page[KnowledgeView](
            items=knowledge_views(db, list(bases)), total=total, page=paging.page, page_size=paging.page_size
        )
    app.cache.put(key, page.model_dump(mode="json"), ttl=180)
    return Envelope(data=page)


@router.post("", response_model=Envelope[KnowledgeView], status_code=201)
def create_knowledge(body: KnowledgeWrite, app: RuntimeDep, identity: IdentityDep):
    kb = KnowledgeBase(user_id=identity.user_id, **body.model_dump())
    with app.sessions.begin() as db:
        db.add(kb)
        change_revision(db, identity.user_id)
        db.flush()
        return Envelope(data=knowledge_views(db, [kb])[0], message="知识库已创建")


@router.get("/{kb_id}", response_model=Envelope[KnowledgeView])
def get_knowledge(kb_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    with app.sessions() as db:
        kb = owned_kb(db, identity.user_id, kb_id)
        return Envelope(data=knowledge_views(db, [kb])[0])


@router.patch("/{kb_id}", response_model=Envelope[KnowledgeView])
def update_knowledge(kb_id: ResourceId, body: KnowledgeWrite, app: RuntimeDep, identity: IdentityDep):
    with app.sessions.begin() as db:
        kb = owned_kb(db, identity.user_id, kb_id, lock=True)
        kb.name, kb.description = body.name, body.description
        change_revision(db, identity.user_id, kb)
        db.flush()
        return Envelope(data=knowledge_views(db, [kb])[0], message="知识库已更新")


@router.delete("/{kb_id}", response_model=Envelope[DeleteView])
def delete_knowledge(kb_id: ResourceId, app: RuntimeDep, identity: IdentityDep):
    with app.sessions.begin() as db:
        kb = owned_kb(db, identity.user_id, kb_id, lock=True)
        names = list(db.scalars(select(Document.storage_name).where(Document.knowledge_base_id == kb.id)))
        job = CleanupJob(user_id=identity.user_id, knowledge_base_id=kb_id, storage_names=names)
        db.add(job)
        db.delete(kb)
        change_revision(db, identity.user_id)
        db.flush()
    complete = process_cleanup(app, job.id)
    if not complete:
        app.cache.poke_worker()
    message = "知识库及关联资料已删除" if complete else "知识库已移除，后台将继续清理关联资料"
    return Envelope(data=DeleteView(cleanup_pending=not complete), message=message)

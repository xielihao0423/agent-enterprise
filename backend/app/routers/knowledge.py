from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import APIError
from app.models import KnowledgeBase, KnowledgeChunk, KnowledgeDocument, User
from app.schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
    KnowledgeDocumentResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResult,
    Page,
)
from app.security import require_admin
from app.models import ModelConfig
from app.services import CAPABILITY_EMBEDDING, chunk_text, embed_texts, parse_document, search_knowledge
from app.utils import get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api/knowledge-bases", tags=["knowledge"])


@router.get("", response_model=Page[KnowledgeBaseResponse])
def list_knowledge_bases(
    keyword: str | None = None,
    embedding_mode: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(KnowledgeBase)
    if keyword:
        query = query.where(or_(KnowledgeBase.name.ilike(f"%{keyword}%"), KnowledgeBase.description.ilike(f"%{keyword}%")))
    if embedding_mode:
        query = query.where(KnowledgeBase.embedding_mode == embedding_mode)
    return page_response(paginate(query, page, page_size), KnowledgeBaseResponse.model_validate)


@router.post("", response_model=KnowledgeBaseResponse, status_code=201)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    if payload.embedding_mode == "api" and payload.embedding_model_id is not None:
        model = db.get(ModelConfig, payload.embedding_model_id)
        if model is None or not (model.capabilities & CAPABILITY_EMBEDDING):
            raise APIError("VALIDATION_ERROR", "请选择具备 Embedding 能力的模型", 422)
    kb = KnowledgeBase(**payload.model_dump())
    db.add(kb)
    db.flush()
    record_audit(db, user.username, "create", "knowledge_base", kb.id, {"name": kb.name})
    db.commit()
    return KnowledgeBaseResponse.model_validate(kb)


@router.put("/{kb_id}", response_model=KnowledgeBaseResponse)
def update_knowledge_base(
    kb_id: int,
    payload: KnowledgeBaseUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    kb = get_object_or_404(db, KnowledgeBase, kb_id)
    values = payload.model_dump(exclude_unset=True)
    effective_mode = values.get("embedding_mode", kb.embedding_mode)
    effective_model_id = values.get("embedding_model_id", kb.embedding_model_id)
    if effective_mode == "api" and effective_model_id is not None:
        model = db.get(ModelConfig, effective_model_id)
        if model is None or not (model.capabilities & CAPABILITY_EMBEDDING):
            raise APIError("VALIDATION_ERROR", "请选择具备 Embedding 能力的模型", 422)
    for field, value in values.items():
        setattr(kb, field, value)
    record_audit(db, user.username, "update", "knowledge_base", kb.id, {})
    db.commit()
    return KnowledgeBaseResponse.model_validate(kb)


@router.delete("/{kb_id}", status_code=204)
def delete_knowledge_base(kb_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    kb = get_object_or_404(db, KnowledgeBase, kb_id)
    record_audit(db, user.username, "delete", "knowledge_base", kb_id, {})
    db.delete(kb)
    db.commit()


@router.post("/{kb_id}/documents", response_model=KnowledgeDocumentResponse, status_code=201)
async def upload_document(
    kb_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    kb = get_object_or_404(db, KnowledgeBase, kb_id)
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise APIError("VALIDATION_ERROR", "文档不能超过 10MB", 422)
    document = KnowledgeDocument(
        knowledge_base_id=kb.id,
        filename=file.filename or "document",
        file_type=(file.filename or "").rsplit(".", 1)[-1].lower(),
        file_size=len(data),
        status="parsing",
    )
    db.add(document)
    db.flush()
    try:
        text = parse_document(document.filename, data)
        chunks = chunk_text(text, kb.chunk_size, kb.overlap)
        vectors = embed_texts(db, kb, chunks, settings)
        for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
            db.add(KnowledgeChunk(knowledge_base_id=kb.id, document_id=document.id, chunk_index=index, content=chunk, vector=vector))
        document.content = text
        document.chunk_count = len(chunks)
        document.status = "ready"
    except APIError as exc:
        document.status = "failed"
        document.error = exc.message
        db.commit()
        return KnowledgeDocumentResponse.model_validate(document)
    except Exception as exc:
        document.status = "failed"
        document.error = f"文档解析失败: {exc}"
        db.commit()
        return KnowledgeDocumentResponse.model_validate(document)
    record_audit(db, user.username, "upload_document", "knowledge_document", document.id, {"filename": document.filename})
    db.commit()
    return KnowledgeDocumentResponse.model_validate(document)


@router.get("/{kb_id}/documents", response_model=Page[KnowledgeDocumentResponse])
def list_documents(
    kb_id: int,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    get_object_or_404(db, KnowledgeBase, kb_id)
    query = db.query(KnowledgeDocument).where(KnowledgeDocument.knowledge_base_id == kb_id)
    if status:
        query = query.where(KnowledgeDocument.status == status)
    return page_response(paginate(query, page, page_size), KnowledgeDocumentResponse.model_validate)


@router.delete("/{kb_id}/documents/{document_id}", status_code=204)
def delete_document(kb_id: int, document_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    get_object_or_404(db, KnowledgeBase, kb_id)
    document = get_object_or_404(db, KnowledgeDocument, document_id)
    if document.knowledge_base_id != kb_id:
        raise APIError("NOT_FOUND", "文档不属于该知识库", 404)
    record_audit(db, user.username, "delete_document", "knowledge_document", document_id, {})
    db.delete(document)
    db.commit()


@router.post("/{kb_id}/search", response_model=list[KnowledgeSearchResult])
def search(
    kb_id: int,
    payload: KnowledgeSearchRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    kb = get_object_or_404(db, KnowledgeBase, kb_id)
    return [KnowledgeSearchResult.model_validate(item) for item in search_knowledge(db, kb, payload.query, payload.top_k, payload.score_threshold, settings)]


@router.post("/{kb_id}/rebuild", response_model=list[KnowledgeDocumentResponse])
def rebuild_index(
    kb_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    kb = get_object_or_404(db, KnowledgeBase, kb_id)
    documents = db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.knowledge_base_id == kb_id)).all()
    for document in documents:
        db.query(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id).delete()
        try:
            chunks = chunk_text(document.content, kb.chunk_size, kb.overlap)
            vectors = embed_texts(db, kb, chunks, settings)
            for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
                db.add(KnowledgeChunk(knowledge_base_id=kb_id, document_id=document.id, chunk_index=index, content=chunk, vector=vector))
            document.chunk_count = len(chunks)
            document.status = "ready"
            document.error = ""
        except Exception as exc:
            document.status = "failed"
            document.error = f"重建索引失败: {exc}"
    record_audit(db, user.username, "rebuild_index", "knowledge_base", kb_id, {})
    db.commit()
    return [KnowledgeDocumentResponse.model_validate(document) for document in documents]

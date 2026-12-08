from __future__ import annotations

import contextvars
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.deps import get_current_user
from app.errors import NOT_FOUND, PARAM_ERROR, STATE_CONFLICT, ApiError, ok
from app.logging_setup import copy_context_values, restore_context_values, set_log_context
from app.models import Agent, AgentKBBinding, Document, DocumentChunk, KnowledgeBase
from app.schemas import KBIn, KBBindIn, SearchIn
from app.serializers import document_out, kb_binding_out, kb_out
from app.services import audit, rag

router = APIRouter(tags=["knowledge-bases"])

ALLOWED_EXT = {".pdf", ".docx", ".txt", ".md", ".markdown", ".csv"}


def _kb(db: Session, kb_id: str) -> KnowledgeBase:
    kb = db.get(KnowledgeBase, kb_id)
    if not kb:
        raise ApiError(NOT_FOUND, "知识库不存在")
    return kb


def _index_in_background(document_id: str) -> None:
    vals = copy_context_values()

    def run():
        restore_context_values(vals)
        db = SessionLocal()
        try:
            doc = db.get(Document, document_id)
            if doc:
                set_log_context(kb_id=doc.kb_id, document_id=doc.id)
                rag.index_document(db, doc)
        finally:
            db.close()

    threading.Thread(target=run, daemon=True).start()


@router.get("/knowledge-bases")
def list_kbs(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(select(KnowledgeBase).order_by(KnowledgeBase.created_at)).scalars().all()
    items = []
    for kb in rows:
        dc = db.execute(select(func.count()).select_from(Document).where(Document.kb_id == kb.id)).scalar() or 0
        items.append(kb_out(kb, document_count=dc))
    return ok({"items": items})


@router.post("/knowledge-bases")
def create_kb(body: KBIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    kb = KnowledgeBase(name=body.name, description=body.description,
                       embedding_provider_id=body.embedding_provider_id, embedding_model=body.embedding_model)
    db.add(kb)
    db.commit()
    db.refresh(kb)
    audit.record(db, operator=user.username, action="kb.create", target_type="kb", target_id=kb.id)
    return ok(kb_out(kb), "已创建")


@router.get("/knowledge-bases/{kb_id}")
def get_kb(kb_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    kb = _kb(db, kb_id)
    dc = db.execute(select(func.count()).select_from(Document).where(Document.kb_id == kb.id)).scalar() or 0
    return ok(kb_out(kb, document_count=dc))


@router.put("/knowledge-bases/{kb_id}")
def update_kb(kb_id: str, body: KBIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    kb = _kb(db, kb_id)
    kb.name = body.name
    kb.description = body.description
    kb.embedding_provider_id = body.embedding_provider_id
    kb.embedding_model = body.embedding_model
    db.commit()
    return ok(kb_out(kb), "已更新")


@router.delete("/knowledge-bases/{kb_id}")
def delete_kb(kb_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    kb = _kb(db, kb_id)
    bound = db.execute(select(func.count()).select_from(AgentKBBinding).where(AgentKBBinding.kb_id == kb_id)).scalar() or 0
    if bound:
        raise ApiError(STATE_CONFLICT, f"仍有 {bound} 个 Agent 绑定该知识库，请先解绑")
    docs = db.execute(select(Document).where(Document.kb_id == kb_id)).scalars().all()
    db.execute(delete(DocumentChunk).where(DocumentChunk.kb_id == kb_id))
    db.execute(delete(AgentKBBinding).where(AgentKBBinding.kb_id == kb_id))
    for d in docs:
        p = Path(d.file_path)
        if p.is_file():
            try:
                p.unlink()
            except OSError:
                pass
        db.delete(d)
    db.delete(kb)
    db.commit()
    audit.record(db, operator=user.username, action="kb.delete", target_type="kb", target_id=kb_id)
    return ok({"id": kb_id, "deleted": True}, "已删除")


@router.post("/knowledge-bases/search")
def search(body: SearchIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    scopes = []
    if body.kb_ids:
        for kid in body.kb_ids:
            kb = db.get(KnowledgeBase, kid)
            if not kb:
                raise ApiError(NOT_FOUND, f"知识库不存在：{kid}")
            scopes.append(rag.RetrievalScope(kb_id=kid, top_k=body.top_k, threshold=body.similarity_threshold,
                                             document_ids=body.document_ids))
    else:
        for kb in db.execute(select(KnowledgeBase)).scalars():
            scopes.append(rag.RetrievalScope(kb_id=kb.id, top_k=body.top_k, threshold=body.similarity_threshold,
                                             document_ids=body.document_ids))
    result = rag.search_with_diagnostics(db, scopes, body.query)
    return ok({"query": body.query, "hits": result["hits"], "total": len(result["hits"]), "top_k": body.top_k,
               "similarity_threshold": body.similarity_threshold,
               "below_threshold": result["diagnostics"].get("below_threshold", False),
               "diagnostics": result["diagnostics"]})


@router.post("/knowledge-bases/{kb_id}/documents")
def upload_document(kb_id: str, file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(get_current_user)):
    kb = _kb(db, kb_id)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ApiError(PARAM_ERROR, f"不支持的文件类型：{ext}")
    raw = file.file.read()
    if len(raw) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ApiError(PARAM_ERROR, "文件超过大小限制")
    # replace same-name document
    old = db.execute(select(Document).where(Document.kb_id == kb_id, Document.filename == file.filename)).scalars().first()
    if old:
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == old.id))
        p = Path(old.file_path)
        if p.is_file():
            p.unlink()
        db.delete(old)
        db.commit()
    kb_dir = settings.upload_dir / "kb" / kb_id
    kb_dir.mkdir(parents=True, exist_ok=True)
    stored = kb_dir / f"{uuid.uuid4().hex[:12]}_{Path(file.filename).name}"
    stored.write_bytes(raw)
    doc = Document(kb_id=kb_id, filename=file.filename, file_path=str(stored), file_size=len(raw), status="uploading")
    db.add(doc)
    db.commit()
    db.refresh(doc)
    _index_in_background(doc.id)
    audit.record(db, operator=user.username, action="kb.upload", target_type="kb", target_id=kb_id,
                 detail={"filename": file.filename})
    return ok(document_out(doc), "已上传，正在后台解析索引")


@router.get("/knowledge-bases/{kb_id}/documents")
def list_documents(kb_id: str, status: str = "", db: Session = Depends(get_db), user=Depends(get_current_user)):
    _kb(db, kb_id)
    stmt = select(Document).where(Document.kb_id == kb_id)
    if status:
        stmt = stmt.where(Document.status == status)
    rows = db.execute(stmt.order_by(Document.created_at.desc())).scalars().all()
    return ok([document_out(d) for d in rows])


@router.delete("/knowledge-bases/{kb_id}/documents/{document_id}")
def delete_document(kb_id: str, document_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    doc = db.get(Document, document_id)
    if not doc or doc.kb_id != kb_id:
        raise ApiError(NOT_FOUND, "文档不存在")
    p = Path(doc.file_path)
    if p.is_file():
        p.unlink()
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    db.delete(doc)
    db.commit()
    return ok({"id": document_id, "deleted": True}, "已删除")


@router.post("/knowledge-bases/{kb_id}/documents/{document_id}/retry")
def retry_document(kb_id: str, document_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    doc = db.get(Document, document_id)
    if not doc or doc.kb_id != kb_id:
        raise ApiError(NOT_FOUND, "文档不存在")
    doc.status = "uploading"
    doc.error_reason = ""
    db.commit()
    _index_in_background(doc.id)
    return ok(document_out(doc), "已重新索引")


@router.post("/knowledge-bases/{kb_id}/reindex")
def reindex(kb_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _kb(db, kb_id)
    docs = db.execute(select(Document).where(Document.kb_id == kb_id)).scalars().all()
    for d in docs:
        d.status = "uploading"
        d.error_reason = ""
    db.commit()
    for d in docs:
        _index_in_background(d.id)
    return ok({"count": len(docs)}, "已开始重建索引")


@router.get("/agents/{agent_id}/knowledge-bases")
def agent_kbs(agent_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not db.get(Agent, agent_id):
        raise ApiError(NOT_FOUND, "Agent 不存在")
    rows = db.execute(select(AgentKBBinding).where(AgentKBBinding.agent_id == agent_id)).scalars().all()
    return ok([kb_binding_out(b) for b in rows])


@router.post("/agents/{agent_id}/knowledge-bases")
def bind_kb(agent_id: str, body: KBBindIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not db.get(Agent, agent_id):
        raise ApiError(NOT_FOUND, "Agent 不存在")
    if not db.get(KnowledgeBase, body.kb_id):
        raise ApiError(NOT_FOUND, "知识库不存在")
    b = db.execute(select(AgentKBBinding).where(AgentKBBinding.agent_id == agent_id,
                                                AgentKBBinding.kb_id == body.kb_id)).scalar_one_or_none()
    if b:
        b.top_k = body.top_k
        b.similarity_threshold = body.similarity_threshold
    else:
        b = AgentKBBinding(agent_id=agent_id, kb_id=body.kb_id, top_k=body.top_k,
                           similarity_threshold=body.similarity_threshold)
        db.add(b)
    db.commit()
    db.refresh(b)
    audit.record(db, operator=user.username, action="kb.bind", target_type="agent", target_id=agent_id,
                 detail={"kb_id": body.kb_id})
    return ok(kb_binding_out(b), "已绑定")


@router.delete("/agents/{agent_id}/knowledge-bases/{kb_id}")
def unbind_kb(agent_id: str, kb_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = db.execute(select(AgentKBBinding).where(AgentKBBinding.agent_id == agent_id,
                                                AgentKBBinding.kb_id == kb_id)).scalar_one_or_none()
    if not b:
        raise ApiError(NOT_FOUND, "绑定不存在")
    db.delete(b)
    db.commit()
    return ok({"kb_id": kb_id, "unbound": True}, "已解绑")

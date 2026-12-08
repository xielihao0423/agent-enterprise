"""Document parsing, chunking, embedding, hybrid retrieval, and indexing."""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.crypto import decrypt_secret
from app.logging_setup import get_logger
from app.models import AgentKBBinding, Document, DocumentChunk, KnowledgeBase, ModelProvider
from app.services import llm

logger = get_logger("rag")

_STOP_BG = {"什么", "怎么", "可以", "是否", "哪些", "现在", "这个", "如何", "请问", "一下", "我们", "你们"}
_HASH_DIM = 512


class EmbeddingConfigError(Exception):
    pass


@dataclass
class RetrievalScope:
    kb_id: str
    top_k: int = 3
    threshold: float = 0.1
    document_ids: list[str] = field(default_factory=list)


# ---------------- parsing & chunking ----------------

def parse_document(path: Path, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if ext == ".docx":
        import docx
        doc = docx.Document(str(path))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts)
    text = path.read_text(encoding="utf-8", errors="strict")
    if "\x00" in text:
        raise ValueError("不支持该文件格式")
    return text


def chunk_text(text: str, size: int | None = None, overlap: int | None = None) -> list[str]:
    size = size or settings.CHUNK_SIZE
    overlap = overlap or settings.CHUNK_OVERLAP
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(para) > size:
            if buf:
                chunks.append(buf)
                buf = ""
            step = max(1, size - overlap)
            for i in range(0, len(para), step):
                piece = para[i:i + size]
                if piece.strip():
                    chunks.append(piece)
            continue
        if len(buf) + len(para) + 1 > size and buf:
            chunks.append(buf)
            buf = para
        else:
            buf = f"{buf}\n{para}" if buf else para
    if buf:
        chunks.append(buf)
    return [c for c in chunks if c.strip()]


# ---------------- embeddings ----------------

def local_embed(text: str) -> list[float]:
    vec = [0.0] * _HASH_DIM
    tokens = [w.lower() for w in re.findall(r"[a-zA-Z0-9]+", text or "")]
    for seg in re.findall(r"[\u4e00-\u9fff]+", text or ""):
        tokens.extend(seg)
        tokens.extend(seg[i:i + 2] for i in range(len(seg) - 1))
    for tok in tokens:
        h = hashlib.md5(tok.encode("utf-8")).digest()
        idx = int.from_bytes(h[:4], "big") % _HASH_DIM
        sign = 1.0 if h[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _provider_target(db: Session, provider_id: str | None, model: str) -> tuple[ModelProvider | None, str]:
    provider = db.get(ModelProvider, provider_id) if provider_id else None
    return provider, model


def resolve_embedding_target(db: Session, kb: KnowledgeBase, *, strict: bool) -> tuple[str, ModelProvider | None, str]:
    """Return (backend, provider, model). backend is 'api' or 'local'."""
    explicit_kb = bool(kb.embedding_provider_id or kb.embedding_model)
    provider, model = _provider_target(db, kb.embedding_provider_id, kb.embedding_model)
    if not provider and not model:
        providers = db.execute(select(ModelProvider).order_by(ModelProvider.created_at)).scalars().all()
        provider = next((p for p in providers if p.api_key_encrypted), None)
        model = settings.DEFAULT_EMBEDDING_MODEL
    if not model and provider and provider.embedding_models:
        model = provider.embedding_models[0]
    model = model or settings.DEFAULT_EMBEDDING_MODEL
    if not provider:
        return "local", None, model
    try:
        key = decrypt_secret(provider.api_key_encrypted)
        if not key:
            raise EmbeddingConfigError("供应商缺少 API Key")
        base = llm.base_url_for(provider.provider_type, provider.base_url)
        llm.embed_texts(base_url=base, api_key=key, model=model, texts=["ping"])
        return "api", provider, model
    except Exception as exc:  # noqa: BLE001
        if explicit_kb or strict:
            raise EmbeddingConfigError(f"Embedding 调用失败（{provider.name}/{model}）：{exc}")
        return "local", None, model


# ---------------- indexing ----------------

def index_document(db: Session, document: Document) -> None:
    kb = db.get(KnowledgeBase, document.kb_id)
    path = Path(document.file_path)
    try:
        document.status = "parsing"
        db.commit()
        text = parse_document(path, document.filename)
        chunks = chunk_text(text)
        if not chunks:
            raise ValueError("文档内容为空")
        document.status = "indexing"
        db.commit()
        backend, provider, model = resolve_embedding_target(db, kb, strict=False)
        if backend == "api":
            key = decrypt_secret(provider.api_key_encrypted)
            base = llm.base_url_for(provider.provider_type, provider.base_url)
            vectors = llm.embed_texts(base_url=base, api_key=key, model=model, texts=chunks)
        else:
            vectors = [local_embed(c) for c in chunks]
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        for seq, (content, vec) in enumerate(zip(chunks, vectors)):
            db.add(DocumentChunk(document_id=document.id, kb_id=document.kb_id, seq=seq, content=content, embedding=vec))
        document.chunk_count = len(chunks)
        document.embedding_backend = backend
        document.embedding_provider_id = provider.id if provider else ""
        document.embedding_model = model
        document.embedding_error = ""
        document.status = "ready"
        document.error_reason = ""
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        document.status = "failed"
        document.error_reason = str(exc)[:500]
        document.embedding_error = str(exc)[:500]
        db.commit()
        logger.warning("index failed doc=%s: %s", document.id, exc)


# ---------------- retrieval ----------------

def _query_terms(query: str) -> list[str]:
    terms: list[str] = []
    for w in re.findall(r"[a-zA-Z0-9]{2,}", query or ""):
        terms.append(w.lower())
    for seg in re.findall(r"[\u4e00-\u9fff]+", query or ""):
        for i in range(len(seg) - 1):
            bg = seg[i:i + 2]
            if bg not in _STOP_BG:
                terms.append(bg)
        if len(seg) == 1:
            terms.append(seg)
    return terms


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


def _lexical_score(terms: list[str], weights: dict[str, float], content: str) -> float:
    total = sum(weights.get(t, 0) for t in terms) or 1.0
    hit = sum(weights.get(t, 0) for t in terms if t in content.lower())
    return hit / total


def search_scopes(db: Session, scopes: list[RetrievalScope], query: str) -> dict:
    diagnostics = {"bound_kbs": len(scopes), "ready_documents": 0, "candidate_chunks": 0, "returned": 0,
                   "max_score": 0.0, "threshold_min": None, "threshold_max": None, "reason": "ok",
                   "below_threshold": False}
    if not scopes:
        diagnostics["reason"] = "no_binding"
        return {"hits": [], "diagnostics": diagnostics}
    if not (query or "").strip():
        diagnostics["reason"] = "empty_query"
        return {"hits": [], "diagnostics": diagnostics}

    terms = _query_terms(query)
    all_chunks: list[tuple[RetrievalScope, DocumentChunk, Document]] = []
    thresholds = []
    for scope in scopes:
        thresholds.append(scope.threshold)
        docs = db.execute(select(Document).where(Document.kb_id == scope.kb_id, Document.status == "ready")).scalars().all()
        if scope.document_ids:
            docs = [d for d in docs if d.id in scope.document_ids]
        diagnostics["ready_documents"] += len(docs)
        doc_map = {d.id: d for d in docs}
        if not docs:
            continue
        chunks = db.execute(select(DocumentChunk).where(DocumentChunk.document_id.in_(doc_map.keys()))).scalars().all()
        diagnostics["candidate_chunks"] += len(chunks)
        for c in chunks:
            all_chunks.append((scope, c, doc_map[c.document_id]))

    if not all_chunks:
        diagnostics["reason"] = "no_ready_document"
        return {"hits": [], "diagnostics": diagnostics}

    # document-frequency term weights across candidate chunks
    df: dict[str, int] = {t: 0 for t in terms}
    for _, c, _ in all_chunks:
        low = c.content.lower()
        for t in terms:
            if t in low:
                df[t] += 1
    n = len(all_chunks)
    weights = {t: math.log((n + 1) / (df[t] + 1)) + 1 for t in terms}

    # query vector per backend group
    query_vectors: dict[str, list[float]] = {}

    def _qv(doc: Document) -> list[float] | None:
        if doc.embedding_backend == "api":
            key_ = f"api:{doc.embedding_provider_id}:{doc.embedding_model}"
            if key_ not in query_vectors:
                provider = db.get(ModelProvider, doc.embedding_provider_id)
                if provider:
                    try:
                        base = llm.base_url_for(provider.provider_type, provider.base_url)
                        query_vectors[key_] = llm.embed_texts(base_url=base, api_key=decrypt_secret(provider.api_key_encrypted),
                                                              model=doc.embedding_model, texts=[query])[0]
                    except Exception:  # noqa: BLE001
                        query_vectors[key_] = []
                else:
                    query_vectors[key_] = []
            return query_vectors[key_]
        key_ = "local"
        if key_ not in query_vectors:
            query_vectors[key_] = local_embed(query)
        return query_vectors[key_]

    scored = []
    for scope, chunk, doc in all_chunks:
        qv = _qv(doc) or []
        vector_score = _cosine(qv, chunk.embedding or [])
        lexical = _lexical_score(terms, weights, chunk.content)
        final = 0.9 * max(vector_score, lexical) + 0.1 * vector_score
        if final >= scope.threshold:
            scored.append((final, vector_score, lexical, scope, chunk, doc))
        else:
            diagnostics["below_threshold"] = True

    scored.sort(key=lambda x: x[0], reverse=True)
    # per-scope top_k
    per_scope: dict[str, list] = {}
    for item in scored:
        per_scope.setdefault(item[3].kb_id, []).append(item)
    final_items = []
    for kb_id, items in per_scope.items():
        top_k = next(s.top_k for s in scopes if s.kb_id == kb_id)
        final_items.extend(items[:top_k])
    final_items.sort(key=lambda x: x[0], reverse=True)

    hits = []
    for final, vec, lex, scope, chunk, doc in final_items:
        kb = db.get(KnowledgeBase, scope.kb_id)
        hits.append({
            "chunk_id": chunk.id, "kb_id": scope.kb_id, "kb_name": kb.name if kb else "",
            "document_id": doc.id, "filename": doc.filename, "content": chunk.content,
            "score": round(final, 4), "vector_score": round(vec, 4), "lexical_score": round(lex, 4),
            "embedding_backend": doc.embedding_backend, "embedding_model": doc.embedding_model,
            "embedding_provider_id": doc.embedding_provider_id,
        })
    diagnostics["returned"] = len(hits)
    if hits:
        diagnostics["max_score"] = hits[0]["score"]
        diagnostics["reason"] = "ok"
    elif diagnostics["reason"] == "ok":
        diagnostics["reason"] = "below_threshold" if diagnostics["below_threshold"] else "ok"
    if thresholds:
        diagnostics["threshold_min"] = min(thresholds)
        diagnostics["threshold_max"] = max(thresholds)
    return {"hits": hits, "diagnostics": diagnostics}


def agent_scopes(db: Session, agent_id: str) -> list[RetrievalScope]:
    bindings = db.execute(select(AgentKBBinding).where(AgentKBBinding.agent_id == agent_id)).scalars().all()
    return [RetrievalScope(kb_id=b.kb_id, top_k=b.top_k, threshold=b.similarity_threshold) for b in bindings]


def search_with_diagnostics(db: Session, scopes: list[RetrievalScope], query: str) -> dict:
    return search_scopes(db, scopes, query)

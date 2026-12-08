"""ORM -> API dict conversion (single output point for times, masks)."""
from __future__ import annotations

from datetime import datetime


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def user_out(u) -> dict:
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "is_admin": u.is_admin}


def agent_out(a, *, sessions_count: int = 0) -> dict:
    return {
        "id": a.id,
        "name": a.name,
        "description": a.description,
        "status": a.status,
        "avatar": a.avatar,
        "created_at": iso(a.created_at),
        "updated_at": iso(a.updated_at),
        "sessions_count": sessions_count,
    }


def role_file_out(rf) -> dict:
    return {"file_type": rf.file_type, "content": rf.content, "version": rf.version, "operator": rf.operator,
            "created_at": iso(rf.created_at)}


def provider_out(p, masked_key: str) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "provider_type": p.provider_type,
        "api_key_masked": masked_key,
        "base_url": p.base_url,
        "available_models": p.available_models or [],
        "embedding_models": p.embedding_models or [],
        "status": p.status,
        "last_error": p.last_error,
        "created_at": iso(p.created_at),
    }


def model_binding_out(b) -> dict | None:
    if not b:
        return None
    return {
        "provider_id": b.provider_id,
        "provider_name": b.provider.name if b.provider else "",
        "provider_type": b.provider.provider_type if b.provider else "",
        "model_name": b.model_name,
        "temperature": b.temperature,
        "max_tokens": b.max_tokens,
        "top_p": b.top_p,
    }


def skill_out(s) -> dict:
    return {"id": s.id, "name": s.name, "description": s.description, "version": s.version,
            "source": s.source, "instructions": s.instructions, "created_at": iso(s.created_at)}


def skill_binding_out(b) -> dict:
    return {"id": b.id, "skill": skill_out(b.skill), "enabled": b.enabled,
            "bound_version": b.bound_version, "bound_at": iso(b.bound_at)}


def kb_out(kb, *, document_count: int = 0) -> dict:
    return {"id": kb.id, "name": kb.name, "description": kb.description,
            "embedding_provider_id": kb.embedding_provider_id, "embedding_model": kb.embedding_model,
            "document_count": document_count, "created_at": iso(kb.created_at)}


def document_out(d) -> dict:
    return {"id": d.id, "kb_id": d.kb_id, "filename": d.filename, "file_size": d.file_size,
            "status": d.status, "error_reason": d.error_reason, "chunk_count": d.chunk_count,
            "embedding_backend": d.embedding_backend, "embedding_model": d.embedding_model,
            "created_at": iso(d.created_at)}


def kb_binding_out(b) -> dict:
    return {"id": b.id, "kb_id": b.kb_id, "kb_name": b.knowledge_base.name if b.knowledge_base else "",
            "top_k": b.top_k, "similarity_threshold": b.similarity_threshold}


def memory_config_out(c) -> dict:
    return {"agent_scope_enabled": c.agent_scope_enabled, "user_scope_enabled": c.user_scope_enabled,
            "session_scope_enabled": c.session_scope_enabled, "write_strategy": c.write_strategy}


def memory_out(m) -> dict:
    return {"id": m.id, "scope": m.scope, "user_id": m.user_id, "session_id": m.session_id,
            "content": m.content, "source": m.source, "created_at": iso(m.created_at)}


def feishu_bot_out(b, masked_secret: str) -> dict:
    return {"id": b.id, "name": b.name, "app_id": b.app_id, "app_secret_masked": masked_secret,
            "agent_id": b.agent_id, "agent_name": b.agent.name if b.agent else "",
            "connection_mode": b.connection_mode, "status": b.status, "last_error": b.last_error,
            "created_at": iso(b.created_at)}


def session_out(s, *, agent_name: str = "", message_count: int = 0) -> dict:
    return {"id": s.id, "agent_id": s.agent_id, "agent_name": agent_name, "user_id": s.user_id,
            "title": s.title, "source": s.source, "chat_type": s.chat_type,
            "external_chat_id": s.external_chat_id, "status": s.status,
            "message_count": message_count, "created_at": iso(s.created_at),
            "last_message_at": iso(s.last_message_at)}


def message_out(m) -> dict:
    return {"id": m.id, "session_id": m.session_id, "role": m.role, "content": m.content,
            "attachments": m.attachments or [], "token_usage": m.token_usage or {},
            "created_at": iso(m.created_at)}


def trace_out(t) -> dict:
    return {"id": t.id, "session_id": t.session_id, "agent_id": t.agent_id, "model_name": t.model_name,
            "provider_type": t.provider_type, "engine": t.engine, "input_tokens": t.input_tokens,
            "output_tokens": t.output_tokens, "tool_calls": t.tool_calls or [],
            "duration_ms": t.duration_ms, "status": t.status, "error_type": t.error_type,
            "error_message": t.error_message, "created_at": iso(t.created_at)}


def audit_out(a) -> dict:
    return {"id": a.id, "operator": a.operator, "action": a.action, "target_type": a.target_type,
            "target_id": a.target_id, "detail": a.detail or {}, "created_at": iso(a.created_at)}

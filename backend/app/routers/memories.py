from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import Pagination, get_current_user, pagination
from app.errors import NOT_FOUND, PARAM_ERROR, ApiError, ok
from app.models import Agent, MemoryEntry
from app.schemas import MemoryConfigIn, MemoryIn
from app.serializers import memory_config_out, memory_out
from app.services.memory import delete_by_scope, get_or_create_config

router = APIRouter(prefix="/agents/{agent_id}", tags=["memories"])


def _agent(db: Session, agent_id: str) -> Agent:
    a = db.get(Agent, agent_id)
    if not a:
        raise ApiError(NOT_FOUND, "Agent 不存在")
    return a


@router.get("/memory-config")
def get_config(agent_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    return ok(memory_config_out(get_or_create_config(db, agent_id)))


@router.put("/memory-config")
def update_config(agent_id: str, body: MemoryConfigIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    cfg = get_or_create_config(db, agent_id)
    for f in ("agent_scope_enabled", "user_scope_enabled", "session_scope_enabled", "write_strategy"):
        v = getattr(body, f)
        if v is not None:
            setattr(cfg, f, v)
    db.commit()
    return ok(memory_config_out(cfg), "已更新")


@router.get("/memories")
def list_memories(agent_id: str, scope: str = "", user_id: str = "", session_id: str = "",
                  pg: Pagination = Depends(pagination), db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    stmt = select(MemoryEntry).where(MemoryEntry.agent_id == agent_id)
    if scope:
        stmt = stmt.where(MemoryEntry.scope == scope)
    if user_id:
        stmt = stmt.where(MemoryEntry.user_id == user_id)
    if session_id:
        stmt = stmt.where(MemoryEntry.session_id == session_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    rows = db.execute(stmt.order_by(MemoryEntry.created_at.desc()).offset(pg.offset).limit(pg.page_size)).scalars().all()
    return ok({"items": [memory_out(m) for m in rows], "total": total, "page": pg.page, "page_size": pg.page_size})


@router.post("/memories")
def add_memory(agent_id: str, body: MemoryIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    if body.scope not in ("agent", "user", "session"):
        raise ApiError(PARAM_ERROR, "scope 必须为 agent/user/session")
    if body.scope == "user" and not body.user_id:
        raise ApiError(PARAM_ERROR, "user 作用域必须提供 user_id")
    if body.scope == "session" and not body.session_id:
        raise ApiError(PARAM_ERROR, "session 作用域必须提供 session_id")
    m = MemoryEntry(agent_id=agent_id, scope=body.scope, user_id=body.user_id, session_id=body.session_id,
                    content=body.content, source="manual")
    db.add(m)
    db.commit()
    db.refresh(m)
    return ok(memory_out(m), "已添加")


@router.delete("/memories/{memory_id}")
def delete_memory(agent_id: str, memory_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    m = db.get(MemoryEntry, memory_id)
    if not m or m.agent_id != agent_id:
        raise ApiError(NOT_FOUND, "记忆不存在")
    db.delete(m)
    db.commit()
    return ok({"id": memory_id, "deleted": True}, "已删除")


@router.delete("/memories")
def clear_memories(agent_id: str, scope: str = "", db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    if scope not in ("agent", "user", "session"):
        raise ApiError(PARAM_ERROR, "scope 必须为 agent/user/session")
    count = delete_by_scope(db, agent_id, scope)
    return ok({"scope": scope, "deleted": count}, "已清理")

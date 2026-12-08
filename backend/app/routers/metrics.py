from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import Pagination, get_current_user, pagination
from app.errors import PARAM_ERROR, ApiError, ok
from app.models import Agent, AuditLog, ChatSession, ExecutionTrace, FeishuBot, Message
from app.serializers import audit_out

router = APIRouter(tags=["metrics"])


@router.get("/audit-logs")
def audit_logs(action: str = "", operator: str = "", target_type: str = "", pg: Pagination = Depends(pagination),
               db: Session = Depends(get_db), user=Depends(get_current_user)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if operator:
        stmt = stmt.where(AuditLog.operator == operator)
    if target_type:
        stmt = stmt.where(AuditLog.target_type == target_type)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc()).offset(pg.offset).limit(pg.page_size)).scalars().all()
    return ok({"items": [audit_out(a) for a in rows], "total": total, "page": pg.page, "page_size": pg.page_size})


@router.get("/metrics/overview")
def overview(db: Session = Depends(get_db), user=Depends(get_current_user)):
    agents = dict(db.execute(select(Agent.status, func.count()).group_by(Agent.status)).all())
    sessions = dict(db.execute(select(ChatSession.status, func.count()).group_by(ChatSession.status)).all())
    messages = db.execute(select(func.count()).select_from(Message)).scalar() or 0
    tok = db.execute(select(func.coalesce(func.sum(ExecutionTrace.input_tokens), 0),
                            func.coalesce(func.sum(ExecutionTrace.output_tokens), 0))).one()
    errors = db.execute(select(func.count()).select_from(ExecutionTrace).where(ExecutionTrace.status == "error")).scalar() or 0
    bots = dict(db.execute(select(FeishuBot.status, func.count()).group_by(FeishuBot.status)).all())
    return ok({"agents": agents, "sessions": sessions, "messages": messages,
               "tokens": {"input": int(tok[0]), "output": int(tok[1])}, "errors": errors, "feishu_bots": bots})


@router.get("/metrics/token-usage")
def token_usage(group_by: str = "day", db: Session = Depends(get_db), user=Depends(get_current_user)):
    if group_by not in ("day", "agent", "model"):
        raise ApiError(PARAM_ERROR, "group_by 必须为 day/agent/model")
    if group_by == "day":
        col = func.date(ExecutionTrace.created_at)
    elif group_by == "agent":
        col = ExecutionTrace.agent_id
    else:
        col = ExecutionTrace.model_name
    rows = db.execute(select(col, func.count(), func.coalesce(func.sum(ExecutionTrace.input_tokens), 0),
                             func.coalesce(func.sum(ExecutionTrace.output_tokens), 0)).group_by(col)).all()
    items = [{"key": str(r[0]), "calls": int(r[1]), "input_tokens": int(r[2]), "output_tokens": int(r[3])} for r in rows]
    return ok({"group_by": group_by, "items": items})


@router.get("/metrics/errors")
def errors(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(select(ExecutionTrace.error_type, func.count()).where(ExecutionTrace.status == "error")
                      .group_by(ExecutionTrace.error_type)).all()
    recent = db.execute(select(ExecutionTrace).where(ExecutionTrace.status == "error")
                        .order_by(ExecutionTrace.created_at.desc()).limit(10)).scalars().all()
    return ok({"by_type": [{"error_type": r[0] or "unknown", "count": int(r[1])} for r in rows],
               "recent": [{"id": t.id, "session_id": t.session_id, "error_type": t.error_type,
                           "error_message": t.error_message, "created_at": t.created_at.isoformat() if t.created_at else None}
                          for t in recent]})

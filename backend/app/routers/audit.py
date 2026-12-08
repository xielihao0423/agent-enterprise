from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, ExecutionTrace, RequestLog, TokenUsage, User
from app.schemas import ExecutionTraceResponse, Page, TokenUsageResponse
from app.security import require_admin
from app.utils import as_dict, page_response, paginate

router = APIRouter(prefix="/api/audit", tags=["audit"])


def parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


@router.get("/logs")
def audit_logs(
    actor: str | None = None,
    action: str | None = None,
    object_type: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(AuditLog)
    if actor:
        query = query.where(AuditLog.actor == actor)
    if action:
        query = query.where(AuditLog.action == action)
    if object_type:
        query = query.where(AuditLog.object_type == object_type)
    if start_time:
        query = query.where(AuditLog.created_at >= parse_time(start_time))
    if end_time:
        query = query.where(AuditLog.created_at <= parse_time(end_time))
    return page_response(paginate(query, page, page_size), as_dict)


@router.get("/token-usage", response_model=Page[TokenUsageResponse])
def token_usage(
    agent_id: int | None = None,
    model_id: int | None = None,
    session_id: int | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(TokenUsage)
    if agent_id:
        query = query.where(TokenUsage.agent_id == agent_id)
    if model_id:
        query = query.where(TokenUsage.model_id == model_id)
    if session_id:
        query = query.where(TokenUsage.session_id == session_id)
    if start_time:
        query = query.where(TokenUsage.created_at >= parse_time(start_time))
    if end_time:
        query = query.where(TokenUsage.created_at <= parse_time(end_time))
    return page_response(paginate(query, page, page_size), TokenUsageResponse.model_validate)


@router.get("/errors")
def error_statistics(
    start_time: str | None = None,
    end_time: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(RequestLog).where(RequestLog.status_code >= 400)
    if start_time:
        query = query.where(RequestLog.created_at >= parse_time(start_time))
    if end_time:
        query = query.where(RequestLog.created_at <= parse_time(end_time))
    items = query.all()
    by_code: dict[str, dict[str, int]] = {}
    for item in items:
        key = str(item.status_code)
        by_code.setdefault(key, {"status_code": item.status_code, "count": 0, "request_errors": 0, "server_errors": 0})
        by_code[key]["count"] += 1
        if 400 <= item.status_code < 500:
            by_code[key]["request_errors"] += 1
        else:
            by_code[key]["server_errors"] += 1
    return {"total": len(items), "items": list(by_code.values())}


@router.get("/request-logs")
def request_logs(
    method: str | None = None,
    path: str | None = None,
    status_code: int | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(RequestLog)
    if method:
        query = query.where(RequestLog.method == method.upper())
    if path:
        query = query.where(RequestLog.path.ilike(f"%{path}%"))
    if status_code:
        query = query.where(RequestLog.status_code == status_code)
    if start_time:
        query = query.where(RequestLog.created_at >= parse_time(start_time))
    if end_time:
        query = query.where(RequestLog.created_at <= parse_time(end_time))
    return page_response(paginate(query, page, page_size), as_dict)


@router.get("/traces", response_model=Page[ExecutionTraceResponse])
def execution_traces(
    agent_id: int | None = None,
    session_id: int | None = None,
    status: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = Query(default=20, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(ExecutionTrace)
    if agent_id:
        query = query.where(ExecutionTrace.agent_id == agent_id)
    if session_id:
        query = query.where(ExecutionTrace.session_id == session_id)
    if status:
        query = query.where(ExecutionTrace.status == status)
    if start_time:
        query = query.where(ExecutionTrace.created_at >= parse_time(start_time))
    if end_time:
        query = query.where(ExecutionTrace.created_at <= parse_time(end_time))
    return page_response(paginate(query, page, page_size), ExecutionTraceResponse.model_validate)

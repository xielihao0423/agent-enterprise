from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, AuditLog, ExecutionTrace, Message, ModelConfig, RequestLog, Session as ChatSession, TokenUsage, ToolCall, User
from app.schemas import ConversationAuditEntry, ExecutionTraceResponse, MessageResponse, Page, TokenUsageResponse, TraceToolCall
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
    page_size: int = Query(default=20, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(AuditLog)
    if actor:
        query = query.where(AuditLog.actor.ilike(f"%{actor}%"))
    if action:
        query = query.where(AuditLog.action == action)
    if object_type:
        query = query.where(AuditLog.object_type == object_type)
    if start_time:
        query = query.where(AuditLog.created_at >= parse_time(start_time))
    if end_time:
        query = query.where(AuditLog.created_at <= parse_time(end_time))
    return page_response(paginate(query.order_by(AuditLog.id.desc()), page, page_size), as_dict)


@router.get("/conversations", response_model=Page[ConversationAuditEntry])
def conversation_audits(
    agent_id: int | None = None,
    session_id: int | None = None,
    tool_name: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = Query(default=20, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    """Return trace-centric conversation history with full tool payloads."""
    query = db.query(ExecutionTrace)
    if agent_id is not None:
        query = query.where(ExecutionTrace.agent_id == agent_id)
    if session_id is not None:
        query = query.where(ExecutionTrace.session_id == session_id)
    if status:
        query = query.where(ExecutionTrace.status == status)
    if tool_name:
        matching_traces = select(ToolCall.trace_id).where(ToolCall.tool_name.ilike(f"%{tool_name.strip()}%"))
        query = query.where(ExecutionTrace.id.in_(matching_traces))
    if keyword:
        matching_messages = select(Message.message_id).where(Message.content.ilike(f"%{keyword.strip()}%"))
        query = query.where(ExecutionTrace.message_id.in_(matching_messages))
    if start_time:
        query = query.where(ExecutionTrace.created_at >= parse_time(start_time))
    if end_time:
        query = query.where(ExecutionTrace.created_at <= parse_time(end_time))

    result = paginate(query.order_by(ExecutionTrace.id.desc()), page, page_size)
    items: list[ConversationAuditEntry] = []
    for trace in result["items"]:
        session = db.get(ChatSession, trace.session_id)
        agent = db.get(Agent, trace.agent_id)
        assistant = db.scalar(select(Message).where(Message.message_id == trace.message_id))
        parent = None
        if assistant and assistant.parent_message_id:
            parent = db.scalar(select(Message).where(Message.message_id == assistant.parent_message_id))
        calls = db.scalars(select(ToolCall).where(ToolCall.trace_id == trace.id).order_by(ToolCall.id)).all()
        items.append(
            ConversationAuditEntry(
                trace_id=trace.id,
                trace_key=trace.trace_key,
                agent_id=trace.agent_id,
                agent_name=agent.name if agent else f"Agent {trace.agent_id}",
                session_id=trace.session_id,
                session_key=session.public_id if session and session.public_id else f"sess_{trace.session_id:06d}",
                session_title=session.title if session else "已删除会话",
                session_source=session.source if session else "unknown",
                message_id=trace.message_id,
                status=trace.status,
                error=trace.error,
                duration_ms=trace.duration_ms,
                events=trace.events or [],
                user_message=MessageResponse.model_validate(parent) if parent else None,
                assistant_message=MessageResponse.model_validate(assistant) if assistant else None,
                tool_calls=[TraceToolCall.model_validate(call) for call in calls],
                token_usage=assistant.token_usage if assistant else {},
                created_at=trace.created_at,
            )
        )
    return {**result, "items": items}


@router.get("/token-usage", response_model=Page[TokenUsageResponse])
def token_usage(
    agent_id: int | None = None,
    model_id: int | None = None,
    session_id: int | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = Query(default=20, le=100),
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
    def serialize_usage(item: TokenUsage) -> TokenUsageResponse:
        data = as_dict(item)
        agent = db.get(Agent, item.agent_id) if item.agent_id else None
        model = db.get(ModelConfig, item.model_id) if item.model_id else None
        session = db.get(ChatSession, item.session_id) if item.session_id else None
        data.update(
            agent_name=agent.name if agent else f"Agent {item.agent_id}",
            model_name=model.name if model else "",
            session_key=session.public_id if session and session.public_id else f"sess_{item.session_id:06d}",
        )
        return TokenUsageResponse.model_validate(data)

    return page_response(paginate(query.order_by(TokenUsage.id.desc()), page, page_size), serialize_usage)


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
    by_code: dict[str, dict[str, Any]] = {}
    for item in items:
        key = str(item.status_code)
        by_code.setdefault(
            key,
            {
                "status_code": item.status_code,
                "count": 0,
                "request_errors": 0,
                "server_errors": 0,
                "latest_path": item.path,
                "latest_error_code": item.error_code,
                "latest_at": item.created_at,
            },
        )
        by_code[key]["count"] += 1
        if 400 <= item.status_code < 500:
            by_code[key]["request_errors"] += 1
        else:
            by_code[key]["server_errors"] += 1
        if item.created_at > by_code[key]["latest_at"]:
            by_code[key]["latest_path"] = item.path
            by_code[key]["latest_error_code"] = item.error_code
            by_code[key]["latest_at"] = item.created_at
    return {"total": len(items), "items": list(by_code.values())}


@router.get("/request-logs")
def request_logs(
    method: str | None = None,
    path: str | None = None,
    status_code: int | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = Query(default=20, le=100),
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
    return page_response(paginate(query.order_by(RequestLog.id.desc()), page, page_size), as_dict)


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
    def serialize_trace(item: ExecutionTrace) -> ExecutionTraceResponse:
        data = as_dict(item)
        agent = db.get(Agent, item.agent_id)
        session = db.get(ChatSession, item.session_id)
        data.update(
            trace_key=item.trace_key,
            agent_name=agent.name if agent else f"Agent {item.agent_id}",
            session_key=session.public_id if session and session.public_id else f"sess_{item.session_id:06d}",
            tool_calls=[TraceToolCall.model_validate(call) for call in item.tool_calls],
        )
        return ExecutionTraceResponse.model_validate(data)

    return page_response(paginate(query.order_by(ExecutionTrace.id.desc()), page, page_size), serialize_trace)

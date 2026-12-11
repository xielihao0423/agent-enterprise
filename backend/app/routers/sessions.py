import asyncio
import threading
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import APIError
from app.events import EventBus
from app.models import (
    AgentModelBinding,
    LongTermMemory,
    Agent,
    ExecutionTrace,
    Message,
    Session as ChatSession,
    TokenUsage,
    ToolCall,
    User,
)
from app.runtime import RuntimeInterrupted, RuntimeRequest
from app.schemas import (
    ExecutionTraceResponse,
    MessageResponse,
    MessageSend,
    Page,
    SessionCreate,
    SessionResponse,
)
from app.security import current_user
from app.services import build_runtime_context
from app.utils import as_dict, get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def get_bus(request: Request) -> EventBus:
    return request.app.state.event_bus


def get_runtime(request: Request):
    return request.app.state.runtime


def serialize_message(message: Message) -> MessageResponse:
    return MessageResponse.model_validate(message)


def serialize_session(db: Session, session: ChatSession) -> SessionResponse:
    """Add stable display identity and list metadata without changing storage."""
    token_totals = db.execute(
        select(
            func.coalesce(func.sum(TokenUsage.prompt_tokens), 0),
            func.coalesce(func.sum(TokenUsage.completion_tokens), 0),
            func.coalesce(func.sum(TokenUsage.total_tokens), 0),
        ).where(TokenUsage.session_id == session.id)
    ).one()
    data = as_dict(session)
    data.update(
        prompt_tokens=int(token_totals[0]),
        completion_tokens=int(token_totals[1]),
        total_tokens=int(token_totals[2]),
        session_key=session.public_id or f"sess_{session.id:06d}",
        agent_name=session.agent.name if session.agent else f"Agent {session.agent_id}",
        message_count=db.scalar(select(func.count(Message.id)).where(Message.session_id == session.id)) or 0,
        trace_count=db.scalar(select(func.count(ExecutionTrace.id)).where(ExecutionTrace.session_id == session.id)) or 0,
        tool_call_count=db.scalar(select(func.count(ToolCall.id)).where(ToolCall.session_id == session.id)) or 0,
        last_message_at=db.scalar(select(func.max(Message.created_at)).where(Message.session_id == session.id)),
    )
    return SessionResponse.model_validate(data)


def ensure_session_access(session: ChatSession, user: User) -> None:
    if user.role != "admin" and session.user_id != user.id:
        raise APIError("FORBIDDEN", "无权访问该会话", 403)


@router.get("", response_model=Page[SessionResponse])
def list_sessions(
    status: str | None = None,
    agent_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    query = db.query(ChatSession)
    if user.role != "admin":
        query = query.where(ChatSession.user_id == user.id)
    if status:
        query = query.where(ChatSession.status == status)
    if agent_id:
        query = query.where(ChatSession.agent_id == agent_id)
    query = query.order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
    return page_response(paginate(query, page, page_size), lambda item: serialize_session(db, item))


@router.post("", response_model=SessionResponse, status_code=201)
def create_session(
    payload: SessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    agent = get_object_or_404(db, Agent, payload.agent_id)
    if agent.status != "active":
        raise APIError("VALIDATION_ERROR", "仅 active Agent 可创建新会话", 422)
    session = ChatSession(agent_id=agent.id, user_id=user.id, title=payload.title)
    db.add(session)
    db.flush()
    record_audit(
        db,
        user.username,
        "create",
        "session",
        session.id,
        {"agent_id": agent.id, "agent_name": agent.name, "session_key": session.public_id, "title": session.title},
    )
    db.commit()
    return serialize_session(db, session)


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    return serialize_session(db, session)


@router.post("/{session_id}/close", response_model=SessionResponse)
def close_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    if session.status == "closed":
        raise APIError("VALIDATION_ERROR", "会话已关闭", 422)
    session.status = "closed"
    session.closed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    record_audit(
        db,
        user.username,
        "close",
        "session",
        session.id,
        {"agent_id": session.agent_id, "session_key": session.public_id, "title": session.title},
    )
    db.commit()
    return serialize_session(db, session)


@router.delete("/{session_id}", status_code=204)
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    bus: EventBus = Depends(get_bus),
):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    state = _running_states.get(session.id)
    if state is not None:
        running_message = db.scalar(select(Message).where(Message.message_id == state["message_id"]))
        if running_message is not None and running_message.status == "draft":
            raise APIError("VALIDATION_ERROR", "推理进行中，请先中断后再删除会话", 422)
        _running_states.pop(session.id, None)

    detail = {
        "session_key": session.public_id,
        "title": session.title,
        "agent_id": session.agent_id,
        "message_count": db.scalar(select(func.count(Message.id)).where(Message.session_id == session.id)) or 0,
        "trace_count": db.scalar(select(func.count(ExecutionTrace.id)).where(ExecutionTrace.session_id == session.id)) or 0,
    }
    record_audit(db, user.username, "delete", "session", session.id, detail)
    db.query(TokenUsage).where(TokenUsage.session_id == session.id).delete(synchronize_session=False)
    db.query(ToolCall).where(ToolCall.session_id == session.id).delete(synchronize_session=False)
    db.query(ExecutionTrace).where(ExecutionTrace.session_id == session.id).delete(synchronize_session=False)
    db.query(LongTermMemory).where(LongTermMemory.session_id == session.id).delete(synchronize_session=False)
    db.query(Message).where(Message.session_id == session.id).delete(synchronize_session=False)
    db.delete(session)
    db.commit()
    bus.publish_threadsafe(session_id, {"type": "session_deleted", "session_id": session_id})


@router.get("/{session_id}/messages", response_model=Page[MessageResponse])
def list_messages(
    session_id: int,
    role: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    query = db.query(Message).where(Message.session_id == session_id).order_by(Message.id.desc())
    if role:
        query = query.where(Message.role == role)
    return page_response(paginate(query, page, page_size), serialize_message)


def _persist_runtime_tool_calls(
    db: Session,
    session: ChatSession,
    trace: ExecutionTrace,
    calls: list[dict[str, Any]],
) -> None:
    for call in calls:
        db.add(
            ToolCall(
                trace_id=trace.id,
                agent_id=session.agent_id,
                session_id=session.id,
                tool_name=call.get("tool_name", "unknown"),
                input=call.get("input", {}),
                output=call.get("output", {}),
                status=call.get("status", "success"),
                duration_ms=call.get("duration_ms", 0),
            )
        )


async def _generate_and_persist(
    db: Session,
    session: ChatSession,
    assistant_message: Message,
    trace: ExecutionTrace,
    query: str,
    history: list[dict[str, str]],
    bus: EventBus,
    runtime,
    settings: Settings,
    interrupt_event: threading.Event,
    resume_prefix: str = "",
) -> Message:
    context = build_runtime_context(db, session, query, settings)
    prompt = context["prompt"]
    # Include prior conversation turns so multi-turn context works.
    # `history` excludes the current user message and the empty draft assistant message.
    prior_turns = [item for item in history if item.get("content", "").strip()]
    if prior_turns:
        history_text = "\n".join(
            f"{'用户' if item['role'] == 'user' else '助手'}: {item['content']}"
            for item in prior_turns
        )
        prompt = f"## 对话历史\n{history_text}\n\n{prompt}"
    if resume_prefix:
        prompt += f"\n\n## 已生成内容\n{resume_prefix}\n\n请从中断点继续，不要重复已生成内容。"
    model = context["model"]
    request = RuntimeRequest(
        agent_id=session.agent_id,
        session_id=session.id,
        user_id=f"user-{session.user_id or 0}",
        message_id=assistant_message.message_id,
        query=query,
        instruction=context["instruction"],
        prompt=prompt,
        history=history,
        model_provider=model.get("provider", ""),
        model_name=model.get("model_name", ""),
        api_key=model.get("api_key", ""),
        base_url=model.get("base_url", ""),
        temperature=model.get("temperature", 0.7),
        max_tokens=model.get("max_tokens", 2048),
        top_p=model.get("top_p", 0.9),
        interrupt_event=interrupt_event,
        resume_prefix=resume_prefix,
    )
    state = {"draft": ""}

    def on_event(event: dict[str, Any]) -> None:
        if event.get("type") == "delta":
            state["draft"] += event.get("content", "")
        elif event.get("type") == "message_draft":
            state["draft"] = event.get("content", state["draft"])
        bus.publish_threadsafe(session.id, event)

    started = time.perf_counter()
    try:
        result = await asyncio.to_thread(runtime.generate_reply, request, on_event)
        assistant_message.content = result.content
        assistant_message.status = "final"
        assistant_message.token_usage = result.token_usage
        trace.status = "success"
        trace.duration_ms = int((time.perf_counter() - started) * 1000)
        trace.events = [*result.events, {"type": "runtime_finished", "engine": "veadk", "at": time.time()}]
        db.add(
            LongTermMemory(
                agent_id=session.agent_id,
                scope="session",
                session_id=session.id,
                content=f"用户询问：{query}",
                source="auto",
                relevance_score=1.0,
            )
        )
        _persist_runtime_tool_calls(db, session, trace, result.tool_calls)
        usage = result.token_usage
        if usage:
            model_id = None
            binding = session.agent.model_binding
            if binding:
                model_id = binding.model_id
            db.add(
                TokenUsage(
                    agent_id=session.agent_id,
                    model_id=model_id,
                    session_id=session.id,
                    prompt_tokens=usage.get("prompt_tokens", 0),
                    completion_tokens=usage.get("completion_tokens", 0),
                    total_tokens=usage.get("total_tokens", 0),
                )
            )
    except RuntimeInterrupted as exc:
        _persist_runtime_tool_calls(db, session, trace, getattr(exc, "tool_calls", []))
        assistant_message.content = state["draft"]
        assistant_message.status = "interrupted"
        trace.status = "interrupted"
        trace.duration_ms = int((time.perf_counter() - started) * 1000)
        trace.events = [*getattr(exc, "events", []), {"type": "runtime_interrupted", "at": time.time()}]
        db.commit()
        bus.publish_threadsafe(
            session.id,
            {"type": "message_final", "message_id": assistant_message.message_id, "content": assistant_message.content, "status": "interrupted"},
        )
        raise asyncio.CancelledError from exc
    except Exception as exc:
        _persist_runtime_tool_calls(db, session, trace, getattr(exc, "tool_calls", []))
        if isinstance(exc, APIError):
            assistant_message.content = exc.message + (f"：{exc.detail}" if exc.detail else "")
        else:
            assistant_message.content = type(exc).__name__
        assistant_message.status = "error"
        trace.status = "error"
        trace.error = str(exc)
        trace.duration_ms = int((time.perf_counter() - started) * 1000)
        trace.events = [*getattr(exc, "events", []), {"type": "runtime_failed", "at": time.time()}]
        db.commit()
        bus.publish_threadsafe(
            session.id,
            {"type": "error", "code": "RUNTIME_ERROR", "message": "veadk 推理失败", "message_id": assistant_message.message_id},
        )
        if isinstance(exc, APIError):
            raise
        raise APIError("RUNTIME_ERROR", "veadk 推理失败", 500, type(exc).__name__) from exc
    db.commit()
    bus.publish_threadsafe(
        session.id,
        {"type": "message_final", "message_id": assistant_message.message_id, "content": assistant_message.content, "status": assistant_message.status},
    )
    return assistant_message


_running_states: dict[int, dict[str, Any]] = {}


@router.post("/{session_id}/messages", response_model=MessageResponse)
async def send_message(
    session_id: int,
    payload: MessageSend,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    bus: EventBus = Depends(get_bus),
    runtime=Depends(get_runtime),
    settings: Settings = Depends(get_settings),
):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    if session.status != "active":
        raise APIError("VALIDATION_ERROR", "会话已关闭，不能继续发送消息", 422)
    if session.agent.status != "active":
        raise APIError("VALIDATION_ERROR", "Agent 当前不可用", 422)
    model_binding = db.scalar(select(AgentModelBinding).where(AgentModelBinding.agent_id == session.agent_id))
    if model_binding is None or model_binding.model is None:
        raise APIError("VALIDATION_ERROR", "Agent 未绑定模型，请先在 Agent 详情的模型 Tab 完成配置", 422)

    title_changed = False
    if session.title == "新会话" and payload.content.strip():
        title = " ".join(payload.content.strip().split())[:80]
        session.title = title
        title_changed = True
        record_audit(
            db,
            user.username,
            "rename",
            "session",
            session.id,
            {"session_key": session.public_id, "from": "新会话", "to": title, "source": "first_message"},
        )

    user_message = Message(
        session_id=session.id,
        role="user",
        content=payload.content,
        status="final",
        message_id=uuid.uuid4().hex,
        attachments=[item.model_dump() for item in payload.attachments],
    )
    db.add(user_message)
    db.commit()
    if title_changed:
        bus.publish_threadsafe(
            session.id,
            {"type": "session_updated", "session_id": session.id, "title": session.title, "agent_id": session.agent_id, "agent_name": session.agent.name},
        )
    bus.publish_threadsafe(session.id, {"type": "message", "message_id": user_message.message_id, "role": "user", "content": user_message.content, "status": "final"})

    assistant_message = Message(
        session_id=session.id,
        role="assistant",
        content="",
        status="draft",
        message_id=uuid.uuid4().hex,
        parent_message_id=user_message.message_id,
    )
    trace = ExecutionTrace(agent_id=session.agent_id, session_id=session.id, message_id=assistant_message.message_id, status="running", events=[])
    db.add_all([assistant_message, trace])
    db.commit()
    bus.publish_threadsafe(session.id, {"type": "status", "status": "running", "message_id": assistant_message.message_id})

    history = [
        {"role": message.role, "content": (message.content or "")[:500]}
        for message in db.scalars(
            select(Message).where(
                Message.session_id == session.id,
                Message.id < user_message.id,
            ).order_by(Message.id.desc()).limit(10)
        ).all()
    ][::-1]
    interrupt_event = threading.Event()
    _running_states[session.id] = {"event": interrupt_event, "message_id": assistant_message.message_id, "query": payload.content, "history": history}
    try:
        return serialize_message(
            await _generate_and_persist(db, session, assistant_message, trace, payload.content, history, bus, runtime, settings, interrupt_event)
        )
    except asyncio.CancelledError:
        return serialize_message(assistant_message)
    finally:
        if assistant_message.status != "interrupted":
            _running_states.pop(session.id, None)


@router.post("/{session_id}/interrupt", response_model=MessageResponse)
def interrupt(session_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    state = _running_states.get(session.id)
    if state is None:
        raise APIError("VALIDATION_ERROR", "当前没有正在运行的推理", 422)
    state["event"].set()
    message = db.scalar(select(Message).where(Message.message_id == state["message_id"]))
    if message:
        message.status = "interrupted"
        db.commit()
        return serialize_message(message)
    raise APIError("NOT_FOUND", "推理消息不存在", 404)


@router.post("/{session_id}/resume", response_model=MessageResponse)
async def resume(
    session_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    bus: EventBus = Depends(get_bus),
    runtime=Depends(get_runtime),
    settings: Settings = Depends(get_settings),
):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    state = _running_states.get(session.id)
    if state is None:
        state = _running_states.get(session.id)
        if state is None:
            raise APIError("VALIDATION_ERROR", "没有可续跑的推理", 422)
    message = db.scalar(select(Message).where(Message.message_id == state["message_id"]))
    trace = db.scalar(select(ExecutionTrace).where(ExecutionTrace.message_id == state["message_id"]))
    if message is None or trace is None:
        raise APIError("NOT_FOUND", "推理消息或轨迹不存在", 404)
    state["event"].clear()
    message.status = "draft"
    db.commit()
    bus.publish_threadsafe(session.id, {"type": "status", "status": "resumed", "message_id": message.message_id})
    try:
        return serialize_message(
            await _generate_and_persist(
                db,
                session,
                message,
                trace,
                state["query"],
                state["history"],
                bus,
                runtime,
                settings,
                state["event"],
                message.content,
            )
        )
    finally:
        _running_states.pop(session.id, None)


@router.post("/{session_id}/attachments", response_model=MessageResponse, status_code=201)
async def upload_attachment(
    session_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    bus: EventBus = Depends(get_bus),
):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    data = await file.read()
    message = Message(
        session_id=session.id,
        role="user",
        content=file.filename or "附件",
        status="final",
        message_id=uuid.uuid4().hex,
        attachments=[
            {
                "filename": file.filename,
                "content_type": file.content_type,
                "size": len(data),
                "content_b64": "",
            }
        ],
    )
    db.add(message)
    db.commit()
    bus.publish_threadsafe(session.id, {"type": "message", "message_id": message.message_id, "role": "user", "content": message.content, "status": "final", "attachments": message.attachments})
    return serialize_message(message)


@router.get("/{session_id}/traces", response_model=Page[ExecutionTraceResponse])
def list_traces(
    session_id: int,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    query = db.query(ExecutionTrace).where(ExecutionTrace.session_id == session_id).order_by(ExecutionTrace.id.desc())
    return page_response(paginate(query, page, page_size), ExecutionTraceResponse.model_validate)


@router.get("/{session_id}/sse")
async def sse(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    bus: EventBus = Depends(get_bus),
):
    session = get_object_or_404(db, ChatSession, session_id)
    ensure_session_access(session, user)
    queue = bus.subscribe(session_id)

    async def stream() -> AsyncIterator[str]:
        try:
            yield 'data: {"type":"status","status":"connected"}\n\n'
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                import json

                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                if event.get("type") == "error":
                    break
        finally:
            bus.unsubscribe(session_id, queue)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

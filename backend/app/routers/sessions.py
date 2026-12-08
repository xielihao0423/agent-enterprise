from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.deps import Pagination, get_current_user, get_current_user_ephemeral, pagination
from app.errors import NOT_FOUND, STATE_CONFLICT, ApiError, ok
from app.models import (
    Agent, ChatSession, ExecutionTrace, MemoryEntry, Message, SkillInstallRequest,
)
from app.schemas import MessageIn, SessionStatusIn
from app.serializers import message_out, session_out, trace_out
from app.services import audit, session_events
from app.services.runtime import run_manager

router = APIRouter(tags=["sessions"])


def _get_session(db: Session, session_id: str) -> ChatSession:
    s = db.get(ChatSession, session_id)
    if not s:
        raise ApiError(NOT_FOUND, "会话不存在")
    return s


def _sess_out(db: Session, s: ChatSession) -> dict:
    mc = db.execute(select(func.count()).select_from(Message).where(Message.session_id == s.id)).scalar() or 0
    return session_out(s, agent_name=s.agent.name if s.agent else "", message_count=mc)


def _publish_status(db: Session, s: ChatSession) -> None:
    session_events.bus.publish_from_thread(s.id, session_events.status_event(_sess_out(db, s)))


@router.get("/sessions/{session_id}")
def get_session(session_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    s = _get_session(db, session_id)
    return ok(_sess_out(db, s))


@router.get("/sessions/{session_id}/messages")
def list_messages(session_id: str, pg: Pagination = Depends(pagination), db: Session = Depends(get_db),
                  user=Depends(get_current_user)):
    _get_session(db, session_id)
    total = db.execute(select(func.count()).select_from(Message).where(Message.session_id == session_id)).scalar() or 0
    rows = db.execute(select(Message).where(Message.session_id == session_id).order_by(Message.created_at)
                      .offset(pg.offset).limit(pg.page_size)).scalars().all()
    return ok({"items": [message_out(m) for m in rows], "total": total, "page": pg.page, "page_size": pg.page_size})


@router.post("/sessions/{session_id}/messages")
def send_message(session_id: str, body: MessageIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    s = _get_session(db, session_id)
    if s.status == "closed":
        raise ApiError(STATE_CONFLICT, "会话已关闭")
    if s.status == "running" or run_manager.is_running(session_id):
        raise ApiError(STATE_CONFLICT, "会话正在执行，请等待完成或中断")
    if not body.content.strip() and not body.attachments:
        raise ApiError(1001, "消息内容不能为空")
    msg = Message(session_id=session_id, role="user", content=body.content, attachments=body.attachments)
    db.add(msg)
    if not s.title or s.title == "新对话":
        s.title = (body.content or "附件消息")[:50]
    s.last_message_at = datetime.now(UTC)
    s.status = "running"
    db.commit()
    db.refresh(msg)
    session_events.bus.publish_from_thread(session_id, session_events.message_event(session_id, message_out(msg)))
    _publish_status(db, s)
    audit.record(db, operator=user.username, action="session.message", target_type="session", target_id=session_id)
    if not run_manager.start(session_id):
        s.status = "running"
        db.commit()
    return ok({"message": message_out(msg), "session": _sess_out(db, s)}, "消息已发送，Agent 正在执行")


@router.post("/sessions/{session_id}/interrupt")
def interrupt(session_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    s = _get_session(db, session_id)
    if s.status != "running":
        raise ApiError(STATE_CONFLICT, "会话当前不处于执行状态")
    run_manager.interrupt(session_id)
    s.status = "interrupted"
    db.commit()
    _publish_status(db, s)
    audit.record(db, operator=user.username, action="session.interrupt", target_type="session", target_id=session_id)
    return ok({"id": s.id, "status": s.status}, "已请求中断")


@router.post("/sessions/{session_id}/resume")
def resume(session_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    s = _get_session(db, session_id)
    if s.status != "interrupted":
        raise ApiError(STATE_CONFLICT, "只有 interrupted 状态可以续跑")
    s.status = "running"
    db.commit()
    _publish_status(db, s)
    if not run_manager.start(session_id):
        s.status = "running"
        db.commit()
    audit.record(db, operator=user.username, action="session.resume", target_type="session", target_id=session_id)
    return ok({"id": s.id, "status": "running"}, "已续跑")


@router.patch("/sessions/{session_id}/status")
def update_status(session_id: str, body: SessionStatusIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    s = _get_session(db, session_id)
    if body.action != "close":
        raise ApiError(1001, "不支持的操作")
    if s.status == "running" or run_manager.is_running(session_id):
        raise ApiError(STATE_CONFLICT, "执行中无法关闭会话")
    s.status = "closed"
    db.commit()
    _publish_status(db, s)
    audit.record(db, operator=user.username, action="session.close", target_type="session", target_id=session_id)
    return ok({"id": s.id, "status": s.status}, "已关闭")


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    s = _get_session(db, session_id)
    if s.status == "running" or run_manager.is_running(session_id):
        raise ApiError(STATE_CONFLICT, "执行中无法删除会话")
    msgs = db.execute(select(Message).where(Message.session_id == session_id)).scalars().all()
    from pathlib import Path
    for m in msgs:
        for att in m.attachments or []:
            url = att.get("url", "")
            if url.startswith("/uploads/"):
                p = settings.upload_dir / url[len("/uploads/"):]
                if p.is_file():
                    try:
                        Path(p).unlink()
                    except OSError:
                        pass
    db.execute(delete(Message).where(Message.session_id == session_id))
    db.execute(delete(ExecutionTrace).where(ExecutionTrace.session_id == session_id))
    db.execute(delete(MemoryEntry).where(MemoryEntry.session_id == session_id))
    db.execute(delete(SkillInstallRequest).where(SkillInstallRequest.session_id == session_id))
    db.delete(s)
    db.commit()
    session_events.bus.close_session(session_id)
    audit.record(db, operator=user.username, action="session.delete", target_type="session", target_id=session_id)
    return ok({"id": session_id, "deleted": True}, "会话已删除")


@router.get("/sessions/{session_id}/traces")
def traces(session_id: str, pg: Pagination = Depends(pagination), db: Session = Depends(get_db),
           user=Depends(get_current_user)):
    _get_session(db, session_id)
    total = db.execute(select(func.count()).select_from(ExecutionTrace).where(ExecutionTrace.session_id == session_id)).scalar() or 0
    rows = db.execute(select(ExecutionTrace).where(ExecutionTrace.session_id == session_id)
                      .order_by(ExecutionTrace.created_at.desc()).offset(pg.offset).limit(pg.page_size)).scalars().all()
    return ok({"items": [trace_out(t) for t in rows], "total": total, "page": pg.page, "page_size": pg.page_size})


@router.get("/sessions/{session_id}/events")
async def stream_events(session_id: str, user=Depends(get_current_user_ephemeral)):
    if not settings.SSE_ENABLED:
        raise ApiError(NOT_FOUND, "SSE 未启用")
    db = SessionLocal()
    try:
        s = db.get(ChatSession, session_id)
        if not s:
            raise ApiError(NOT_FOUND, "会话不存在")
        snapshot_session = _sess_out(db, s)
        msgs = db.execute(select(Message).where(Message.session_id == session_id)
                          .order_by(Message.created_at.desc()).limit(settings.SSE_SNAPSHOT_MESSAGE_LIMIT)).scalars().all()
        snapshot_messages = [message_out(m) for m in reversed(msgs)]
    finally:
        db.close()

    async def gen():
        yield f"retry: {settings.SSE_RETRY_MS}\n\n"
        sub = session_events.bus.subscribe(session_id, settings.SSE_QUEUE_SIZE)
        try:
            yield session_events.format_sse(session_events.snapshot_event(snapshot_session, snapshot_messages))
            while True:
                try:
                    item = await asyncio.wait_for(sub.queue.get(), timeout=settings.SSE_HEARTBEAT_SECONDS)
                except asyncio.TimeoutError:
                    yield session_events.format_sse(session_events.ping_event())
                    continue
                if item is session_events.SENTINEL:
                    break
                yield session_events.format_sse(item)
                if item.get("event") == "deleted":
                    break
        except Exception as exc:  # noqa: BLE001
            yield session_events.format_sse(session_events.build_event("error", {"code": "stream_error", "message": str(exc)[:200]}))
        finally:
            session_events.bus.unsubscribe(sub)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    })

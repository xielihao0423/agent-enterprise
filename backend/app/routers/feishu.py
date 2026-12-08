import asyncio
import json
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import APIError
from app.events import EventBus
from app.models import Agent, ExecutionTrace, FeishuBot, Message, Session as ChatSession, User
from app.routers.sessions import _generate_and_persist, get_bus, get_runtime
from app.schemas import FeishuBotCreate, FeishuBotResponse, FeishuBotUpdate, Page
from app.security import current_user, decrypt_secret, encrypt_secret, mask_secret, require_admin
from app.services import send_feishu_text
from app.utils import as_dict, get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api", tags=["feishu"])


def serialize_bot(bot: FeishuBot, settings: Settings) -> FeishuBotResponse:
    data = as_dict(bot)
    try:
        secret = decrypt_secret(bot.app_secret_encrypted, settings.encryption_key)
    except ValueError:
        secret = "invalid"
    data["app_secret_masked"] = mask_secret(secret)
    return FeishuBotResponse.model_validate(data)


@router.get("/feishu-bots", response_model=Page[FeishuBotResponse])
def list_bots(
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    query = db.query(FeishuBot)
    if status:
        query = query.where(FeishuBot.status == status)
    return page_response(paginate(query, page, page_size), lambda item: serialize_bot(item, settings))


@router.post("/feishu-bots", response_model=FeishuBotResponse, status_code=201)
def create_bot(
    payload: FeishuBotCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    if payload.agent_id:
        get_object_or_404(db, Agent, payload.agent_id)
    bot = FeishuBot(
        name=payload.name,
        app_id=payload.app_id,
        app_secret_encrypted=encrypt_secret(payload.app_secret, settings.encryption_key),
        verification_token_encrypted=encrypt_secret(payload.verification_token, settings.encryption_key),
        encrypt_key_encrypted=encrypt_secret(payload.encrypt_key, settings.encryption_key),
        mode=payload.mode,
        agent_id=payload.agent_id,
        status="offline",
    )
    db.add(bot)
    db.flush()
    if bot.mode == "long_connection":
        bot.status = "online"
        db.commit()
        request.app.state.feishu_long_connections.start_bot(bot.id)
    else:
        db.commit()
    record_audit(db, user.username, "create", "feishu_bot", bot.id, {"app_id": bot.app_id})
    db.commit()
    return serialize_bot(bot, settings)


@router.put("/feishu-bots/{bot_id}", response_model=FeishuBotResponse)
def update_bot(
    bot_id: int,
    payload: FeishuBotUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    values = payload.model_dump(exclude_unset=True)
    for field in ("app_secret", "verification_token", "encrypt_key"):
        value = values.pop(field, None)
        if value:
            setattr(bot, f"{field}_encrypted", encrypt_secret(value, settings.encryption_key))
    if "agent_id" in values and values["agent_id"]:
        get_object_or_404(db, Agent, values["agent_id"])
    for field, value in values.items():
        setattr(bot, field, value)
    if bot.mode == "long_connection":
        bot.status = "online"
        db.commit()
        request.app.state.feishu_long_connections.start_bot(bot.id)
    else:
        bot.status = "online" if bot.mode == "webhook" else bot.status
        request.app.state.feishu_long_connections.stop_bot(bot.id)
        db.commit()
    record_audit(db, user.username, "update", "feishu_bot", bot.id, {"fields": list(values)})
    db.commit()
    return serialize_bot(bot, settings)


@router.delete("/feishu-bots/{bot_id}", status_code=204)
def delete_bot(bot_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    request.app.state.feishu_long_connections.stop_bot(bot_id)
    record_audit(db, user.username, "delete", "feishu_bot", bot_id, {})
    db.delete(bot)
    db.commit()


@router.put("/feishu-bots/{bot_id}/agent-binding", response_model=FeishuBotResponse)
def bind_agent(
    bot_id: int,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    agent_id = payload.get("agent_id")
    if agent_id:
        agent = get_object_or_404(db, Agent, int(agent_id))
        existing = db.scalar(select(FeishuBot).where(FeishuBot.agent_id == agent.id, FeishuBot.id != bot.id))
        if existing:
            raise APIError("VALIDATION_ERROR", "每个 Agent 只能绑定一个飞书机器人", 422)
        bot.agent_id = agent.id
    else:
        bot.agent_id = None
    record_audit(db, user.username, "bind_agent", "feishu_bot", bot.id, {"agent_id": bot.agent_id})
    db.commit()
    return serialize_bot(bot, settings)


def _message_content(message: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    content_raw = message.get("content", "{}")
    try:
        content = json.loads(content_raw)
    except Exception:
        content = {"text": str(content_raw)}
    text = content.get("text") or content.get("file_name") or message.get("message_type", "message")
    attachments: list[dict[str, Any]] = []
    if message.get("message_type") in {"file", "image"}:
        key = content.get("file_key") or content.get("image_key")
        attachments.append({"filename": content.get("file_name", ""), "content_type": message.get("message_type"), "size": 0, "content_b64": "", "external_key": key})
    return text, attachments


async def _process_feishu_message(
    db: Session,
    bot: FeishuBot,
    chat_id: str,
    text: str,
    attachments: list[dict[str, Any]],
    bus: EventBus | Any,
    runtime,
    settings: Settings,
) -> tuple[int, Message, dict[str, Any]]:
    session = db.scalar(select(ChatSession).where(ChatSession.source == "feishu", ChatSession.external_id == chat_id))
    if session is None:
        session = ChatSession(agent_id=bot.agent_id, user_id=None, title=f"飞书会话 {chat_id[-6:]}", source="feishu", external_id=chat_id)
        db.add(session)
        db.commit()
    user_message = Message(session_id=session.id, role="user", content=text, status="final", message_id=uuid.uuid4().hex, attachments=attachments)
    assistant_message = Message(session_id=session.id, role="assistant", content="", status="draft", message_id=uuid.uuid4().hex, parent_message_id=user_message.message_id)
    trace = ExecutionTrace(agent_id=session.agent_id, session_id=session.id, message_id=assistant_message.message_id, status="running")
    db.add_all([user_message, assistant_message, trace])
    db.commit()
    publish: Callable[[int, dict[str, Any]], None] = getattr(bus, "publish_threadsafe")
    publish(session.id, {"type": "message", "message_id": user_message.message_id, "role": "user", "content": text, "status": "final"})
    result = await _generate_and_persist(
        db,
        session,
        assistant_message,
        trace,
        text,
        [{"role": "user", "content": text}],
        bus,
        runtime,
        settings,
        __import__("threading").Event(),
    )
    send_result = send_feishu_text(bot, result.content, chat_id, "chat_id", settings)
    return session.id, result, send_result


@router.post("/feishu/webhook/{bot_id}")
async def feishu_webhook(
    bot_id: int,
    request: Request,
    db: Session = Depends(get_db),
    bus: EventBus = Depends(get_bus),
    runtime=Depends(get_runtime),
    settings: Settings = Depends(get_settings),
):
    body = await request.json()
    bot = get_object_or_404(db, FeishuBot, bot_id)
    supplied_token = body.get("token") or body.get("header", {}).get("token")
    if not bot.verification_token_encrypted or not supplied_token or supplied_token != decrypt_secret(bot.verification_token_encrypted, settings.encryption_key):
        raise APIError("UNAUTHORIZED", "飞书 Webhook 验证失败", 401)
    if body.get("type") == "url_verification" or body.get("header", {}).get("event_type") == "url_verification":
        return {"challenge": body.get("challenge", "")}
    if bot.agent_id is None:
        raise APIError("VALIDATION_ERROR", "机器人未绑定 Agent", 422)
    event = body.get("event", {})
    message = event.get("message")
    if not message or not message.get("chat_id"):
        return {"success": False, "message": "忽略非消息事件"}
    chat_id = message["chat_id"]
    text, attachments = _message_content(message)
    try:
        session_id, result, send_result = await _process_feishu_message(db, bot, chat_id, text, attachments, bus, runtime, settings)
    except Exception as exc:
        raise APIError("RUNTIME_ERROR", "飞书消息处理失败", 500, type(exc).__name__) from exc
    return {"success": True, "session_id": session_id, "message_id": result.message_id, "feishu": send_result}

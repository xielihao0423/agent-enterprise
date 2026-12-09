import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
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
from app.schemas import (
    FeishuBotCreate,
    FeishuBotResponse,
    FeishuBotScanConfirm,
    FeishuBotScanResponse,
    FeishuBotUpdate,
    Page,
)
from app.security import current_user, decrypt_secret, encrypt_secret, mask_secret, require_admin
from app.services import send_feishu_text
from app.utils import as_dict, get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api", tags=["feishu"])


def serialize_bot(bot: FeishuBot, settings: Settings) -> FeishuBotResponse:
    data = as_dict(bot)
    if bot.app_secret_encrypted:
        try:
            secret = decrypt_secret(bot.app_secret_encrypted, settings.encryption_key)
        except ValueError:
            secret = "invalid"
        data["app_secret_masked"] = mask_secret(secret)
    else:
        data["app_secret_masked"] = ""
    return FeishuBotResponse.model_validate(data)


@router.get("/feishu-bots", response_model=Page[FeishuBotResponse])
def list_bots(
    status: str | None = None,
    page: int = 1,
    page_size: int = 100,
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
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    if payload.agent_id:
        get_object_or_404(db, Agent, payload.agent_id)
    bot = FeishuBot(name=payload.name, mode=payload.mode, agent_id=payload.agent_id, status="scan_pending")
    db.add(bot)
    db.flush()
    record_audit(db, user.username, "create", "feishu_bot", bot.id, {"name": bot.name})
    db.commit()
    return serialize_bot(bot, settings)


@router.put("/feishu-bots/{bot_id}", response_model=FeishuBotResponse)
def update_bot(
    bot_id: int,
    payload: FeishuBotUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    values = payload.model_dump(exclude_unset=True)
    if "agent_id" in values and values["agent_id"]:
        get_object_or_404(db, Agent, values["agent_id"])
    for field, value in values.items():
        setattr(bot, field, value)
    record_audit(db, user.username, "update", "feishu_bot", bot.id, {"fields": list(values)})
    db.commit()
    return serialize_bot(bot, settings)


@router.delete("/feishu-bots/{bot_id}", status_code=204)
def delete_bot(bot_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    bot = get_object_or_404(db, FeishuBot, bot_id)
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


def _simple_qr_svg(content: str) -> str:
    """Tiny visual QR-style placeholder until the scan endpoint is configured.

    The authoritative code is in `binding_code`; the endpoint URL must still be
    supplied through AGENT_ENT_FEISHU_SCAN_URL for production.
    """
    import base64
    import hashlib

    digest = hashlib.sha256(content.encode()).digest()
    cells = 21
    rects = []
    for y in range(cells):
        for x in range(cells):
            bit = (digest[(y * cells + x) % len(digest)] >> ((x + y) % 8)) & 1
            if bit:
                rects.append(f'<rect x="{x}" y="{y}" width="1" height="1"/>')
    data = base64.b64encode(content.encode()).decode()
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {cells + 4} {cells + 4}" '
        f'shape-rendering="crispEdges" role="img" aria-label="飞书扫码绑定二维码"><rect width="100%" height="100%" fill="#fff"/>'
        f'<g fill="#0f172a" transform="translate(2,2)">{"".join(rects)}</g>'
        f'<desc>{data}</desc></svg>'
    )


@router.post("/feishu-bots/{bot_id}/scan", response_model=FeishuBotScanResponse)
def create_scan_binding(
    bot_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    if bot.status not in {"scan_pending", "offline"}:
        raise APIError("VALIDATION_ERROR", "当前机器人状态不支持重新生成扫码绑定", 422)
    now = datetime.now(timezone.utc)
    bot.binding_code = secrets.token_urlsafe(24)
    bot.binding_payload = settings.feishu_scan_url.format(binding_code=bot.binding_code) if settings.feishu_scan_url else f"agentent://feishu/bind/{bot.binding_code}"
    bot.binding_expires_at = now + timedelta(minutes=5)
    bot.status = "scan_pending"
    db.commit()
    return FeishuBotScanResponse(bot_id=bot.id, binding_code=bot.binding_code, qr_svg=_simple_qr_svg(bot.binding_payload), expires_at=bot.binding_expires_at)


@router.post("/feishu-bots/{bot_id}/scan/confirm", response_model=FeishuBotResponse)
def confirm_scan_binding(
    bot_id: int,
    payload: FeishuBotScanConfirm,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    if not bot.binding_code or bot.binding_code != payload.binding_code:
        raise APIError("VALIDATION_ERROR", "绑定码无效", 422)
    if bot.binding_expires_at and bot.binding_expires_at < datetime.now(timezone.utc):
        raise APIError("VALIDATION_ERROR", "绑定码已过期，请重新生成二维码", 422)
    if db.scalar(select(FeishuBot.id).where(FeishuBot.app_id == payload.app_id, FeishuBot.id != bot.id)):
        raise APIError("VALIDATION_ERROR", "该飞书应用已绑定其他机器人", 422)
    bot.app_id = payload.app_id
    bot.app_secret_encrypted = encrypt_secret(payload.app_secret, settings.encryption_key)
    bot.verification_token_encrypted = encrypt_secret(payload.verification_token, settings.encryption_key)
    bot.encrypt_key_encrypted = encrypt_secret(payload.encrypt_key, settings.encryption_key)
    bot.binding_code = None
    bot.binding_payload = ""
    bot.binding_expires_at = None
    bot.status = "online"
    record_audit(db, user.username, "scan_bind", "feishu_bot", bot.id, {"app_id": bot.app_id})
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
    session = db.scalar(select(ChatSession).where(ChatSession.source == "feishu", ChatSession.external_id == chat_id))
    if session is None:
        session = ChatSession(agent_id=bot.agent_id, user_id=None, title=f"飞书会话 {chat_id[-6:]}", source="feishu", external_id=chat_id)
        db.add(session)
        db.commit()
    text, attachments = _message_content(message)
    user_message = Message(session_id=session.id, role="user", content=text, status="final", message_id=uuid.uuid4().hex, attachments=attachments)
    assistant_message = Message(session_id=session.id, role="assistant", content="", status="draft", message_id=uuid.uuid4().hex, parent_message_id=user_message.message_id)
    trace = ExecutionTrace(agent_id=session.agent_id, session_id=session.id, message_id=assistant_message.message_id, status="running")
    db.add_all([user_message, assistant_message, trace])
    db.commit()
    bus.publish_threadsafe(session.id, {"type": "message", "message_id": user_message.message_id, "role": "user", "content": text, "status": "final"})
    try:
        result = await _generate_and_persist(db, session, assistant_message, trace, text, [{"role": "user", "content": text}], bus, runtime, settings, __import__("threading").Event())
    except Exception as exc:
        raise APIError("RUNTIME_ERROR", "飞书消息处理失败", 500, type(exc).__name__) from exc
    send_result = send_feishu_text(bot, result.content, chat_id, "chat_id", settings)
    return {"success": True, "session_id": session.id, "message_id": result.message_id, "feishu": send_result}

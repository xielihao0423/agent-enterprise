import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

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
    FeishuBotScanResponse,
    FeishuBotUpdate,
    FeishuBotUserAuthorizationResponse,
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
    data["has_user_access_token"] = bool(bot.user_access_token_encrypted)
    if bot.user_access_token_encrypted and bot.user_authorization_status == "not_authorized":
        data["user_authorization_status"] = "authorized"
    if bot.user_access_token_expires_at is not None:
        expires_at = bot.user_access_token_expires_at
        expires_at = expires_at.replace(tzinfo=timezone.utc) if expires_at.tzinfo is None else expires_at.astimezone(timezone.utc)
        if expires_at <= datetime.now(timezone.utc) and bot.user_access_token_encrypted:
            data["user_authorization_status"] = "expired"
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
    bot = FeishuBot(
        name=payload.name,
        mode=payload.mode,
        agent_id=payload.agent_id,
        status="scan_pending",
    )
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
def delete_bot(bot_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    request.app.state.feishu_registrations.cancel(bot_id)
    request.app.state.feishu_user_authorizations.cancel(bot_id)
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


def _qr_svg(content: str) -> str:
    """Generate a standards-compliant QR code for the official auth URL."""
    import qrcode
    from qrcode.image.svg import SvgPathImage

    image = qrcode.make(content, image_factory=SvgPathImage, box_size=12, border=4)
    svg = image.to_string().decode("utf-8")
    return svg[svg.index("<svg"):]


@router.post("/feishu-bots/{bot_id}/scan", response_model=FeishuBotScanResponse)
def create_scan_binding(
    bot_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    if bot.status not in {"scan_pending", "scan_failed", "offline"}:
        raise APIError("VALIDATION_ERROR", "当前机器人状态不支持重新生成扫码绑定", 422)
    bot.binding_code = secrets.token_urlsafe(24)
    bot.binding_payload = ""
    bot.binding_expires_at = None
    bot.status = "scan_pending"
    record_audit(db, user.username, "scan_start", "feishu_bot", bot.id, {"provider": "lark-oapi.register_app", "create_only": True})
    db.commit()
    binding_code = bot.binding_code
    manager = request.app.state.feishu_registrations
    state = manager.start(
        bot.id,
        binding_code,
        user.username,
        settings,
        request.app.state.feishu_long_connections.start_bot,
    )
    if not state.ready.wait(timeout=settings.request_timeout_seconds):
        manager.cancel(bot.id)
        raise APIError("CONNECTION_FAILED", "飞书官方授权链接获取超时，请检查网络后重试", 504)
    if not state.url:
        raise APIError("CONNECTION_FAILED", "飞书官方授权链接获取失败", 502, state.error or "unknown error")
    return FeishuBotScanResponse(
        bot_id=bot.id,
        binding_code=binding_code,
        authorization_url=state.url,
        qr_svg=_qr_svg(state.url),
        expires_at=state.expires_at or datetime.now(timezone.utc) + timedelta(seconds=state.expire_in),
    )


@router.post("/feishu-bots/{bot_id}/user-authorization", response_model=FeishuBotUserAuthorizationResponse)
def create_user_authorization(
    bot_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    bot = get_object_or_404(db, FeishuBot, bot_id)
    if not bot.app_id or not bot.app_secret_encrypted:
        raise APIError("VALIDATION_ERROR", "请先完成机器人扫码创建，再发起用户授权", 422)
    manager = request.app.state.feishu_user_authorizations
    state = manager.start(bot.id, user.username, settings)
    if not state.ready.wait(timeout=settings.request_timeout_seconds):
        manager.cancel(bot.id)
        raise APIError("CONNECTION_FAILED", "飞书用户授权链接获取超时，请检查网络后重试", 504)
    if not state.url:
        raise APIError("CONNECTION_FAILED", "飞书用户授权链接获取失败", 502, state.error or "unknown error")
    return FeishuBotUserAuthorizationResponse(
        bot_id=bot.id,
        authorization_url=state.url,
        qr_svg=_qr_svg(state.url),
        expires_at=state.expires_at or datetime.now(timezone.utc) + timedelta(seconds=state.expires_in),
    )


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
    feishu_message_id: str | None = None,
) -> tuple[int, Message, dict[str, Any]]:
    """Shared Webhook/WebSocket path: dedup, persist, generate, then send exactly once.

    Feishu delivers events at-least-once; ``feishu_message_id`` (om_ ...) is the
    only reliable identity, so we key the user message on it and skip redelivered
    events instead of running the model and replying again.
    """
    session = db.scalar(select(ChatSession).where(ChatSession.source == "feishu", ChatSession.external_id == chat_id))
    if session is not None and feishu_message_id:
        existing = db.scalar(select(Message).where(Message.feishu_message_id == feishu_message_id))
        if existing is not None:
            # Redelivered event: already persisted, never re-run or re-reply.
            return session.id, existing, {"deduplicated": True}
    if session is None:
        session = ChatSession(agent_id=bot.agent_id, user_id=None, title=f"飞书会话 {chat_id[-6:]}", source="feishu", external_id=chat_id)
        db.add(session)
        db.commit()
    user_message = Message(session_id=session.id, role="user", content=text, status="final", message_id=uuid.uuid4().hex, attachments=attachments, feishu_message_id=feishu_message_id or None)
    assistant_message = Message(session_id=session.id, role="assistant", content="", status="draft", message_id=uuid.uuid4().hex, parent_message_id=user_message.message_id)
    trace = ExecutionTrace(agent_id=session.agent_id, session_id=session.id, message_id=assistant_message.message_id, status="running")
    db.add_all([user_message, assistant_message, trace])
    db.commit()
    publish: Callable[[int, dict[str, Any]], None] = bus.publish_threadsafe
    publish(session.id, {"type": "message", "message_id": user_message.message_id, "role": "user", "content": text, "status": "final"})
    try:
        result = await _generate_and_persist(db, session, assistant_message, trace, text, [{"role": "user", "content": text}], bus, runtime, settings, __import__("threading").Event())
    except Exception as exc:
        raise APIError("RUNTIME_ERROR", "飞书消息处理失败", 500, type(exc).__name__) from exc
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
    session_id, result, send_result = await _process_feishu_message(
        db,
        bot,
        chat_id,
        *_message_content(message),
        bus,
        runtime,
        settings,
        feishu_message_id=message.get("message_id"),
    )
    return {"success": True, "session_id": session_id, "message_id": result.message_id, "feishu": send_result}

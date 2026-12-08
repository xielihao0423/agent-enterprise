from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.database import get_db
from app.deps import get_current_user
from app.errors import NOT_FOUND, PARAM_ERROR, STATE_CONFLICT, ApiError, ok
from app.models import Agent, ChatSession, FeishuBot
from app.schemas import FeishuBindIn, FeishuBotIn, FeishuBotUpdateIn, FeishuSendIn
from app.serializers import feishu_bot_out, session_out
from app.services import audit
from app.services.feishu import _client_for, handle_event_payload, lc_manager

router = APIRouter(tags=["feishu"])


def _masked(b: FeishuBot) -> str:
    try:
        return mask_secret(decrypt_secret(b.app_secret_encrypted))
    except Exception:  # noqa: BLE001
        return "****"


def _bot(db: Session, bot_id: str) -> FeishuBot:
    b = db.get(FeishuBot, bot_id)
    if not b:
        raise ApiError(NOT_FOUND, "机器人不存在")
    return b


@router.get("/feishu-bots")
def list_bots(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(select(FeishuBot).order_by(FeishuBot.created_at)).scalars().all()
    return ok([feishu_bot_out(b, _masked(b)) for b in rows])


@router.post("/feishu-bots")
def create_bot(body: FeishuBotIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if db.execute(select(FeishuBot).where(FeishuBot.app_id == body.app_id)).scalar_one_or_none():
        raise ApiError(STATE_CONFLICT, "app_id 已存在")
    b = FeishuBot(name=body.name, app_id=body.app_id, app_secret_encrypted=encrypt_secret(body.app_secret),
                  connection_mode=body.connection_mode, status="disconnected")
    db.add(b)
    db.commit()
    db.refresh(b)
    audit.record(db, operator=user.username, action="bot.create", target_type="bot", target_id=b.id)
    return ok(feishu_bot_out(b, _masked(b)), "已创建")


@router.put("/feishu-bots/{bot_id}")
def update_bot(bot_id: str, body: FeishuBotUpdateIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = _bot(db, bot_id)
    if body.name is not None:
        b.name = body.name
    if body.app_secret:
        b.app_secret_encrypted = encrypt_secret(body.app_secret)
    if body.connection_mode is not None:
        b.connection_mode = body.connection_mode
    db.commit()
    return ok(feishu_bot_out(b, _masked(b)), "已更新")


@router.delete("/feishu-bots/{bot_id}")
def delete_bot(bot_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = _bot(db, bot_id)
    lc_manager.stop(bot_id)
    db.delete(b)
    db.commit()
    return ok({"id": bot_id, "deleted": True}, "已删除")


@router.put("/feishu-bots/{bot_id}/agent")
def bind_agent(bot_id: str, body: FeishuBindIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = _bot(db, bot_id)
    if body.agent_id:
        agent = db.get(Agent, body.agent_id)
        if not agent or agent.status == "deleted":
            raise ApiError(NOT_FOUND, "Agent 不存在")
        other = db.execute(select(FeishuBot).where(FeishuBot.agent_id == body.agent_id)).scalar_one_or_none()
        if other and other.id != bot_id:
            raise ApiError(STATE_CONFLICT, "该 Agent 已绑定其他机器人")
        b.agent_id = body.agent_id
    else:
        b.agent_id = None
    db.commit()
    db.refresh(b)
    audit.record(db, operator=user.username, action="bot.bind", target_type="bot", target_id=b.id,
                 detail={"agent_id": b.agent_id})
    return ok(feishu_bot_out(b, _masked(b)), "已绑定")


@router.get("/feishu-bots/{bot_id}/status")
def bot_status(bot_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = _bot(db, bot_id)
    return ok({"status": b.status, "connection_mode": b.connection_mode,
               "long_connection_alive": lc_manager.alive(b.id), "last_error": b.last_error})


@router.post("/feishu-bots/{bot_id}/connect")
def connect(bot_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = _bot(db, bot_id)
    if b.connection_mode != "long_polling":
        raise ApiError(STATE_CONFLICT, "只有长连接模式需要建立连接")
    if not b.agent_id:
        raise ApiError(STATE_CONFLICT, "请先绑定 Agent")
    status = lc_manager.start(b)
    b.status = status
    b.last_error = "" if status == "connected" else "未安装 lark-oapi，长连接不可用，可改用 Webhook"
    db.commit()
    return ok({"status": b.status, "last_error": b.last_error}, "已请求连接")


@router.post("/feishu-bots/{bot_id}/disconnect")
def disconnect(bot_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = _bot(db, bot_id)
    lc_manager.stop(bot_id)
    b.status = "disconnected"
    db.commit()
    return ok({"status": b.status}, "已断开")


@router.post("/feishu-bots/{bot_id}/messages")
def send_message(bot_id: str, body: FeishuSendIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = _bot(db, bot_id)
    try:
        client = _client_for(b)
        if body.text:
            client.send_text(body.chat_id, body.text)
        return ok({"sent": True}, "已发送")
    except Exception as exc:  # noqa: BLE001
        raise ApiError(2004, f"飞书发送失败：{exc}")


@router.get("/feishu-bots/{bot_id}/sessions")
def bot_sessions(bot_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = _bot(db, bot_id)
    if not b.agent_id:
        return ok({"items": [], "total": 0})
    rows = db.execute(select(ChatSession).where(ChatSession.agent_id == b.agent_id, ChatSession.source == "feishu")).scalars().all()
    return ok({"items": [session_out(s, agent_name=b.agent.name if b.agent else "") for s in rows], "total": len(rows)})


@router.post("/feishu/webhook/{bot_id}")
def webhook(bot_id: str, payload: dict, db: Session = Depends(get_db)):
    if payload.get("type") == "url_verification" or "challenge" in payload:
        return {"challenge": payload.get("challenge", "")}
    b = db.get(FeishuBot, bot_id)
    if not b:
        raise ApiError(NOT_FOUND, "机器人不存在")
    return handle_event_payload(db, b, payload)

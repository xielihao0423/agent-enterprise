"""Feishu (Lark) client, message intake, session mapping, long connection, replies."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.crypto import decrypt_secret
from app.logging_setup import get_logger
from app.models import ChatSession, FeishuBot, Message

logger = get_logger("feishu")
BASE = "https://open.feishu.cn/open-apis"


class FeishuError(Exception):
    pass


class FeishuClient:
    def __init__(self, app_id: str, app_secret: str):
        self.app_id = app_id
        self.app_secret = app_secret
        self._token = ""
        self._exp = 0.0
        self._lock = threading.Lock()

    def tenant_token(self) -> str:
        with self._lock:
            if self._token and time.time() < self._exp:
                return self._token
            with httpx.Client(timeout=15) as c:
                resp = c.post(f"{BASE}/auth/v3/tenant_access_token/internal",
                              json={"app_id": self.app_id, "app_secret": self.app_secret})
                obj = resp.json()
            if obj.get("code") != 0:
                raise FeishuError(obj.get("msg", "获取 tenant_access_token 失败"))
            self._token = obj["tenant_access_token"]
            self._exp = time.time() + obj.get("expire", 7200) - 120
            return self._token

    def send_text(self, chat_id: str, text: str) -> None:
        with httpx.Client(timeout=20) as c:
            resp = c.post(f"{BASE}/im/v1/messages", params={"receive_id_type": "chat_id"},
                          headers={"Authorization": f"Bearer {self.tenant_token()}"},
                          json={"receive_id": chat_id, "msg_type": "text",
                                "content": __import__("json").dumps({"text": text[:8000]}, ensure_ascii=False)})
        if resp.json().get("code") != 0:
            raise FeishuError(resp.json().get("msg", "发送失败"))


def _client_for(bot: FeishuBot) -> FeishuClient:
    return FeishuClient(bot.app_id, decrypt_secret(bot.app_secret_encrypted))


def get_or_create_session(db: Session, *, bot: FeishuBot, chat_id: str, chat_type: str, sender_id: str) -> ChatSession:
    stmt = select(ChatSession).where(ChatSession.agent_id == bot.agent_id, ChatSession.source == "feishu",
                                     ChatSession.external_chat_id == chat_id, ChatSession.chat_type == chat_type)
    s = db.execute(stmt).scalars().first()
    if s:
        return s
    s = ChatSession(agent_id=bot.agent_id, user_id=("" if chat_type == "group" else sender_id),
                    source="feishu", chat_type=chat_type, external_chat_id=chat_id, status="idle",
                    title=f"飞书-{chat_type}-{chat_id[:8]}")
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def handle_incoming_message(db: Session, *, bot: FeishuBot, event: dict) -> None:
    if not bot.agent_id:
        logger.warning("bot %s not bound to agent, ignore", bot.id)
        return
    message = event.get("message", {})
    sender = event.get("sender", {}).get("sender_id", {}).get("open_id", "")
    chat_id = message.get("chat_id", "")
    chat_type = "group" if message.get("chat_type") == "group" else "single"
    content_type = message.get("message_type", "text")
    text = ""
    try:
        body = __import__("json").loads(message.get("content", "{}"))
    except Exception:  # noqa: BLE001
        body = {}
    if content_type == "text":
        text = body.get("text", "")
    if not text.strip():
        return
    s = get_or_create_session(db, bot=bot, chat_id=chat_id, chat_type=chat_type, sender_id=sender)
    if s.status == "closed":
        logger.warning("feishu session closed, ignore")
        return
    db.add(Message(session_id=s.id, role="user", content=text, attachments=[]))
    from datetime import UTC, datetime
    s.status = "running"
    s.last_message_at = datetime.now(UTC)
    db.commit()
    from app.services.runtime import run_manager
    run_manager.start(s.id)


def send_reply_for_session(db: Session, session: ChatSession, content: str) -> None:
    if session.source != "feishu" or not session.external_chat_id or not content.strip():
        return
    bot = db.execute(select(FeishuBot).where(FeishuBot.agent_id == session.agent_id)).scalar_one_or_none()
    if not bot:
        return
    _client_for(bot).send_text(session.external_chat_id, content)


def handle_event_payload(db: Session, bot: FeishuBot, payload: dict) -> dict:
    header = payload.get("header", {})
    event_type = header.get("event_type") or payload.get("event", {}).get("type", "")
    if event_type in ("im.message.receive_v1", "im.message.receive"):
        event = payload.get("event", {})
        handle_incoming_message(db, bot=bot, event=event)
    return {"code": 0, "msg": "success"}


class LongConnectionManager:
    def __init__(self) -> None:
        self._threads: dict[str, threading.Thread] = {}
        self._stop: dict[str, threading.Event] = {}

    def alive(self, bot_id: str) -> bool:
        t = self._threads.get(bot_id)
        return bool(t and t.is_alive())

    def start(self, bot: FeishuBot) -> str:
        try:
            import lark_oapi  # noqa: F401
        except ImportError:
            return "unsupported"
        if self.alive(bot.id):
            return "connected"

        def run():
            from app.database import SessionLocal
            from lark_oapi import EventDispatcherHandler, ws
            import lark_oapi as lark

            def on_message(data):  # noqa: ANN001
                d = SessionLocal()
                try:
                    b = d.get(FeishuBot, bot.id)
                    if not b:
                        return
                    ev = {
                        "message": {"message_id": getattr(data.event.message, "message_id", ""),
                                    "chat_id": getattr(data.event.message, "chat_id", ""),
                                    "chat_type": getattr(data.event.message, "chat_type", "p2p"),
                                    "message_type": getattr(data.event.message, "message_type", "text"),
                                    "content": getattr(data.event.message, "content", "{}")},
                        "sender": {"sender_id": {"open_id": getattr(data.event.sender.sender_id, "open_id", "")}},
                    }
                    handle_incoming_message(d, bot=b, event=ev)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("lark message handling failed: %s", exc)
                finally:
                    d.close()

            handler = EventDispatcherHandler.builder("", "").register_p2_im_message_receive_v1(on_message).build()
            client = ws.Client(app_id=bot.app_id, app_secret=decrypt_secret(bot.app_secret_encrypted),
                               event_handler=handler, log_level=lark.LogLevel.INFO)
            stop = self._stop[bot.id]
            while not stop.is_set():
                try:
                    client.start()
                except Exception as exc:  # noqa: BLE001
                    logger.warning("lark ws error: %s", exc)
                    stop.wait(5)

        ev = threading.Event()
        self._stop[bot.id] = ev
        t = threading.Thread(target=run, daemon=True)
        self._threads[bot.id] = t
        t.start()
        return "connected"

    def stop(self, bot_id: str) -> None:
        ev = self._stop.pop(bot_id, None)
        if ev:
            ev.set()
        self._threads.pop(bot_id, None)


lc_manager = LongConnectionManager()

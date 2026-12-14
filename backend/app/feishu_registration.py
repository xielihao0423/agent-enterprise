"""Official Feishu/Lark device-flow application registration."""

import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from app.config import Settings
from app.database import get_session_factory
from app.models import FeishuBot, RequestLog
from app.utils import record_audit

# Minimal robot base plus only the capabilities used by agent-ent.
BOT_ADDONS = {
    "preset": False,
    "scopes": {
        "tenant": [
            "im:message:send_as_bot",
            "im:message.p2p_msg:readonly",
            "im:message.group_at_msg:readonly",
            "im:message:readonly",
        ]
    },
    "events": {"items": {"tenant": ["im.message.receive_v1"]}},
}


@dataclass
class RegistrationState:
    ready: threading.Event = field(default_factory=threading.Event)
    cancel: threading.Event = field(default_factory=threading.Event)
    url: str = ""
    expire_in: int = 0
    expires_at: datetime | None = None
    error: str = ""
    start_timer: threading.Timer | None = None


class FeishuRegistrationManager:
    def __init__(self):
        self._states: dict[int, RegistrationState] = {}
        self._lock = threading.Lock()

    def cancel(self, bot_id: int) -> None:
        with self._lock:
            state = self._states.pop(bot_id, None)
        if state:
            state.cancel.set()
            if state.start_timer is not None:
                state.start_timer.cancel()
            state.ready.set()

    def cancel_all(self) -> None:
        with self._lock:
            bot_ids = list(self._states)
        for bot_id in bot_ids:
            self.cancel(bot_id)

    def start(
        self,
        bot_id: int,
        binding_code: str,
        actor: str,
        settings: Settings,
        on_bound: Callable[[int], None],
    ) -> RegistrationState:
        self.cancel(bot_id)
        state = RegistrationState()
        with self._lock:
            self._states[bot_id] = state

        def on_qr_code(info: dict[str, Any]) -> None:
            state.url = str(info["url"])
            state.expire_in = int(info["expire_in"])
            state.expires_at = datetime.now(timezone.utc) + timedelta(seconds=state.expire_in)
            with get_session_factory()() as db:
                bot = db.get(FeishuBot, bot_id)
                if bot is None or bot.binding_code != binding_code:
                    return
                bot.binding_payload = state.url
                bot.binding_expires_at = state.expires_at
                bot.status = "scan_pending"
                db.commit()
            state.ready.set()

        def run() -> None:
            try:
                import lark_oapi as lark

                result = lark.register_app(
                    on_qr_code=on_qr_code,
                    source="agent-ent",
                    cancel_event=state.cancel,
                    app_preset={
                        "name": bot_name,
                        "desc": "agent-ent Agent 机器人",
                    },
                    addons=BOT_ADDONS,
                    create_only=True,
                )
                if not result.get("client_id") or not result.get("client_secret"):
                    raise ValueError("missing credentials")
                with get_session_factory()() as db:
                    bot = db.get(FeishuBot, bot_id)
                    if bot is None or bot.binding_code != binding_code:
                        return
                    from app.feishu_user_authorization import clear_user_authorization
                    from app.security import encrypt_secret

                    if bot.app_id != result["client_id"]:
                        clear_user_authorization(bot)
                    bot.app_id = result["client_id"]
                    bot.app_secret_encrypted = encrypt_secret(result["client_secret"], settings.encryption_key)
                    bot.binding_code = None
                    bot.binding_payload = ""
                    bot.binding_expires_at = None
                    bot.status = "online"
                    record_audit(db, actor, "scan_create", "feishu_bot", bot.id, {"app_id": bot.app_id, "addons": BOT_ADDONS})
                    db.commit()
                    if bot.mode == "long_connection":
                        def start_connection() -> None:
                            if state.cancel.is_set():
                                return
                            try:
                                on_bound(bot.id)
                            except Exception as exc:
                                with get_session_factory()() as error_db:
                                    error_db.add(
                                        RequestLog(
                                            method="FEISHU_WS",
                                            path=f"/api/feishu/long-connection/{bot.id}",
                                            status_code=502,
                                            request_summary="feishu long connection start after registration",
                                            error_code=type(exc).__name__,
                                        )
                                    )
                                    error_db.commit()

                        delay = max(0, settings.feishu_ws_start_delay_seconds)
                        if delay:
                            state.start_timer = threading.Timer(delay, start_connection)
                            state.start_timer.daemon = True
                            state.start_timer.start()
                        else:
                            start_connection()
            except Exception as exc:
                state.error = f"{type(exc).__name__}: {getattr(exc, 'description', '')}".rstrip(": ")
                with get_session_factory()() as db:
                    bot = db.get(FeishuBot, bot_id)
                    if bot is not None and bot.binding_code == binding_code:
                        bot.status = "scan_failed"
                        record_audit(db, actor, "scan_failed", "feishu_bot", bot.id, {"error": state.error})
                        db.commit()
                state.ready.set()
            finally:
                state.ready.set()

        with get_session_factory()() as db:
            bot_name = db.get(FeishuBot, bot_id).name
        threading.Thread(target=run, daemon=True, name=f"feishu-register-{bot_id}").start()
        return state

    def get(self, bot_id: int) -> RegistrationState | None:
        with self._lock:
            return self._states.get(bot_id)

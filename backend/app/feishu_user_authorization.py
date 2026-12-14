"""Feishu user OAuth Device Flow for lark-cli credentials."""

import base64
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import get_session_factory
from app.models import FeishuBot
from app.security import decrypt_secret, encrypt_secret
from app.utils import record_audit

_SCOPES_URL = "https://open.feishu.cn/lark-cli/apis/scopes.json"
_DEVICE_AUTHORIZATION_URL = "https://accounts.feishu.cn/oauth/v1/device_authorization"
_TOKEN_URL = "https://accounts.feishu.cn/oauth/v3/token"
_DEVICE_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:device_code"
_SCOPE_PATTERN = re.compile(r"[a-z0-9_.]+(?::[a-z0-9_.]+)+")
_BATCH_EXCLUDED_SCOPES = {"im:message.send_as_user"}
_refresh_lock = threading.Lock()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _response_data(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except Exception as exc:
        raise RuntimeError(f"飞书 OAuth 返回了非 JSON 响应（HTTP {response.status_code}）") from exc
    if not isinstance(data, dict):
        raise RuntimeError("飞书 OAuth 返回格式不正确")
    return data


def _oauth_error(data: dict[str, Any], fallback: str) -> str:
    detail = data.get("error_description") or data.get("error") or data.get("msg") or fallback
    return str(detail)[:500]


def _lark_cli_user_scopes(client: httpx.Client) -> str:
    """Use the official CLI scope catalog; the user confirms it on Feishu's page."""
    response = client.get(_SCOPES_URL)
    response.raise_for_status()
    if len(response.content) > 10 * 1024 * 1024:
        raise RuntimeError("飞书用户权限目录过大")
    data = _response_data(response)
    domains = data.get("scopes")
    if not isinstance(domains, dict) or not domains:
        raise RuntimeError("飞书用户权限目录为空或格式不正确")
    scopes = {"offline_access"}
    for entry in domains.values():
        if not isinstance(entry, dict) or not isinstance(entry.get("user_scopes"), list):
            raise RuntimeError("飞书用户权限目录格式不正确")
        for scope in entry["user_scopes"]:
            if not isinstance(scope, str) or not _SCOPE_PATTERN.fullmatch(scope):
                raise RuntimeError("飞书用户权限目录包含无效权限标识")
            if scope not in _BATCH_EXCLUDED_SCOPES:
                scopes.add(scope)
    return " ".join(sorted(scopes))


def _save_token_response(bot: FeishuBot, data: dict[str, Any], settings: Settings) -> None:
    access_token = data.get("access_token")
    token_type = str(data.get("token_type") or "Bearer")
    if not isinstance(access_token, str) or not access_token:
        raise RuntimeError("飞书用户授权未返回 access_token")
    if token_type.lower() != "bearer":
        raise RuntimeError("当前仅支持 Bearer 类型的飞书用户 Token，请关闭 DPoP 后重新授权")
    now = _utc_now()
    refresh_token = data.get("refresh_token")
    bot.user_access_token_encrypted = encrypt_secret(access_token, settings.encryption_key)
    bot.user_access_token_expires_at = now + timedelta(seconds=max(1, int(data.get("expires_in") or 7200)))
    if isinstance(refresh_token, str) and refresh_token:
        bot.user_refresh_token_encrypted = encrypt_secret(refresh_token, settings.encryption_key)
        bot.user_refresh_token_expires_at = now + timedelta(seconds=max(1, int(data.get("refresh_token_expires_in") or 2592000)))
    else:
        bot.user_refresh_token_encrypted = ""
        bot.user_refresh_token_expires_at = None
    bot.user_token_scope = str(data.get("scope") or "")
    bot.user_authorization_status = "authorized"
    bot.user_authorization_detail = str(data.get("status_message") or "")[:500]


class FeishuUserTokenError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def clear_user_authorization(bot: FeishuBot) -> None:
    """Remove credentials issued to a previous Feishu app."""
    bot.user_access_token_encrypted = ""
    bot.user_refresh_token_encrypted = ""
    bot.user_access_token_expires_at = None
    bot.user_refresh_token_expires_at = None
    bot.user_token_scope = ""
    bot.user_authorization_status = "not_authorized"
    bot.user_authorization_detail = ""


def resolve_user_access_token(db: Session, bot: FeishuBot, settings: Settings) -> str:
    """Return a usable token, refreshing it before expiry when Feishu allows it."""
    if not bot.user_access_token_encrypted:
        return ""
    expires_at = bot.user_access_token_expires_at
    if expires_at is None or _as_utc(expires_at) > _utc_now() + timedelta(seconds=60):
        return decrypt_secret(bot.user_access_token_encrypted, settings.encryption_key)
    if not bot.user_refresh_token_encrypted or not bot.app_id or not bot.app_secret_encrypted:
        bot.user_authorization_status = "expired"
        bot.user_authorization_detail = "用户授权已过期，请在机器人列表重新授权"
        db.commit()
        raise FeishuUserTokenError("FEISHU_USER_AUTH_REQUIRED", "飞书用户授权已过期，请重新授权")
    refresh_expires_at = bot.user_refresh_token_expires_at
    if refresh_expires_at is not None and _as_utc(refresh_expires_at) <= _utc_now():
        bot.user_authorization_status = "expired"
        bot.user_authorization_detail = "用户刷新凭证已过期，请在机器人列表重新授权"
        db.commit()
        raise FeishuUserTokenError("FEISHU_USER_AUTH_REQUIRED", "飞书用户授权已过期，请重新授权")

    # Refresh token rotation must not race between simultaneous Shell calls.
    with _refresh_lock:
        db.refresh(bot)
        if bot.user_access_token_expires_at is None or _as_utc(bot.user_access_token_expires_at) > _utc_now() + timedelta(seconds=60):
            return decrypt_secret(bot.user_access_token_encrypted, settings.encryption_key)
        try:
            response = httpx.post(
                _TOKEN_URL,
                json={
                    "grant_type": "refresh_token",
                    "refresh_token": decrypt_secret(bot.user_refresh_token_encrypted, settings.encryption_key),
                    "client_id": bot.app_id,
                    "client_secret": decrypt_secret(bot.app_secret_encrypted, settings.encryption_key),
                },
                timeout=settings.request_timeout_seconds,
            )
            data = _response_data(response)
            if response.status_code >= 400 or data.get("error") or not data.get("access_token"):
                raise RuntimeError(_oauth_error(data, "刷新用户 Token 失败"))
            _save_token_response(bot, data, settings)
            record_audit(db, "system", "user_token_refresh", "feishu_bot", bot.id, {"expires_at": bot.user_access_token_expires_at.isoformat()})
            db.commit()
            return decrypt_secret(bot.user_access_token_encrypted, settings.encryption_key)
        except Exception as exc:
            db.rollback()
            bot = db.get(FeishuBot, bot.id)
            if bot is not None:
                bot.user_authorization_status = "expired"
                bot.user_authorization_detail = "自动刷新失败，请在机器人列表重新授权"
                db.commit()
            raise FeishuUserTokenError("FEISHU_USER_TOKEN_REFRESH_FAILED", "飞书用户 Token 自动刷新失败，请重新授权") from exc


@dataclass
class UserAuthorizationState:
    ready: threading.Event = field(default_factory=threading.Event)
    cancel: threading.Event = field(default_factory=threading.Event)
    url: str = ""
    expires_in: int = 0
    expires_at: datetime | None = None
    error: str = ""


class FeishuUserAuthorizationManager:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._states: dict[int, UserAuthorizationState] = {}
        self._lock = threading.Lock()
        self._transport = transport

    def _is_current(self, bot_id: int, state: UserAuthorizationState) -> bool:
        with self._lock:
            return self._states.get(bot_id) is state

    def cancel(self, bot_id: int) -> None:
        with self._lock:
            state = self._states.pop(bot_id, None)
        if state:
            state.cancel.set()
            state.ready.set()
        with get_session_factory()() as db:
            bot = db.get(FeishuBot, bot_id)
            if bot is not None and bot.user_authorization_status == "authorizing":
                bot.user_authorization_status = "authorized" if bot.user_access_token_encrypted else "not_authorized"
                bot.user_authorization_detail = ""
                db.commit()

    def cancel_all(self) -> None:
        with self._lock:
            bot_ids = list(self._states)
        for bot_id in bot_ids:
            self.cancel(bot_id)

    def start(self, bot_id: int, actor: str, settings: Settings) -> UserAuthorizationState:
        self.cancel(bot_id)
        state = UserAuthorizationState()
        with self._lock:
            self._states[bot_id] = state

        def run() -> None:
            try:
                with httpx.Client(timeout=settings.request_timeout_seconds, transport=self._transport) as client:
                    with get_session_factory()() as db:
                        bot = db.get(FeishuBot, bot_id)
                        if bot is None or not bot.app_id or not bot.app_secret_encrypted:
                            raise RuntimeError("请先完成机器人扫码创建，再发起用户授权")
                        app_id = bot.app_id
                        app_secret = decrypt_secret(bot.app_secret_encrypted, settings.encryption_key)
                    scope = _lark_cli_user_scopes(client)
                    basic = base64.b64encode(f"{app_id}:{app_secret}".encode()).decode()
                    response = client.post(
                        _DEVICE_AUTHORIZATION_URL,
                        data={"client_id": app_id, "scope": scope},
                        headers={"Authorization": f"Basic {basic}"},
                    )
                    data = _response_data(response)
                    if response.status_code >= 400 or data.get("error"):
                        raise RuntimeError(_oauth_error(data, "获取用户授权链接失败"))
                    device_code = str(data.get("device_code") or "")
                    url = str(data.get("verification_uri_complete") or data.get("verification_uri") or "")
                    if not device_code or not url:
                        raise RuntimeError("飞书用户授权响应缺少 device_code 或授权链接")
                    expires_in = max(1, int(data.get("expires_in") or 240))
                    interval = max(1, int(data.get("interval") or 5))
                    state.url = url
                    state.expires_in = expires_in
                    state.expires_at = _utc_now() + timedelta(seconds=expires_in)
                    if not self._is_current(bot_id, state):
                        return
                    with get_session_factory()() as db:
                        bot = db.get(FeishuBot, bot_id)
                        if bot is None:
                            return
                        bot.user_authorization_status = "authorizing"
                        bot.user_authorization_detail = ""
                        record_audit(db, actor, "user_authorization_start", "feishu_bot", bot.id, {"provider": "feishu.oauth.device"})
                        db.commit()
                    state.ready.set()
                    self._poll(client, bot_id, actor, settings, state, app_id, app_secret, device_code, interval)
            except Exception as exc:
                state.error = str(exc)[:500] or type(exc).__name__
                if self._is_current(bot_id, state):
                    with get_session_factory()() as db:
                        bot = db.get(FeishuBot, bot_id)
                        if bot is not None:
                            bot.user_authorization_status = "failed"
                            bot.user_authorization_detail = state.error
                            record_audit(db, actor, "user_authorization_failed", "feishu_bot", bot.id, {"error": state.error})
                            db.commit()
                state.ready.set()

        threading.Thread(target=run, daemon=True, name=f"feishu-user-auth-{bot_id}").start()
        return state

    def _poll(
        self,
        client: httpx.Client,
        bot_id: int,
        actor: str,
        settings: Settings,
        state: UserAuthorizationState,
        app_id: str,
        app_secret: str,
        device_code: str,
        interval: int,
    ) -> None:
        deadline = _utc_now() + timedelta(seconds=state.expires_in)
        attempts = 0
        while _utc_now() < deadline and attempts < 600 and self._is_current(bot_id, state):
            attempts += 1
            if state.cancel.wait(interval):
                return
            try:
                response = client.post(
                    _TOKEN_URL,
                    data={
                        "grant_type": _DEVICE_GRANT_TYPE,
                        "device_code": device_code,
                        "client_id": app_id,
                        "client_secret": app_secret,
                    },
                )
                data = _response_data(response)
            except Exception:
                interval = min(interval + 1, 60)
                continue
            error = str(data.get("error") or "")
            if not error and data.get("access_token"):
                with get_session_factory()() as db:
                    bot = db.get(FeishuBot, bot_id)
                    if bot is None or not self._is_current(bot_id, state):
                        return
                    _save_token_response(bot, data, settings)
                    record_audit(db, actor, "user_authorization_success", "feishu_bot", bot.id, {"expires_at": bot.user_access_token_expires_at.isoformat()})
                    db.commit()
                return
            if error == "authorization_pending":
                continue
            if error == "slow_down":
                interval = min(interval + 5, 60)
                continue
            raise RuntimeError(_oauth_error(data, "用户授权已拒绝、过期或失效"))
        if self._is_current(bot_id, state):
            raise RuntimeError("用户授权超时，请重新生成二维码")

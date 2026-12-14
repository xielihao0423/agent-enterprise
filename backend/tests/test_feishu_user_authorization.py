import json
import time
from urllib.parse import parse_qs

import httpx
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import get_session_factory
from app.feishu_user_authorization import FeishuUserAuthorizationManager
from app.models import FeishuBot
from app.security import decrypt_secret, encrypt_secret


def _create_app_bot(client: TestClient, headers) -> dict:
    response = client.post("/api/feishu-bots", headers=headers, json={"name": "User OAuth Bot"})
    assert response.status_code == 201
    bot = response.json()
    with get_session_factory()() as db:
        stored = db.get(FeishuBot, bot["id"])
        stored.app_id = "cli_user_oauth"
        stored.app_secret_encrypted = encrypt_secret("app-secret-test", get_settings().encryption_key)
        stored.status = "online"
        db.commit()
    return bot


def _wait_for_user_status(bot_id: int, expected: str) -> FeishuBot:
    deadline = time.time() + 5
    while time.time() < deadline:
        with get_session_factory()() as db:
            bot = db.get(FeishuBot, bot_id)
            if bot.user_authorization_status == expected:
                return bot
        time.sleep(0.05)
    raise AssertionError(f"user authorization did not reach {expected}")


def test_user_authorization_obtains_and_encrypts_token(client: TestClient, admin_headers):
    bot = _create_app_bot(client, admin_headers)
    captured: dict[str, str] = {}

    def oauth_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"scopes": {
                "docs": {"user_scopes": ["docx:document:readonly"]},
                "im": {"user_scopes": ["im:message", "im:message.send_as_user"]},
            }})
        form = parse_qs(request.content.decode())
        if request.url.path == "/oauth/v1/device_authorization":
            captured["scope"] = form["scope"][0]
            assert request.headers["Authorization"].startswith("Basic ")
            return httpx.Response(200, json={
                "device_code": "device-code-test",
                "verification_uri_complete": "https://accounts.feishu.cn/user-authorization?code=test",
                "expires_in": 60,
                "interval": 1,
            })
        assert request.url.path == "/oauth/v3/token"
        assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:device_code"]
        assert form["device_code"] == ["device-code-test"]
        return httpx.Response(200, json={
            "access_token": "oauth-user-token",
            "refresh_token": "oauth-refresh-token",
            "token_type": "Bearer",
            "expires_in": 7200,
            "refresh_token_expires_in": 86400,
            "scope": "docx:document:readonly im:message offline_access",
        })

    client.app.state.feishu_user_authorizations = FeishuUserAuthorizationManager(transport=httpx.MockTransport(oauth_handler))
    response = client.post(f"/api/feishu-bots/{bot['id']}/user-authorization", headers=admin_headers)
    assert response.status_code == 200
    authorization = response.json()
    assert authorization["authorization_url"].startswith("https://accounts.feishu.cn/")
    assert authorization["qr_svg"].startswith("<svg")
    assert "oauth-user-token" not in json.dumps(authorization)
    assert "offline_access" in captured["scope"].split()
    assert "docx:document:readonly" in captured["scope"].split()
    assert "im:message.send_as_user" not in captured["scope"].split()

    stored = _wait_for_user_status(bot["id"], "authorized")
    settings = get_settings()
    assert stored.user_access_token_encrypted != "oauth-user-token"
    assert decrypt_secret(stored.user_access_token_encrypted, settings.encryption_key) == "oauth-user-token"
    assert decrypt_secret(stored.user_refresh_token_encrypted, settings.encryption_key) == "oauth-refresh-token"
    assert stored.user_access_token_expires_at is not None

    listed = client.get("/api/feishu-bots", headers=admin_headers)
    assert listed.json()["items"][0]["user_authorization_status"] == "authorized"
    serialized = json.dumps(listed.json())
    assert "oauth-user-token" not in serialized
    assert "oauth-refresh-token" not in serialized
    assert "app-secret-test" not in serialized

    previous_token = stored.user_access_token_encrypted
    updated = client.put(f"/api/feishu-bots/{bot['id']}", headers=admin_headers, json={"user_access_token": "manual-token-rejected"})
    assert updated.status_code == 422
    with get_session_factory()() as db:
        assert db.get(FeishuBot, bot["id"]).user_access_token_encrypted == previous_token


def test_user_authorization_denied_is_explicit_and_stores_no_token(client: TestClient, admin_headers):
    bot = _create_app_bot(client, admin_headers)

    def denied_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"scopes": {"docs": {"user_scopes": ["docx:document:readonly"]}}})
        if request.url.path == "/oauth/v1/device_authorization":
            return httpx.Response(200, json={"device_code": "denied-device", "verification_uri": "https://accounts.feishu.cn/denied", "expires_in": 60, "interval": 1})
        return httpx.Response(400, json={"error": "access_denied", "error_description": "用户拒绝授权"})

    client.app.state.feishu_user_authorizations = FeishuUserAuthorizationManager(transport=httpx.MockTransport(denied_handler))
    response = client.post(f"/api/feishu-bots/{bot['id']}/user-authorization", headers=admin_headers)
    assert response.status_code == 200
    stored = _wait_for_user_status(bot["id"], "failed")
    assert stored.user_authorization_detail == "用户拒绝授权"
    assert stored.user_access_token_encrypted == ""


def test_user_authorization_requires_completed_app_registration(client: TestClient, admin_headers):
    response = client.post("/api/feishu-bots", headers=admin_headers, json={"name": "Not Created Yet"})
    bot_id = response.json()["id"]
    authorization = client.post(f"/api/feishu-bots/{bot_id}/user-authorization", headers=admin_headers)
    assert authorization.status_code == 422


def test_manual_user_access_token_fields_do_not_set_credentials(client: TestClient, admin_headers):
    response = client.post(
        "/api/feishu-bots",
        headers=admin_headers,
        json={"name": "Manual Token Disabled", "user_access_token": "manual-token"},
    )
    assert response.status_code == 422
    with get_session_factory()() as db:
        assert db.query(FeishuBot).filter(FeishuBot.name == "Manual Token Disabled").count() == 0

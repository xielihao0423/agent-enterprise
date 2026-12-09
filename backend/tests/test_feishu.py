import sys
import time
import types

from fastapi.testclient import TestClient

from app.feishu_registration import BOT_ADDONS
from tests.conftest import create_agent


def create_bot(client: TestClient, headers, agent_id: int | None = None) -> dict:
    response = client.post(
        "/api/feishu-bots",
        headers=headers,
        json={"name": "测试机器人", "mode": "long_connection", "agent_id": agent_id},
    )
    assert response.status_code == 201
    return response.json()


def fake_official_registration(client: TestClient, monkeypatch, calls: dict):
    module = types.ModuleType("lark_oapi")

    def register_app(**kwargs):
        calls.update(kwargs)
        kwargs["on_qr_code"]({
            "url": "https://accounts.feishu.cn/oauth/v1/app/registration/verify?device_code=test",
            "expire_in": 600,
        })
        return {"client_id": "cli_scan_test", "client_secret": "secret-test-123456"}

    module.register_app = register_app
    monkeypatch.setitem(sys.modules, "lark_oapi", module)
    monkeypatch.setattr(client.app.state.feishu_long_connections, "start_bot", lambda bot_id: None)


def wait_for_bot_status(client: TestClient, headers, bot_id: int, status: str) -> dict:
    for _ in range(30):
        bots = client.get("/api/feishu-bots", headers=headers).json()["items"]
        bot = next(item for item in bots if item["id"] == bot_id)
        if bot["status"] == status:
            return bot
        time.sleep(0.05)
    raise AssertionError(f"bot did not reach {status}")


def test_scan_binding_flow_masks_secret(client: TestClient, admin_headers, monkeypatch):
    bot = create_bot(client, admin_headers)
    calls = {}
    fake_official_registration(client, monkeypatch, calls)
    scan_response = client.post(f"/api/feishu-bots/{bot['id']}/scan", headers=admin_headers)
    assert scan_response.status_code == 200
    scan = scan_response.json()
    assert scan["authorization_url"].startswith("https://accounts.feishu.cn/")
    assert scan["qr_svg"].startswith("<svg")
    assert "<path" in scan["qr_svg"]
    assert calls["addons"] == BOT_ADDONS
    assert calls["create_only"] is True
    assert calls["app_preset"]["name"] == bot["name"]
    bound = wait_for_bot_status(client, admin_headers, bot["id"], "online")
    assert bound["app_id"] == "cli_scan_test"
    assert bound["app_secret_masked"].endswith("3456")


def test_list_bots(client: TestClient, admin_headers):
    create_bot(client, admin_headers)
    assert client.get("/api/feishu-bots", headers=admin_headers).json()["total"] == 1


def test_update_bot(client: TestClient, admin_headers):
    bot = create_bot(client, admin_headers)
    response = client.put(f"/api/feishu-bots/{bot['id']}", headers=admin_headers, json={"name": "改名机器人"})
    assert response.json()["name"] == "改名机器人"


def test_delete_bot(client: TestClient, admin_headers):
    bot = create_bot(client, admin_headers)
    assert client.delete(f"/api/feishu-bots/{bot['id']}", headers=admin_headers).status_code == 204


def test_agent_binding_is_one_to_one(client: TestClient, admin_headers):
    agent_one = create_agent(client, admin_headers, "Agent一")
    agent_two = create_agent(client, admin_headers, "Agent二")
    bot_one = create_bot(client, admin_headers, agent_one["id"])
    create_bot(client, admin_headers, None)
    bots = client.get("/api/feishu-bots", headers=admin_headers).json()["items"]
    second = next(item for item in bots if item["id"] != bot_one["id"])
    response = client.put(f"/api/feishu-bots/{second['id']}/agent-binding", headers=admin_headers, json={"agent_id": agent_one["id"]})
    assert response.status_code == 422


def test_webhook_rejects_invalid_token(client: TestClient, admin_headers):
    bot = create_bot(client, admin_headers)
    response = client.post(f"/api/feishu/webhook/{bot['id']}", json={"token": "wrong", "type": "url_verification", "challenge": "ok"})
    assert response.status_code == 401


def test_webhook_url_verification(client: TestClient, admin_headers, monkeypatch):
    bot = create_bot(client, admin_headers)
    fake_official_registration(client, monkeypatch, {})
    client.post(f"/api/feishu-bots/{bot['id']}/scan", headers=admin_headers)
    wait_for_bot_status(client, admin_headers, bot["id"], "online")
    from app.config import get_settings
    from app.database import get_session_factory
    from app.models import FeishuBot
    from app.security import encrypt_secret

    with get_session_factory()() as db:
        current = db.get(FeishuBot, bot["id"])
        current.verification_token_encrypted = encrypt_secret("token-test", get_settings().encryption_key)
        db.commit()
    response = client.post(f"/api/feishu/webhook/{bot['id']}", json={"token": "token-test", "type": "url_verification", "challenge": "challenge-value"})
    assert response.json()["challenge"] == "challenge-value"


def test_long_connection_worker_import_contract():
    from app.routers.feishu import _process_feishu_message

    assert callable(_process_feishu_message)


def test_shared_message_helper_sends_exactly_once(client: TestClient, admin_headers, monkeypatch):
    import asyncio

    from app.config import get_settings
    from app.database import get_session_factory
    from app.events import EventBus
    from app.models import FeishuBot, Message
    from app.routers.feishu import _process_feishu_message
    from tests.conftest import StubRuntime, create_model

    agent = create_agent(client, admin_headers)
    model = create_model(client, admin_headers)
    client.put(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers, json={"model_id": model["id"]})
    bot_data = create_bot(client, admin_headers, agent["id"])
    sent = []
    monkeypatch.setattr("app.routers.feishu.send_feishu_text", lambda bot, content, chat_id, receive_id_type, settings: sent.append(content) or {"ok": True})
    with get_session_factory()() as db:
        bot = db.get(FeishuBot, bot_data["id"])
        session_id, result, send_result = asyncio.run(
            _process_feishu_message(
                db,
                bot,
                "oc_single_delivery",
                "你好",
                [],
                EventBus(),
                StubRuntime("只回复一次"),
                get_settings(),
            )
        )
        message_count = db.query(Message).filter_by(session_id=session_id).count()
    assert result.content == "只回复一次"
    assert send_result == {"ok": True}
    assert sent == ["只回复一次"]
    assert message_count == 2

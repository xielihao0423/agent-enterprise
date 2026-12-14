import json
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


def test_worker_runs_async_helper_outside_lark_event_loop(client: TestClient, admin_headers, monkeypatch):
    import asyncio
    import queue
    import threading
    import types

    from app.config import get_settings
    from app.database import get_session_factory
    from app.feishu_long_connection import _run_feishu_bot
    from app.models import FeishuBot
    from app.security import encrypt_secret

    agent = create_agent(client, admin_headers)
    bot_data = create_bot(client, admin_headers, agent["id"])
    with get_session_factory()() as db:
        bot = db.get(FeishuBot, bot_data["id"])
        bot.app_id = "cli_loop_test"
        bot.app_secret_encrypted = encrypt_secret("secret-loop-test", get_settings().encryption_key)
        db.commit()

    calls = {}

    async def fake_process(*args):
        calls["thread_id"] = threading.get_ident()
        calls["loop"] = asyncio.get_running_loop()
        calls["loop_running"] = calls["loop"].is_running()
        return 1, types.SimpleNamespace(content="ok"), {}

    monkeypatch.setattr("app.routers.feishu._process_feishu_message", fake_process)
    callbacks = {}

    class Builder:
        def register_p2_im_message_receive_v1(self, callback):
            callbacks["on_message"] = callback
            return self

        def build(self):
            return object()

    class Dispatcher:
        @classmethod
        def builder(cls, *args):
            return Builder()

    class FakeWsClient:
        def __init__(self, **kwargs):
            pass

        def start(self):
            message = types.SimpleNamespace(content='{"text":"hello"}', chat_id="oc_loop", message_type="text")
            event = types.SimpleNamespace(event=types.SimpleNamespace(message=message))

            async def invoke_callback_inside_lark_loop():
                calls["lark_loop"] = asyncio.get_running_loop()
                await asyncio.sleep(0)
                callbacks["on_message"](event)

            asyncio.run(invoke_callback_inside_lark_loop())

    base = types.ModuleType("lark_oapi")
    base.__path__ = []
    event_package = types.ModuleType("lark_oapi.event")
    event_package.__path__ = []
    dispatcher_module = types.ModuleType("lark_oapi.event.dispatcher_handler")
    dispatcher_module.EventDispatcherHandler = Dispatcher
    ws_module = types.ModuleType("lark_oapi.ws")
    ws_module.Client = FakeWsClient
    monkeypatch.setitem(sys.modules, "lark_oapi", base)
    monkeypatch.setitem(sys.modules, "lark_oapi.event", event_package)
    monkeypatch.setitem(sys.modules, "lark_oapi.event.dispatcher_handler", dispatcher_module)
    monkeypatch.setitem(sys.modules, "lark_oapi.ws", ws_module)

    event_queue = queue.Queue()
    _run_feishu_bot(bot_data["id"], event_queue)
    assert calls["thread_id"] != threading.get_ident()
    assert calls["loop_running"] is True
    assert calls["loop"] is not calls["lark_loop"]
    assert event_queue.empty()


def test_new_long_connection_waits_for_event_route(client: TestClient, admin_headers, monkeypatch):
    from app.config import get_settings

    bot = create_bot(client, admin_headers)
    fake_official_registration(client, monkeypatch, {})
    monkeypatch.setattr(get_settings(), "feishu_ws_start_delay_seconds", 30)
    starts = []
    monkeypatch.setattr(client.app.state.feishu_long_connections, "start_bot", lambda bot_id: starts.append(bot_id))
    timers = []

    class FakeTimer:
        def __init__(self, interval, function):
            self.interval = interval
            self.function = function
            self.daemon = False
            self.cancelled = False

        def start(self):
            timers.append(self)

        def cancel(self):
            self.cancelled = True

    monkeypatch.setattr("app.feishu_registration.threading.Timer", FakeTimer)
    response = client.post(f"/api/feishu-bots/{bot['id']}/scan", headers=admin_headers)
    assert response.status_code == 200
    wait_for_bot_status(client, admin_headers, bot["id"], "online")
    assert len(timers) == 1
    assert timers[0].interval == 30
    assert timers[0].daemon is True
    assert starts == []


def test_webhook_dedups_redelivered_feishu_message_id(client: TestClient, admin_headers, monkeypatch):
    import asyncio
    from types import SimpleNamespace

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
    monkeypatch.setattr("app.routers.feishu.send_feishu_text", lambda *a, **k: sent.append(a[1]) or {"ok": True})

    async def run_once():
        with get_session_factory()() as db:
            bot = db.get(FeishuBot, bot_data["id"])
            return await _process_feishu_message(db, bot, "oc_dup", "你好", [], EventBus(), StubRuntime("回复"), get_settings(), feishu_message_id="om_same")

    first_session, first_msg, first_send = asyncio.run(run_once())
    second_session, second_msg, second_send = asyncio.run(run_once())

    assert first_msg.feishu_message_id == "om_same"
    assert second_send == {"deduplicated": True}
    assert second_msg.message_id == first_msg.message_id
    # Only the first invocation actually sent a Feishu reply.
    assert sent == ["回复"]
    with get_session_factory()() as db:
        assert db.query(Message).filter_by(feishu_message_id="om_same").count() == 1


def test_ws_inmemory_dedup_drops_redelivered_om_id(client: TestClient, admin_headers, monkeypatch):
    import queue
    import threading
    import time
    import types

    from app.config import get_settings
    from app.database import get_session_factory
    from app.feishu_long_connection import _run_feishu_bot
    from app.models import FeishuBot
    from app.security import encrypt_secret

    agent = create_agent(client, admin_headers)
    bot_data = create_bot(client, admin_headers, agent["id"])
    with get_session_factory()() as db:
        bot = db.get(FeishuBot, bot_data["id"])
        bot.app_id = "cli_dedup_test"
        bot.app_secret_encrypted = encrypt_secret("secret-dedup-test", get_settings().encryption_key)
        db.commit()

    processed = []

    async def fake_process(*args, **kwargs):
        processed.append(kwargs.get("feishu_message_id"))
        return 1, types.SimpleNamespace(content="ok"), {}

    monkeypatch.setattr("app.routers.feishu._process_feishu_message", fake_process)
    callbacks = {}

    class Builder:
        def register_p2_im_message_receive_v1(self, callback):
            callbacks["on_message"] = callback
            return self

        def build(self):
            return object()

    class Dispatcher:
        @classmethod
        def builder(cls, *args):
            return Builder()

    class FakeWsClient:
        def __init__(self, **kwargs):
            pass

        def start(self):
            return None

    base = types.ModuleType("lark_oapi"); base.__path__ = []
    ev = types.ModuleType("lark_oapi.event"); ev.__path__ = []
    disp = types.ModuleType("lark_oapi.event.dispatcher_handler"); disp.EventDispatcherHandler = Dispatcher
    ws = types.ModuleType("lark_oapi.ws"); ws.Client = FakeWsClient
    monkeypatch.setitem(sys.modules, "lark_oapi", base)
    monkeypatch.setitem(sys.modules, "lark_oapi.event", ev)
    monkeypatch.setitem(sys.modules, "lark_oapi.event.dispatcher_handler", disp)
    monkeypatch.setitem(sys.modules, "lark_oapi.ws", ws)

    event_queue = queue.Queue()
    _run_feishu_bot(bot_data["id"], event_queue)
    on_message = callbacks["on_message"]

    def make_event(om_id):
        message = types.SimpleNamespace(content='{"text":"hi"}', chat_id="oc_dedup", message_type="text", message_id=om_id)
        return types.SimpleNamespace(event=types.SimpleNamespace(message=message))

    # on_message returns immediately (no join) even though the worker runs detached.
    started = time.time()
    on_message(make_event("om_repeat"))
    on_message(make_event("om_repeat"))  # redelivery, must be dropped in-memory
    on_message(make_event("om_other"))
    assert time.time() - started < 1.0

    deadline = time.time() + 5
    while len(processed) < 2 and time.time() < deadline:
        time.sleep(0.02)

    assert sorted(processed) == ["om_other", "om_repeat"]


def test_bot_user_access_token_is_encrypted_and_can_be_cleared(client: TestClient, admin_headers):
    from app.config import get_settings
    from app.database import get_session_factory
    from app.models import FeishuBot
    from app.security import decrypt_secret

    response = client.post(
        "/api/feishu-bots",
        headers=admin_headers,
        json={"name": "Token Bot", "mode": "long_connection", "user_access_token": "user-token-test"},
    )
    assert response.status_code == 201
    bot = response.json()
    assert bot["has_user_access_token"] is True
    assert "user-token-test" not in json.dumps(bot)
    with get_session_factory()() as db:
        stored = db.get(FeishuBot, bot["id"])
        assert stored.user_access_token_encrypted != "user-token-test"
        assert decrypt_secret(stored.user_access_token_encrypted, get_settings().encryption_key) == "user-token-test"

    renamed = client.put(f"/api/feishu-bots/{bot['id']}", headers=admin_headers, json={"name": "Renamed Token Bot"})
    assert renamed.status_code == 200
    assert renamed.json()["has_user_access_token"] is True

    updated = client.put(f"/api/feishu-bots/{bot['id']}", headers=admin_headers, json={"user_access_token": ""})
    assert updated.status_code == 200
    assert updated.json()["has_user_access_token"] is False

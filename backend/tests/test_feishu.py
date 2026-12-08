from tests.conftest import ready_agent


def test_bot_crud_and_mask(client, headers):
    r = client.post("/api/v1/feishu-bots", headers=headers,
                    json={"name": "Bot1", "app_id": "cli_test_1", "app_secret": "feishu-secret-9999"})
    assert r.json()["code"] == 0
    data = r.json()["data"]
    assert data["app_secret_masked"] == "****9999"
    text = client.get("/api/v1/feishu-bots", headers=headers).text
    assert "feishu-secret-9999" not in text


def test_bind_agent(client, headers):
    a, _ = ready_agent(client, headers, "飞书Agent")
    bot = client.post("/api/v1/feishu-bots", headers=headers,
                      json={"name": "BotB", "app_id": "cli_b", "app_secret": "s"}).json()["data"]
    r = client.put(f"/api/v1/feishu-bots/{bot['id']}/agent", headers=headers, json={"agent_id": a["id"]})
    assert r.json()["data"]["agent_id"] == a["id"]


def test_webhook_challenge(client, headers):
    bot = client.post("/api/v1/feishu-bots", headers=headers,
                      json={"name": "BotW", "app_id": "cli_w", "app_secret": "s"}).json()["data"]
    r = client.post(f"/api/v1/feishu/webhook/{bot['id']}", json={"type": "url_verification", "challenge": "abc"})
    assert r.json()["challenge"] == "abc"


def test_message_mapping_p2p_and_group(client, headers):
    a, _ = ready_agent(client, headers, "映射Agent")
    bot = client.post("/api/v1/feishu-bots", headers=headers,
                      json={"name": "BotM", "app_id": "cli_m", "app_secret": "s"}).json()["data"]
    client.put(f"/api/v1/feishu-bots/{bot['id']}/agent", headers=headers, json={"agent_id": a["id"]})

    def evt(chat_id, chat_type):
        return {"header": {"event_type": "im.message.receive_v1"}, "event": {
            "message": {"chat_id": chat_id, "chat_type": chat_type, "message_type": "text",
                        "content": '{"text":"你好"}'},
            "sender": {"sender_id": {"open_id": "ou_1"}}}}

    client.post(f"/api/v1/feishu/webhook/{bot['id']}", json=evt("chat-p2p", "p2p"))
    client.post(f"/api/v1/feishu/webhook/{bot['id']}", json=evt("chat-group", "group"))
    import time
    time.sleep(0.5)
    sessions = client.get(f"/api/v1/feishu-bots/{bot['id']}/sessions", headers=headers).json()["data"]["items"]
    types = {s["chat_type"] for s in sessions}
    assert "single" in types and "group" in types


def test_connect_requires_binding(client, headers):
    bot = client.post("/api/v1/feishu-bots", headers=headers,
                      json={"name": "BotC", "app_id": "cli_c", "app_secret": "s"}).json()["data"]
    assert client.post(f"/api/v1/feishu-bots/{bot['id']}/connect", headers=headers).status_code == 409

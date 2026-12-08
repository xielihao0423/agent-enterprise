from uuid import uuid4

from fastapi.testclient import TestClient

from tests.conftest import create_agent


def create_bot(client: TestClient, headers, agent_id: int | None = None) -> dict:
    response = client.post(
        "/api/feishu-bots",
        headers=headers,
        json={"name": "测试机器人", "app_id": f"cli_test_{uuid4().hex[:8]}", "app_secret": "secret-test-123456", "verification_token": "token-test", "mode": "webhook", "agent_id": agent_id},
    )
    assert response.status_code == 201
    return response.json()


def test_create_bot_masks_secret(client: TestClient, admin_headers):
    bot = create_bot(client, admin_headers)
    assert bot["app_secret_masked"].endswith("3456")
    assert "secret-test-123456" not in str(bot)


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


def test_webhook_url_verification(client: TestClient, admin_headers):
    bot = create_bot(client, admin_headers)
    response = client.post(f"/api/feishu/webhook/{bot['id']}", json={"token": "token-test", "type": "url_verification", "challenge": "challenge-value"})
    assert response.json()["challenge"] == "challenge-value"

import httpx
from fastapi.testclient import TestClient

from tests.conftest import create_agent, create_model


def test_create_model_masks_api_key(client: TestClient, admin_headers):
    model = create_model(client, admin_headers)
    assert model["api_key_masked"].startswith("sk-****")
    assert "sk-test-12345678" not in str(model)


def test_model_list(client: TestClient, admin_headers):
    create_model(client, admin_headers)
    response = client.get("/api/models", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_update_model_reencrypts_key(client: TestClient, admin_headers):
    model = create_model(client, admin_headers)
    response = client.put(f"/api/models/{model['id']}", headers=admin_headers, json={"api_key": "sk-new-123456789"})
    assert response.json()["api_key_masked"] != model["api_key_masked"]


def test_delete_model(client: TestClient, admin_headers):
    model = create_model(client, admin_headers, "删除模型")
    assert client.delete(f"/api/models/{model['id']}", headers=admin_headers).status_code == 204


def test_connection_failure_is_explicit(client: TestClient, admin_headers, monkeypatch):
    model = create_model(client, admin_headers, "失败模型")
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    response = client.post(f"/api/models/{model['id']}/test", headers=admin_headers)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "CONNECTION_FAILED"


def test_embedding_failure_is_explicit(client: TestClient, admin_headers, monkeypatch):
    model = create_model(client, admin_headers, "Embedding失败")
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    response = client.post(f"/api/models/{model['id']}/test-embedding", headers=admin_headers)
    assert response.status_code == 502


def test_bind_model_to_agent(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    model = create_model(client, admin_headers)
    response = client.put(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers, json={"model_id": model["id"], "temperature": 0.2, "max_tokens": 128, "top_p": 0.8})
    assert response.status_code == 200
    assert response.json()["temperature"] == 0.2


def test_bind_missing_model_returns_404(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.put(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers, json={"model_id": 999})
    assert response.status_code == 404

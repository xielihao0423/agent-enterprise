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


def test_model_can_be_llm_only(client: TestClient, admin_headers):
    response = client.post(
        "/api/models",
        headers=admin_headers,
        json={"provider": "OpenAI", "name": "仅 LLM", "model_name": "gpt-test", "api_key": "sk-test-12345678", "capabilities": ["llm"]},
    )
    assert response.status_code == 201
    assert response.json()["capabilities"] == ["llm"]
    assert client.post(f"/api/models/{response.json()['id']}/test-embedding", headers=admin_headers).status_code == 422


def test_model_can_be_embedding_only(client: TestClient, admin_headers):
    response = client.post(
        "/api/models",
        headers=admin_headers,
        json={"provider": "OpenAI", "name": "仅 Embedding", "embedding_model": "text-embedding-test", "api_key": "sk-test-12345678", "capabilities": ["embedding"]},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["capabilities"] == ["embedding"]
    assert body["model_name"] == ""
    assert client.post(f"/api/models/{body['id']}/test", headers=admin_headers).status_code == 422


def test_delete_unbound_model(client: TestClient, admin_headers):
    model = create_model(client, admin_headers, "删除模型")
    assert client.delete(f"/api/models/{model['id']}", headers=admin_headers).status_code == 204


def test_delete_model_blocked_by_agent_binding(client: TestClient, admin_headers):
    from tests.conftest import create_agent, create_session
    agent = create_agent(client, admin_headers, "绑定删除模型 Agent")
    session = create_session(client, admin_headers, agent["id"])
    binding = client.get(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers).json()
    response = client.delete(f"/api/models/{binding['model_id']}", headers=admin_headers)
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "模型已被 Agent 绑定，无法删除"
    assert "绑定删除模型 Agent" in response.json()["error"]["detail"]


def test_delete_model_blocked_by_knowledge_embedding(client: TestClient, admin_headers):
    model = create_model(client, admin_headers, "知识库 Embedding")
    kb = client.post(
        "/api/knowledge-bases",
        headers=admin_headers,
        json={"name": "引用模型知识库", "embedding_mode": "api", "embedding_model_id": model["id"]},
    ).json()
    response = client.delete(f"/api/models/{model['id']}", headers=admin_headers)
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "模型已被知识库 Embedding 配置引用，无法删除"
    assert kb["name"] in response.json()["error"]["detail"]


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


def test_bind_model_rejects_empty_selection(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.put(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers, json={"model_id": 0})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

from fastapi.testclient import TestClient

from tests.conftest import create_agent, create_session


def test_agent_scope_memory(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.post(f"/api/agents/{agent['id']}/memories", headers=admin_headers, json={"scope": "agent", "content": "团队使用 SQLite"})
    assert response.status_code == 201
    assert response.json()["scope"] == "agent"


def test_user_scope_memory_requires_user(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.post(f"/api/agents/{agent['id']}/memories", headers=admin_headers, json={"scope": "user", "content": "偏好"})
    assert response.status_code == 422


def test_session_scope_memory_validates_agent(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    other = create_agent(client, admin_headers, "其他 Agent")
    session = create_session(client, admin_headers, other["id"])
    response = client.post(f"/api/agents/{agent['id']}/memories", headers=admin_headers, json={"scope": "session", "session_id": session["id"], "content": "错误"})
    assert response.status_code == 422


def test_list_memories_by_scope(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    client.post(f"/api/agents/{agent['id']}/memories", headers=admin_headers, json={"scope": "agent", "content": "记忆一"})
    response = client.get(f"/api/agents/{agent['id']}/memories?scope=agent", headers=admin_headers)
    assert response.json()["total"] == 1


def test_clear_memories(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    client.post(f"/api/agents/{agent['id']}/memories", headers=admin_headers, json={"scope": "agent", "content": "清理"})
    response = client.delete(f"/api/agents/{agent['id']}/memories?scope=agent", headers=admin_headers)
    assert response.status_code == 204
    assert client.get(f"/api/agents/{agent['id']}/memories", headers=admin_headers).json()["total"] == 0


def test_memory_is_injected_by_relevance(client: TestClient, admin_headers):
    from app.utils import keyword_score
    assert keyword_score("SQLite 部署", "默认 SQLite 部署") > 0

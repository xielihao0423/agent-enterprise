from fastapi.testclient import TestClient

from tests.conftest import create_agent, create_model


def test_create_agent_defaults_to_active(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    assert agent["status"] == "active"


def test_list_agents(client: TestClient, admin_headers):
    create_agent(client, admin_headers, "列表 Agent")
    response = client.get("/api/agents", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["total"] >= 1


def test_default_list_hides_deleted_agent(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers, "隐藏 Agent")
    assert client.delete(f"/api/agents/{agent['id']}", headers=admin_headers).status_code == 200
    assert client.get("/api/agents", headers=admin_headers).json()["total"] == 0
    assert client.get("/api/agents?status=deleted", headers=admin_headers).json()["total"] == 1


def test_update_agent(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers, "待更新")
    response = client.put(f"/api/agents/{agent['id']}", headers=admin_headers, json={"description": "更新后的描述"})
    assert response.status_code == 200
    assert response.json()["description"] == "更新后的描述"


def test_toggle_agent(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers, "启停")
    response = client.post(f"/api/agents/{agent['id']}/toggle", headers=admin_headers)
    assert response.json()["status"] == "inactive"
    response = client.post(f"/api/agents/{agent['id']}/toggle", headers=admin_headers)
    assert response.json()["status"] == "active"


def test_soft_delete_then_restore(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers, "恢复")
    assert client.delete(f"/api/agents/{agent['id']}", headers=admin_headers).json()["status"] == "deleted"
    response = client.post(f"/api/agents/{agent['id']}/restore", headers=admin_headers)
    assert response.json()["status"] == "inactive"


def test_duplicate_copies_config_not_sessions(client: TestClient, admin_headers):
    source = create_agent(client, admin_headers, "复制源")
    client.put(f"/api/agents/{source['id']}/roles/Agent.md", headers=admin_headers, json={"content": "# 复制角色"})
    response = client.post(f"/api/agents/{source['id']}/duplicate", headers=admin_headers)
    assert response.status_code == 201
    clone_id = response.json()["id"]
    roles = client.get(f"/api/agents/{clone_id}/roles", headers=admin_headers).json()
    assert any(role["content"] == "# 复制角色" for role in roles)
    assert client.get("/api/sessions", headers=admin_headers).json()["total"] == 0


def test_purge_removes_agent_and_related_data(client: TestClient, admin_headers):
    from tests.conftest import create_session
    from app.database import get_session_factory
    from app.models import ExecutionTrace, LongTermMemory, Message, Session as ChatSession, ToolCall
    agent = create_agent(client, admin_headers, "Purge")
    model = create_model(client, admin_headers)
    client.put(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers, json={"model_id": model["id"]})
    session = create_session(client, admin_headers, agent["id"])
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "生成轨迹"})
    factory = get_session_factory()
    with factory() as db:
        assert db.query(ChatSession).filter_by(agent_id=agent["id"]).count() == 1
        assert db.query(ExecutionTrace).filter_by(agent_id=agent["id"]).count() == 1
        assert db.query(ToolCall).filter_by(agent_id=agent["id"]).count() >= 1
        assert db.query(LongTermMemory).filter_by(agent_id=agent["id"]).count() == 1
    assert client.delete(f"/api/agents/{agent['id']}?purge=true", headers=admin_headers).status_code == 200
    with factory() as db:
        assert db.query(ChatSession).filter_by(agent_id=agent["id"]).count() == 0
        assert db.query(Message).filter_by(session_id=session["id"]).count() == 0
        assert db.query(ExecutionTrace).filter_by(agent_id=agent["id"]).count() == 0
        assert db.query(ToolCall).filter_by(agent_id=agent["id"]).count() == 0
        assert db.query(LongTermMemory).filter_by(agent_id=agent["id"]).count() == 0
    assert client.get(f"/api/agents/{agent['id']}", headers=admin_headers).status_code == 404


def test_agent_detail_for_regular_user(client: TestClient, admin_headers, user_headers):
    agent = create_agent(client, admin_headers, "用户可见")
    assert client.get(f"/api/agents/{agent['id']}", headers=user_headers).status_code == 200


def test_agent_validation_error(client: TestClient, admin_headers):
    response = client.post("/api/agents", headers=admin_headers, json={"name": "", "description": ""})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_agent_binding_read_endpoints(client: TestClient, admin_headers):
    from tests.conftest import create_session
    agent = create_agent(client, admin_headers, "绑定读取")
    model = create_model(client, admin_headers, "绑定读取模型")
    skill = client.post("/api/skills", headers=admin_headers, json={"name": "绑定读取技能", "description": "测试"}).json()
    kb = client.post("/api/knowledge-bases", headers=admin_headers, json={"name": "绑定读取知识库", "description": "测试", "embedding_mode": "local_hash"}).json()

    assert client.get(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers).json() is None
    assert client.get(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers).json() == []
    assert client.get(f"/api/agents/{agent['id']}/kb-bindings", headers=admin_headers).json() == []

    client.put(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers, json={"model_id": model["id"], "temperature": 0.2, "max_tokens": 4096, "top_p": 0.9})
    client.put(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers, json={"skill_ids": [skill["id"]]})
    client.put(f"/api/agents/{agent['id']}/kb-bindings", headers=admin_headers, json={"bindings": [{"knowledge_base_id": kb["id"], "top_k": 8, "score_threshold": 0.72, "status": "enabled"}]})

    assert client.get(f"/api/agents/{agent['id']}/model-binding", headers=admin_headers).json()["model_id"] == model["id"]
    assert client.get(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers).json()[0]["skill_id"] == skill["id"]
    assert client.get(f"/api/agents/{agent['id']}/kb-bindings", headers=admin_headers).json()[0]["knowledge_base_id"] == kb["id"]

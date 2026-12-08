from tests.conftest import create_agent, ready_agent


def test_create_and_get(client, headers):
    a = create_agent(client, headers, "创建测试")
    detail = client.get(f"/api/v1/agents/{a['id']}", headers=headers).json()["data"]
    assert detail["name"] == "创建测试" and detail["status"] == "draft"


def test_activate_without_model_fails(client, headers):
    a = create_agent(client, headers, "无模型")
    r = client.patch(f"/api/v1/agents/{a['id']}/status", headers=headers, json={"action": "activate"})
    assert r.status_code == 409


def test_status_flow(client, headers):
    a, _ = ready_agent(client, headers, "流转")
    assert client.patch(f"/api/v1/agents/{a['id']}/status", headers=headers, json={"action": "deactivate"}).json()["data"]["status"] == "inactive"


def test_search_and_filter(client, headers):
    create_agent(client, headers, "搜索专用Alpha")
    items = client.get("/api/v1/agents?name=Alpha", headers=headers).json()["data"]["items"]
    assert any("Alpha" in i["name"] for i in items)


def test_duplicate(tmp_path, client, headers):
    a, _ = ready_agent(client, headers, "复制源")
    client.put(f"/api/v1/agents/{a['id']}/role-files/Agent.md", headers=headers, json={"content": "指令A"})
    dup = client.post(f"/api/v1/agents/{a['id']}/duplicate", headers=headers).json()["data"]
    detail = client.get(f"/api/v1/agents/{dup['id']}", headers=headers).json()["data"]
    assert detail["role_files"]["Agent.md"]["content"] == "指令A"
    assert detail["model"]["model_name"] == "doubao-pro-32k"


def test_delete_requires_inactive(client, headers):
    a, _ = ready_agent(client, headers, "删除保护")
    assert client.delete(f"/api/v1/agents/{a['id']}", headers=headers).status_code == 409
    client.patch(f"/api/v1/agents/{a['id']}/status", headers=headers, json={"action": "deactivate"})
    assert client.delete(f"/api/v1/agents/{a['id']}", headers=headers).json()["data"]["status"] == "deleted"


def test_restore(client, headers):
    a = create_agent(client, headers, "恢复")
    client.delete(f"/api/v1/agents/{a['id']}", headers=headers)
    r = client.patch(f"/api/v1/agents/{a['id']}/status", headers=headers, json={"action": "restore"})
    assert r.json()["data"]["status"] == "draft"


def test_purge(client, headers):
    a = create_agent(client, headers, "彻底删除")
    r = client.delete(f"/api/v1/agents/{a['id']}?purge=true", headers=headers)
    assert r.json()["data"]["purged"] is True
    assert client.get(f"/api/v1/agents/{a['id']}", headers=headers).status_code == 404


def test_purge_cleans_sessions_and_traces(client, headers):
    from app.database import SessionLocal
    from app.models import ChatSession, ExecutionTrace, Message
    a, _ = ready_agent(client, headers, "彻底清理")
    sid = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    client.post(f"/api/v1/sessions/{sid}/messages", headers=headers, json={"content": "hi"})
    import time
    for _ in range(80):
        if client.get(f"/api/v1/sessions/{sid}", headers=headers).json()["data"]["status"] == "idle":
            break
        time.sleep(0.1)
    r = client.delete(f"/api/v1/agents/{a['id']}?purge=true", headers=headers).json()["data"]
    assert r["purged"] is True and r["sessions"] >= 1
    db = SessionLocal()
    try:
        assert db.query(ChatSession).filter(ChatSession.agent_id == a["id"]).count() == 0
        assert db.query(ExecutionTrace).filter(ExecutionTrace.session_id == sid).count() == 0
        assert db.query(Message).filter(Message.session_id == sid).count() == 0
    finally:
        db.close()

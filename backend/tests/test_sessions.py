import time

from tests.conftest import ready_agent


def _wait_idle(client, headers, sid, timeout=10):
    for _ in range(timeout * 10):
        st = client.get(f"/api/v1/sessions/{sid}", headers=headers).json()["data"]["status"]
        if st in ("idle", "interrupted", "closed"):
            return st
        time.sleep(0.1)
    return st


def test_create_session_requires_active(client, headers):
    from tests.conftest import create_agent
    a = create_agent(client, headers, "未激活")
    r = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={})
    assert r.status_code == 409


def test_send_and_history_fake(client, headers):
    a, _ = ready_agent(client, headers, "会话流")
    sid = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    r = client.post(f"/api/v1/sessions/{sid}/messages", headers=headers, json={"content": "你好"})
    assert r.json()["code"] == 0
    assert _wait_idle(client, headers, sid) == "idle"
    msgs = client.get(f"/api/v1/sessions/{sid}/messages", headers=headers).json()["data"]["items"]
    roles = [m["role"] for m in msgs]
    assert "user" in roles and "assistant" in roles
    assistant = [m for m in msgs if m["role"] == "assistant"][-1]
    assert "你好" in assistant["content"] and "fake" in assistant["content"]
    # trace recorded
    traces = client.get(f"/api/v1/sessions/{sid}/traces", headers=headers).json()["data"]
    assert traces["total"] >= 1


def test_context_isolation(client, headers):
    a, _ = ready_agent(client, headers, "隔离")
    s1 = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    s2 = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    client.post(f"/api/v1/sessions/{s1}/messages", headers=headers, json={"content": "只在会话一"})
    _wait_idle(client, headers, s1)
    items = client.get(f"/api/v1/sessions/{s2}/messages", headers=headers).json()["data"]["items"]
    assert all("只在会话一" not in m["content"] for m in items)


def test_interrupt_resume_flow(client, headers):
    a, _ = ready_agent(client, headers, "中断")
    sid = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    # interrupt requires running status; simulate
    from app.database import SessionLocal
    from app.models import ChatSession
    db = SessionLocal()
    s = db.get(ChatSession, sid)
    s.status = "running"
    db.commit()
    db.close()
    assert client.post(f"/api/v1/sessions/{sid}/interrupt", headers=headers).json()["data"]["status"] == "interrupted"
    assert client.post(f"/api/v1/sessions/{sid}/resume", headers=headers).json()["data"]["status"] == "running"
    _wait_idle(client, headers, sid)


def test_close_and_delete(client, headers):
    a, _ = ready_agent(client, headers, "关闭删除")
    sid = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    assert client.patch(f"/api/v1/sessions/{sid}/status", headers=headers, json={"action": "close"}).json()["data"]["status"] == "closed"
    assert client.post(f"/api/v1/sessions/{sid}/messages", headers=headers, json={"content": "x"}).status_code == 409
    assert client.delete(f"/api/v1/sessions/{sid}", headers=headers).json()["data"]["deleted"] is True
    assert client.get(f"/api/v1/sessions/{sid}", headers=headers).status_code == 404

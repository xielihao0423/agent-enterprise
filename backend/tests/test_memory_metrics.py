from tests.conftest import create_agent, ready_agent


def test_memory_crud(client, headers):
    a = create_agent(client, headers, "记忆")
    cfg = client.get(f"/api/v1/agents/{a['id']}/memory-config", headers=headers).json()["data"]
    assert cfg["write_strategy"] == "auto"
    client.put(f"/api/v1/agents/{a['id']}/memory-config", headers=headers,
               json={"session_scope_enabled": True, "write_strategy": "manual"})
    r = client.post(f"/api/v1/agents/{a['id']}/memories", headers=headers,
                    json={"scope": "user", "user_id": "u1", "content": "我是运维部的张三"})
    assert r.json()["code"] == 0
    items = client.get(f"/api/v1/agents/{a['id']}/memories?scope=user", headers=headers).json()["data"]["items"]
    assert any("张三" in m["content"] for m in items)
    cleared = client.delete(f"/api/v1/agents/{a['id']}/memories?scope=user", headers=headers).json()["data"]
    assert cleared["deleted"] >= 1


def test_memory_scope_required(client, headers):
    a = create_agent(client, headers, "记忆校验")
    assert client.post(f"/api/v1/agents/{a['id']}/memories", headers=headers,
                       json={"scope": "user", "content": "x"}).status_code == 400


def test_auto_write_and_inject(client, headers):
    a, _ = ready_agent(client, headers, "自动记忆")
    sid = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    client.post(f"/api/v1/sessions/{sid}/messages", headers=headers, json={"content": "我是负责支付系统的李四"})
    import time
    for _ in range(80):
        if client.get(f"/api/v1/sessions/{sid}", headers=headers).json()["data"]["status"] == "idle":
            break
        time.sleep(0.1)
    mems = client.get(f"/api/v1/agents/{a['id']}/memories?scope=user", headers=headers).json()["data"]["items"]
    assert any("李四" in m["content"] for m in mems)


def test_metrics(client, headers):
    ov = client.get("/api/v1/metrics/overview", headers=headers).json()["data"]
    assert "agents" in ov and "tokens" in ov
    tu = client.get("/api/v1/metrics/token-usage?group_by=day", headers=headers).json()["data"]
    assert tu["group_by"] == "day"
    er = client.get("/api/v1/metrics/errors", headers=headers).json()["data"]
    assert "by_type" in er


def test_audit_logs(client, headers):
    r = client.get("/api/v1/audit-logs", headers=headers).json()["data"]
    assert r["total"] >= 1

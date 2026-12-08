"""Verify the veadk branch is real: no mock reply, explicit error on bad credentials."""
import time

import pytest

from tests.conftest import ready_agent


def test_veadk_missing_binding_raises(db):
    from app.models import Agent
    from app.services import runtime
    agent = Agent(name="no-model", status="active")
    db.add(agent); db.commit(); db.refresh(agent)
    with pytest.raises(runtime.LLMError):
        runtime._provider_and_binding(db, agent)


def test_build_instruction_includes_role_files_and_kb(client, headers):
    from app.services import runtime
    from app.database import SessionLocal
    from app.models import Agent
    a, _ = ready_agent(client, headers, "指令Agent")
    client.put(f"/api/v1/agents/{a['id']}/role-files/Agent.md", headers=headers, json={"content": "你是运维助手"})
    db = SessionLocal()
    try:
        agent = db.get(Agent, a["id"])
        instr, _sources, _diag = runtime.build_instruction(
            db, agent=agent, user_id="u", session_id="s", query="你好")
        assert "你是运维助手" in instr
        assert "运维助手" in instr or agent.name in instr
    finally:
        db.close()


def test_auto_mode_veadk_failure_falls_back_to_explicit_error(client, headers, monkeypatch):
    """In veadk mode a bad model key surfaces a real error, never a mock reply."""
    from app.config import settings
    from app.services import runtime
    # simulate veadk raising (missing dep / auth)
    def boom(**kwargs):
        raise RuntimeError("veadk simulated failure")
    monkeypatch.setattr(runtime, "_run_veadk", lambda *a, **k: (_ for _ in ()).throw(runtime.LLMError("auth", "认证失败")))
    monkeypatch.setattr(settings, "RUNTIME_ENGINE", "veadk")
    a, _ = ready_agent(client, headers, "veadk失败")
    sid = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    client.post(f"/api/v1/sessions/{sid}/messages", headers=headers, json={"content": "触发错误"})
    for _ in range(80):
        st = client.get(f"/api/v1/sessions/{sid}", headers=headers).json()["data"]["status"]
        if st == "idle":
            break
        time.sleep(0.1)
    msgs = client.get(f"/api/v1/sessions/{sid}/messages", headers=headers).json()["data"]["items"]
    assistants = [m for m in msgs if m["role"] == "assistant"]
    assert assistants
    assert "模拟回复" not in assistants[-1]["content"]
    assert "失败" in assistants[-1]["content"]
    traces = client.get(f"/api/v1/sessions/{sid}/traces", headers=headers).json()["data"]["items"]
    assert any(t["status"] == "error" for t in traces)

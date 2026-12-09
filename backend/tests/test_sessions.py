from fastapi.testclient import TestClient

from tests.conftest import StubRuntime, create_agent, create_session


def test_create_session(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    assert session["status"] == "active"


def test_send_message_requires_model_binding(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers, "未绑定模型 Agent")
    session = create_session(client, admin_headers, agent["id"], bind_model=False)
    response = client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "你好"})
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "Agent 未绑定模型，请先在 Agent 详情的模型 Tab 完成配置"


def test_list_sessions(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    create_session(client, admin_headers, agent["id"])
    assert client.get("/api/sessions", headers=admin_headers).json()["total"] == 1


def test_get_session(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    assert client.get(f"/api/sessions/{session['id']}", headers=admin_headers).status_code == 200


def test_session_is_isolated_between_users(client: TestClient, admin_headers, user_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    response = client.get(f"/api/sessions/{session['id']}", headers=user_headers)
    assert response.status_code == 403


def test_close_session(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    response = client.post(f"/api/sessions/{session['id']}/close", headers=admin_headers)
    assert response.json()["status"] == "closed"


def test_send_message_returns_veadk_result(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    response = client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "你好"})
    assert response.status_code == 200
    assert response.json()["role"] == "assistant"
    assert response.json()["status"] == "final"
    memories = client.get(f"/api/agents/{agent['id']}/memories", headers=admin_headers).json()
    assert memories["total"] == 1
    assert memories["items"][0]["source"] == "auto"


def test_message_history_contains_user_and_assistant(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "历史"})
    response = client.get(f"/api/sessions/{session['id']}/messages", headers=admin_headers)
    roles = [item["role"] for item in response.json()["items"]]
    assert roles == ["assistant", "user"]


def test_execution_trace_and_tool_call_are_recorded(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "轨迹"})
    response = client.get(f"/api/sessions/{session['id']}/traces", headers=admin_headers)
    trace = response.json()["items"][0]
    assert trace["status"] == "success"
    assert trace["tool_calls"][0]["tool_name"] == "stub_tool"
    assert trace["trace_key"].startswith("trace_")
    assert trace["trace_key"] != f"trace_{trace['id']:08d}"


def test_token_usage_is_recorded(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "统计"})
    usage = client.get("/api/audit/token-usage", headers=admin_headers).json()
    assert usage["total"] == 1
    assert usage["items"][0]["total_tokens"] == 15
    detail = client.get(f"/api/sessions/{session['id']}", headers=admin_headers).json()
    assert detail["prompt_tokens"] == 10
    assert detail["completion_tokens"] == 5
    assert detail["total_tokens"] == 15


def test_closed_session_rejects_new_message(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    client.post(f"/api/sessions/{session['id']}/close", headers=admin_headers)
    response = client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "继续"})
    assert response.status_code == 422


def test_runtime_failure_is_explicit(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    client.app.state.runtime = StubRuntime(fail=True)
    response = client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "失败"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "RUNTIME_ERROR"


def test_upload_attachment_creates_message(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    response = client.post(f"/api/sessions/{session['id']}/attachments", headers=admin_headers, files={"file": ("a.txt", b"file", "text/plain")})
    assert response.status_code == 201
    assert response.json()["attachments"][0]["filename"] == "a.txt"


def test_interrupt_without_running_returns_422(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    response = client.post(f"/api/sessions/{session['id']}/interrupt", headers=admin_headers)
    assert response.status_code == 422


def test_session_public_ids_are_random_and_persistent(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    first = create_session(client, admin_headers, agent["id"], bind_model=False)
    second = create_session(client, admin_headers, agent["id"], bind_model=False)
    assert first["session_key"] != second["session_key"]
    assert first["session_key"].startswith("sess_")
    assert not first["session_key"].endswith(f"{first['id']:06d}")
    assert client.get(f"/api/sessions/{first['id']}", headers=admin_headers).json()["session_key"] == first["session_key"]


def test_first_message_becomes_session_title_only_once(client: TestClient, admin_headers, monkeypatch):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"], title="新会话")
    events = []
    monkeypatch.setattr(client.app.state.event_bus, "publish_threadsafe", lambda session_id, event: events.append(event))
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "  第一条消息\n作为标题  "})
    assert client.get(f"/api/sessions/{session['id']}", headers=admin_headers).json()["title"] == "第一条消息 作为标题"
    assert [event["title"] for event in events if event["type"] == "session_updated"] == ["第一条消息 作为标题"]
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "第二条消息"})
    assert client.get(f"/api/sessions/{session['id']}", headers=admin_headers).json()["title"] == "第一条消息 作为标题"


def test_existing_session_agent_is_immutable(client: TestClient, admin_headers):
    first = create_agent(client, admin_headers, "Agent A")
    second = create_agent(client, admin_headers, "Agent B")
    session = create_session(client, admin_headers, first["id"])
    response = client.put(f"/api/sessions/{session['id']}/agent", headers=admin_headers, json={"agent_id": second["id"]})
    assert response.status_code == 404


def test_delete_session_removes_related_runtime_data(client: TestClient, admin_headers):
    from app.database import get_session_factory
    from app.models import ExecutionTrace, LongTermMemory, Message, Session as ChatSession, TokenUsage, ToolCall

    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "待删除会话"})
    response = client.delete(f"/api/sessions/{session['id']}", headers=admin_headers)
    assert response.status_code == 204
    assert client.get(f"/api/sessions/{session['id']}", headers=admin_headers).status_code == 404
    with get_session_factory()() as db:
        assert db.get(ChatSession, session["id"]) is None
        assert db.query(Message).filter_by(session_id=session["id"]).count() == 0
        assert db.query(ExecutionTrace).filter_by(session_id=session["id"]).count() == 0
        assert db.query(ToolCall).filter_by(session_id=session["id"]).count() == 0
        assert db.query(TokenUsage).filter_by(session_id=session["id"]).count() == 0
        assert db.query(LongTermMemory).filter_by(session_id=session["id"]).count() == 0
    logs = client.get("/api/audit/logs?action=delete&object_type=session", headers=admin_headers).json()["items"]
    assert logs[0]["detail"]["session_key"] == session["session_key"]


def test_delete_session_enforces_ownership(client: TestClient, admin_headers, user_headers):
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    assert client.delete(f"/api/sessions/{session['id']}", headers=user_headers).status_code == 403

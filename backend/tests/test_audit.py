from fastapi.testclient import TestClient

from tests.conftest import create_agent, create_session


def test_operation_audit_is_recorded(client: TestClient, admin_headers):
    create_agent(client, admin_headers)
    response = client.get("/api/audit/logs?action=create", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["total"] >= 1


def test_audit_log_has_actor_and_object(client: TestClient, admin_headers):
    create_agent(client, admin_headers, "审计对象")
    log = client.get("/api/audit/logs?action=create", headers=admin_headers).json()["items"][0]
    assert log["actor"] == "admin"
    assert log["object_type"] == "agent"


def test_token_usage_endpoint(client: TestClient, admin_headers):
    response = client.get("/api/audit/token-usage", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_error_statistics(client: TestClient, admin_headers):
    client.get("/api/agents/999", headers=admin_headers)
    response = client.get("/api/audit/errors", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["total"] >= 1


def test_request_logs_are_recorded(client: TestClient, admin_headers):
    client.get("/api/agents", headers=admin_headers)
    response = client.get("/api/audit/request-logs?path=/api/agents", headers=admin_headers)
    assert response.json()["total"] >= 1


def test_execution_trace_audit(client: TestClient, admin_headers):
    from tests.conftest import create_agent as _create_agent, create_session as _create_session
    agent = _create_agent(client, admin_headers, "轨迹 Agent")
    session = _create_session(client, admin_headers, agent["id"])
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "audit trace"})
    response = client.get("/api/audit/traces", headers=admin_headers)
    assert response.json()["total"] == 1


def test_audit_requires_admin(client: TestClient, user_headers):
    assert client.get("/api/audit/logs", headers=user_headers).status_code == 403

from fastapi.testclient import TestClient


def test_not_found_error_model(client: TestClient, admin_headers):
    response = client.get("/api/agents/999", headers=admin_headers)
    assert response.json()["error"] == {"code": "NOT_FOUND", "message": "Agent 不存在"}


def test_validation_error_model(client: TestClient, admin_headers):
    response = client.post("/api/agents", headers=admin_headers, json={"description": ""})
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unauthorized_error_model(client: TestClient):
    response = client.get("/api/agents")
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_runtime_error_has_explicit_code(client: TestClient, admin_headers):
    from tests.conftest import create_agent, create_session, StubRuntime
    agent = create_agent(client, admin_headers)
    session = create_session(client, admin_headers, agent["id"])
    client.app.state.runtime = StubRuntime(fail=True)
    response = client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "x"})
    assert response.json()["error"]["code"] == "RUNTIME_ERROR"


def test_cors_is_restricted(client: TestClient):
    response = client.get(
        "/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") != "https://evil.example"

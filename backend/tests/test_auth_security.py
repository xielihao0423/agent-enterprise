from fastapi.testclient import TestClient

from tests.conftest import create_agent, login


def test_health_is_public(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["engine"] == "veadk"


def test_login_returns_jwt_and_admin_user(client: TestClient):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "admin-test-password"})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "admin"


def test_login_rejects_wrong_password(client: TestClient):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_me_requires_token(client: TestClient):
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_me_returns_current_user(client: TestClient, admin_headers):
    response = client.get("/api/auth/me", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["username"] == "admin"


def test_regular_user_cannot_create_agent(client: TestClient, user_headers):
    response = client.post("/api/agents", headers=user_headers, json={"name": "越权", "description": ""})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_regular_user_can_create_session(client: TestClient, user_headers, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.post("/api/sessions", headers=user_headers, json={"agent_id": agent["id"]})
    assert response.status_code == 201


def test_invalid_token_is_rejected(client: TestClient):
    response = client.get("/api/agents", headers={"Authorization": "Bearer invalid"})
    assert response.status_code == 401


def test_shell_can_be_disabled_by_test_environment(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.get(f"/api/agents/{agent['id']}", headers=admin_headers)
    assert response.status_code == 200
    assert client.get("/health").json()["shell_enabled"] is False

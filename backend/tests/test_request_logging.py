from fastapi.testclient import TestClient


def test_request_log_contains_method_path_and_status(client: TestClient, admin_headers):
    client.get("/api/agents", headers=admin_headers)
    logs = client.get("/api/audit/request-logs", headers=admin_headers).json()["items"]
    assert any(log["method"] == "GET" and log["path"] == "/api/agents" for log in logs)


def test_request_log_records_duration(client: TestClient, admin_headers):
    client.get("/api/agents", headers=admin_headers)
    log = client.get("/api/audit/request-logs", headers=admin_headers).json()["items"][0]
    assert log["duration_ms"] >= 0


def test_health_is_not_logged(client: TestClient, admin_headers):
    client.get("/health")
    response = client.get("/api/audit/request-logs?path=/health", headers=admin_headers)
    assert response.json()["total"] == 0


def test_error_request_log_records_status(client: TestClient, admin_headers):
    client.get("/api/agents/999", headers=admin_headers)
    response = client.get("/api/audit/request-logs?status_code=404", headers=admin_headers)
    assert response.json()["total"] >= 1

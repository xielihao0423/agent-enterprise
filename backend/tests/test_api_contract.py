from fastapi.testclient import TestClient


def test_openapi_contains_agent_lifecycle(client: TestClient):
    paths = client.get("/api/openapi.json").json()["paths"]
    for path in ["/api/agents", "/api/agents/{agent_id}/restore", "/api/agents/{agent_id}/duplicate", "/api/agents/{agent_id}/toggle"]:
        assert path in paths


def test_openapi_contains_model_endpoints(client: TestClient):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/models/{model_id}/test" in paths
    assert "/api/models/{model_id}/test-embedding" in paths


def test_openapi_contains_skill_endpoints(client: TestClient):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/skills/scan" in paths
    assert "/api/skills/install-url" in paths


def test_openapi_contains_knowledge_endpoints(client: TestClient):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/knowledge-bases/{kb_id}/documents" in paths
    assert "/api/knowledge-bases/{kb_id}/search" in paths


def test_openapi_contains_session_endpoints(client: TestClient):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/sessions/{session_id}/sse" in paths
    assert "/api/sessions/{session_id}/interrupt" in paths
    assert "/api/sessions/{session_id}/resume" in paths


def test_openapi_contains_audit_endpoints(client: TestClient):
    paths = client.get("/api/openapi.json").json()["paths"]
    for path in ["/api/audit/logs", "/api/audit/token-usage", "/api/audit/errors", "/api/audit/request-logs", "/api/audit/traces"]:
        assert path in paths


def test_openapi_contains_feishu_user_authorization(client: TestClient):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/feishu-bots/{bot_id}/user-authorization" in paths

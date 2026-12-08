from fastapi.testclient import TestClient

from tests.conftest import create_agent


def test_agent_has_four_role_files(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.get(f"/api/agents/{agent['id']}/roles", headers=admin_headers)
    assert [item["file_type"] for item in response.json()] == ["Agent.md", "USER.md", "IDENTITY.md", "SOUL.md"]


def test_update_role_creates_version(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.put(f"/api/agents/{agent['id']}/roles/Agent.md", headers=admin_headers, json={"content": "# v1"})
    assert response.status_code == 200
    assert response.json()["version_count"] == 1


def test_role_versions_are_descending(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    client.put(f"/api/agents/{agent['id']}/roles/SOUL.md", headers=admin_headers, json={"content": "# one"})
    client.put(f"/api/agents/{agent['id']}/roles/SOUL.md", headers=admin_headers, json={"content": "# two"})
    response = client.get(f"/api/agents/{agent['id']}/roles/SOUL.md/versions", headers=admin_headers)
    versions = response.json()["items"]
    assert versions[0]["version_number"] == 2
    assert versions[1]["version_number"] == 1


def test_restore_role_version_creates_new_snapshot(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    client.put(f"/api/agents/{agent['id']}/roles/USER.md", headers=admin_headers, json={"content": "# old"})
    response = client.put(f"/api/agents/{agent['id']}/roles/USER.md", headers=admin_headers, json={"content": "# new"})
    version_id = client.get(f"/api/agents/{agent['id']}/roles/USER.md/versions", headers=admin_headers).json()["items"][-1]["id"]
    response = client.post(f"/api/agents/{agent['id']}/roles/USER.md/versions/{version_id}/restore", headers=admin_headers)
    assert response.json()["content"] == "# old"
    assert response.json()["version_count"] == 3


def test_invalid_role_type_returns_404(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    response = client.put(f"/api/agents/{agent['id']}/roles/BAD.md", headers=admin_headers, json={"content": "x"})
    assert response.status_code == 404


def test_role_access_requires_admin(client: TestClient, admin_headers, user_headers):
    agent = create_agent(client, admin_headers)
    assert client.get(f"/api/agents/{agent['id']}/roles", headers=user_headers).status_code == 403


def test_role_audit_is_recorded(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    client.put(f"/api/agents/{agent['id']}/roles/IDENTITY.md", headers=admin_headers, json={"content": "# identity"})
    logs = client.get("/api/audit/logs?action=update_role_file", headers=admin_headers).json()
    assert logs["total"] >= 1

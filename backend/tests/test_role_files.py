from tests.conftest import create_agent


def test_versioning(client, headers):
    a = create_agent(client, headers, "角色文件")
    client.put(f"/api/v1/agents/{a['id']}/role-files/Agent.md", headers=headers, json={"content": "v1"})
    client.put(f"/api/v1/agents/{a['id']}/role-files/Agent.md", headers=headers, json={"content": "v2"})
    files = client.get(f"/api/v1/agents/{a['id']}/role-files", headers=headers).json()["data"]
    assert files["Agent.md"]["content"] == "v2" and files["Agent.md"]["version"] == 2


def test_versions_and_restore(client, headers):
    a = create_agent(client, headers, "回溯")
    client.put(f"/api/v1/agents/{a['id']}/role-files/identity.md", headers=headers, json={"content": "原始"})
    client.put(f"/api/v1/agents/{a['id']}/role-files/identity.md", headers=headers, json={"content": "修改"})
    versions = client.get(f"/api/v1/agents/{a['id']}/role-files/IDENTITY.md/versions", headers=headers).json()["data"]
    assert len(versions) == 2
    client.post(f"/api/v1/agents/{a['id']}/role-files/IDENTITY.md/versions/1/restore", headers=headers)
    files = client.get(f"/api/v1/agents/{a['id']}/role-files", headers=headers).json()["data"]
    assert files["IDENTITY.md"]["content"] == "原始"
    assert files["IDENTITY.md"]["version"] == 3


def test_invalid_type(client, headers):
    a = create_agent(client, headers, "非法类型")
    r = client.put(f"/api/v1/agents/{a['id']}/role-files/FOO.md", headers=headers, json={"content": "x"})
    assert r.status_code == 400

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import create_agent


def test_preset_skills_are_seeded(client: TestClient, admin_headers):
    response = client.get("/api/skills", headers=admin_headers)
    assert response.status_code == 200
    assert any(skill["is_preset"] for skill in response.json()["items"])


def test_create_platform_skill(client: TestClient, admin_headers):
    response = client.post("/api/skills", headers=admin_headers, json={"name": "平台技能", "description": "测试"})
    assert response.status_code == 201
    assert response.json()["source_type"] == "platform"


def test_update_skill_version_hint(client: TestClient, admin_headers):
    skill = client.post("/api/skills", headers=admin_headers, json={"name": "升级技能"}).json()
    response = client.put(f"/api/skills/{skill['id']}", headers=admin_headers, json={"latest_version": "2.0.0"})
    assert response.json()["upgrade_available"] is True


def test_delete_platform_skill(client: TestClient, admin_headers):
    skill = client.post("/api/skills", headers=admin_headers, json={"name": "删除技能"}).json()
    assert client.delete(f"/api/skills/{skill['id']}", headers=admin_headers).status_code == 204


def test_preset_skill_cannot_be_deleted(client: TestClient, admin_headers):
    skill = next(item for item in client.get("/api/skills", headers=admin_headers).json()["items"] if item["is_preset"])
    assert client.delete(f"/api/skills/{skill['id']}", headers=admin_headers).status_code == 403


def test_scan_local_skills(client: TestClient, admin_headers):
    root = Path("/tmp/agent-ent-test-skills/demo")
    root.mkdir(parents=True, exist_ok=True)
    (root / "SKILL.md").write_text("# 本机技能\n正文不进入 prompt", encoding="utf-8")
    response = client.post("/api/skills/scan", headers=admin_headers)
    assert response.status_code == 200
    assert any(skill["name"] == "本机技能" for skill in response.json())


def test_external_skill_requires_approval(client: TestClient, admin_headers):
    response = client.post("/api/skills", headers=admin_headers, json={"name": "外部技能", "source_type": "external", "status": "enabled"})
    assert response.json()["status"] == "pending"
    skill_id = response.json()["id"]
    response = client.post(f"/api/skills/{skill_id}/approve", headers=admin_headers)
    assert response.json()["status"] == "enabled"


def test_agent_skill_bindings_replace_old_set(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    skills = client.post("/api/skills", headers=admin_headers, json={"name": "绑定技能"}).json()
    response = client.put(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers, json={"skill_ids": [skills["id"]]})
    assert response.status_code == 200
    response = client.put(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers, json={"skill_ids": []})
    assert response.json() == []


def test_skillhub_not_configured_is_explicit(client: TestClient, admin_headers):
    response = client.post("/api/skills/search", headers=admin_headers, json={"query": "test"})
    assert response.status_code == 200
    assert response.json()["configured"] is False

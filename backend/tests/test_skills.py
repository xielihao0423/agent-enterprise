from tests.conftest import create_agent


def test_presets_seeded(client, headers):
    items = client.get("/api/v1/skills/presets", headers=headers).json()["data"]["items"]
    slugs = [i["slug"] for i in items]
    assert "code-review" in slugs and len(slugs) == 7


def test_create_and_bind_preset(client, headers):
    a = create_agent(client, headers, "技能")
    r = client.post(f"/api/v1/agents/{a['id']}/skills/presets/translation", headers=headers)
    assert r.json()["code"] == 0
    skills = client.get(f"/api/v1/agents/{a['id']}/skills", headers=headers).json()["data"]
    assert any(s["skill"]["name"] == "translation" for s in skills)


def test_toggle_and_unbind(client, headers):
    a = create_agent(client, headers, "技能开关")
    b = client.post(f"/api/v1/agents/{a['id']}/skills/presets/log-analysis", headers=headers).json()["data"]
    skid = b["skill"]["id"]
    assert client.patch(f"/api/v1/agents/{a['id']}/skills/{skid}", headers=headers,
                        json={"enabled": False}).json()["data"]["enabled"] is False
    assert client.delete(f"/api/v1/agents/{a['id']}/skills/{skid}", headers=headers).json()["data"]["unbound"] is True


def test_write_managed_skill_md(client, headers):
    from app.config import settings
    a = create_agent(client, headers, "目录")
    client.post(f"/api/v1/agents/{a['id']}/skills/presets/meeting-notes", headers=headers)
    p = settings.skills_dir / "library" / "meeting-notes" / "SKILL.md"
    assert p.is_file()
    assert "meeting-notes" in p.read_text(encoding="utf-8")


def test_install_request_flow(client, headers):
    a = create_agent(client, headers, "审批")
    r = client.post("/api/v1/skills/install-requests/url", headers=headers,
                    json={"agent_id": a["id"], "url": "https://example.com/SKILL.md"})
    rid = r.json()["data"]["id"]
    # rejected path first
    assert client.post(f"/api/v1/skills/install-requests/{rid}/reject", headers=headers,
                       json={"note": "no"}).json()["data"]["status"] == "rejected"

    # preset approval path: create request with slug directly through DB
    from app.database import SessionLocal
    from app.models import SkillInstallRequest
    db = SessionLocal()
    req = SkillInstallRequest(agent_id=a["id"], skill_slug="document-summary", status="pending", requested_by="admin")
    db.add(req); db.commit(); db.refresh(req)
    rid2 = req.id
    db.close()
    assert client.post(f"/api/v1/skills/install-requests/{rid2}/approve", headers=headers).json()["data"]["status"] == "approved"


def test_delete_bound_skill_conflict(client, headers):
    a = create_agent(client, headers, "删除冲突")
    b = client.post(f"/api/v1/agents/{a['id']}/skills/presets/sql-query", headers=headers).json()["data"]
    assert client.delete(f"/api/v1/skills/{b['skill']['id']}", headers=headers).status_code == 409

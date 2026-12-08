import os
from pathlib import Path


def test_scan_and_validate(client, headers, tmp_path, monkeypatch):
    from app.config import settings
    lib = tmp_path / "skills"
    good = lib / "good-skill"
    good.mkdir(parents=True)
    (good / "SKILL.md").write_text("---\nname: good-skill\ndescription: a good skill\n---\n\nBody here.", encoding="utf-8")
    bad = lib / "bad name"
    bad.mkdir()
    (bad / "SKILL.md").write_text("---\nname: bad name\ndescription: x\n---\nbody", encoding="utf-8")
    monkeypatch.setattr(settings, "EXTERNAL_SKILL_DIRS", str(lib))
    monkeypatch.setattr(settings, "SKILL_LIBRARY_DIRS", "")
    from app.services import external_skills
    result = external_skills.scan_library()
    names = {s["name"]: s for s in result["skills"]}
    assert names["good-skill"]["loadable"] is True
    assert any(not s["loadable"] for s in result["skills"])


def test_bind_directory_skill(client, headers, tmp_path, monkeypatch):
    from app.config import settings
    lib = tmp_path / "lib2"
    sk = lib / "my-skill"
    sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text("---\nname: my-skill\ndescription: dir skill\n---\nbody", encoding="utf-8")
    monkeypatch.setattr(settings, "EXTERNAL_SKILL_DIRS", str(lib))
    monkeypatch.setattr(settings, "SKILL_LIBRARY_DIRS", "")
    a = client.post("/api/v1/agents", headers=headers, json={"name": "目录技能"}).json()["data"]
    r = client.post(f"/api/v1/agents/{a['id']}/skills", headers=headers, json={"skill_path": str(sk)})
    assert r.json()["code"] == 0, r.text
    assert r.json()["data"]["skill"]["source"].startswith("dir:")

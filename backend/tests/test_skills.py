import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import create_agent

SCAN_BASE = Path("/tmp/agent-ent-test-skills")
ROOT_ONE = SCAN_BASE / "one"
ROOT_TWO = SCAN_BASE / "two"
ROOT_MISSING = SCAN_BASE / "missing"


def write_skill(root: Path, name: str, *, content: str | None = None, description: str = "测试技能") -> None:
    directory = root / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        "---\n"
        f'name: {name}\n'
        'description: |\n'
        f'  {description}\n'
        "version: 1.2.0\n"
        "author: agent-ent\n"
        "allowed-tools: [kb_search, doc_parse]\n"
        "---\n\n"
        f"# {name}\n\n{content or description}\n",
        encoding="utf-8",
    )


def test_legacy_preset_skills_are_removed(client: TestClient, admin_headers):
    response = client.get("/api/skills", headers=admin_headers)
    assert response.status_code == 200
    assert not any(skill["is_preset"] for skill in response.json()["items"])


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


def test_scan_ordered_roots_and_deduplicate_by_name(client: TestClient, admin_headers):
    shutil.rmtree(SCAN_BASE, ignore_errors=True)
    write_skill(ROOT_ONE, "unique-one")
    write_skill(ROOT_ONE, "shared-skill")
    write_skill(ROOT_TWO, "shared-skill", description="后扫描的同名技能不计入")
    write_skill(ROOT_TWO, "unique-two")
    response = client.post("/api/skills/scan", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["existing_directories"] == 2
    assert [item["path"] for item in body["directories"]] == [str(ROOT_ONE), str(ROOT_TWO), str(ROOT_MISSING)]
    assert body["directories"][0] == {"path": str(ROOT_ONE), "exists": True, "discovered": 2, "accepted": 2}
    assert body["directories"][1] == {"path": str(ROOT_TWO), "exists": True, "discovered": 2, "accepted": 1}
    assert body["directories"][2] == {"path": str(ROOT_MISSING), "exists": False, "discovered": 0, "accepted": 0}
    assert {item["name"] for item in body["skills"]} == {"unique-one", "shared-skill", "unique-two"}


def test_skill_directory_endpoint_does_not_mutate_library(client: TestClient, admin_headers):
    before = client.get("/api/skills", headers=admin_headers).json()["total"]
    response = client.get("/api/skills/directories", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["total"] == 3
    assert client.get("/api/skills", headers=admin_headers).json()["total"] == before


def test_skill_detail_exposes_metadata_and_files(client: TestClient, admin_headers):
    assert client.post("/api/skills/scan", headers=admin_headers).status_code == 200
    skills = client.get("/api/skills?source_type=local&page_size=100", headers=admin_headers).json()["items"]
    skill = next(item for item in skills if item["name"] == "unique-one")
    response = client.get(f"/api/skills/{skill['id']}", headers=admin_headers)
    assert response.status_code == 200
    detail = response.json()
    assert detail["relative_dir"] == "unique-one"
    assert detail["source_dir"] == str(ROOT_ONE)
    assert detail["metadata"]["description"] == "测试技能"
    assert detail["metadata"]["author"] == "agent-ent"
    assert detail["metadata"]["allowedTools"] == ["kb_search", "doc_parse"]
    assert detail["files"][0]["path"] == "SKILL.md"
    assert detail["size"] > 0


def test_external_skill_requires_approval_and_rejection(client: TestClient, admin_headers):
    response = client.post("/api/skills", headers=admin_headers, json={"name": "外部技能", "source_type": "external", "status": "enabled"})
    assert response.json()["status"] == "pending"
    skill_id = response.json()["id"]
    response = client.post(f"/api/skills/{skill_id}/reject", headers=admin_headers)
    assert response.json()["status"] == "disabled"
    response = client.get("/api/skills?status=pending", headers=admin_headers)
    assert all(item["id"] != skill_id for item in response.json()["items"])


def test_agent_skill_bindings_replace_old_set(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    skills = client.post("/api/skills", headers=admin_headers, json={"name": "绑定技能"}).json()
    response = client.put(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers, json={"skill_ids": [skills["id"]]})
    assert response.status_code == 200
    response = client.put(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers, json={"skill_ids": []})
    assert response.json() == []


def test_upload_skill_markdown_requires_approval(client: TestClient, admin_headers):
    files = {"file": ("my-upload.md", b"---\nname: my-upload\ndescription: uploaded skill\nversion: 1.0.0\n---\n# my-upload\n", "text/markdown")}
    response = client.post("/api/skills/upload", headers=admin_headers, files=files)
    assert response.status_code == 201
    body = response.json()
    assert body["source_type"] == "uploaded"
    assert body["status"] == "pending"
    assert body["requires_approval"] is True


def test_upload_skill_zip_and_approve(client: TestClient, admin_headers):
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("zip-skill/SKILL.md", "---\nname: zip-skill\ndescription: zip uploaded skill\nversion: 2.0.0\n---\n# zip-skill\n")
        archive.writestr("zip-skill/helper.md", "# helper\n")
    files = {"file": ("zip-skill.zip", buffer.getvalue(), "application/zip")}
    response = client.post("/api/skills/upload", headers=admin_headers, files=files)
    assert response.status_code == 201
    skill = response.json()
    assert skill["name"] == "zip-skill"
    detail = client.get(f"/api/skills/{skill['id']}", headers=admin_headers).json()
    assert {item["path"] for item in detail["files"]} == {"SKILL.md", "helper.md"}
    approved = client.post(f"/api/skills/{skill['id']}/approve", headers=admin_headers).json()
    assert approved["status"] == "enabled"


def test_upload_skill_rejects_invalid_zip(client: TestClient, admin_headers):
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("one/SKILL.md", "# one\n")
        archive.writestr("two/SKILL.md", "# two\n")
    response = client.post("/api/skills/upload", headers=admin_headers, files={"file": ("bad.zip", buffer.getvalue(), "application/zip")})
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "ZIP 包必须且只能包含一个 SKILL.md"


def test_skillhub_not_configured_is_explicit(client: TestClient, admin_headers):
    response = client.post("/api/skills/search", headers=admin_headers, json={"query": "test"})
    assert response.status_code == 200
    assert response.json()["configured"] is False


def test_parse_multiline_skill_front_matter():
    from app.routers.skills import _parse_skill_markdown

    metadata, body = _parse_skill_markdown(
        "---\n"
        "name: folded-skill\n"
        "description: >-\n"
        "  第一行描述\n"
        "  第二行描述\n"
        "allowed-tools: [demo_tool]\n"
        "---\n"
        "# folded-skill\n"
        "正文内容\n"
    )
    assert metadata["name"] == "folded-skill"
    assert metadata["description"] == "第一行描述 第二行描述"
    assert metadata["allowed-tools"] == ["demo_tool"]
    assert body == "# folded-skill\n正文内容"

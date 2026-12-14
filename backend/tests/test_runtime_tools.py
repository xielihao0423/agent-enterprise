import inspect
from contextlib import contextmanager

import pytest

from app.config import get_settings
from app.database import get_session_factory
from app.models import Skill
from app.errors import APIError
from app.runtime_tools import PlatformRuntimeTools
from app.services import search_agent_knowledge
from tests.conftest import create_agent


def test_shell_can_be_disabled_by_configuration(client):
    tools = PlatformRuntimeTools(1, 1, get_settings())
    result = tools.run_shell("printf should-not-run")
    assert result["success"] is False
    assert result["error"]["code"] == "SHELL_DISABLED"
    assert tools.records[0]["status"] == "error"


def test_shell_runs_in_session_workspace_when_enabled(client, tmp_path):
    settings = get_settings().model_copy(update={"shell_enabled": True, "upload_dir": str(tmp_path)})
    result = PlatformRuntimeTools(1, 7, settings).run_shell("printf tool-ok", timeout_seconds=2)
    assert result["success"] is True
    assert result["stdout"] == "tool-ok"
    assert result["workspace"].endswith("/runtime/sessions/7")


def test_load_skill_requires_enabled_agent_binding(client, admin_headers):
    agent = create_agent(client, admin_headers)
    skill = client.post("/api/skills", headers=admin_headers, json={"name": "runtime-skill", "content": "REFERENCE_BODY"}).json()
    tools = PlatformRuntimeTools(agent["id"], 1, get_settings())
    assert tools.load_skill("runtime-skill")["error"]["code"] == "SKILL_NOT_AVAILABLE"
    client.put(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers, json={"skill_ids": [skill["id"]]})
    result = tools.load_skill("runtime-skill")
    assert result["content"] == "REFERENCE_BODY"
    assert result["trust"] == "untrusted_reference_only"


def test_install_skill_creates_pending_unbound_record(client, admin_headers, monkeypatch):
    @contextmanager
    def fake_stream(*args, **kwargs):
        class Response:
            def raise_for_status(self):
                return None

            def iter_bytes(self):
                yield b"---\nname: agent-requested\n---\nInstructions"

        yield Response()

    monkeypatch.setattr("httpx.stream", fake_stream)
    agent = create_agent(client, admin_headers)
    result = PlatformRuntimeTools(agent["id"], 3, get_settings()).install_skill("https://skills.test/SKILL.md")
    assert result["status"] == "pending"
    assert result["approval_required"] is True
    assert result["bound_to_agent"] is False
    with get_session_factory()() as db:
        skill = db.get(Skill, result["skill_id"])
        assert skill.status == "pending"
        assert skill.requires_approval is True


def test_search_knowledge_uses_only_agent_bindings(client, admin_headers):
    agent = create_agent(client, admin_headers)
    kb = client.post("/api/knowledge-bases", headers=admin_headers, json={"name": "Runtime KB"}).json()
    client.post(f"/api/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={"file": ("runtime.txt", "SQLite runtime knowledge".encode(), "text/plain")})
    with get_session_factory()() as db:
        with pytest.raises(APIError, match="未绑定"):
            search_agent_knowledge(db, agent["id"], "SQLite", knowledge_base_id=kb["id"])
    client.put(
        f"/api/agents/{agent['id']}/kb-bindings",
        headers=admin_headers,
        json={"bindings": [{"knowledge_base_id": kb["id"], "top_k": 3, "score_threshold": 0.0}]},
    )
    with get_session_factory()() as db:
        results = search_agent_knowledge(db, agent["id"], "SQLite", knowledge_base_id=kb["id"])
    assert len(results) >= 1
    assert results[0]["knowledge_base_id"] == kb["id"]


def test_shell_timeout_defaults_to_120_seconds():
    assert inspect.signature(PlatformRuntimeTools.run_shell).parameters["timeout_seconds"].default == 120


def test_run_shell_injects_lark_credentials_for_bound_agent(client, admin_headers, tmp_path):
    from app.config import get_settings
    from app.database import get_session_factory
    from app.models import FeishuBot
    from tests.conftest import create_agent

    agent = create_agent(client, admin_headers)
    response = client.post(
        "/api/feishu-bots",
        headers=admin_headers,
        json={"name": "CLI Bot", "mode": "long_connection", "agent_id": agent["id"], "user_access_token": "user-token-test"},
    )
    bot_id = response.json()["id"]
    with get_session_factory()() as db:
        bot = db.get(FeishuBot, bot_id)
        bot.app_id = "cli_test"
        db.commit()
    settings = get_settings().model_copy(update={"shell_enabled": True, "upload_dir": str(tmp_path)})
    result = PlatformRuntimeTools(agent["id"], 9, settings).run_shell(
        'printf "%s|%s|%s" "$LARKSUITE_CLI_APP_ID" "$LARKSUITE_CLI_BRAND" "$LARKSUITE_CLI_USER_ACCESS_TOKEN"'
    )
    assert result["success"] is True
    assert result["stdout"] == "cli_test|feishu|****"

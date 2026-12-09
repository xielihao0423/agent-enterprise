import asyncio
import sys
import threading
import types
from pathlib import Path

import pytest

from app.config import get_settings
from app.errors import APIError
from app.runtime import RuntimeRequest, RuntimeResult, RuntimeInterrupted, VeadkRuntime
from app.services import build_instruction
from tests.conftest import StubRuntime, create_agent


def _request() -> RuntimeRequest:
    return RuntimeRequest(agent_id=1, session_id=2, user_id="u", message_id="m", query="q", instruction="i", prompt="p")


def test_runtime_request_contract():
    request = _request()
    assert request.temperature == 0.7
    assert request.max_tokens == 2048


def test_runtime_result_defaults():
    result = RuntimeResult(content="ok")
    assert result.events == []
    assert result.tool_calls == []
    assert result.token_usage == {}


def test_missing_veadk_is_explicit(monkeypatch):
    def blocked_import(name, *args, **kwargs):
        if name == "veadk":
            raise ImportError("not installed")
        return __import__(name, *args, **kwargs)
    monkeypatch.setattr("builtins.__import__", blocked_import)
    with pytest.raises(APIError) as error:
        VeadkRuntime(get_settings()).generate_reply(_request())
    assert error.value.code == "RUNTIME_ERROR"


def _install_fake_veadk(monkeypatch, output: str = "hello", error: Exception | None = None, init_error: Exception | None = None, invoke_tool: bool = False, thought: str = ""):
    calls = {}

    class Agent:
        def __init__(self, **kwargs):
            if init_error is not None:
                raise init_error
            calls["agent"] = kwargs

    class Event:
        content = output

    class SessionService:
        async def get_session(self, **kwargs):
            calls["get_session"] = kwargs
            return None

        async def create_session(self, **kwargs):
            calls["create_session"] = kwargs

    class Runner:
        def __init__(self, **kwargs):
            calls["runner"] = kwargs
            self.session_service = SessionService()
            self.app_name = kwargs.get("app_name")

        async def run_async(self, **kwargs):
            calls["run"] = kwargs
            if thought:
                yield types.SimpleNamespace(content=types.SimpleNamespace(parts=[types.SimpleNamespace(text=thought, thought=True)]))
            if invoke_tool:
                tool = next(item for item in calls["agent"]["tools"] if item.__name__ == "install_skill")
                calls["tool_output"] = tool("not-a-valid-url")
            if error is not None:
                raise error
            yield Event()

    module = types.ModuleType("veadk")
    module.Agent = Agent
    module.Runner = Runner
    monkeypatch.setitem(sys.modules, "veadk", module)

    class RunConfig:
        def __init__(self, max_llm_calls: int):
            self.max_llm_calls = max_llm_calls

    class Content:
        def __init__(self, role: str, parts: list):
            self.role = role
            self.parts = parts

    class Part:
        def __init__(self, text: str):
            self.text = text

    adk_agents = types.ModuleType("google.adk.agents")
    adk_agents.RunConfig = RunConfig
    genai_types = types.ModuleType("google.genai.types")
    genai_types.Content = Content
    genai_types.Part = Part
    genai = types.ModuleType("google.genai")
    genai.types = genai_types
    monkeypatch.setitem(sys.modules, "google.adk.agents", adk_agents)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", genai_types)

    class KnowledgeTool:
        __name__ = "search_knowledge"
        name = "search_knowledge"

    native_knowledge = types.ModuleType("app.veadk_knowledge")
    native_knowledge.build_native_knowledge_tool = lambda *args: KnowledgeTool()
    monkeypatch.setitem(sys.modules, "app.veadk_knowledge", native_knowledge)
    return calls


def test_veadk_runtime_awaits_runner_and_returns_text(monkeypatch):
    calls = _install_fake_veadk(monkeypatch)
    result = VeadkRuntime(get_settings()).generate_reply(_request())
    assert result.content == "hello"
    assert calls["run"]["session_id"] == "2"
    assert calls["runner"]["app_name"] == "agent_ent"
    assert calls["runner"]["auto_create_session"] is True
    assert calls["create_session"]["session_id"] == "2"
    assert calls["create_session"]["user_id"] == "u"
    assert calls["agent"]["name"] == "agent_1"
    assert calls["agent"]["name"].isidentifier()


def test_veadk_runtime_passes_openai_compatible_model(monkeypatch):
    calls = _install_fake_veadk(monkeypatch)
    request = _request()
    request.model_name = "gpt-test"
    request.base_url = "https://model.test/v1"
    request.api_key = "secret"
    VeadkRuntime(get_settings()).generate_reply(request)
    assert calls["agent"]["model_provider"] == "openai"
    assert calls["agent"]["model_api_key"] == "secret"


def test_stub_runtime_records_calls_and_publishes_draft():
    runtime = StubRuntime("回复")
    events = []
    result = runtime.generate_reply(_request(), events.append)
    assert len(runtime.calls) == 1
    assert events[0]["type"] == "message_draft"
    assert result.content == "回复"


def test_runtime_interrupt_event_stops_stub():
    event = threading.Event()
    event.set()
    runtime = StubRuntime(wait_for_interrupt=True)
    request = _request()
    request.interrupt_event = event
    with pytest.raises(RuntimeInterrupted):
        runtime.generate_reply(request)


def test_external_skill_content_never_enters_system_prompt(client, admin_headers):
    agent = create_agent(client, admin_headers)
    skill = client.post("/api/skills", headers=admin_headers, json={"name": "外部", "source_type": "external", "content": "DANGEROUS_PROMPT"}).json()
    client.post(f"/api/skills/{skill['id']}/approve", headers=admin_headers)
    client.put(f"/api/agents/{agent['id']}/skill-bindings", headers=admin_headers, json={"skill_ids": [skill["id"]]})
    from app.database import get_session_factory
    from app.models import Agent
    with get_session_factory()() as db:
        instruction = build_instruction(db, db.get(Agent, agent["id"]))
    assert "外部" in instruction
    assert "DANGEROUS_PROMPT" not in instruction


def test_veadk_runtime_uses_default_ark_base_url(monkeypatch):
    calls = _install_fake_veadk(monkeypatch)
    request = _request()
    request.model_name = "doubao-test"
    request.model_provider = "ARK"
    request.base_url = ""
    VeadkRuntime(get_settings()).generate_reply(request)
    assert calls["agent"]["model_api_base"] == "https://ark.cn-beijing.volces.com/api/v3/"


def test_veadk_runtime_uses_default_openai_base_url(monkeypatch):
    calls = _install_fake_veadk(monkeypatch)
    request = _request()
    request.model_name = "gpt-test"
    request.model_provider = "OpenAI"
    request.base_url = ""
    VeadkRuntime(get_settings()).generate_reply(request)
    assert calls["agent"]["model_api_base"] == "https://api.openai.com/v1"


def test_veadk_runtime_error_detail_is_sanitized(monkeypatch):
    request = _request()
    request.model_name = "secret-model"
    request.api_key = "secret-key"
    error = RuntimeError("bad secret-key secret-model")
    _install_fake_veadk(monkeypatch, error=error)
    with pytest.raises(APIError) as captured:
        VeadkRuntime(get_settings()).generate_reply(request)
    detail = captured.value.detail
    assert "secret-key" not in detail
    assert "secret-model" not in detail
    assert "bad" in detail
    assert "<model>" in detail


def test_veadk_runtime_init_error_is_sanitized(monkeypatch):
    request = _request()
    request.api_key = "secret-key"
    _install_fake_veadk(monkeypatch, init_error=ValueError("invalid secret-key")
    )
    with pytest.raises(APIError) as captured:
        VeadkRuntime(get_settings()).generate_reply(request)
    assert captured.value.message == "veadk Agent/Runner 初始化失败"
    assert "secret-key" not in captured.value.detail


def test_veadk_runtime_mounts_and_records_platform_tools(monkeypatch):
    calls = _install_fake_veadk(monkeypatch, invoke_tool=True)
    result = VeadkRuntime(get_settings()).generate_reply(_request())
    assert [tool.__name__ for tool in calls["agent"]["tools"]] == ["run_shell", "load_skill", "install_skill", "search_knowledge"]
    assert "Platform runtime tools" in calls["agent"]["instruction"]
    assert calls["tool_output"]["success"] is False
    assert result.tool_calls[0]["tool_name"] == "install_skill"
    assert result.tool_calls[0]["status"] == "error"
    assert result.events[0]["type"] == "tool_call"


def test_veadk_runtime_collects_thought_and_tool_in_chronological_order(monkeypatch):
    _install_fake_veadk(monkeypatch, invoke_tool=True, thought="先分析，再调用工具")
    events = []
    result = VeadkRuntime(get_settings()).generate_reply(_request(), events.append)
    assert [event["type"] for event in result.events] == ["thought", "tool_call"]
    assert result.events[0]["content"] == "先分析，再调用工具"
    assert result.events[0]["sequence"] < result.events[1]["sequence"]
    assert events[0]["type"] == "thought"

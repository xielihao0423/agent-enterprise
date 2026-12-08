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


def _install_fake_veadk(monkeypatch, output: str = "hello"):
    calls = {}

    class Agent:
        def __init__(self, **kwargs):
            calls["agent"] = kwargs

    class Event:
        content = output

    class Runner:
        def __init__(self, **kwargs):
            calls["runner"] = kwargs

        async def run_async(self, **kwargs):
            calls["run"] = kwargs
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
    return calls


def test_veadk_runtime_awaits_runner_and_returns_text(monkeypatch):
    calls = _install_fake_veadk(monkeypatch)
    result = VeadkRuntime(get_settings()).generate_reply(_request())
    assert result.content == "hello"
    assert calls["run"]["session_id"] == "2"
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

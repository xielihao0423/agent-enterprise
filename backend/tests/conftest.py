import os
import threading
from typing import Any, Callable

os.environ.update(
    {
        "AGENT_ENT_ENV": "test",
        "AGENT_ENT_DATABASE_URL": "sqlite:///:memory:",
        "AGENT_ENT_JWT_SECRET": "test-jwt-secret-0123456789abcdef",
        "AGENT_ENT_ENCRYPTION_KEY": "test-encryption-key-0123456789abcdef",
        "AGENT_ENT_CORS_ORIGINS": '["http://localhost:5173"]',
        "AGENT_ENT_SHELL_ENABLED": "false",
        "AGENT_ENT_BOOTSTRAP_ADMIN_PASSWORD": "admin-test-password",
        "AGENT_ENT_BOOTSTRAP_USER_PASSWORD": "user-test-password-123",
        "AGENT_ENT_SKILL_SCAN_ROOTS": '["/tmp/agent-ent-test-skills/one", "/tmp/agent-ent-test-skills/two", "/tmp/agent-ent-test-skills/missing"]',
        "AGENT_ENT_UPLOAD_DIR": "/tmp/agent-ent-test-uploads",
        "AGENT_ENT_FEISHU_WS_START_DELAY_SECONDS": "0",
    }
)

import pytest
from fastapi.testclient import TestClient

from app.database import reset_engine
from app.main import app
from app.runtime import RuntimeInterrupted, RuntimeResult


class StubRuntime:
    """Test double for veadk; production code never selects another engine."""

    def __init__(self, content: str = "veadk 测试回复", *, fail: bool = False, wait_for_interrupt: bool = False):
        self.content = content
        self.fail = fail
        self.wait_for_interrupt = wait_for_interrupt
        self.calls: list[Any] = []

    def generate_reply(
        self,
        request,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> RuntimeResult:
        self.calls.append(request)
        if request.interrupt_event is not None and self.wait_for_interrupt:
            request.interrupt_event.wait(timeout=2)
            if request.interrupt_event.is_set():
                if on_event:
                    on_event({"type": "message_draft", "message_id": request.message_id, "content": "部分生成内容"})
                raise RuntimeInterrupted()
        if self.fail:
            raise RuntimeError("model timeout")
        if on_event:
            on_event({"type": "message_draft", "message_id": request.message_id, "content": self.content})
        return RuntimeResult(
            content=self.content,
            tool_calls=[{"tool_name": "stub_tool", "input": {"x": 1}, "output": {"y": 2}, "status": "success", "duration_ms": 5}],
            token_usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )


@pytest.fixture()
def client():
    reset_engine()
    with TestClient(app) as test_client:
        test_client.app.state.runtime = StubRuntime()
        yield test_client
    reset_engine()


@pytest.fixture()
def admin_headers(client: TestClient) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"username": "admin", "password": "admin-test-password"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def user_headers(client: TestClient) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"username": "user", "password": "user-test-password-123"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def login(client: TestClient, username: str = "admin", password: str = "admin-test-password") -> dict[str, str]:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_agent(client: TestClient, headers: dict[str, str], name: str = "测试 Agent") -> dict:
    response = client.post("/api/agents", headers=headers, json={"name": name, "description": "集成测试"})
    assert response.status_code == 201
    return response.json()


def create_model(client: TestClient, headers: dict[str, str], name: str = "测试模型") -> dict:
    response = client.post(
        "/api/models",
        headers=headers,
        json={
            "provider": "OpenAI",
            "name": name,
            "model_name": "gpt-test",
            "api_key": "sk-test-12345678",
            "base_url": "https://model.test/v1",
            "embedding_model": "embedding-test",
            "capabilities": ["llm", "embedding"],
        },
    )
    assert response.status_code == 201
    return response.json()


def create_session(client: TestClient, headers: dict[str, str], agent_id: int, *, bind_model: bool = True, title: str = "测试会话") -> dict:
    if bind_model:
        model = create_model(client, headers, f"Session model {agent_id}")
        binding_response = client.put(
            f"/api/agents/{agent_id}/model-binding",
            headers=headers,
            json={"model_id": model["id"], "temperature": 0.2, "max_tokens": 4096, "top_p": 0.9},
        )
        assert binding_response.status_code == 200
    response = client.post("/api/sessions", headers=headers, json={"agent_id": agent_id, "title": title})
    assert response.status_code == 201
    return response.json()

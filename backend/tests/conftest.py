import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="agentent-test-"))

os.environ.update({
    "DATABASE_URL": f"sqlite:///{_TMP / 'test.db'}",
    "UPLOAD_DIR": str(_TMP / "uploads"),
    "WORKSPACES_DIR": str(_TMP / "workspaces"),
    "SKILLS_DIR": str(_TMP / "skills"),
    "SKILL_INSTALL_ENABLED": "true",
    "RUNTIME_ENGINE": "fake",
    "JWT_SECRET": "test-secret-0123456789abcdef0123456789",
    "ENCRYPTION_KEY": "test-encryption-key",
    "ADMIN_USERNAME": "admin",
    "ADMIN_PASSWORD": "admin123",
    "MEMORY_AUTO_WRITE": "true",
    "SSE_ENABLED": "true",
    "EXTERNAL_SKILLS_ENABLED": "true",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def headers(client):
    resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def create_provider(client, headers, name="ARK", key="sk-test-key-12345", models=None, emb=None):
    r = client.post("/api/v1/model-providers", headers=headers, json={
        "name": name, "provider_type": "ark", "api_key": key,
        "available_models": models or ["doubao-pro-32k"],
        "embedding_models": emb or ["text-embedding-3-small"],
    })
    assert r.json()["code"] == 0, r.text
    return r.json()["data"]


def create_agent(client, headers, name="测试Agent"):
    r = client.post("/api/v1/agents", headers=headers, json={"name": name, "description": "desc"})
    assert r.json()["code"] == 0, r.text
    return r.json()["data"]


def ready_agent(client, headers, name="测试Agent"):
    agent = create_agent(client, headers, name)
    provider = create_provider(client, headers, name=f"P-{name}")
    client.put(f"/api/v1/agents/{agent['id']}/model", headers=headers, json={
        "provider_id": provider["id"], "model_name": "doubao-pro-32k"})
    resp = client.patch(f"/api/v1/agents/{agent['id']}/status", headers=headers, json={"action": "activate"})
    assert resp.json()["data"]["status"] == "active", resp.text
    return agent, provider

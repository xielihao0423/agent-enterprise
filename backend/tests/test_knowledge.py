from fastapi.testclient import TestClient

from tests.conftest import create_agent, create_session


def create_kb(client: TestClient, headers) -> dict:
    response = client.post("/api/knowledge-bases", headers=headers, json={"name": "测试知识库", "description": "知识"})
    assert response.status_code == 201
    return response.json()


def test_create_knowledge_base(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    assert kb["embedding_mode"] == "local_hash"


def test_list_knowledge_bases(client: TestClient, admin_headers):
    create_kb(client, admin_headers)
    response = client.get("/api/knowledge-bases", headers=admin_headers)
    assert response.json()["total"] == 1


def test_update_knowledge_base(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    response = client.put(f"/api/knowledge-bases/{kb['id']}", headers=admin_headers, json={"chunk_size": 500})
    assert response.json()["chunk_size"] == 500


def test_delete_knowledge_base(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    assert client.delete(f"/api/knowledge-bases/{kb['id']}", headers=admin_headers).status_code == 204


def test_upload_text_document_chunks(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    response = client.post(
        f"/api/knowledge-bases/{kb['id']}/documents",
        headers=admin_headers,
        files={"file": ("doc.txt", "agent-ent 支持 SQLite 和 PostgreSQL。知识库会自动分块。".encode(), "text/plain")},
    )
    assert response.status_code == 201
    assert response.json()["status"] == "ready"
    assert response.json()["chunk_count"] >= 1


def test_invalid_document_marks_failed(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    response = client.post(
        f"/api/knowledge-bases/{kb['id']}/documents",
        headers=admin_headers,
        files={"file": ("bad.xyz", b"data", "application/octet-stream")},
    )
    assert response.status_code == 201
    assert response.json()["status"] == "failed"


def test_document_list(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    client.post(f"/api/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={"file": ("a.md", b"# hello", "text/markdown")})
    response = client.get(f"/api/knowledge-bases/{kb['id']}/documents", headers=admin_headers)
    assert response.json()["total"] == 1


def test_delete_document(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    document = client.post(f"/api/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={"file": ("b.txt", b"content", "text/plain")}).json()
    assert client.delete(f"/api/knowledge-bases/{kb['id']}/documents/{document['id']}", headers=admin_headers).status_code == 204


def test_hybrid_search(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    client.post(f"/api/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={"file": ("c.txt", "SQLite 默认数据库。".encode(), "text/plain")})
    response = client.post(f"/api/knowledge-bases/{kb['id']}/search", headers=admin_headers, json={"query": "SQLite 数据库", "top_k": 3, "score_threshold": 0.05})
    assert response.status_code == 200
    assert len(response.json()) >= 1
    assert response.json()[0]["score"] > 0


def test_rebuild_index(client: TestClient, admin_headers):
    kb = create_kb(client, admin_headers)
    client.post(f"/api/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={"file": ("d.txt", b"rebuild me", "text/plain")})
    response = client.post(f"/api/knowledge-bases/{kb['id']}/rebuild", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()[0]["status"] == "ready"


def test_agent_kb_binding(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    kb = create_kb(client, admin_headers)
    response = client.put(f"/api/agents/{agent['id']}/kb-bindings", headers=admin_headers, json={"bindings": [{"knowledge_base_id": kb["id"], "top_k": 3, "score_threshold": 0.2}]})
    assert response.status_code == 200
    assert response.json()[0]["top_k"] == 3


def test_veadk_session_does_not_create_legacy_kb_search_record(client: TestClient, admin_headers):
    agent = create_agent(client, admin_headers)
    kb = create_kb(client, admin_headers)
    client.put(
        f"/api/agents/{agent['id']}/kb-bindings",
        headers=admin_headers,
        json={"bindings": [{"knowledge_base_id": kb["id"], "top_k": 3, "score_threshold": 0.0}]},
    )
    session = create_session(client, admin_headers, agent["id"])
    client.post(f"/api/sessions/{session['id']}/messages", headers=admin_headers, json={"content": "按需查询知识库"})
    traces = client.get(f"/api/sessions/{session['id']}/traces", headers=admin_headers).json()["items"]
    names = [call["tool_name"] for trace in traces for call in trace["tool_calls"]]
    assert "kb_search" not in names

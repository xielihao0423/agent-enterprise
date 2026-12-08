import io
import time

from tests.conftest import create_agent, ready_agent


def _make_kb(client, headers, name="KB"):
    return client.post("/api/v1/knowledge-bases", headers=headers, json={"name": name}).json()["data"]


def _upload(client, headers, kb_id, filename, content: bytes):
    r = client.post(f"/api/v1/knowledge-bases/{kb_id}/documents", headers=headers,
                    files={"file": (filename, io.BytesIO(content), "text/markdown")})
    assert r.json()["code"] == 0, r.text
    return r.json()["data"]


def _wait_ready(client, headers, kb_id, doc_id, timeout=15):
    for _ in range(timeout * 10):
        docs = client.get(f"/api/v1/knowledge-bases/{kb_id}/documents", headers=headers).json()["data"]
        d = next((x for x in docs if x["id"] == doc_id), None)
        if d and d["status"] in ("ready", "failed"):
            return d
        time.sleep(0.1)
    return d


def test_upload_index_and_ready(client, headers):
    kb = _make_kb(client, headers)
    doc = _upload(client, headers, kb["id"], "环境清单.md",
                  "# E81\nE81 控制台地址是 https://e81.example.com，端口 8443。\n\n# E82\nE82 控制台是 https://e82.example.com。".encode())
    d = _wait_ready(client, headers, kb["id"], doc["id"])
    assert d["status"] == "ready"
    assert d["chunk_count"] >= 1


def test_search_hits(client, headers):
    kb = _make_kb(client, headers, "检索KB")
    doc = _upload(client, headers, kb["id"], "ops.md",
                  "E81 环境的控制台地址是 https://e81.internal.example，登录端口 8443。".encode())
    _wait_ready(client, headers, kb["id"], doc["id"])
    r = client.post("/api/v1/knowledge-bases/search", headers=headers,
                    json={"query": "E81 控制台", "kb_ids": [kb["id"]], "top_k": 5, "similarity_threshold": 0.1})
    data = r.json()["data"]
    assert data["total"] >= 1
    assert "E81" in data["hits"][0]["content"]
    assert data["diagnostics"]["reason"] == "ok"


def test_search_no_hit(client, headers):
    kb = _make_kb(client, headers, "空KB")
    r = client.post("/api/v1/knowledge-bases/search", headers=headers,
                    json={"query": "完全不相关zzz", "kb_ids": [kb["id"]]})
    assert r.json()["data"]["total"] == 0
    assert r.json()["data"]["diagnostics"]["reason"] in ("no_ready_document", "below_threshold")


def test_bind_and_unbind(client, headers):
    a = create_agent(client, headers, "绑定KB")
    kb = _make_kb(client, headers, "绑定用")
    r = client.post(f"/api/v1/agents/{a['id']}/knowledge-bases", headers=headers,
                    json={"kb_id": kb["id"], "top_k": 5, "similarity_threshold": 0.25})
    assert r.json()["data"]["top_k"] == 5 and r.json()["data"]["similarity_threshold"] == 0.25
    # delete requires unbind
    assert client.delete(f"/api/v1/knowledge-bases/{kb['id']}", headers=headers).status_code == 409
    assert client.delete(f"/api/v1/agents/{a['id']}/knowledge-bases/{kb['id']}", headers=headers).json()["code"] == 0
    assert client.delete(f"/api/v1/knowledge-bases/{kb['id']}", headers=headers).json()["code"] == 0


def test_reject_bad_extension(client, headers):
    kb = _make_kb(client, headers, "扩展名")
    r = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=headers,
                    files={"file": ("evil.exe", io.BytesIO(b"x"), "application/octet-stream")})
    assert r.status_code == 400

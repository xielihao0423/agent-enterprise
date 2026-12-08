import io
from pathlib import Path

from tests.conftest import ready_agent


def test_upload_and_attachment_in_message(client, headers):
    a, _ = ready_agent(client, headers, "附件Agent")
    up = client.post("/api/v1/uploads", headers=headers,
                     files={"file": ("拓扑.txt", io.BytesIO("设备拓扑".encode()), "text/plain")})
    assert up.json()["code"] == 0
    att = up.json()["data"]
    assert att["url"].startswith("/uploads/chat/")

    sid = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    client.post(f"/api/v1/sessions/{sid}/messages", headers=headers,
                json={"content": "看附件", "attachments": [att]})
    import time
    for _ in range(80):
        if client.get(f"/api/v1/sessions/{sid}", headers=headers).json()["data"]["status"] == "idle":
            break
        time.sleep(0.1)
    msgs = client.get(f"/api/v1/sessions/{sid}/messages", headers=headers).json()["data"]["items"]
    user_msg = [m for m in msgs if m["role"] == "user"][0]
    assert user_msg["attachments"][0]["filename"] == "拓扑.txt"


def test_upload_rejects_executable(client, headers):
    r = client.post("/api/v1/uploads", headers=headers,
                    files={"file": ("evil.exe", io.BytesIO(b"x"), "application/octet-stream")})
    assert r.status_code == 400

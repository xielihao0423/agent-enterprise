from tests.conftest import ready_agent


def test_subscribe_publish_and_delete(client, headers):
    from app.services import session_events
    sub = session_events.bus.subscribe("sess-x")
    session_events.bus.publish("sess-x", session_events.delta_event("sess-x", "m1", "hi", 1))
    item = sub.queue.get_nowait()
    assert item["event"] == "delta" and item["data"]["delta"] == "hi"
    session_events.bus.close_session("sess-x")
    session_events.bus.unsubscribe(sub)


def test_sse_endpoint_snapshot(client, headers):
    a, _ = ready_agent(client, headers, "SSE")
    sid = client.post(f"/api/v1/agents/{a['id']}/sessions", headers=headers, json={}).json()["data"]["id"]
    with client.stream("GET", f"/api/v1/sessions/{sid}/events", headers=headers) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        chunk = next(resp.iter_text())
        assert "retry:" in chunk or "snapshot" in chunk

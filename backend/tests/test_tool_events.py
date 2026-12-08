from app.services.runtime import ToolCallRecorder, _merge_tool_calls


def test_recorder_lifecycle():
    events = []
    rec = ToolCallRecorder(emitter=events.append)
    call = rec.started("search_knowledge_base", {"query": "E81"})
    assert call["status"] == "running"
    rec.finished("search_knowledge_base", {"count": 2, "hits": [{"filename": "a.md", "kb_name": "kb", "score": 0.8}]})
    calls = rec.finalize()
    assert calls[0]["status"] == "success" and calls[0]["hits"] == 2
    assert len(events) >= 2


def test_recorder_error_and_interrupt():
    rec = ToolCallRecorder()
    rec.started("run_shell", {})
    rec.failed("run_shell", "boom")
    c = rec.finalize()[0]
    assert c["status"] == "error" and "boom" in c["error"]

    rec2 = ToolCallRecorder()
    rec2.started("x", {})
    assert rec2.finalize()[0]["status"] == "interrupted"


def test_merge_tool_calls():
    recorded = [{"id": "1", "name": "search_knowledge_base", "arguments": {"query": "q"}, "status": "success",
                 "duration_ms": 50, "hits": 0, "sources": []}]
    extra = [{"name": "search_knowledge_base", "arguments": {"query": "q"}, "hits": 3,
              "sources": [{"filename": "a"}], "duration_ms": 99}]
    merged = _merge_tool_calls(recorded, extra)
    assert merged[0]["hits"] == 3
    assert merged[0]["duration_ms"] == 50  # keeps callback duration


def test_merge_appends_unmatched():
    merged = _merge_tool_calls([], [{"name": "installed_tool", "arguments": {}, "status": "success"}])
    assert len(merged) == 1 and merged[0]["name"] == "installed_tool"

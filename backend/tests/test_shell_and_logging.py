from app.logging_setup import _redact, set_log_context, copy_context_values, restore_context_values


def test_redact():
    assert "sk-abcdef123456" not in _redact("key=sk-abcdef123456 end")
    assert "Bearer abc.def" not in _redact("Authorization: Bearer abc.def")


def test_context_roundtrip():
    set_log_context(session_id="s1", agent_id="a1")
    vals = copy_context_values()
    set_log_context(session_id="s2")
    restore_context_values(vals)
    assert copy_context_values()["session_id"] == "s1"

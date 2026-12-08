import io

import pytest

from app.services import llm


class _FakeResp:
    def __init__(self, lines, status=200):
        self._lines = lines
        self.status_code = status

    def iter_lines(self):
        yield from self._lines

    def read(self):
        return b"error"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeClient:
    def __init__(self, resp):
        self._resp = resp

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def stream(self, *a, **k):
        return self._resp


def _install(monkeypatch, resp):
    monkeypatch.setattr(llm.httpx, "Client", lambda *a, **k: _FakeClient(resp))


def test_chat_completion_content_and_reasoning(monkeypatch):
    lines = [
        'data: {"choices":[{"delta":{"reasoning_content":"思考A"}}]}',
        'data: {"choices":[{"delta":{"content":"你好"}}]}',
        'data: {"choices":[{"delta":{"content":"世界"}}]}',
        "data: [DONE]",
    ]
    _install(monkeypatch, _FakeResp(lines))
    deltas, reasons = [], []
    res = llm.chat_completion(base_url="http://x", api_key="k", model="m", messages=[{"role": "user", "content": "hi"}],
                              temperature=0.1, max_tokens=10, top_p=1, timeout=5,
                              on_delta=deltas.append, on_reasoning_delta=reasons.append)
    assert res.content == "你好世界"
    assert res.reasoning == "思考A"
    assert deltas == ["你好", "世界"]
    assert reasons == ["思考A"]


def test_chat_completion_auth_error(monkeypatch):
    _install(monkeypatch, _FakeResp([], status=401))
    with pytest.raises(llm.LLMError) as exc:
        llm.chat_completion(base_url="http://x", api_key="k", model="m", messages=[], temperature=0, max_tokens=1,
                            top_p=1, timeout=5)
    assert exc.value.error_type == "auth"


def test_estimate_tokens():
    assert llm.estimate_tokens("中文四个字") == 5
    assert llm.estimate_tokens("") == 0

"""OpenAI-compatible streaming chat completion and embeddings with error mapping."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

from app.config import settings
from app.logging_setup import get_logger

logger = get_logger("llm")


class LLMError(Exception):
    def __init__(self, error_type: str, message: str):
        self.error_type = error_type  # auth / quota / timeout / unknown
        self.message = message
        super().__init__(message)


@dataclass
class ChatResult:
    content: str = ""
    reasoning: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: list = field(default_factory=list)
    interrupted: bool = False


FRIENDLY = {
    "auth": "模型认证失败，请检查 API Key。",
    "quota": "模型额度不足或触发限流，请稍后重试。",
    "timeout": "模型响应超时，请稍后重试。",
    "unknown": "模型调用失败。",
}


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other = len(text) - cjk
    return cjk + (max(1, other // 4) if other else 0)


def base_url_for(provider_type: str, base_url: str) -> str:
    if base_url:
        return base_url.rstrip("/")
    return settings.ARK_BASE_URL if provider_type == "ark" else settings.OPENAI_BASE_URL


def _map_http_error(status: int, text: str) -> LLMError:
    low = (text or "").lower()
    if status in (401, 403) or "invalid api key" in low or "authentication" in low:
        return LLMError("auth", FRIENDLY["auth"])
    if status == 429 or "quota" in low or "rate limit" in low:
        return LLMError("quota", FRIENDLY["quota"])
    return LLMError("unknown", f"模型调用失败（HTTP {status}）")


def chat_completion(*, base_url: str, api_key: str, model: str, messages: list[dict], temperature: float,
                    max_tokens: int, top_p: float, timeout: int,
                    on_delta: Callable[[str], None] | None = None,
                    on_reasoning_delta: Callable[[str], None] | None = None,
                    cancel_event=None) -> ChatResult:
    url = f"{base_url}/chat/completions"
    payload = {"model": model, "messages": messages, "temperature": temperature,
               "max_tokens": max_tokens, "top_p": top_p, "stream": True}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    result = ChatResult()
    try:
        with httpx.Client(timeout=timeout) as client:
            with client.stream("POST", url, json=payload, headers=headers) as resp:
                if resp.status_code >= 400:
                    body = resp.read().decode("utf-8", "ignore")
                    raise _map_http_error(resp.status_code, body)
                for line in resp.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        result.interrupted = True
                        break
                    if not line:
                        continue
                    line = line.strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if obj.get("usage"):
                        result.input_tokens = obj["usage"].get("prompt_tokens", result.input_tokens)
                        result.output_tokens = obj["usage"].get("completion_tokens", result.output_tokens)
                    for choice in obj.get("choices", []):
                        delta = choice.get("delta", {}) or {}
                        rc = delta.get("reasoning_content") or delta.get("reasoning")
                        if rc:
                            result.reasoning += rc
                            if on_reasoning_delta:
                                on_reasoning_delta(rc)
                        content = delta.get("content")
                        if content:
                            result.content += content
                            if on_delta:
                                on_delta(content)
                        if delta.get("tool_calls"):
                            result.tool_calls.extend(delta["tool_calls"])
    except LLMError:
        raise
    except httpx.TimeoutException as exc:
        raise LLMError("timeout", FRIENDLY["timeout"]) from exc
    except httpx.HTTPError as exc:
        raise LLMError("unknown", f"{FRIENDLY['unknown']}网络错误") from exc
    if result.interrupted:
        result.content += "（已中断）"
    if not result.input_tokens:
        result.input_tokens = estimate_tokens("".join(m.get("content", "") for m in messages))
    if not result.output_tokens:
        result.output_tokens = estimate_tokens(result.content)
    return result


def embed_texts(*, base_url: str, api_key: str, model: str, texts: list[str], timeout: int = 60) -> list[list[float]]:
    url = f"{base_url.rstrip('/')}/embeddings"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, json={"model": model, "input": texts}, headers=headers)
        if resp.status_code >= 400:
            raise _map_http_error(resp.status_code, resp.text)
        obj = resp.json()
    return [item["embedding"] for item in obj.get("data", [])]


def ping_model(*, base_url: str, api_key: str, model: str, timeout: int = 30) -> None:
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {"model": model, "messages": [{"role": "user", "content": "ping"}],
               "temperature": 0, "max_tokens": 8, "stream": False}
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, json=payload, headers=headers)
        if resp.status_code >= 400:
            raise _map_http_error(resp.status_code, resp.text)

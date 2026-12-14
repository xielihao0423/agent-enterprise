import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from app.config import Settings, get_settings
from app.errors import APIError
from app.runtime_tools import PlatformRuntimeTools


@dataclass(slots=True)
class RuntimeRequest:
    agent_id: int
    session_id: int
    user_id: str
    message_id: str
    query: str
    instruction: str
    prompt: str
    history: list[dict[str, str]] = field(default_factory=list)
    model_provider: str = ""
    model_name: str = ""
    api_key: str = ""
    base_url: str = ""
    temperature: float = 0.7
    max_tokens: int = 2048
    top_p: float = 0.9
    interrupt_event: Any = None
    resume_prefix: str = ""


@dataclass(slots=True)
class RuntimeResult:
    content: str
    events: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    token_usage: dict[str, int] = field(default_factory=dict)


class RuntimeClient(Protocol):
    def generate_reply(
        self,
        request: RuntimeRequest,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> RuntimeResult:
        ...


class RuntimeInterrupted(Exception):
    pass


def _extract_content(result: Any) -> str:
    for attribute in ("content", "final_output", "output", "text"):
        value = getattr(result, attribute, None)
        if isinstance(value, str) and value:
            return value
    if isinstance(result, str):
        return result
    raise APIError("RUNTIME_ERROR", "veadk Runner 未返回可用的文本结果", 500)


def _extract_usage(result: Any) -> dict[str, int]:
    usage = getattr(result, "usage", None)
    if isinstance(usage, dict):
        return {
            "prompt_tokens": int(usage.get("prompt_tokens", 0)),
            "completion_tokens": int(usage.get("completion_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
        }
    metadata = getattr(result, "usage_metadata", None)
    if metadata is not None:
        prompt = int(getattr(metadata, "prompt_token_count", 0) or 0)
        completion = int(getattr(metadata, "candidates_token_count", 0) or getattr(metadata, "completion_token_count", 0) or 0)
        return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion}
    return {}


def _event_text(event: Any) -> str:
    content = getattr(event, "content", None)
    if isinstance(content, str):
        return content
    parts = getattr(content, "parts", None) or []
    texts: list[str] = []
    for part in parts:
        text = getattr(part, "text", None)
        if text and not getattr(part, "thought", False):
            texts.append(text)
    return "".join(texts)


def _event_thought(event: Any) -> str:
    """Extract provider-marked thought parts without mixing them into output."""
    content = getattr(event, "content", None)
    parts = getattr(content, "parts", None) or []
    return "".join(
        str(getattr(part, "text", ""))
        for part in parts
        if getattr(part, "thought", False) and getattr(part, "text", None)
    )


def _default_model_api_base(provider: str) -> str:
    if provider == "OpenAI":
        return "https://api.openai.com/v1"
    return "https://ark.cn-beijing.volces.com/api/v3/"


def _safe_runtime_error_detail(request: RuntimeRequest, exc: Exception) -> str:
    """Keep the actionable original error while redacting credentials."""
    detail = str(exc).strip() or type(exc).__name__
    if request.api_key:
        detail = detail.replace(request.api_key, "****")
    if request.model_name:
        detail = detail.replace(request.model_name, "<model>")
    if len(detail) > 1000:
        return detail[:997] + "..."
    return detail


class VeadkRuntime:
    """The only production runtime. It never falls back to another engine."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def generate_reply(
        self,
        request: RuntimeRequest,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> RuntimeResult:
        try:
            from veadk import Agent, Runner
        except Exception as exc:  # dependency or import errors are explicit
            raise APIError("RUNTIME_ERROR", "veadk 运行时不可用，请安装 veadk-python==1.1.28 并重启服务", 500, type(exc).__name__) from exc

        if request.interrupt_event is not None and request.interrupt_event.is_set():
            raise RuntimeInterrupted()

        platform_tools = PlatformRuntimeTools(request.agent_id, request.session_id, self.settings, on_event, request.message_id)
        runtime_events: list[dict[str, Any]] = []

        def collect_events() -> list[dict[str, Any]]:
            tool_events = [
                {
                    "type": "tool_call",
                    "record_index": item["record_index"],
                    "tool_name": item["tool_name"],
                    "status": item["status"],
                    "duration_ms": item["duration_ms"],
                    "sequence": item["sequence"],
                    "at": item["started_at"],
                }
                for item in platform_tools.records
            ]
            return sorted([*runtime_events, *tool_events], key=lambda item: item.get("sequence", 0))

        agent_kwargs: dict[str, Any] = {
            "name": f"agent_{request.agent_id}",
            "instruction": request.instruction + platform_tools.instruction(),
            "tools": platform_tools.tools(),
        }
        if request.model_name:
            # ARK and OpenAI both use LiteLLM's OpenAI-compatible provider.
            agent_kwargs.update(
                {
                    "model_name": request.model_name,
                    "model_provider": "openai",
                    "model_api_base": request.base_url.strip() or _default_model_api_base(request.model_provider),
                    "model_api_key": request.api_key,
                    "model_extra_config": {
                        "extra_body": {
                            "temperature": request.temperature,
                            "max_tokens": request.max_tokens,
                            "top_p": request.top_p,
                        }
                    },
                }
            )
        try:
            agent = Agent(**agent_kwargs)
            runner_kwargs: dict[str, Any] = {"agent": agent, "app_name": self.settings.veadk_app_name}
            try:
                runner = Runner(**runner_kwargs, auto_create_session=True)
            except TypeError:
                # Older ADK builds do not expose auto_create_session. The
                # compatible fallback creates the session explicitly below.
                runner = Runner(**runner_kwargs)
        except Exception as exc:
            error = APIError("RUNTIME_ERROR", "veadk Agent/Runner 初始化失败", 500, _safe_runtime_error_detail(request, exc))
            error.tool_calls = platform_tools.records
            error.events = collect_events()
            raise error from exc
        try:
            from google.adk.agents import RunConfig
            from google.adk.agents._streaming_mode import StreamingMode
            from google.genai import types
        except Exception as exc:
            raise APIError("RUNTIME_ERROR", "veadk 运行时依赖不完整", 500, type(exc).__name__) from exc

        new_message = types.Content(role="user", parts=[types.Part(text=request.prompt)])
        run_config = RunConfig(max_llm_calls=100, streaming_mode=StreamingMode.SSE)
        usage: dict[str, int] = {}

        async def ensure_session() -> None:
            """Create the ADK session before run_async; ADK requires it."""
            session_service = getattr(runner, "session_service", None)
            if session_service is None:
                return
            session_id = str(request.session_id)
            app_name = getattr(runner, "app_name", self.settings.veadk_app_name)
            current = await session_service.get_session(
                app_name=app_name,
                user_id=request.user_id,
                session_id=session_id,
            )
            if current is not None:
                return
            await session_service.create_session(
                app_name=app_name,
                user_id=request.user_id,
                session_id=session_id,
            )

        async def execute() -> tuple[str, dict[str, int]]:
            await ensure_session()
            final_output = ""
            all_text = ""
            stream_started = False
            current_thought = ""
            thought_seq = None
            thought_at = None
            last_closed_thought = ""
            current_text = ""
            text_seq = None
            last_closed_text = ""
            last_tool_count = 0

            def close_thought_segment() -> None:
                nonlocal current_thought, thought_seq, thought_at, last_closed_thought
                if current_thought and thought_seq is not None:
                    last_closed_thought = current_thought
                    # Skip the final aggregate if it duplicates the last emitted thought.
                    last_thought = next((e for e in reversed(runtime_events) if e.get("type") == "thought"), None)
                    is_duplicate = last_thought is not None and last_thought.get("content") == current_thought
                    if not is_duplicate:
                        runtime_events.append({
                            "type": "thought",
                            "message_id": request.message_id,
                            "content": current_thought,
                            "sequence": thought_seq,
                            "at": thought_at or time.time(),
                        })
                current_thought = ""
                thought_seq = None
                thought_at = None

            def close_text_segment() -> None:
                nonlocal current_text, text_seq, last_closed_text
                if current_text and text_seq is not None:
                    last_closed_text = current_text
                    runtime_events.append({
                        "type": "text_segment",
                        "message_id": request.message_id,
                        "content": current_text,
                        "sequence": text_seq,
                        "at": time.time(),
                    })
                current_text = ""
                text_seq = None

            async for event in runner.run_async(
                user_id=request.user_id,
                session_id=str(request.session_id),
                new_message=new_message,
                run_config=run_config,
            ):
                if request.interrupt_event is not None and request.interrupt_event.is_set():
                    raise RuntimeInterrupted()

                # A tool call splits both reasoning and text into separate segments.
                if len(platform_tools.records) > last_tool_count:
                    close_thought_segment()
                    close_text_segment()
                    last_tool_count = len(platform_tools.records)

                thought = _event_thought(event)
                if thought:
                    # A late-arriving final aggregate after close_thought_segment() would
                    # re-send the entire previous segment as a "new" thought. Skip it.
                    if not current_thought and thought == last_closed_thought:
                        thought = ""
                    # New thought means prior text is a completed segment.
                    close_text_segment()
                if thought:
                    if thought_seq is None:
                        thought_seq = platform_tools.next_sequence()
                        thought_at = time.time()
                    # Use the same startswith strategy as body text: handles both
                    # cumulative partial events and incremental delta fragments.
                    if thought.startswith(current_thought) and len(thought) > len(current_thought):
                        thought_delta = thought[len(current_thought):]
                        current_thought = thought
                    elif thought != current_thought:
                        thought_delta = thought
                        current_thought += thought
                    else:
                        # Final aggregate duplicates accumulated partials; skip.
                        thought_delta = ""
                    if thought_delta and on_event:
                        on_event({
                            "type": "thought_delta",
                            "message_id": request.message_id,
                            "content": thought_delta,
                            "sequence": thought_seq,
                            "at": thought_at,
                        })

                event_usage = _extract_usage(event)
                if event_usage:
                    usage.clear()
                    usage.update(event_usage)

                text = _event_text(event)
                if text:
                    # Late-arriving final aggregate after close_text_segment(): skip it.
                    if not current_text and text == last_closed_text:
                        text = ""
                if text:
                    # Text output ends the current thinking segment.
                    close_thought_segment()
                    if not stream_started and on_event:
                        on_event({"type": "stream_start", "message_id": request.message_id, "role": "assistant"})
                        stream_started = True
                    # Compare against current_text (this segment), not all_text (cross-segment).
                    if text.startswith(current_text) and len(text) > len(current_text):
                        delta = text[len(current_text):]
                        current_text = text
                    elif text != current_text:
                        delta = text
                        current_text += text
                    else:
                        delta = ""
                    all_text += delta
                    final_output = current_text
                    if delta:
                        if text_seq is None:
                            text_seq = platform_tools.next_sequence()
                    if on_event and delta:
                        on_event({"type": "delta", "message_id": request.message_id, "content": delta, "status": "draft", "role": "assistant"})

            close_thought_segment()
            # The final text segment is the final_output (shown in the message bubble).
            # Don't add it to runtime_events to avoid duplication in the timeline.
            return final_output, usage

        try:
            content, event_usage = asyncio.run(execute())
        except RuntimeInterrupted as exc:
            exc.tool_calls = platform_tools.records
            exc.events = collect_events()
            raise
        except APIError as exc:
            exc.tool_calls = platform_tools.records
            exc.events = collect_events()
            raise
        except Exception as exc:
            error = APIError("RUNTIME_ERROR", "veadk 推理失败", 500, _safe_runtime_error_detail(request, exc))
            error.tool_calls = platform_tools.records
            error.events = collect_events()
            raise error from exc
        if not content:
            error = APIError("RUNTIME_ERROR", "veadk Runner 未返回文本结果", 500)
            error.tool_calls = platform_tools.records
            error.events = collect_events()
            raise error
        if not event_usage:
            # Provider metadata is preferred. This deterministic fallback keeps
            # token accounting observable when an event does not carry usage.
            event_usage = {
                "prompt_tokens": max(1, len(request.prompt) // 4),
                "completion_tokens": max(1, len(content) // 4),
            }
            event_usage["total_tokens"] = event_usage["prompt_tokens"] + event_usage["completion_tokens"]
        return RuntimeResult(content=content, events=collect_events(), tool_calls=list(platform_tools.records), token_usage=event_usage)

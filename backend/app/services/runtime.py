"""Runtime orchestration: context assembly, veadk/native/fake engines, RunManager."""
from __future__ import annotations

import contextvars
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.crypto import decrypt_secret
from app.logging_setup import copy_context_values, get_logger, restore_context_values, set_log_context
from app.models import Agent, ChatSession, ExecutionTrace, Message, ModelProvider
from app.services import attachments, llm, memory, rag, session_events
from app.services.knowledge_tool import build_knowledge_tools
from app.services.skill_files import agent_skill_dirs

logger = get_logger("runtime")


class LLMError(Exception):
    def __init__(self, error_type: str, message: str):
        self.error_type = error_type
        self.message = message
        super().__init__(message)


@dataclass
class RunOutput:
    content: str = ""
    reasoning: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: list = field(default_factory=list)
    model_name: str = ""
    provider_type: str = ""
    engine: str = "native"
    error_type: str = ""
    error_message: str = ""
    interrupted: bool = False
    knowledge_sources: list[dict] = field(default_factory=list)
    knowledge_status: dict = field(default_factory=dict)


class ToolCallRecorder:
    def __init__(self, emitter: Callable[[dict], None] | None = None):
        self._calls: list[dict] = []
        self._lock = threading.Lock()
        self._emitter = emitter
        self._seq = 0

    def _emit(self, call: dict) -> None:
        if self._emitter:
            try:
                self._emitter(call)
            except Exception:  # noqa: BLE001
                pass

    def started(self, name: str, arguments: dict, call_id: str = "") -> dict:
        self._seq += 1
        call = {"id": call_id or f"tool-{self._seq}", "name": name, "arguments": arguments or {},
                "status": "running", "duration_ms": 0, "hits": 0, "error": "", "result": "",
                "sources": [], "started_at": datetime.now(UTC).isoformat()}
        with self._lock:
            self._calls.append(call)
        self._emit(call)
        return call

    def finished(self, name: str, result, call_id: str = "") -> None:
        with self._lock:
            call = self._find(name, call_id)
            if not call:
                return
            text = str(result)
            call["result"] = text[:1200]
            call["status"] = "success"
            if isinstance(result, dict):
                if result.get("error"):
                    call["status"] = "error"
                    call["error"] = str(result["error"])[:500]
                if "count" in result:
                    call["hits"] = result.get("count", 0)
                if result.get("hits"):
                    call["sources"] = [{"filename": h.get("filename"), "kb_name": h.get("kb_name"), "score": h.get("score")}
                                       for h in result["hits"]]
        self._emit(call)

    def failed(self, name: str, error: str, call_id: str = "") -> None:
        with self._lock:
            call = self._find(name, call_id)
            if not call:
                return
            call["status"] = "error"
            call["error"] = (error or "")[:500]
        self._emit(call)

    def _find(self, name: str, call_id: str) -> dict | None:
        if call_id:
            for c in self._calls:
                if c["id"] == call_id:
                    return c
        for c in reversed(self._calls):
            if c["name"] == name and c["status"] == "running":
                return c
        return None

    def finalize(self) -> list[dict]:
        with self._lock:
            for c in self._calls:
                if c["status"] == "running":
                    c["status"] = "interrupted"
            return list(self._calls)


# ---------------- context assembly ----------------

def _role_sections(db: Session, agent_id: str) -> list[str]:
    from app.models import RoleFileVersion
    labels = {"Agent.md": "通用指令", "USER.md": "用户上下文", "IDENTITY.md": "身份设定", "SOUL.md": "性格与表达风格"}
    out = []
    for ftype, label in labels.items():
        rf = db.execute(
            select(RoleFileVersion)
            .where(RoleFileVersion.agent_id == agent_id, RoleFileVersion.file_type == ftype)
            .order_by(RoleFileVersion.version.desc())
        ).scalars().first()
        if rf and rf.content.strip():
            out.append(f"## {label}\n{rf.content.strip()}")
    return out


def _skill_section(db: Session, agent_id: str, skill_mode: str) -> str:
    from app.models import AgentSkillBinding, Skill
    rows = db.execute(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id,
                                                      AgentSkillBinding.enabled == True)).scalars().all()  # noqa: E712
    items = []
    for b in rows:
        s = db.get(Skill, b.skill_id)
        if not s:
            continue
        if skill_mode == "tool":
            items.append(f"- {s.name}: {s.description}")
        elif s.source.startswith(("dir:", "url:")):
            items.append(f"- {s.name}: {s.description}（外部技能，native 无法加载）")
        else:
            items.append(f"- {s.name}: {s.description}\n  说明：{s.instructions}")
    if not items:
        return ""
    if skill_mode == "tool":
        return "## 可用技能\n可先调用 load_skill 加载技能完整说明再使用：\n" + "\n".join(items)
    return "## 可用技能\n" + "\n".join(items)


def _kb_section(db: Session, agent_id: str, query: str, kb_mode: str) -> tuple[str, list[dict], dict]:
    scopes = rag.agent_scopes(db, agent_id)
    if not scopes:
        return "", [], {}
    if kb_mode == "tool":
        names = []
        from app.models import KnowledgeBase
        for s in scopes:
            kb = db.get(KnowledgeBase, s.kb_id)
            if kb:
                names.append(kb.name)
        return "## 知识库\n已绑定知识库：" + "、".join(names) + "。请使用 search_knowledge_base 工具检索后再回答。", [], {}
    result = rag.search_with_diagnostics(db, scopes, query)
    hits = result["hits"]
    diag = result["diagnostics"]
    if hits:
        lines = [f"[{i+1}] 来源：{h['filename']}（{h['kb_name']}，相关度 {h['score']}）\n{h['content']}"
                 for i, h in enumerate(hits)]
        text = "## 知识库参考\n以下片段来自知识库，请据此回答；不要编造片段中没有的信息。\n" + "\n\n".join(lines)
        sources = [{"filename": h["filename"], "kb_name": h["kb_name"], "score": h["score"]} for h in hits]
        return text, sources, diag
    reason = diag.get("reason", "")
    hint = {"no_ready_document": "知识库暂无可用索引。", "below_threshold": "知识库未命中相关内容。",
            "empty_query": "查询为空。"}.get(reason, "知识库未命中相关内容。")
    return f"## 知识库\n{hint}请勿编造知识库内容。", [], diag


def build_instruction(db: Session, *, agent: Agent, user_id: str, session_id: str, query: str,
                      kb_mode: str = "prefetch", skill_mode: str = "prompt",
                      attachment_paths: list[str] | None = None) -> tuple[str, list[dict], dict]:
    parts = [f"你是「{agent.name}」，一个由企业 Agent 平台托管的智能助手。请遵循以下角色设定与上下文，用中文简洁、准确地回答用户。"]
    parts.extend(_role_sections(db, agent.id))
    if agent.description:
        parts.append(f"## 描述\n{agent.description}")
    skill_text = _skill_section(db, agent.id, skill_mode)
    if skill_text:
        parts.append(skill_text)
    mem = memory.build_context(db, agent_id=agent.id, user_id=user_id, session_id=session_id, query=query)
    if mem:
        parts.append(mem)
    kb_text, sources, diag = _kb_section(db, agent.id, query, kb_mode)
    if kb_text:
        parts.append(kb_text)
    if attachment_paths:
        parts.append("## 用户上传的附件\n" + "\n".join(f"- {p}" for p in attachment_paths))
    return "\n\n".join(parts), sources, diag


def _history(db: Session, session_id: str) -> list[dict]:
    msgs = db.execute(select(Message).where(Message.session_id == session_id).order_by(Message.created_at)).scalars().all()
    msgs = [m for m in msgs if m.role in ("user", "assistant") and (m.content or "").strip()]
    msgs = msgs[-settings.MAX_CONTEXT_MESSAGES:]
    out = []
    for m in msgs:
        text = m.content
        atts = m.attachments or []
        if m.role == "user" and atts:
            names = "、".join(a.get("filename", "") for a in atts)
            text += f"\n（用户上传了附件：{names}）"
        out.append({"role": m.role, "content": text})
    return out


def _provider_and_binding(db: Session, agent: Agent):
    b = agent.model_binding
    if not b:
        raise LLMError("unknown", "Agent 未绑定模型")
    provider = db.get(ModelProvider, b.provider_id)
    if not provider:
        raise LLMError("unknown", "Agent 绑定的模型供应商不存在")
    return b, provider


def _fake_reply(user_text: str, on_delta):
    text = f"（fake 模式）已收到你的消息：{user_text}。当前运行时为 fake，未调用真实模型。"
    for i in range(0, len(text), 24):
        if on_delta:
            on_delta(text[i:i + 24])
    return RunOutput(content=text, engine="fake", input_tokens=llm.estimate_tokens(user_text),
                     output_tokens=llm.estimate_tokens(text))


def _run_native(db: Session, *, agent: Agent, session_obj: ChatSession, user_text: str, cancel_event,
                on_delta, on_reasoning) -> RunOutput:
    b, provider = _provider_and_binding(db, agent)
    instruction, sources, diag = build_instruction(
        db, agent=agent, user_id=session_obj.user_id, session_id=session_obj.id, query=user_text,
        kb_mode="prefetch", skill_mode="prompt",
    )
    messages = [{"role": "system", "content": instruction}]
    messages.extend(_history(db, session_obj.id))
    messages.append({"role": "user", "content": user_text})
    result = llm.chat_completion(
        base_url=llm.base_url_for(provider.provider_type, provider.base_url),
        api_key=decrypt_secret(provider.api_key_encrypted),
        model=b.model_name, messages=messages, temperature=b.temperature, max_tokens=b.max_tokens,
        top_p=b.top_p, timeout=settings.REQUEST_TIMEOUT_SECONDS, on_delta=on_delta,
        on_reasoning_delta=on_reasoning, cancel_event=cancel_event,
    )
    return RunOutput(content=result.content, reasoning=result.reasoning, input_tokens=result.input_tokens,
                     output_tokens=result.output_tokens, tool_calls=result.tool_calls, model_name=b.model_name,
                     provider_type=provider.provider_type, engine="native", interrupted=result.interrupted,
                     knowledge_sources=sources, knowledge_status=diag)


def _run_veadk(db: Session, *, agent: Agent, session_obj: ChatSession, user_text: str, cancel_event,
               on_delta, on_reasoning, on_tool_call) -> RunOutput:
    import asyncio

    from veadk import Agent as VeadkAgent, Runner as VeadkRunner

    b, provider = _provider_and_binding(db, agent)
    collector: list[dict] = []
    recorder = ToolCallRecorder(emitter=on_tool_call)
    tools = build_knowledge_tools(db, agent.id, collector)

    skill_dirs = agent_skill_dirs(db, agent.id)
    skills = [name for name, _ in skill_dirs]
    tool_mode = bool(rag.agent_scopes(db, agent.id))
    instruction, sources, diag = build_instruction(
        db, agent=agent, user_id=session_obj.user_id, session_id=session_obj.id, query=user_text,
        kb_mode="tool" if tool_mode else "prefetch", skill_mode="tool",
    )

    try:
        ve_agent = VeadkAgent(
            name=f"agent_{agent.id[:8]}",
            description=agent.description or agent.name,
            instruction=instruction,
            model_name=b.model_name,
            model_provider="openai",
            model_api_key=decrypt_secret(provider.api_key_encrypted),
            model_api_base=llm.base_url_for(provider.provider_type, provider.base_url),
            model_extra_config={"extra_body": {"temperature": b.temperature, "max_tokens": b.max_tokens, "top_p": b.top_p}},
            tools=tools,
            skills=skills,
        )
    except Exception as exc:  # noqa: BLE001
        raise LLMError("unknown", f"Agent 初始化失败：{exc}") from exc

    runner = VeadkRunner(agent=ve_agent, app_name="agent_enterprise", user_id=session_obj.user_id or "web-user")
    adk_session_id = f"platform-{session_obj.id}"
    history = _history(db, session_obj.id)
    if history:
        transcript = "\n".join(f"{'用户' if h['role'] == 'user' else '助手'}：{h['content']}" for h in history)
        prompt = f"以下是此前的对话记录：\n{transcript}\n\n用户最新消息：{user_text}"
    else:
        prompt = user_text

    output = RunOutput(engine="veadk", model_name=b.model_name, provider_type=provider.provider_type,
                       knowledge_sources=sources, knowledge_status=diag)
    streamed = ""
    reasoning = ""

    async def _consume():
        nonlocal streamed, reasoning
        from google.adk.agents import RunConfig
        from google.genai import types as genai_types
        from google.genai.types import Content, Part

        if getattr(runner, "short_term_memory", None) is not None:
            try:
                await runner.short_term_memory.create_session(
                    app_name="agent_enterprise", user_id=session_obj.user_id or "web-user", session_id=adk_session_id
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("create adk session failed: %s", exc)
        new_message = Content(role="user", parts=[Part(text=prompt)])
        run_config = RunConfig(streaming_mode=genai_types.StreamingMode.SSE)
        async for event in runner.run_async(user_id=session_obj.user_id or "web-user",
                                            session_id=adk_session_id, new_message=new_message,
                                            run_config=run_config):
            if cancel_event is not None and cancel_event.is_set():
                output.interrupted = True
                break
            if not getattr(event, "content", None) or not event.content.parts:
                continue
            partial = getattr(event, "partial", False)
            for part in event.content.parts:
                text = getattr(part, "text", "") or ""
                if not text:
                    continue
                if getattr(part, "thought", False):
                    if partial:
                        reasoning += text
                        if on_reasoning:
                            on_reasoning(text)
                    elif text.startswith(reasoning):
                        tail = text[len(reasoning):]
                        if tail:
                            reasoning += tail
                            if on_reasoning:
                                on_reasoning(tail)
                    continue
                if partial:
                    streamed += text
                    if on_delta:
                        on_delta(text)
                else:
                    if text.startswith(streamed):
                        tail = text[len(streamed):]
                        if tail:
                            streamed += tail
                            if on_delta:
                                on_delta(tail)
                    elif not streamed:
                        streamed = text
                        if on_delta:
                            on_delta(text)

    try:
        asyncio.run(_consume())
    except LLMError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LLMError("unknown", f"veadk 执行失败：{exc}") from exc

    output.content = streamed
    output.reasoning = reasoning
    output.tool_calls = _merge_tool_calls(recorder.finalize(), collector)
    output.input_tokens = llm.estimate_tokens(instruction + prompt)
    output.output_tokens = llm.estimate_tokens(streamed)
    return output


def _merge_tool_calls(recorded: list[dict], extra: list[dict]) -> list[dict]:
    merged = [dict(c) for c in recorded]
    for e in extra:
        match = next((m for m in merged if m["name"] == e["name"] and m["arguments"] == e.get("arguments")), None) \
            or next((m for m in merged if m["name"] == e["name"]), None)
        if match:
            for k in ("hits", "sources"):
                if e.get(k):
                    match[k] = e[k]
        else:
            merged.append({"id": f"collector-{len(merged)}", "name": e["name"], "arguments": e.get("arguments", {}),
                           "status": e.get("status", "success"), "duration_ms": e.get("duration_ms", 0),
                           "hits": e.get("hits", 0), "error": e.get("error", ""), "result": "",
                           "sources": e.get("sources", []), "started_at": e.get("started_at", "")})
    return merged


def generate_reply(db: Session, *, agent: Agent, session_obj: ChatSession, user_text: str, cancel_event,
                   on_delta=None, on_reset=None, on_tool_call=None, on_reasoning=None) -> RunOutput:
    engine = settings.RUNTIME_ENGINE
    if engine == "fake":
        return _fake_reply(user_text, on_delta)
    if engine == "native":
        return _run_native(db, agent=agent, session_obj=session_obj, user_text=user_text,
                           cancel_event=cancel_event, on_delta=on_delta, on_reasoning=on_reasoning)
    # veadk or auto
    try:
        return _run_veadk(db, agent=agent, session_obj=session_obj, user_text=user_text, cancel_event=cancel_event,
                          on_delta=on_delta, on_reasoning=on_reasoning, on_tool_call=on_tool_call)
    except Exception as exc:  # noqa: BLE001
        if engine == "auto":
            logger.warning("veadk failed in auto mode, falling back to native: %s", exc)
            if on_reset:
                on_reset()
            return _run_native(db, agent=agent, session_obj=session_obj, user_text=user_text,
                               cancel_event=cancel_event, on_delta=on_delta, on_reasoning=on_reasoning)
        if isinstance(exc, LLMError):
            raise
        raise LLMError("unknown", f"veadk 运行时错误：{exc}") from exc


# ---------------- RunManager ----------------

class RunManager:
    def __init__(self) -> None:
        self._cancel: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()

    def is_running(self, session_id: str) -> bool:
        t = self._threads.get(session_id)
        return bool(t and t.is_alive())

    def interrupt(self, session_id: str) -> None:
        ev = self._cancel.get(session_id)
        if ev:
            ev.set()

    def start(self, session_id: str) -> bool:
        with self._lock:
            if self.is_running(session_id):
                return False
            ev = threading.Event()
            self._cancel[session_id] = ev
            ctx = contextvars.copy_context()
            t = threading.Thread(target=lambda: ctx.run(self._run, session_id, ev), daemon=True)
            self._threads[session_id] = t
            t.start()
            return True

    def finish(self, session_id: str) -> None:
        with self._lock:
            cur = threading.current_thread()
            if self._threads.get(session_id) is cur:
                self._threads.pop(session_id, None)
                self._cancel.pop(session_id, None)

    def _run(self, session_id: str, cancel_event: threading.Event) -> None:
        from app.database import SessionLocal
        db = SessionLocal()
        draft = None
        started = time.monotonic()
        try:
            s = db.get(ChatSession, session_id)
            if not s:
                return
            agent = db.get(Agent, s.agent_id)
            if not agent:
                return
            set_log_context(session_id=session_id, agent_id=agent.id)
            run_id = f"run_{int(time.time())}"
            set_log_context(run_id=run_id)

            last_user = db.execute(select(Message).where(Message.session_id == session_id, Message.role == "user")
                                   .order_by(Message.created_at.desc())).scalars().first()
            user_text = last_user.content if last_user else "请继续上一条回复。"

            draft = Message(session_id=session_id, role="assistant", content="",
                            token_usage={"streaming": True, "run_id": run_id, "timeline": []})
            db.add(draft)
            db.commit()
            db.refresh(draft)

            state = {"content": "", "reasoning": "", "seq": 0, "timeline": [], "last_flush": 0.0}
            session_events.bus.publish_from_thread(session_id, session_events.stream_start_event(
                session_id, _msg_dict(draft)))

            def flush():
                now = time.monotonic()
                if now - state["last_flush"] < 0.5:
                    return
                state["last_flush"] = now
                try:
                    draft.content = state["content"]
                    tu = dict(draft.token_usage or {})
                    tu.update({"reasoning": state["reasoning"], "timeline": list(state["timeline"])})
                    draft.token_usage = tu
                    db.commit()
                except Exception:  # noqa: BLE001
                    db.rollback()

            def on_delta(text: str):
                state["content"] += text
                state["seq"] += 1
                session_events.bus.publish_from_thread(session_id, session_events.delta_event(
                    session_id, draft.id, text, state["seq"]))
                flush()

            def on_reasoning(text: str):
                state["reasoning"] += text
                tl = state["timeline"]
                if tl and tl[-1].get("type") == "reasoning":
                    tl[-1]["text"] = tl[-1]["text"] + text
                else:
                    tl.append({"type": "reasoning", "text": text})
                state["seq"] += 1
                session_events.bus.publish_from_thread(session_id, session_events.reasoning_delta_event(
                    session_id, draft.id, text, state["seq"]))
                flush()

            def on_tool_call(call: dict):
                tl = state["timeline"]
                if not any(n.get("type") == "tool" and n.get("id") == call["id"] for n in tl):
                    tl.append({"type": "tool", "id": call["id"]})
                state["seq"] += 1
                session_events.bus.publish_from_thread(session_id, session_events.tool_call_event(
                    session_id, draft.id, call, state["seq"]))

            def on_reset():
                state["content"] = ""
                state["reasoning"] = ""
                state["seq"] = 0
                state["timeline"] = []
                draft.content = ""
                draft.token_usage = {"streaming": True, "run_id": run_id, "timeline": []}
                db.commit()
                session_events.bus.publish_from_thread(session_id, session_events.stream_start_event(
                    session_id, _msg_dict(draft)))

            output = generate_reply(db, agent=agent, session_obj=s, user_text=user_text, cancel_event=cancel_event,
                                    on_delta=on_delta, on_reset=on_reset, on_tool_call=on_tool_call,
                                    on_reasoning=on_reasoning)

            interrupted = cancel_event.is_set() or output.interrupted
            content = output.content
            if not content:
                content = "（已中断）" if interrupted else "（未生成内容）"
            content += _knowledge_footer(output)

            draft.content = content
            draft.token_usage = {
                "input_tokens": output.input_tokens, "output_tokens": output.output_tokens,
                "streaming": False, "run_id": run_id, "reasoning": output.reasoning,
                "timeline": state["timeline"], "knowledge": output.knowledge_status,
                "knowledge_sources": output.knowledge_sources, "tool_calls": output.tool_calls,
            }
            duration = int((time.monotonic() - started) * 1000)
            db.add(ExecutionTrace(session_id=session_id, agent_id=agent.id, model_name=output.model_name,
                                  provider_type=output.provider_type, engine=output.engine,
                                  input_tokens=output.input_tokens, output_tokens=output.output_tokens,
                                  tool_calls=output.tool_calls, duration_ms=duration,
                                  status="interrupted" if interrupted else "success"))
            s.last_message_at = datetime.now(UTC)
            if s.status != "closed":
                s.status = "interrupted" if interrupted else "idle"
            db.commit()
            db.refresh(draft)
            session_events.bus.publish_from_thread(session_id, session_events.message_event(session_id, _msg_dict(draft)))
            session_events.bus.publish_from_thread(session_id, session_events.status_event(_session_dict(s)))
            self.finish(session_id)

            try:
                memory.auto_write(db, agent_id=agent.id, user_id=s.user_id, session_id=session_id,
                                  user_text=user_text, assistant_text=content)
            except Exception as exc:  # noqa: BLE001
                logger.warning("auto memory failed: %s", exc)
            if s.source == "feishu":
                try:
                    from app.services import feishu
                    feishu.send_reply_for_session(db, s, content)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("feishu reply failed: %s", exc)
        except LLMError as exc:
            self._handle_error(db, session_id, draft, exc.error_type, exc.message, started)
        except Exception as exc:  # noqa: BLE001
            logger.error("run failed: %s", exc)
            self._handle_error(db, session_id, draft, "unknown", str(exc), started)
        finally:
            self.finish(session_id)
            db.close()

    def _handle_error(self, db: Session, session_id: str, draft, error_type: str, message: str, started: float) -> None:
        from app.services.llm import FRIENDLY
        friendly = FRIENDLY.get(error_type, message)
        try:
            s = db.get(ChatSession, session_id)
            if draft is not None:
                draft.content = f"（生成失败）{friendly}"
                draft.token_usage = {"streaming": False, "error": friendly}
            else:
                draft = Message(session_id=session_id, role="assistant", content=f"（生成失败）{friendly}")
                db.add(draft)
            db.add(ExecutionTrace(session_id=session_id, agent_id=s.agent_id if s else "", engine=settings.RUNTIME_ENGINE,
                                  duration_ms=int((time.monotonic() - started) * 1000), status="error",
                                  error_type=error_type, error_message=friendly))
            if s and s.status != "closed":
                s.status = "idle"
            db.commit()
            db.refresh(draft)
            session_events.bus.publish_from_thread(session_id, session_events.message_event(session_id, _msg_dict(draft)))
            if s:
                session_events.bus.publish_from_thread(session_id, session_events.status_event(_session_dict(s)))
        except Exception as exc:  # noqa: BLE001
            logger.warning("handle_error failed: %s", exc)
            db.rollback()
        self.finish(session_id)

    def recover_stale_sessions(self) -> None:
        from app.database import SessionLocal
        db = SessionLocal()
        try:
            for s in db.execute(select(ChatSession).where(ChatSession.status == "running")).scalars():
                s.status = "interrupted"
            db.commit()
        finally:
            db.close()


def _knowledge_footer(output: RunOutput) -> str:
    ks = output.knowledge_sources or []
    status = output.knowledge_status or {}
    if ks:
        top = ks[:3]
        return "\n\n---\n知识库参考：" + "；".join(f"{s['filename']}（相关度 {s['score']}）" for s in top)
    reason = status.get("reason")
    if reason == "no_ready_document":
        return "\n\n---\n知识库暂无可用索引。"
    if reason == "below_threshold":
        return "\n\n---\n知识库未命中相关内容。"
    return ""


def _msg_dict(m: Message) -> dict:
    from app.serializers import message_out
    return message_out(m)


def _session_dict(s: ChatSession) -> dict:
    from app.serializers import session_out
    return session_out(s, agent_name=s.agent.name if s.agent else "")


run_manager = RunManager()

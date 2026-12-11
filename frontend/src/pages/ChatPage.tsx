import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Bot, Clock3, FileSearch, Hash, LoaderCircle, MessageSquareText,
  MessagesSquare, Paperclip, Pause, Play, Plus, Search, SendHorizontal,
  Sparkles, SquareX, Trash2, UserRound,
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { api, getToken } from '../lib/api';
import type { Agent, ChatMessage, ChatSession, Page, Trace } from '../types';
import { CopySessionKey, TraceTimeline } from '../components/conversation';
import { Empty, ErrorText, StatusPill } from '../components/ui';

type SseStatus = 'idle' | 'connecting' | 'connected' | 'reconnecting' | 'offline' | 'closed';

type StreamEvent = {
  type: string;
  message_id?: string;
  session_id?: number;
  title?: string;
  agent_id?: number;
  agent_name?: string;
  role?: string;
  content?: string;
  status?: string;
  message?: string;
  attachments?: Array<Record<string, unknown>>;
  tool_name?: string;
  input?: Record<string, unknown>;
  output?: Record<string, unknown>;
  duration_ms?: number;
  delta?: string;
};

function upsertMessage(list: ChatMessage[], message: Partial<ChatMessage> & { message_id: string }): ChatMessage[] {
  const index = list.findIndex((item) => item.message_id === message.message_id);
  if (index !== -1) {
    const copy = [...list];
    copy[index] = {
      ...copy[index],
      ...message,
      attachments: message.attachments ?? copy[index].attachments,
      token_usage: message.token_usage ?? copy[index].token_usage,
    };
    return copy;
  }
  return [...list, {
    id: message.id ?? 0,
    session_id: message.session_id ?? 0,
    role: message.role ?? 'assistant',
    content: message.content ?? '',
    status: message.status ?? 'final',
    message_id: message.message_id,
    parent_message_id: message.parent_message_id ?? null,
    attachments: message.attachments ?? [],
    token_usage: message.token_usage ?? {},
    created_at: message.created_at ?? new Date().toISOString(),
  }];
}

function formatTime(value?: string | null): string {
  return value ? new Date(value).toLocaleString([], { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '暂无消息';
}

export default function ChatPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [selectedAgent, setSelectedAgent] = useState('');
  const [selectedSession, setSelectedSession] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [input, setInput] = useState('');
  const [search, setSearch] = useState('');
  const [sessionFilter, setSessionFilter] = useState('all');
  const [error, setError] = useState('');
  const [status, setStatus] = useState<SseStatus>('idle');
  const [runningMessageId, setRunningMessageId] = useState<string | null>(null);
  const [liveEvents, setLiveEvents] = useState<Array<Record<string, unknown>>>([]);
  const [busy, setBusy] = useState('');
  const [searchParams] = useSearchParams();
  const requestedSession = Number(searchParams.get('session_id')) || 0;
  const readerRef = useRef<ReadableStreamDefaultReader<Uint8Array> | null>(null);
  const streamEndRef = useRef<HTMLDivElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const requestedAgentRef = useRef<number | null>(null);

  const loadAgents = useCallback(async () => {
    const data = await api<Page<Agent>>('/api/agents?status=active&page_size=100');
    setAgents(data.items);
    setSelectedAgent((previous) => previous || String(data.items[0]?.id ?? ''));
  }, []);

  const loadSessions = useCallback(async () => {
    const data = await api<Page<ChatSession>>('/api/sessions?page_size=100');
    setSessions(data.items);
    const requested = data.items.find((item) => item.id === requestedSession);
    if (requested && requestedAgentRef.current !== requested.id) {
      requestedAgentRef.current = requested.id;
      setSelectedAgent(String(requested.agent_id));
    }
    setSelectedSession((previous) => {
      if (previous && data.items.some((item) => item.id === previous)) return previous;
      if (requestedSession && data.items.some((item) => item.id === requestedSession)) return requestedSession;
      return data.items[0]?.id ?? null;
    });
    return data.items;
  }, [requestedSession]);

  useEffect(() => {
    void loadAgents().catch((err) => setError(err instanceof Error ? err.message : 'Agent 加载失败'));
    void loadSessions().catch((err) => setError(err instanceof Error ? err.message : 'Session 加载失败'));
  }, [loadAgents, loadSessions]);

  const loadMessages = useCallback(async (sessionId: number) => {
    const [messageData, traceData] = await Promise.all([
      api<Page<ChatMessage>>(`/api/sessions/${sessionId}/messages?page_size=100`),
      api<Page<Trace>>(`/api/sessions/${sessionId}/traces?page_size=100`),
    ]);
    setMessages(messageData.items.slice().reverse());
    setTraces(traceData.items);
    setRunningMessageId(traceData.items.find((trace) => trace.status === 'running')?.message_id ?? null);
  }, []);

  const stopStream = useCallback(() => {
    readerRef.current?.cancel().catch(() => undefined);
    readerRef.current = null;
    setStatus((value) => value === 'connected' || value === 'connecting' ? 'closed' : value);
  }, []);

  const connectSse = useCallback(async (sessionId: number) => {
    stopStream();
    setStatus('connecting');
    const response = await fetch(`/api/sessions/${sessionId}/sse`, { headers: { Authorization: `Bearer ${getToken()}` } });
    if (!response.ok || !response.body) throw new Error('SSE 连接失败');
    const reader = response.body.getReader();
    readerRef.current = reader;
    setStatus('connected');
    const decoder = new TextDecoder();
    let buffer = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() ?? '';
      for (const part of parts) {
        const dataLine = part.split('\n').find((line) => line.startsWith('data: '));
        if (!dataLine) continue;
        const event = JSON.parse(dataLine.slice(6)) as StreamEvent;
        if (event.type === 'stream_start' && event.message_id) {
          setRunningMessageId(event.message_id);
          setMessages((list) => upsertMessage(list, {
            message_id: event.message_id!,
            session_id: sessionId,
            role: 'assistant',
            content: '',
            status: 'draft',
          }));
        } else if (event.type === 'delta' && event.message_id) {
          setMessages((list) => {
            const index = list.findIndex((item) => item.message_id === event.message_id);
            if (index === -1) return upsertMessage(list, {
              message_id: event.message_id!,
              session_id: sessionId,
              role: 'assistant',
              content: event.content ?? '',
              status: 'draft',
            });
            const copy = [...list];
            copy[index] = { ...copy[index], content: copy[index].content + (event.content ?? ''), status: 'draft' };
            return copy;
          });
        } else if ((event.type === 'message' || event.type === 'message_draft' || event.type === 'message_final') && event.message_id) {
          setMessages((list) => upsertMessage(list, {
            message_id: event.message_id!,
            session_id: sessionId,
            role: event.role ?? 'assistant',
            content: event.content ?? '',
            status: event.status ?? (event.type === 'message_final' ? 'final' : 'draft'),
            attachments: event.attachments,
          }));
          if (event.type === 'message_final') { setRunningMessageId(null); setLiveEvents([]); }
        } else if (event.type === 'session_updated' && event.session_id) {
          setSessions((items) => items.map((item) => item.id === event.session_id ? {
            ...item,
            title: event.title ?? item.title,
            agent_id: event.agent_id ?? item.agent_id,
            agent_name: event.agent_name ?? item.agent_name,
          } : item));
        } else if (event.type === 'thought_delta') {
          setLiveEvents((previous) => {
            const last = previous[previous.length - 1];
            if (last && last.type === 'thought') {
              return [...previous.slice(0, -1), { ...last, content: String(last.content ?? '') + String(event.content ?? '') }];
            }
            return [...previous, { type: 'thought', content: String(event.content ?? '') }];
          });
        } else if (event.type === 'tool_call') {
          setLiveEvents((previous) => [...previous, {
            type: event.type,
            tool_name: event.tool_name,
            input: event.input,
            output: event.output,
            status: event.status,
            duration_ms: event.duration_ms,
          }]);
        } else if (event.type === 'status') {
          if (event.status === 'connected') setStatus('connected');
          if ((event.status === 'running' || event.status === 'resumed') && event.message_id) setRunningMessageId(event.message_id);
        } else if (event.type === 'error') {
          setRunningMessageId(null);
          setError('veadk 推理失败：' + (event.message ?? '未知错误'));
        }
      }
    }
  }, [stopStream]);

  useEffect(() => {
    if (selectedSession == null) return;
    setError('');
    setMessages([]);
    setTraces([]);
    setLiveEvents([]);
    void loadMessages(selectedSession).catch((err) => setError(err instanceof Error ? err.message : '消息加载失败'));
    void connectSse(selectedSession).catch((err) => {
      setError(err instanceof Error ? err.message : 'SSE 连接失败');
      setStatus('reconnecting');
    });
    return stopStream;
  }, [selectedSession, loadMessages, connectSse, stopStream]);

  useEffect(() => {
    streamEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, traces, runningMessageId]);

  async function createSession() {
    if (!selectedAgent) return;
    setBusy('create'); setError('');
    try {
      const session = await api<ChatSession>('/api/sessions', {
        method: 'POST',
        body: JSON.stringify({ agent_id: Number(selectedAgent), title: '新会话' }),
      });
      await loadSessions();
      setSelectedSession(session.id);
      setMessages([]); setTraces([]);
    } catch (err) { setError(err instanceof Error ? err.message : '创建会话失败'); }
    finally { setBusy(''); }
  }

  async function send(event?: { preventDefault: () => void }) {
    event?.preventDefault();
    const content = input.trim();
    if (!selectedSession || !content || runningMessageId) return;
    setError(''); setRunningMessageId('pending'); setInput('');
    const optimisticTitle = current?.title === '新会话' ? content.replace(/\s+/g, ' ').trim().slice(0, 80) : null;
    if (optimisticTitle) setSessions((items) => items.map((item) => item.id === selectedSession ? { ...item, title: optimisticTitle } : item));
    try {
      const result = await api<ChatMessage>(`/api/sessions/${selectedSession}/messages`, {
        method: 'POST', body: JSON.stringify({ content }),
      });
      setMessages((list) => upsertMessage(list, result));
      await Promise.all([loadMessages(selectedSession), loadSessions()]);
    } catch (err) {
      setInput(content);
      setError(err instanceof Error ? err.message : '发送失败');
      await Promise.all([loadMessages(selectedSession), loadSessions()]);
    } finally { setRunningMessageId(null); setLiveEvents([]); }
  }

  async function sessionAction(action: 'interrupt' | 'resume' | 'close') {
    if (!selectedSession) return;
    setBusy(action); setError('');
    try {
      await api(`/api/sessions/${selectedSession}/${action}`, { method: 'POST' });
      await Promise.all([loadMessages(selectedSession), loadSessions()]);
    } catch (err) { setError(err instanceof Error ? err.message : '操作失败'); }
    finally { setBusy(''); }
  }

  async function deleteCurrentSession() {
    if (!current || !window.confirm(`确定删除会话“${current.title}”吗？消息、轨迹和工具记录将一并删除。`)) return;
    setBusy('delete'); setError('');
    try {
      await api(`/api/sessions/${current.id}`, { method: 'DELETE' });
      const remaining = await loadSessions();
      if (!remaining.length) { setMessages([]); setTraces([]); setRunningMessageId(null); }
    } catch (err) { setError(err instanceof Error ? err.message : '删除会话失败'); }
    finally { setBusy(''); }
  }

  async function upload(file?: File) {
    if (!file || !selectedSession) return;
    setBusy('attachment'); setError('');
    try {
      const form = new FormData(); form.append('file', file);
      await api(`/api/sessions/${selectedSession}/attachments`, { method: 'POST', body: form });
      await loadMessages(selectedSession);
    } catch (err) { setError(err instanceof Error ? err.message : '附件上传失败'); }
    finally { setBusy(''); if (fileRef.current) fileRef.current.value = ''; }
  }

  const agentSessions = sessions.filter((session) => !selectedAgent || session.agent_id === Number(selectedAgent));
  useEffect(() => {
    if (!selectedAgent) { setSelectedSession(null); return; }
    setSelectedSession((previous) => previous && agentSessions.some((item) => item.id === previous) ? previous : agentSessions[0]?.id ?? null);
  }, [selectedAgent, sessions]);

  const current = agentSessions.find((item) => item.id === selectedSession) ?? null;
  const visibleSessions = agentSessions.filter((session) => {
    if (sessionFilter !== 'all' && session.status !== sessionFilter) return false;
    const keyword = search.trim().toLowerCase();
    if (!keyword) return true;
    return `${session.title} ${session.agent_name} ${session.session_key} ${session.id}`.toLowerCase().includes(keyword);
  });
  const tracesByMessage = new Map(traces.map((trace) => [trace.message_id, trace]));

  return (
    <div className="grid h-[calc(100vh-56px)] min-h-[620px] grid-cols-1 overflow-hidden lg:grid-cols-[310px_minmax(0,1fr)]">
      <aside className="flex min-h-0 flex-col border-r border-line bg-white">
        <header className="border-b border-lineSoft px-4 py-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink"><MessagesSquare size={17} className="text-brand" />Session 管理</h2>
              <p className="mt-0.5 text-[10px] text-muted">当前 Agent {agentSessions.length} 个 · 全部 {sessions.length} 个</p>
            </div>
            <button className="app-primary !min-h-[30px] !px-2.5 !text-[11px]" onClick={() => void createSession()} disabled={!selectedAgent || busy === 'create'}>
              {busy === 'create' ? <LoaderCircle size={13} className="animate-spin" /> : <Plus size={13} />}新建
            </button>
          </div>
          <p className="mt-2 text-[10px] text-muted">点击即创建；首条消息自动成为 Session 标题。</p>
          <label className="mt-3 grid gap-1 text-[10px] font-semibold text-muted">当前 Agent（筛选 Session 并决定新建归属）
            <select className="app-select !py-2 !text-xs" value={selectedAgent} onChange={(event) => setSelectedAgent(event.target.value)} aria-label="当前 Agent">
              {agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
            </select>
          </label>
          <div className="mt-3 flex gap-2">
            <label className="relative min-w-0 flex-1">
              <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
              <input className="app-input !py-1.5 !pl-8 !text-[11px]" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="搜索标题 / Agent / ID" />
            </label>
            <select className="app-select !w-[82px] !px-2 !py-1.5 !text-[11px]" value={sessionFilter} onChange={(event) => setSessionFilter(event.target.value)} aria-label="会话状态">
              <option value="all">全部</option><option value="active">运行中</option><option value="closed">已关闭</option>
            </select>
          </div>
        </header>

        <div className="min-h-0 flex-1 space-y-2 overflow-y-auto bg-canvas/45 p-2.5">
          {visibleSessions.map((session) => {
            const selected = session.id === selectedSession;
            return (
              <article key={session.id} className={`rounded-xl border p-3 transition ${selected ? 'border-brand/50 bg-white shadow-card ring-2 ring-brand/10' : 'border-lineSoft bg-white hover:border-line hover:shadow-sm'} ${session.status === 'closed' ? 'opacity-75' : ''}`}>
                <button type="button" className="block w-full text-left" onClick={() => setSelectedSession(session.id)}>
                  <span className="flex items-start justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-2">
                      <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-lg ${selected ? 'bg-brand text-white' : 'bg-brand-soft text-brand'}`}><MessageSquareText size={14} /></span>
                      <strong className="truncate text-xs text-ink">{session.title}</strong>
                    </span>
                    <StatusPill status={session.status} />
                  </span>
                </button>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <CopySessionKey id={session.id} value={session.session_key} compact />
                  <span className="text-[10px] text-muted">{session.message_count} msgs</span>
                </div>
                <button type="button" className="block w-full text-left" onClick={() => setSelectedSession(session.id)}>
                  <span className="mt-1.5 block truncate text-[11px] font-medium text-ink600">{session.agent_name || `Agent ${session.agent_id}`}</span>
                  <span className="mt-2 flex items-center justify-between gap-2 border-t border-lineSoft pt-2 text-[10px] text-muted">
                    <span className="inline-flex items-center gap-1"><Clock3 size={11} />{formatTime(session.last_message_at || session.created_at)}</span>
                    <span>{session.source === 'feishu' ? '飞书' : 'Web'} · {session.trace_count} traces</span>
                  </span>
                </button>
              </article>
            );
          })}
          {!visibleSessions.length ? <div className="px-4 py-10 text-center"><MessagesSquare size={24} className="mx-auto text-line" /><p className="mt-2 text-xs text-muted">{sessions.length ? '没有匹配的 Session' : '暂无 Session，点击上方新建'}</p></div> : null}
        </div>
      </aside>

      <section className="flex min-h-0 min-w-0 flex-col bg-canvas/60">
        {!agents.length ? <div className="grid flex-1 place-items-center p-6"><Empty title="暂无可用 Agent" description="请先由管理员创建并启用 Agent，再发起对话。" /></div> : !current ? (
          <div className="grid flex-1 place-items-center p-6"><Empty title="选择或创建 Session" description="从左侧选择会话，或新建一个独立上下文开始对话。" /></div>
        ) : (
          <>
            <header className="border-b border-line bg-white px-5 py-3.5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-3">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-brand to-violet text-white shadow-sm"><Bot size={20} /></span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2"><h2 className="truncate text-sm font-semibold text-ink">{current.title}</h2><StatusPill status={current.status} /></div>
                    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[10px] text-muted">
                      <CopySessionKey id={current.id} value={current.session_key} compact />
                      <span className="font-semibold text-ink600">{current.agent_name}</span><span>·</span><span>{messages.length} 条消息</span><span>·</span><span>{traces.length} 次运行</span>
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="mr-1 inline-flex items-center gap-1 text-[10px] text-muted"><span className={`h-1.5 w-1.5 rounded-full ${status === 'connected' ? 'bg-success' : 'bg-warning'}`} />SSE {status}</span>
                  <button className="app-ghost !min-h-[28px] !px-2 !text-[11px]" disabled={!runningMessageId || busy === 'interrupt'} onClick={() => void sessionAction('interrupt')}><Pause size={12} />中断</button>
                  <button className="app-ghost !min-h-[28px] !px-2 !text-[11px]" disabled={busy === 'resume' || !traces.some((trace) => trace.status === 'interrupted')} onClick={() => void sessionAction('resume')}><Play size={12} />续跑</button>
                  <button className="app-ghost !min-h-[28px] !px-2 !text-[11px]" disabled={current.status === 'closed' || busy === 'close'} onClick={() => void sessionAction('close')}><SquareX size={12} />关闭</button>
                  <Link className="app-ghost !min-h-[28px] !px-2 !text-[11px]" to={`/sessions/${current.id}`}><FileSearch size={12} />详情</Link>
                  <button className="app-danger !min-h-[28px] !px-2 !text-[11px]" disabled={busy === 'delete'} onClick={() => void deleteCurrentSession()}><Trash2 size={12} />删除</button>
                </div>
              </div>
            </header>

            {error ? <div className="px-5 pt-3"><ErrorText error={error} /></div> : null}
            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">
              <div className="mx-auto max-w-4xl space-y-5">
                {messages.map((message) => {
                  const trace = tracesByMessage.get(message.message_id);
                  const isUser = message.role === 'user';
                  if (isUser) return (
                    <article key={message.message_id} className="flex flex-row-reverse gap-3">
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-slate-700 text-white"><UserRound size={15} /></span>
                      <div className="w-fit max-w-[75%] overflow-hidden rounded-2xl rounded-tr-sm border border-brand bg-brand px-4 py-3 text-white shadow-sm">
                        <div className="mb-1.5 flex items-center gap-2 text-[10px] text-indigo-100"><strong>我</strong><span>{new Date(message.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>{['error', 'interrupted'].includes(message.status) ? <StatusPill status={message.status} /> : null}</div>
                        <div className="whitespace-pre-wrap text-[13px] leading-6 break-words [overflow-wrap:anywhere] [&_p]:my-1.5 [&_p]:break-words [&_a]:break-all"><ReactMarkdown>{message.content}</ReactMarkdown></div>
                        {message.attachments.length ? <div className="mt-2 flex flex-wrap gap-1.5">{message.attachments.map((attachment, index) => <span key={index} className="inline-flex items-center gap-1 rounded bg-white/15 px-2 py-1 text-[10px]"><Paperclip size={11} />{String(attachment.filename ?? attachment.name ?? `附件 ${index + 1}`)}</span>)}</div> : null}
                      </div>
                    </article>
                  );
                  const isRunningDraft = message.status === 'draft';
                  return (
                    <article key={message.message_id} className="flex gap-3">
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-soft text-brand"><Bot size={15} /></span>
                      <div className="grid min-w-0 flex-1 content-start gap-3">
                        {trace ? <div className="flex flex-wrap items-center gap-2 text-[10px] text-muted"><span className="inline-flex items-center gap-1 font-mono"><Hash size={11} />{trace.trace_key || `trace_${trace.id}`}</span><StatusPill status={trace.status} /><span>{trace.duration_ms}ms</span><span>{trace.tool_calls.length} 个工具调用</span></div> : null}
                        {trace && !isRunningDraft ? <TraceTimeline trace={trace} /> : null}
                        {trace?.error ? <p className="rounded-lg border border-danger/20 bg-dangerBg px-3 py-2 text-xs text-danger">{trace.error}</p> : null}
                        {isRunningDraft ? liveEvents.map((live, liveIndex) => live.type === 'thought' ? (
                          <div key={`live-thought-${liveIndex}`} className="rounded-xl border border-violet/15 bg-violetBg/35 px-4 py-3 text-xs text-violet">
                            <strong className="block">思考过程</strong>
                            <p className="mt-1 whitespace-pre-wrap break-words text-ink600">{String(live.content ?? '')}</p>
                          </div>
                        ) : (
                          <div key={`live-tool-${liveIndex}`} className="rounded-xl border border-lineSoft bg-white px-4 py-3 text-xs">
                            <div className="flex flex-wrap items-center gap-2">
                              <strong className="font-mono text-ink">{String(live.tool_name ?? 'tool')}</strong>
                              {live.status ? <StatusPill status={String(live.status)} /> : null}
                              {live.duration_ms != null ? <span className="text-[10px] text-muted">{Number(live.duration_ms)}ms</span> : null}
                            </div>
                            {live.input != null ? <pre className="mt-2 max-h-32 overflow-auto rounded bg-slate-950 p-2 font-mono text-[10px] text-slate-100">{JSON.stringify(live.input, null, 2)}</pre> : null}
                            {live.output != null ? <pre className="mt-2 max-h-32 overflow-auto rounded bg-slate-950 p-2 font-mono text-[10px] text-slate-100">{JSON.stringify(live.output, null, 2)}</pre> : null}
                          </div>
                        )) : null}
                        <div className="w-fit max-w-[85%] overflow-hidden rounded-2xl rounded-tl-sm border border-lineSoft bg-white px-4 py-3 text-ink shadow-sm">
                          <div className="mb-1.5 flex items-center gap-2 text-[10px] text-muted"><strong>{current.agent_name || 'Agent'}</strong><span>{new Date(message.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>{['error', 'interrupted'].includes(message.status) ? <StatusPill status={message.status} /> : null}</div>
                          <div className="whitespace-pre-wrap text-[13px] leading-6 break-words [overflow-wrap:anywhere] [&_p]:my-1.5 [&_p]:break-words [&_a]:break-all [&_pre]:max-w-full [&_pre]:overflow-auto [&_pre]:rounded-lg [&_pre]:bg-slate-950 [&_pre]:p-3 [&_pre]:text-[11px] [&_pre]:text-slate-100"><ReactMarkdown>{message.content || (message.status === 'draft' ? '正在生成回复…' : '')}</ReactMarkdown>{message.status === 'draft' && message.content ? <span className="ml-0.5 inline-block animate-pulse text-brand">▍</span> : null}</div>
                          {Object.keys(message.token_usage || {}).length ? <p className="mt-2 text-[10px] text-muted">Tokens {Number(message.token_usage.total_tokens ?? 0)}</p> : null}
                        </div>
                      </div>
                    </article>
                  );
                })}
                {runningMessageId && !messages.some((item) => item.message_id === runningMessageId) ? (
                  <div className="ml-11 flex items-center gap-3 rounded-xl border border-info/20 bg-infoBg px-4 py-3 text-xs text-info">
                    <LoaderCircle size={16} className="animate-spin" /><div><strong>正在思考…</strong></div>
                  </div>
                ) : null}
                {!messages.length && !runningMessageId ? (
                  <div className="grid place-items-center gap-3 py-20 text-center">
                    <span className="grid h-14 w-14 place-items-center rounded-2xl bg-brand text-white shadow-lg shadow-brand/20"><Sparkles size={25} /></span>
                    <div><strong className="text-sm text-ink">开始一段新对话</strong><p className="mt-1 text-xs text-muted">当前上下文仅属于 {current.session_key}，工具调用与 Token 用量会自动留痕。</p></div>
                  </div>
                ) : null}
                <div ref={streamEndRef} />
              </div>
            </div>

            <form className="border-t border-line bg-white px-5 py-3" onSubmit={send}>
              <div className="mx-auto max-w-4xl rounded-2xl border border-line bg-white p-2 shadow-sm focus-within:border-brand/50 focus-within:ring-2 focus-within:ring-brand/10">
                <textarea className="min-h-[68px] w-full resize-none bg-transparent px-2 py-1.5 text-[13px] leading-6 outline-none placeholder:text-muted" value={input} onChange={(event) => setInput(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void send(event); } }} placeholder={current.status === 'active' ? '输入消息，Enter 发送，Shift+Enter 换行' : 'Session 已关闭，仅可查看历史'} disabled={current.status !== 'active'} />
                <div className="flex items-center justify-between gap-3 border-t border-lineSoft px-1 pt-2">
                  <div className="flex items-center gap-2">
                    <button type="button" className="app-ghost !min-h-[28px] !px-2 !text-[11px]" disabled={current.status !== 'active' || busy === 'attachment'} onClick={() => fileRef.current?.click()}><Paperclip size={12} />{busy === 'attachment' ? '上传中…' : '附件'}</button>
                    <input ref={fileRef} className="hidden" type="file" onChange={(event) => void upload(event.target.files?.[0])} />
                  </div>
                  <button className="app-primary !min-h-[30px] !px-4 !text-[11px]" disabled={!input.trim() || current.status !== 'active' || Boolean(runningMessageId)}><SendHorizontal size={13} />发送</button>
                </div>
              </div>
            </form>
          </>
        )}
      </section>
    </div>
  );
}

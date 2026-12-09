import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, MessagesSquare, FileSearch, Paperclip, Pause, Play, Plus, Radio, SendHorizontal, Sparkles, SquareX, UserRound, Wrench } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { api, getToken } from '../lib/api';
import type { Agent, ChatMessage, ChatSession, Page, Trace } from '../types';
import { Card, Empty, ErrorText, StatusPill } from '../components/ui';

type SseStatus = 'idle' | 'connecting' | 'connected' | 'reconnecting' | 'polling' | 'offline' | 'closed';

function upsertMessage(list: ChatMessage[], message: Partial<ChatMessage> & { message_id: string }): ChatMessage[] {
  const normalized: ChatMessage = {
    id: message.id ?? 0,
    session_id: message.session_id ?? 0,
    role: message.role ?? 'assistant',
    content: message.content ?? '',
    status: message.status ?? 'final',
    message_id: message.message_id,
    attachments: message.attachments ?? [],
    token_usage: message.token_usage ?? {},
    created_at: message.created_at ?? new Date().toISOString(),
  };
  const index = list.findIndex((item) => item.message_id === normalized.message_id);
  if (index === -1) return [...list, normalized];
  const copy = [...list]; copy[index] = { ...copy[index], ...normalized }; return copy;
}

export default function ChatPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [selectedAgent, setSelectedAgent] = useState('');
  const [selectedSession, setSelectedSession] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [input, setInput] = useState('');
  const [title, setTitle] = useState('新会话');
  const [error, setError] = useState('');
  const [status, setStatus] = useState<SseStatus>('idle');
  const [runningMessageId, setRunningMessageId] = useState<string | null>(null);
  const readerRef = useRef<ReadableStreamDefaultReader<Uint8Array> | null>(null);

  const loadAgents = useCallback(async () => {
    const data = await api<Page<Agent>>('/api/agents?status=active&page_size=100');
    setAgents(data.items); setSelectedAgent((previous) => previous || String(data.items[0]?.id ?? ''));
  }, []);
  const loadSessions = useCallback(async () => { setSessions((await api<Page<ChatSession>>('/api/sessions?page_size=100')).items); }, []);
  useEffect(() => { void loadAgents().catch(() => undefined); void loadSessions().catch(() => undefined); }, [loadAgents, loadSessions]);

  const loadMessages = useCallback(async (sessionId: number) => {
    const data = await api<Page<ChatMessage>>(`/api/sessions/${sessionId}/messages?page_size=100`);
    setMessages(data.items.slice().reverse());
    const traceData = await api<Page<Trace>>(`/api/sessions/${sessionId}/traces?page_size=100`);
    setTraces(traceData.items);
  }, []);

  const stopStream = useCallback(() => { readerRef.current?.cancel().catch(() => undefined); readerRef.current = null; setStatus((value) => value === 'connected' || value === 'connecting' ? 'closed' : value); }, []);

  const connectSse = useCallback(async (sessionId: number) => {
    stopStream(); setStatus('connecting');
    const response = await fetch(`/api/sessions/${sessionId}/sse`, { headers: { Authorization: `Bearer ${getToken()}` } });
    if (!response.ok || !response.body) throw new Error('SSE 连接失败');
    const reader = response.body.getReader(); readerRef.current = reader; setStatus('connected');
    const decoder = new TextDecoder(); let buffer = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n'); buffer = parts.pop() ?? '';
      for (const part of parts) {
        const dataLine = part.split('\n').find((line) => line.startsWith('data: '));
        if (!dataLine) continue;
        const event = JSON.parse(dataLine.slice(6)) as { type: string; message_id: string; role?: string; content?: string; status?: string; status_text?: string; message?: string };
        if (event.type === 'message' || event.type === 'message_draft' || event.type === 'message_final') {
          setMessages((list) => upsertMessage(list, { message_id: event.message_id, role: event.role ?? 'assistant', content: event.content ?? '', status: event.status ?? 'final' }));
        } else if (event.type === 'status') { setStatus(String(event.status_text ?? event.status ?? 'connected') as SseStatus); }
        else if (event.type === 'error') { setError('veadk 推理失败：' + (event.message ?? '未知错误')); setStatus('offline'); }
      }
    }
  }, [stopStream]);

  useEffect(() => {
    if (selectedSession == null) return;
    void loadMessages(selectedSession).catch(() => undefined);
    void connectSse(selectedSession).catch((err) => { setError(err instanceof Error ? err.message : 'SSE 连接失败'); setStatus('reconnecting'); });
    return stopStream;
  }, [selectedSession, loadMessages, connectSse, stopStream]);

  async function createSession() {
    if (!selectedAgent) return;
    const session = await api<ChatSession>('/api/sessions', { method: 'POST', body: JSON.stringify({ agent_id: Number(selectedAgent), title }) });
    await loadSessions(); setMessages([]); setTraces([]); setSelectedSession(session.id); setTitle('新会话');
  }

  async function send(event?: { preventDefault: () => void }) {
    event?.preventDefault();
    if (!selectedSession || !input.trim()) return;
    setError(''); setRunningMessageId('running-placeholder');
    try {
      const result = await api<ChatMessage>(`/api/sessions/${selectedSession}/messages`, { method: 'POST', body: JSON.stringify({ content: input }) });
      setMessages((list) => upsertMessage(list, result)); setInput('');
      await loadMessages(selectedSession);
    } catch (err) { setError(err instanceof Error ? err.message : '发送失败'); await loadMessages(selectedSession); }
    finally { setRunningMessageId(null); }
  }

  const current = sessions.find((item) => item.id === selectedSession) ?? null;
  const activeAgent = agents.find((item) => item.id === current?.agent_id);

  return (
    <div className="mx-auto grid h-[calc(100vh-56px)] w-full max-w-[1320px] gap-4 p-4 xl:grid-cols-[minmax(256px,45%)_minmax(0,1fr)]">
      <Card className="flex min-h-0 flex-col overflow-hidden">
        <header className="flex items-center justify-between border-b border-lineSoft px-3 py-3"><strong className="inline-flex items-center gap-1.5 text-[13px]"><MessagesSquare size={16} />会话</strong><button className="app-primary !min-h-[26px] !px-2 !text-[11px]" onClick={() => void createSession()}><Plus size={14} />新建会话</button></header>
        <div className="grid flex-1 content-start gap-2 overflow-y-auto p-2.5">
          {sessions.map((session) => <button key={session.id} className={`grid gap-1.5 rounded-[10px] border p-2.5 text-left transition ${session.id === selectedSession ? 'border-brand bg-white shadow-card ring-[3px] ring-brand/10' : session.status === 'closed' ? 'border-line bg-white/80 opacity-80' : 'border-lineSoft bg-white'}`} onClick={() => setSelectedSession(session.id)}>
            <span className="flex items-center justify-between gap-2"><strong className="text-xs text-ink">{session.title}</strong><StatusPill status={session.status} /></span>
            <span className="flex flex-wrap gap-1.5 text-[10px] text-muted"><span>Agent {session.agent_id}</span><span>{session.source}</span>{session.status === 'active' ? <span className="pill pill-info">SSE {status}</span> : null}</span>
          </button>)}
          {!sessions.length ? <div className="px-3 py-6 text-center text-xs text-muted">暂无会话</div> : null}
        </div>
      </Card>

      {!agents.length ? <Empty title="暂无可用 Agent" description="请先由管理员创建并启用 Agent，再发起对话。" /> : !current ? <Empty title="选择或创建会话" description="选择左侧会话，或点击新建会话开始对话。" /> : (
        <Card className="flex min-h-0 flex-col overflow-hidden">
          <header className="flex flex-wrap items-center justify-between gap-3 border-b border-lineSoft px-4 py-3">
            <div className="flex items-start gap-2"><Bot size={18} className="mt-0.5 text-brand" /><div><strong className="block text-sm">{current.title}</strong><span className="block text-[10px] text-muted">{activeAgent?.name ?? `Agent ${current.agent_id}`} · {messages.length} messages · SSE {status}</span></div></div>
            <div className="flex flex-wrap gap-1.5">
              <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" onClick={() => selectedSession && void api(`/api/sessions/${selectedSession}/interrupt`, { method: 'POST' }).then(() => loadMessages(selectedSession)).catch((err) => setError(err instanceof Error ? err.message : String(err)))}><Pause size={12} />中断</button>
              <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" onClick={() => selectedSession && void api(`/api/sessions/${selectedSession}/resume`, { method: 'POST' }).then(() => loadMessages(selectedSession)).catch((err) => setError(err instanceof Error ? err.message : String(err)))}><Play size={12} />续跑</button>
              <button className="app-danger !min-h-[26px] !px-2 !text-[11px]" onClick={() => selectedSession && void api(`/api/sessions/${selectedSession}/close`, { method: 'POST' }).then(() => loadSessions()).catch((err) => setError(err instanceof Error ? err.message : String(err)))}><SquareX size={12} />关闭</button>
              <Link className="app-ghost !min-h-[26px] !px-2 !text-[11px]" to={`/sessions/${current.id}`}><FileSearch size={12} />详情</Link>
            </div>
          </header>
          <ErrorText error={error} />
          <div className="flex-1 space-y-3 overflow-y-auto bg-canvas/40 p-4">
            {runningMessageId ? <article className="rounded-[10px] border border-sky-200 bg-sky-50 p-3"><div className="flex items-center justify-between text-xs"><strong className="inline-flex items-center gap-1.5"><Wrench size={14} />#1 veadk_runner</strong><span className="pill pill-info">running · —</span></div><p className="mt-1 font-mono text-[11px] text-ink600">veadk Agent + Runner · stream</p><p className="font-mono text-[11px] text-ink600">流式生成中，完成后原地更新</p></article> : null}
            {traces.slice().reverse().flatMap((trace) => trace.tool_calls.map((call) => <article key={call.id} className="rounded-[10px] border border-lineSoft bg-white p-3 shadow-card"><div className="flex items-center justify-between text-xs"><strong className="inline-flex items-center gap-1.5"><Wrench size={14} />#{call.id} {call.tool_name}</strong><span className={`pill ${call.status === 'success' ? 'pill-good' : 'pill-error'}`}>{call.status} · {call.duration_ms}ms</span></div><pre className="mt-1 overflow-auto rounded bg-canvas p-2 text-[11px] whitespace-pre-wrap">{JSON.stringify(call.input, null, 2)}{'\n'}{JSON.stringify(call.output, null, 2)}</pre></article>))}
            {messages.map((message) => <div key={message.message_id} className={`max-w-[80%] rounded-card border p-3 shadow-card ${message.role === 'user' ? 'ml-auto border-indigo-200 bg-brand text-white' : 'mr-auto border-line bg-white'}`}>
              <strong className="mb-1 flex items-center gap-1.5 text-[11px] opacity-80">{message.role === 'user' ? <UserRound size={13} /> : <Bot size={13} />}{message.role}</strong>
              <div className={message.role === 'user' ? 'text-[13px] text-white' : 'text-[13px] text-ink'}><ReactMarkdown>{message.content}</ReactMarkdown></div>
              <div className="mt-2 flex gap-1.5 text-[10px] opacity-70"><span>{new Date(message.created_at).toLocaleTimeString()}</span><StatusPill status={message.status} /></div>
            </div>)}
            {!messages.length && !runningMessageId ? <div className="grid place-items-center gap-2 py-10 text-center"><span className="grid h-12 w-12 place-items-center rounded-[14px] bg-brand font-bold text-white"><Sparkles size={24} /></span><strong className="text-sm">开始对话</strong><p className="text-xs text-muted">选择 Agent 后输入问题，或直接新建会话。</p></div> : null}
          </div>
          <form className="border-t border-lineSoft bg-white" onSubmit={send}>
            <div className="grid gap-2 px-3 pt-2.5 md:grid-cols-[minmax(0,1fr)_auto]">
              <textarea className="app-textarea min-h-16" value={input} onChange={(event) => setInput(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void send(event); } }} placeholder="输入消息，Enter 发送，Shift+Enter 换行" />
              <div className="flex items-end gap-2"><button type="button" className="app-ghost" onClick={() => document.getElementById('chat-attachment')?.click()}><Paperclip size={14} />附件</button><button className="app-primary" disabled={!input.trim() || current.status !== 'active'}><SendHorizontal size={14} />发送</button></div>
              <input id="chat-attachment" className="hidden" type="file" onChange={async (event) => { const file = event.target.files?.[0]; if (!file || !selectedSession) return; const form = new FormData(); form.append('file', file); await api(`/api/sessions/${selectedSession}/attachments`, { method: 'POST', body: form }); await loadMessages(selectedSession); }} />
            </div>
            <div className="flex justify-between px-4 py-2 text-[10px] text-muted"><span className="inline-flex items-center gap-1"><Radio size={12} />SSE：<strong>{status}</strong></span><span>Enter 发送 · Shift+Enter 换行</span></div>
          </form>
        </Card>
      )}
    </div>
  );
}

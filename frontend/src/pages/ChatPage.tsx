import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, getToken } from '../lib/api';
import type { Agent, ChatMessage, ChatSession, Page } from '../types';
import { Empty, ErrorText, Field, Panel, StatusPill } from '../components/ui';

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
  const copy = [...list];
  copy[index] = { ...copy[index], ...normalized };
  return copy;
}

export default function ChatPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [selectedAgent, setSelectedAgent] = useState('');
  const [selectedSession, setSelectedSession] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [title, setTitle] = useState('新会话');
  const [error, setError] = useState('');
  const [streamStatus, setStreamStatus] = useState('idle');
  const readerRef = useRef<ReadableStreamDefaultReader<Uint8Array> | null>(null);

  const loadAgents = useCallback(async () => {
    const data = (await api<Page<Agent>>('/api/agents?status=active&page_size=100')).items;
    setAgents(data);
    if (data.length && !selectedAgent) setSelectedAgent(String(data[0].id));
  }, [selectedAgent]);

  const loadSessions = useCallback(async () => {
    setSessions((await api<Page<ChatSession>>('/api/sessions?page_size=100')).items);
  }, []);
  useEffect(() => { void loadAgents().catch(() => undefined); void loadSessions().catch(() => undefined); }, [loadAgents, loadSessions]);

  const loadMessages = useCallback(async (sessionId: number) => {
    const data = await api<Page<ChatMessage>>(`/api/sessions/${sessionId}/messages?page_size=100`);
    setMessages(data.items.slice().reverse());
  }, []);

  const stopStream = useCallback(() => {
    readerRef.current?.cancel().catch(() => undefined);
    readerRef.current = null;
    setStreamStatus('idle');
  }, []);

  const connectSse = useCallback(async (sessionId: number) => {
    stopStream();
    setStreamStatus('connecting');
    const response = await fetch(`/api/sessions/${sessionId}/sse`, { headers: { Authorization: `Bearer ${getToken()}` } });
    if (!response.ok || !response.body) throw new Error('SSE 连接失败');
    const reader = response.body.getReader();
    readerRef.current = reader;
    setStreamStatus('connected');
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
        const event = JSON.parse(dataLine.slice(6)) as {
            type: string;
            message_id: string;
            role?: string;
            content?: string;
            status?: string;
            status_text?: string;
            message?: string;
          };
        if (event.type === 'message' || event.type === 'message_draft' || event.type === 'message_final') {
          setMessages((list) => upsertMessage(list, { message_id: event.message_id, role: event.role ?? 'assistant', content: event.content ?? '', status: event.status ?? 'final' }));
        } else if (event.type === 'status') {
          setStreamStatus(String(event.status_text ?? event.status ?? 'connected'));
        } else if (event.type === 'error') {
          setError('veadk 推理失败：' + (event.message ?? '未知错误'));
        }
      }
    }
  }, [stopStream]);

  useEffect(() => {
    if (selectedSession == null) return;
    void loadMessages(selectedSession).catch(() => undefined);
    void connectSse(selectedSession).catch((err) => setError(err instanceof Error ? err.message : 'SSE 连接失败'));
    return stopStream;
  }, [selectedSession, loadMessages, connectSse, stopStream]);

  async function createSession() {
    if (!selectedAgent) return;
    const session = await api<ChatSession>('/api/sessions', { method: 'POST', body: JSON.stringify({ agent_id: Number(selectedAgent), title }) });
    await loadSessions();
    setSelectedSession(session.id);
  }

  async function send(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedSession || !input.trim()) return;
    setError('');
    try {
      const result = await api<ChatMessage>(`/api/sessions/${selectedSession}/messages`, { method: 'POST', body: JSON.stringify({ content: input }) });
      setMessages((list) => upsertMessage(list, result));
      setInput('');
    } catch (err) {
      setError(err instanceof Error ? err.message : '发送失败');
    }
  }

  async function closeSession() {
    if (!selectedSession) return;
    await api(`/api/sessions/${selectedSession}/close`, { method: 'POST' });
    await loadSessions();
  }
  async function interrupt() { if (selectedSession) await api(`/api/sessions/${selectedSession}/interrupt`, { method: 'POST' }); }
  async function resume() { if (selectedSession) await api(`/api/sessions/${selectedSession}/resume`, { method: 'POST' }); }

  async function upload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !selectedSession) return;
    const form = new FormData();
    form.append('file', file);
    await api(`/api/sessions/${selectedSession}/attachments`, { method: 'POST', body: form });
    await loadMessages(selectedSession);
  }

  return (
    <div className="grid h-full gap-6 lg:grid-cols-[280px_1fr]">
      <Panel title="会话">
        <div className="space-y-3">
          <Field label="Agent"><select className="app-select" value={selectedAgent} onChange={(e) => setSelectedAgent(e.target.value)}>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></Field>
          <Field label="标题"><input className="app-input" value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
          <button className="app-primary w-full" onClick={() => void createSession().catch((err) => setError(err instanceof Error ? err.message : '创建失败'))}>创建会话</button>
          <div className="space-y-2">
            {sessions.map((session) => <button key={session.id} className={`w-full rounded border p-3 text-left text-sm ${session.id === selectedSession ? 'border-brand bg-brand-surface' : ''}`} style={{ borderColor: 'var(--brand-color-border)' }} onClick={() => setSelectedSession(session.id)}><strong>{session.title}</strong><div className="mt-1 flex items-center justify-between text-xs text-muted"><span>Agent {session.agent_id}</span><StatusPill status={session.status} /></div></button>)}
          </div>
        </div>
      </Panel>
      <Panel title="对话" action={selectedSession ? <div className="flex gap-2"><button className="app-ghost !px-2 !py-1" onClick={() => void interrupt()}>中断</button><button className="app-ghost !px-2 !py-1" onClick={() => void resume()}>续跑</button><button className="app-danger !px-2 !py-1" onClick={() => void closeSession()}>关闭</button><Link className="app-ghost !px-2 !py-1" to={`/sessions/${selectedSession}`}>详情</Link></div> : null}>
        <ErrorText error={error} />
        <div className="flex h-[calc(100%-120px)] flex-col gap-4 overflow-y-auto pr-2">
          {messages.length ? messages.map((message) => (
            <div key={message.message_id} className={message.role === 'user' ? 'self-end rounded bg-brand-surface p-3' : 'self-start rounded bg-white p-3'}>
              <div className="mb-1 flex items-center gap-2 text-xs text-muted"><strong>{message.role}</strong><StatusPill status={message.status} /></div>
              <p className="whitespace-pre-wrap text-sm">{message.content}</p>
            </div>
          )) : <Empty title="暂无消息" description="发送消息后通过 veadk Runner 生成回复。" />}
        </div>
        <form className="mt-4 flex gap-3" onSubmit={send}>
          <input className="app-input flex-1" value={input} onChange={(e) => setInput(e.target.value)} placeholder={selectedSession ? '输入消息…' : '请先创建会话'} disabled={!selectedSession} />
          <label className="app-ghost cursor-pointer"><input type="file" className="hidden" onChange={(event) => void upload(event).catch(() => undefined)} />附件</label>
          <button className="app-primary" disabled={!selectedSession}>发送</button>
        </form>
        <p className="mt-2 text-xs text-muted">SSE：{streamStatus} · 草稿与最终消息按 message_id 替换展示。</p>
      </Panel>
    </div>
  );
}

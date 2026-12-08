import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../lib/api';
import type { ChatMessage, ChatSession, Page, Trace } from '../types';
import { Empty, ErrorText, PageHeader, Panel, StatusPill } from '../components/ui';

export default function SessionDetailPage() {
  const { id } = useParams();
  const sessionId = Number(id);
  const [session, setSession] = useState<ChatSession | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setSession(await api<ChatSession>(`/api/sessions/${sessionId}`));
    setMessages((await api<Page<ChatMessage>>(`/api/sessions/${sessionId}/messages?page_size=100`)).items.slice().reverse());
    setTraces((await api<Page<Trace>>(`/api/sessions/${sessionId}/traces?page_size=100`)).items);
  }, [sessionId]);

  useEffect(() => { void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败')); }, [load]);

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="运维 / Session 详情" title={`Session ${sessionId}`} description="查看消息历史、执行轨迹与工具调用。" />
      <div className="grid gap-4 xl:grid-cols-2">
      <Panel title={`会话 ${sessionId}`}>
        <ErrorText error={error} />
        {session ? <div className="space-y-2 text-sm"><div className="flex items-center gap-2"><StatusPill status={session.status} /><span className="text-muted">{session.title}</span></div><p className="text-muted">Agent {session.agent_id} · 来源 {session.source}</p></div> : null}
        <div className="mt-4 space-y-3">
          {messages.map((message) => (
            <article key={message.message_id} className="rounded border border-line p-3">
              <div className="flex items-center justify-between text-xs text-muted"><strong>{message.role}</strong><StatusPill status={message.status} /></div>
              <p className="mt-1 whitespace-pre-wrap text-sm">{message.content}</p>
            </article>
          ))}
        </div>
      </Panel>
      <Panel title="执行轨迹与工具调用">
        {traces.length ? (
          <ol className="space-y-4">
            {traces.map((trace) => (
              <li key={trace.id} className="rounded border border-line p-3">
                <div className="flex items-center justify-between"><strong>Trace {trace.id}</strong><StatusPill status={trace.status} /></div>
                <p className="text-xs text-muted">{trace.duration_ms}ms · message {trace.message_id}</p>
                {trace.error ? <p className="mt-2 text-sm text-red-600">{trace.error}</p> : null}
                <div className="mt-3 space-y-2">
                  {trace.tool_calls.map((call) => (
                    <details key={call.id} className="rounded bg-canvas p-2">
                      <summary className="cursor-pointer text-sm font-medium">{call.tool_name} · {call.status}</summary>
                      <pre className="mt-2 max-h-56 overflow-auto text-xs">输入：{JSON.stringify(call.input, null, 2)}\n输出：{JSON.stringify(call.output, null, 2)}</pre>
                    </details>
                  ))}
                </div>
              </li>
            ))}
          </ol>
        ) : <Empty title="暂无轨迹" />}
      </Panel>
      </div>
    </div>
  );
}

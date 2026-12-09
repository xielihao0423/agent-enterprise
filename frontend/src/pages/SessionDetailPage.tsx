import { useCallback, useEffect, useState } from 'react';
import { ArrowLeft, Bot, Clock3, Coins, FileText, Hash, MessageSquareText, Trash2, UserRound, Wrench } from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import { api } from '../lib/api';
import type { ChatMessage, ChatSession, Page, Trace } from '../types';
import { CopySessionKey, PayloadBlock, TraceTimeline } from '../components/conversation';
import { Empty, ErrorText, PageHeader, StatusPill } from '../components/ui';

export default function SessionDetailPage() {
  const { id } = useParams();
  const sessionId = Number(id);
  const navigate = useNavigate();
  const [session, setSession] = useState<ChatSession | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const [sessionData, messageData, traceData] = await Promise.all([
      api<ChatSession>(`/api/sessions/${sessionId}`),
      api<Page<ChatMessage>>(`/api/sessions/${sessionId}/messages?page_size=100`),
      api<Page<Trace>>(`/api/sessions/${sessionId}/traces?page_size=100`),
    ]);
    setSession(sessionData);
    setMessages(messageData.items.slice().reverse());
    setTraces(traceData.items);
  }, [sessionId]);

  useEffect(() => { void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败')); }, [load]);

  return (
    <div className="mx-auto w-full max-w-[1440px] px-6 py-6">
      <PageHeader
        eyebrow="运维 / Session 详情"
        title={session?.title || `Session ${sessionId}`}
        description="完整还原对话上下文、每次模型运行和工具输入输出。"
        actions={<><CopySessionKey id={sessionId} value={session?.session_key} /><Link className="app-ghost" to="/sessions"><ArrowLeft size={14} />Session 列表</Link><Link className="app-primary" to={`/chat?session_id=${sessionId}`}>继续对话</Link><button className="app-danger" onClick={() => { if (window.confirm('确定删除该 Session 及全部关联数据吗？')) void api(`/api/sessions/${sessionId}`, { method: 'DELETE' }).then(() => navigate('/sessions')).catch((err) => setError(err instanceof Error ? err.message : '删除失败')); }}><Trash2 size={14} />删除</button></>}
      />
      <ErrorText error={error} />
      {session ? (
        <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { label: 'Session ID', value: session.session_key, icon: Hash },
            { label: 'Agent', value: session.agent_name, icon: Bot },
            { label: '消息 / 运行', value: `${session.message_count} / ${session.trace_count}`, icon: MessageSquareText },
            { label: '工具调用', value: String(session.tool_call_count), icon: Wrench },
            { label: '最近活动', value: session.last_message_at ? new Date(session.last_message_at).toLocaleString() : '暂无消息', icon: Clock3 },
            { label: '输入 Token', value: String(session.prompt_tokens), icon: Coins },
            { label: '输出 Token', value: String(session.completion_tokens), icon: Coins },
            { label: '总 Token', value: String(session.total_tokens), icon: Coins },
          ].map((item) => <div key={item.label} className="app-card flex items-center gap-3 p-3.5"><span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-soft text-brand"><item.icon size={15} /></span><div className="min-w-0"><p className="text-[10px] text-muted">{item.label}</p><strong className="block truncate text-xs text-ink" title={item.value}>{item.value}</strong></div></div>)}
        </div>
      ) : null}

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,.95fr)]">
        <section className="app-card overflow-hidden">
          <header className="flex items-center justify-between border-b border-lineSoft px-4 py-3"><h2 className="flex items-center gap-2 text-sm font-semibold"><FileText size={15} className="text-brand" />消息历史</h2>{session ? <StatusPill status={session.status} /> : null}</header>
          <div className="max-h-[760px] space-y-4 overflow-y-auto bg-canvas/40 p-4">
            {messages.map((message) => {
              const isUser = message.role === 'user';
              return <article key={message.message_id} className={`flex gap-2.5 ${isUser ? 'flex-row-reverse' : ''}`}>
                <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-lg ${isUser ? 'bg-slate-700 text-white' : 'bg-brand-soft text-brand'}`}>{isUser ? <UserRound size={13} /> : <Bot size={13} />}</span>
                <div className={`max-w-[86%] rounded-xl border p-3 ${isUser ? 'border-brand/20 bg-brand-soft/60' : 'border-lineSoft bg-white'}`}>
                  <div className="flex flex-wrap items-center gap-2 text-[10px] text-muted"><strong>{isUser ? '用户' : session?.agent_name || 'Agent'}</strong>{message.status !== 'final' ? <StatusPill status={message.status} /> : null}<span>{new Date(message.created_at).toLocaleString()}</span></div>
                  <div className="mt-2 text-[13px] leading-6 [&_p]:my-1.5 [&_pre]:overflow-auto [&_pre]:rounded [&_pre]:bg-slate-950 [&_pre]:p-2 [&_pre]:text-slate-100"><ReactMarkdown>{message.content}</ReactMarkdown></div>
                  <code className="mt-2 block break-all text-[9px] text-muted">message_id={message.message_id}</code>
                </div>
              </article>;
            })}
            {!messages.length ? <Empty title="暂无消息" /> : null}
          </div>
        </section>

        <section className="app-card overflow-hidden">
          <header className="border-b border-lineSoft px-4 py-3"><h2 className="flex items-center gap-2 text-sm font-semibold"><Wrench size={15} className="text-violet" />执行轨迹与工具调用</h2></header>
          <div className="max-h-[760px] space-y-3 overflow-y-auto p-4">
            {traces.map((trace, index) => <details key={trace.id} className="rounded-xl border border-lineSoft bg-white" open={index === 0}>
              <summary className="cursor-pointer list-none px-3.5 py-3">
                <span className="flex flex-wrap items-center gap-2"><strong className="font-mono text-xs">{trace.trace_key || `trace_${trace.id}`}</strong><StatusPill status={trace.status} /><span className="ml-auto text-[10px] text-muted">{trace.duration_ms}ms</span></span>
                <span className="mt-1 block text-[10px] text-muted">{new Date(trace.created_at).toLocaleString()} · {trace.tool_calls.length} 个工具 · message {trace.message_id.slice(0, 12)}…</span>
              </summary>
              <div className="space-y-3 border-t border-lineSoft p-3">
                {trace.error ? <p className="rounded-lg bg-dangerBg p-2 text-xs text-danger">{trace.error}</p> : null}
                <TraceTimeline trace={trace} defaultOpen />
                {!trace.tool_calls.length && !trace.events.some((event) => event.type === 'thought') ? <p className="text-xs text-muted">本次运行没有工具调用或思考事件。</p> : null}
                <details className="rounded-lg bg-canvas p-2"><summary className="cursor-pointer text-[11px] font-semibold text-ink600">运行事件（{trace.events.length}）</summary><div className="mt-2"><PayloadBlock label="Events" value={trace.events} /></div></details>
              </div>
            </details>)}
            {!traces.length ? <Empty title="暂无执行轨迹" description="发送一条 Agent 消息后，这里会展示完整运行链路。" /> : null}
          </div>
        </section>
      </div>
    </div>
  );
}

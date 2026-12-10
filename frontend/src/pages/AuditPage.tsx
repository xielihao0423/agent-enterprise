import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import type { LucideIcon } from 'lucide-react';
import {
  Activity, AlertTriangle, Bot, Braces, ChevronRight, CircleDollarSign,
  Clock3, FileClock, Filter, History, MessageSquareText, RefreshCw, Search,
  Server, ShieldCheck, UserRound, Wrench,
} from 'lucide-react';
import { api } from '../lib/api';
import type {
  Agent, AuditRecord, ConversationAuditEntry, ErrorStatistic, Page,
  RequestLog, TokenUsage, Trace,
} from '../types';
import { CopySessionKey, PayloadBlock, TraceTimeline } from '../components/conversation';
import { Empty, ErrorText, PageHeader, StatusPill } from '../components/ui';

type Tab = 'conversations' | 'logs' | 'token' | 'errors' | 'requests' | 'traces';
type ConversationFilters = { agent_id: string; session_id: string; tool_name: string; status: string; keyword: string };

const emptyFilters: ConversationFilters = { agent_id: '', session_id: '', tool_name: '', status: '', keyword: '' };

function dateTime(value: string): string {
  return new Date(value).toLocaleString();
}

export default function AuditPage() {
  const [tab, setTab] = useState<Tab>('conversations');
  const [agents, setAgents] = useState<Agent[]>([]);
  const [conversations, setConversations] = useState<ConversationAuditEntry[]>([]);
  const [logs, setLogs] = useState<AuditRecord[]>([]);
  const [tokens, setTokens] = useState<TokenUsage[]>([]);
  const [requests, setRequests] = useState<RequestLog[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [errors, setErrors] = useState<{ total: number; items: ErrorStatistic[] }>({ total: 0, items: [] });
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [filterDraft, setFilterDraft] = useState<ConversationFilters>(emptyFilters);
  const [filters, setFilters] = useState<ConversationFilters>(emptyFilters);
  const [logActor, setLogActor] = useState('');
  const [logAction, setLogAction] = useState('');

  useEffect(() => {
    void api<Page<Agent>>('/api/agents?page_size=100').then((data) => setAgents(data.items)).catch(() => undefined);
  }, []);

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      if (tab === 'conversations') {
        const params = new URLSearchParams({ page_size: '50' });
        Object.entries(filters).forEach(([key, value]) => { if (value.trim()) params.set(key, value.trim()); });
        const data = await api<Page<ConversationAuditEntry>>(`/api/audit/conversations?${params}`);
        setConversations(data.items); setTotal(data.total);
      }
      if (tab === 'logs') {
        const params = new URLSearchParams({ page_size: '100' });
        if (logActor.trim()) params.set('actor', logActor.trim());
        if (logAction.trim()) params.set('action', logAction.trim());
        const data = await api<Page<AuditRecord>>(`/api/audit/logs?${params}`);
        setLogs(data.items); setTotal(data.total);
      }
      if (tab === 'token') {
        const data = await api<Page<TokenUsage>>('/api/audit/token-usage?page_size=100');
        setTokens(data.items); setTotal(data.total);
      }
      if (tab === 'requests') {
        const data = await api<Page<RequestLog>>('/api/audit/request-logs?page_size=100');
        setRequests(data.items); setTotal(data.total);
      }
      if (tab === 'traces') {
        const data = await api<Page<Trace>>('/api/audit/traces?page_size=100');
        setTraces(data.items); setTotal(data.total);
      }
      if (tab === 'errors') setErrors(await api<{ total: number; items: ErrorStatistic[] }>('/api/audit/errors'));
    } catch (err) { setError(err instanceof Error ? err.message : '审计数据加载失败'); }
    finally { setLoading(false); }
  }, [tab, filters, logActor, logAction]);

  useEffect(() => { void load(); }, [load]);

  const tabs = useMemo<Array<{ key: Tab; label: string; icon: LucideIcon }>>(() => [
    { key: 'conversations', label: 'Agent 对话审计', icon: MessageSquareText },
    { key: 'logs', label: '操作审计', icon: ShieldCheck },
    { key: 'token', label: 'Token 用量', icon: CircleDollarSign },
    { key: 'errors', label: '错误统计', icon: AlertTriangle },
    { key: 'requests', label: '请求日志', icon: Server },
    { key: 'traces', label: '执行轨迹', icon: Activity },
  ], []);

  const conversationTotals = useMemo(() => ({
    tools: conversations.reduce((sum, item) => sum + item.tool_calls.length, 0),
    tokens: conversations.reduce((sum, item) => sum + Number(item.token_usage.total_tokens ?? 0), 0),
    errors: conversations.filter((item) => item.status === 'error').length,
  }), [conversations]);

  return (
    <div className="mx-auto w-full max-w-[1500px] px-6 py-6">
      <PageHeader
        eyebrow="运维 / 审计"
        title="运维审计"
        description="从管理操作到 Agent 消息、模型运行与工具载荷，提供可追溯的详细记录。"
        actions={<button className="app-ghost" disabled={loading} onClick={() => void load()}><RefreshCw size={14} className={loading ? 'animate-spin' : ''} />刷新</button>}
      />

      <div className="mb-4 flex flex-wrap gap-1 rounded-xl border border-line bg-white p-1 shadow-sm" role="tablist" aria-label="审计数据类型">
        {tabs.map((item) => <button key={item.key} role="tab" aria-selected={tab === item.key} className={`inline-flex min-h-9 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold transition ${tab === item.key ? 'bg-brand text-white shadow-sm' : 'text-ink600 hover:bg-canvas'}`} onClick={() => setTab(item.key)}><item.icon size={14} />{item.label}</button>)}
      </div>
      <ErrorText error={error} />

      {tab === 'conversations' ? (
        <div className="mt-4 space-y-4">
          <section className="app-card p-4">
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.2fr_1fr_1fr_.8fr_1.4fr_auto]">
              <label className="grid gap-1 text-[10px] font-semibold text-muted">Agent<select className="app-select !py-1.5 !text-xs" value={filterDraft.agent_id} onChange={(event) => setFilterDraft({ ...filterDraft, agent_id: event.target.value })}><option value="">全部 Agent</option>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></label>
              <label className="grid gap-1 text-[10px] font-semibold text-muted">Session ID<input className="app-input !py-1.5 !text-xs" inputMode="numeric" placeholder="例如 3" value={filterDraft.session_id} onChange={(event) => setFilterDraft({ ...filterDraft, session_id: event.target.value.replace(/[^0-9]/g, '') })} /></label>
              <label className="grid gap-1 text-[10px] font-semibold text-muted">工具名称<input className="app-input !py-1.5 !text-xs" placeholder="search_knowledge" value={filterDraft.tool_name} onChange={(event) => setFilterDraft({ ...filterDraft, tool_name: event.target.value })} /></label>
              <label className="grid gap-1 text-[10px] font-semibold text-muted">运行状态<select className="app-select !py-1.5 !text-xs" value={filterDraft.status} onChange={(event) => setFilterDraft({ ...filterDraft, status: event.target.value })}><option value="">全部状态</option><option value="success">成功</option><option value="running">运行中</option><option value="interrupted">已中断</option><option value="error">失败</option></select></label>
              <label className="grid gap-1 text-[10px] font-semibold text-muted">回复内容关键词<div className="relative"><Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" /><input className="app-input !py-1.5 !pl-8 !text-xs" placeholder="搜索 Assistant 回复" value={filterDraft.keyword} onChange={(event) => setFilterDraft({ ...filterDraft, keyword: event.target.value })} /></div></label>
              <div className="flex items-end gap-2"><button className="app-primary !min-h-[34px] !text-[11px]" onClick={() => setFilters(filterDraft)}><Filter size={13} />应用筛选</button><button className="app-ghost !min-h-[34px] !px-2.5 !text-[11px]" onClick={() => { setFilterDraft(emptyFilters); setFilters(emptyFilters); }}>重置</button></div>
            </div>
          </section>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              { label: '符合条件的运行', value: total, icon: History, note: '按 Trace 统计' },
              { label: '本页工具调用', value: conversationTotals.tools, icon: Wrench, note: '含完整输入 / 输出' },
              { label: '本页 Total Tokens', value: conversationTotals.tokens, icon: CircleDollarSign, note: '来自最终 Assistant 消息' },
              { label: '本页失败运行', value: conversationTotals.errors, icon: AlertTriangle, note: '显式保留错误详情' },
            ].map((item) => <div key={item.label} className="app-card flex items-center gap-3 p-4"><span className="grid h-9 w-9 place-items-center rounded-lg bg-brand-soft text-brand"><item.icon size={17} /></span><div><p className="text-[10px] text-muted">{item.label}</p><strong className="text-xl font-semibold text-ink">{item.value}</strong><p className="text-[9px] text-muted">{item.note}</p></div></div>)}
          </div>

          {conversations.length ? <div className="space-y-3">{conversations.map((entry, index) => (
            <details key={entry.trace_id} className="group app-card overflow-hidden" open={index === 0}>
              <summary className="cursor-pointer list-none px-4 py-3.5 hover:bg-canvas/40">
                <div className="flex flex-wrap items-center gap-2">
                  <ChevronRight size={14} className="text-muted transition group-open:rotate-90" />
                  <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-soft text-brand"><Bot size={15} /></span>
                  <strong className="text-sm text-ink">{entry.agent_name}</strong>
                  <code className="rounded bg-canvas px-1.5 py-0.5 text-[10px] text-ink600">{entry.trace_key}</code>
                  <StatusPill status={entry.status} />
                  <span className="text-[10px] text-muted">{entry.duration_ms}ms</span>
                  <span className="ml-auto inline-flex items-center gap-1 text-[10px] text-muted"><Clock3 size={11} />{dateTime(entry.created_at)}</span>
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 pl-[72px] text-[10px] text-muted">
                  <span className="font-medium text-ink600">{entry.session_title}</span><CopySessionKey id={entry.session_id} value={entry.session_key} compact /><span>{entry.session_source}</span><span>{entry.tool_calls.length} 个工具调用</span><span>{Number(entry.token_usage.total_tokens ?? 0)} Tokens</span>
                </div>
              </summary>
              <div className="space-y-4 border-t border-lineSoft bg-canvas/35 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <code className="break-all text-[10px] text-muted">assistant_message_id={entry.message_id}</code>
                  <Link className="app-ghost !min-h-[27px] !px-2 !text-[11px]" to={`/sessions/${entry.session_id}`}><FileClock size={12} />打开 Session 详情</Link>
                </div>
                <div className="grid items-start gap-3 xl:grid-cols-2">
                  {[
                    { label: '用户输入', message: entry.user_message, icon: UserRound, className: 'border-line bg-white' },
                    { label: 'Agent 输出', message: entry.assistant_message, icon: Bot, className: 'border-brand/20 bg-brand-soft/30' },
                  ].map((item) => <article key={item.label} className={`min-w-0 rounded-xl border p-3.5 ${item.className}`}>
                    <div className="flex flex-wrap items-center gap-2 text-xs"><item.icon size={14} className="text-brand" /><strong>{item.label}</strong>{item.message && item.message.status !== 'final' ? <StatusPill status={item.message.status} /> : null}</div>
                    <p className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-words text-[13px] leading-6 text-ink700">{item.message?.content || '无消息内容'}</p>
                    {item.message ? <code className="mt-2 block break-all text-[9px] text-muted">message_id={item.message.message_id}</code> : null}
                  </article>)}
                </div>
                <div className="flex flex-wrap gap-4 rounded-lg border border-lineSoft bg-white px-3 py-2 text-[10px] text-muted">
                  <span>Prompt Tokens：<strong className="text-ink">{Number(entry.token_usage.prompt_tokens ?? 0)}</strong></span><span>Completion Tokens：<strong className="text-ink">{Number(entry.token_usage.completion_tokens ?? 0)}</strong></span><span>Total Tokens：<strong className="text-ink">{Number(entry.token_usage.total_tokens ?? 0)}</strong></span>
                </div>
                {entry.error ? <div className="rounded-lg border border-danger/20 bg-dangerBg p-3 text-xs text-danger"><strong>运行错误</strong><p className="mt-1 whitespace-pre-wrap">{entry.error}</p></div> : null}
                <div>
                  <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-ink"><Wrench size={14} className="text-violet" />思考与工具调用时间线（{entry.tool_calls.length}）</h3>
                  <TraceTimeline trace={{ id: entry.trace_id, trace_key: entry.trace_key, agent_id: entry.agent_id, agent_name: entry.agent_name, session_id: entry.session_id, session_key: entry.session_key, message_id: entry.message_id, status: entry.status, error: entry.error, duration_ms: entry.duration_ms, events: entry.events, tool_calls: entry.tool_calls, created_at: entry.created_at }} defaultOpen />
                  {!entry.tool_calls.length ? <p className="rounded-lg border border-dashed border-line bg-white px-3 py-4 text-center text-xs text-muted">本次运行未调用工具</p> : null}
                </div>
                <details className="rounded-lg border border-lineSoft bg-white p-3"><summary className="cursor-pointer text-[11px] font-semibold text-ink600">执行事件（{entry.events.length}）</summary><div className="mt-3"><PayloadBlock label="Execution events" value={entry.events} /></div></details>
              </div>
            </details>
          ))}</div> : <Empty title="暂无 Agent 对话审计" description="完成一次 Agent 推理后，这里会记录用户输入、Assistant 输出、Token 和工具调用内容。" />}
        </div>
      ) : null}

      {tab === 'logs' ? <section className="app-card mt-4 overflow-hidden">
        <div className="flex flex-wrap items-end justify-between gap-3 border-b border-lineSoft p-4"><div><h2 className="text-sm font-semibold">操作审计明细</h2><p className="mt-1 text-[10px] text-muted">共 {total} 条；展示操作对象与结构化变更详情</p></div><div className="flex flex-wrap gap-2"><input className="app-input !w-36 !py-1.5 !text-xs" placeholder="操作人" value={logActor} onChange={(event) => setLogActor(event.target.value)} /><select className="app-select !w-36 !py-1.5 !text-xs" value={logAction} onChange={(event) => setLogAction(event.target.value)}><option value="">全部动作</option><option value="create">create</option><option value="update">update</option><option value="delete">delete</option><option value="login">login</option><option value="bind_model">bind_model</option><option value="scan_bind">scan_bind</option></select></div></div>
        {logs.length ? <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="bg-canvas text-[10px] text-muted"><tr><th className="px-4 py-2.5">时间 / 日志 ID</th><th>操作人</th><th>动作</th><th>操作对象</th><th className="min-w-[360px] px-4">变更详情</th></tr></thead><tbody>{logs.map((log) => <tr key={log.id} className="border-t border-lineSoft align-top"><td className="px-4 py-3"><span>{dateTime(log.created_at)}</span><code className="mt-1 block text-[9px] text-muted">audit_{String(log.id).padStart(6, '0')}</code></td><td><span className="inline-flex items-center gap-1"><UserRound size={12} />{log.actor}</span></td><td><code className="rounded bg-brand-soft px-1.5 py-1 text-brand">{log.action}</code></td><td><strong>{log.object_type}</strong><code className="mt-1 block text-muted">ID {log.object_id}</code></td><td className="px-4 py-3"><details><summary className="cursor-pointer text-[11px] text-brand">查看 {Object.keys(log.detail || {}).length} 个详情字段</summary><div className="mt-2"><PayloadBlock label="Detail" value={log.detail} /></div></details></td></tr>)}</tbody></table></div> : <div className="p-4"><Empty title="暂无操作审计" /></div>}
      </section> : null}

      {tab === 'token' ? <section className="app-card mt-4 overflow-hidden"><div className="border-b border-lineSoft px-4 py-3"><h2 className="text-sm font-semibold">Token 用量明细</h2><p className="text-[10px] text-muted">共 {total} 条，按 Agent / 模型 / Session 关联</p></div>{tokens.length ? <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="bg-canvas text-[10px] text-muted"><tr><th className="px-4 py-2.5">时间</th><th>Agent</th><th>模型</th><th>Session</th><th>Prompt</th><th>Completion</th><th>Total</th></tr></thead><tbody>{tokens.map((token) => <tr key={token.id} className="border-t border-lineSoft"><td className="px-4 py-3">{dateTime(token.created_at)}</td><td>{token.agent_name || `Agent ${token.agent_id}`}</td><td>{token.model_name || token.model_id || '—'}</td><td>{token.session_id ? <CopySessionKey id={token.session_id} value={token.session_key} compact /> : '—'}</td><td>{token.prompt_tokens}</td><td>{token.completion_tokens}</td><td><strong>{token.total_tokens}</strong></td></tr>)}</tbody></table></div> : <div className="p-4"><Empty title="暂无 Token 用量" /></div>}</section> : null}

      {tab === 'errors' ? <div className="mt-4"><div className="mb-4 grid gap-3 md:grid-cols-3"><div className="app-card p-4"><p className="text-xs text-muted">错误请求总数</p><strong className="text-2xl">{errors.total}</strong></div><div className="app-card p-4"><p className="text-xs text-muted">4xx 请求错误</p><strong className="text-2xl">{errors.items.reduce((sum, item) => sum + item.request_errors, 0)}</strong></div><div className="app-card p-4"><p className="text-xs text-muted">5xx 服务错误</p><strong className="text-2xl">{errors.items.reduce((sum, item) => sum + item.server_errors, 0)}</strong></div></div>{errors.items.length ? <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{errors.items.map((item) => <article key={item.status_code} className="app-card p-4"><div className="flex items-center justify-between"><strong className="text-lg">HTTP {item.status_code}</strong><StatusPill status={item.status_code >= 500 ? 'error' : 'interrupted'} /></div><p className="mt-2 text-xs text-muted">出现 <strong className="text-ink">{item.count}</strong> 次</p><code className="mt-3 block break-all rounded bg-canvas p-2 text-[10px]">{item.latest_path}</code><p className="mt-2 text-[10px] text-danger">{item.latest_error_code || '无错误码'}</p><p className="mt-1 text-[10px] text-muted">最近：{dateTime(item.latest_at)}</p></article>)}</div> : <Empty title="暂无错误请求" />}</div> : null}

      {tab === 'requests' ? <section className="app-card mt-4 overflow-hidden"><div className="border-b border-lineSoft px-4 py-3"><h2 className="text-sm font-semibold">API 请求明细</h2><p className="text-[10px] text-muted">共 {total} 条，包含请求摘要、错误码与处理耗时</p></div>{requests.length ? <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="bg-canvas text-[10px] text-muted"><tr><th className="px-4 py-2.5">时间</th><th>方法</th><th className="min-w-[240px]">路径 / 请求摘要</th><th>状态</th><th>错误码</th><th>耗时</th></tr></thead><tbody>{requests.map((item) => <tr key={item.id} className="border-t border-lineSoft align-top"><td className="px-4 py-3 whitespace-nowrap">{dateTime(item.created_at)}</td><td><code className="font-semibold">{item.method}</code></td><td className="py-3"><code className="break-all">{item.path}</code><p className="mt-1 text-[10px] text-muted">{item.request_summary}</p></td><td><StatusPill status={item.status_code < 400 ? 'success' : 'error'} /> <span>{item.status_code}</span></td><td><code className="text-danger">{item.error_code || '—'}</code></td><td>{item.duration_ms}ms</td></tr>)}</tbody></table></div> : <div className="p-4"><Empty title="暂无请求日志" /></div>}</section> : null}

      {tab === 'traces' ? <div className="mt-4 space-y-3">{traces.length ? traces.map((trace) => <details key={trace.id} className="app-card overflow-hidden"><summary className="flex cursor-pointer flex-wrap items-center gap-2 px-4 py-3"><Braces size={14} className="text-brand" /><code className="font-semibold">{trace.trace_key || `trace_${trace.id}`}</code><StatusPill status={trace.status} /><span className="text-xs text-muted">{trace.agent_name || `Agent ${trace.agent_id}`}</span><CopySessionKey id={trace.session_id} value={trace.session_key} compact /><span className="ml-auto text-[10px] text-muted">{trace.duration_ms}ms · {trace.tool_calls.length} tools · {dateTime(trace.created_at)}</span></summary><div className="space-y-3 border-t border-lineSoft bg-canvas/35 p-4"><code className="break-all text-[10px] text-muted">message_id={trace.message_id}</code>{trace.error ? <p className="rounded bg-dangerBg p-2 text-xs text-danger">{trace.error}</p> : null}<TraceTimeline trace={trace} /><PayloadBlock label="Execution events" value={trace.events} /></div></details>) : <Empty title="暂无执行轨迹" />}</div> : null}
    </div>
  );
}

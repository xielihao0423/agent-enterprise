import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { AuditRecord, Page, RequestLog, TokenUsage, Trace } from '../types';
import { Empty, ErrorText, PageHeader, Panel, StatusPill } from '../components/ui';

type Tab = 'logs' | 'token' | 'errors' | 'requests' | 'traces';

export default function AuditPage() {
  const [tab, setTab] = useState<Tab>('logs');
  const [logs, setLogs] = useState<AuditRecord[]>([]);
  const [tokens, setTokens] = useState<TokenUsage[]>([]);
  const [requests, setRequests] = useState<RequestLog[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (tab === 'logs') setLogs((await api<Page<AuditRecord>>('/api/audit/logs?page_size=100')).items);
    if (tab === 'token') setTokens((await api<Page<TokenUsage>>('/api/audit/token-usage?page_size=100')).items);
    if (tab === 'requests') setRequests((await api<Page<RequestLog>>('/api/audit/request-logs?page_size=100')).items);
    if (tab === 'traces') setTraces((await api<Page<Trace>>('/api/audit/traces?page_size=100')).items);
  }, [tab]);

  useEffect(() => { void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败')); }, [load]);

  const tabs: Array<{ key: Tab; label: string }> = [
    { key: 'logs', label: '操作审计' },
    { key: 'token', label: 'Token 用量' },
    { key: 'errors', label: '错误统计' },
    { key: 'requests', label: '请求日志' },
    { key: 'traces', label: '执行轨迹' },
  ];

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="运维 / 审计" title="运维审计" description="查看操作、Token、错误、请求与执行轨迹。" />
      <Panel title="数据视图" action={<div className="flex flex-wrap gap-2">{tabs.map((item) => <button key={item.key} className={tab === item.key ? 'app-primary !px-3 !py-1' : 'app-ghost !px-3 !py-1'} onClick={() => setTab(item.key)}>{item.label}</button>)}</div>}>
      <ErrorText error={error} />
      {tab === 'logs' ? logs.length ? <table className="w-full text-left text-sm"><thead><tr><th>时间</th><th>操作人</th><th>动作</th><th>对象</th></tr></thead><tbody>{logs.map((log) => <tr key={log.id} className="border-t border-line"><td className="py-2">{new Date(log.created_at).toLocaleString()}</td><td>{log.actor}</td><td>{log.action}</td><td className="text-muted">{log.object_type} {log.object_id}</td></tr>)}</tbody></table> : <Empty title="暂无审计日志" /> : null}
      {tab === 'token' ? tokens.length ? <table className="w-full text-left text-sm"><thead><tr><th>Agent</th><th>模型</th><th>Prompt</th><th>Completion</th><th>Total</th></tr></thead><tbody>{tokens.map((token) => <tr key={token.id} className="border-t border-line"><td className="py-2">{token.agent_id}</td><td>{token.model_id ?? '-'}</td><td>{token.prompt_tokens}</td><td>{token.completion_tokens}</td><td>{token.total_tokens}</td></tr>)}</tbody></table> : <Empty title="暂无 Token 用量" /> : null}
      {tab === 'errors' ? <div className="grid gap-3 md:grid-cols-3"><Panel title="4xx"><strong className="text-3xl">{requests.filter((item) => item.status_code < 500).length}</strong></Panel><Panel title="5xx"><strong className="text-3xl">{requests.filter((item) => item.status_code >= 500).length}</strong></Panel><Panel title="总请求"><strong className="text-3xl">{requests.length}</strong></Panel></div> : null}
      {tab === 'requests' ? requests.length ? <table className="w-full text-left text-sm"><thead><tr><th>方法</th><th>路径</th><th>状态</th><th>耗时</th></tr></thead><tbody>{requests.map((item) => <tr key={item.id} className="border-t border-line"><td className="py-2">{item.method}</td><td className="font-mono">{item.path}</td><td><StatusPill status={item.status_code < 400 ? 'success' : 'error'} /> {item.status_code}</td><td>{item.duration_ms}ms</td></tr>)}</tbody></table> : <Empty title="暂无请求日志" /> : null}
      {tab === 'traces' ? traces.length ? <table className="w-full text-left text-sm"><thead><tr><th>Trace</th><th>Agent / Session</th><th>状态</th><th>耗时</th></tr></thead><tbody>{traces.map((trace) => <tr key={trace.id} className="border-t border-line"><td className="py-2">{trace.id}</td><td>{trace.agent_id} / {trace.session_id}</td><td><StatusPill status={trace.status} /></td><td>{trace.duration_ms}ms</td></tr>)}</tbody></table> : <Empty title="暂无执行轨迹" /> : null}
    </Panel>
    </div>
  );
}

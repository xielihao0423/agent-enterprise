import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, Clock3, FileSearch, MessagesSquare, Play, Plus, Search, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import type { ChatSession, Page } from '../types';
import { CopySessionKey } from '../components/conversation';
import { Empty, ErrorText, PageHeader, Spinner, StatusPill } from '../components/ui';

export default function SessionsPage() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setSessions((await api<Page<ChatSession>>('/api/sessions?page_size=100')).items); }
    catch (err) { setError(err instanceof Error ? err.message : 'Session 加载失败'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const visible = useMemo(() => sessions.filter((session) => {
    if (status !== 'all' && session.status !== status) return false;
    const keyword = search.trim().toLowerCase();
    return !keyword || `${session.title} ${session.agent_name} ${session.session_key}`.toLowerCase().includes(keyword);
  }), [sessions, search, status]);

  async function remove(session: ChatSession) {
    if (!window.confirm(`确定删除会话“${session.title}”及其全部执行记录吗？`)) return;
    setError('');
    try { await api(`/api/sessions/${session.id}`, { method: 'DELETE' }); await load(); }
    catch (err) { setError(err instanceof Error ? err.message : '删除会话失败'); }
  }

  return (
    <div className="mx-auto w-full max-w-[1440px] px-6 py-6">
      <PageHeader
        eyebrow="运维 / Session 管理"
        title="Session 列表"
        description="查看所有会话的随机公开 ID、Agent、上下文规模和执行状态。"
        actions={<Link className="app-primary" to="/chat"><Plus size={14} />新建会话</Link>}
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        {[
          { label: '全部 Session', value: sessions.length },
          { label: '运行中', value: sessions.filter((item) => item.status === 'active').length },
          { label: '累计消息', value: sessions.reduce((sum, item) => sum + item.message_count, 0) },
        ].map((item) => <div key={item.label} className="app-card p-4"><p className="text-[11px] text-muted">{item.label}</p><strong className="mt-1 block text-2xl font-semibold">{item.value}</strong></div>)}
      </div>
      <section className="app-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-lineSoft p-4">
          <div className="flex min-w-0 flex-1 flex-wrap gap-2">
            <label className="relative min-w-52 flex-1 md:max-w-md"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><input className="app-input !py-2 !pl-9 !text-xs" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="搜索标题、Agent 或随机 Session ID" /></label>
            <select className="app-select !w-32 !py-2 !text-xs" value={status} onChange={(event) => setStatus(event.target.value)}><option value="all">全部状态</option><option value="active">运行中</option><option value="closed">已关闭</option></select>
          </div>
          <button className="app-ghost !min-h-[34px] !text-xs" onClick={() => void load()}>刷新</button>
        </div>
        <ErrorText error={error} />
        {loading ? <Spinner /> : visible.length ? <div className="overflow-x-auto"><table className="w-full text-left text-xs">
          <thead className="bg-canvas text-[10px] text-muted"><tr><th className="px-4 py-3">Session</th><th>Agent</th><th>状态 / 来源</th><th>消息 / Trace / 工具</th><th>Token 输入 / 输出 / 总计</th><th>最近活动</th><th className="px-4">操作</th></tr></thead>
          <tbody>{visible.map((session) => <tr key={session.id} className="border-t border-lineSoft align-middle hover:bg-canvas/40">
            <td className="min-w-64 px-4 py-3"><div className="flex items-center gap-2"><span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-soft text-brand"><MessagesSquare size={15} /></span><div className="min-w-0"><strong className="block truncate text-ink">{session.title}</strong><CopySessionKey id={session.id} value={session.session_key} compact /></div></div></td>
            <td><span className="inline-flex items-center gap-1.5 whitespace-nowrap"><Bot size={13} className="text-muted" />{session.agent_name}</span></td>
            <td><div className="flex flex-wrap items-center gap-1.5"><StatusPill status={session.status} /><span className="text-[10px] text-muted">{session.source === 'feishu' ? '飞书' : 'Web'}</span></div></td>
            <td><span className="whitespace-nowrap text-ink600">{session.message_count} / {session.trace_count} / {session.tool_call_count}</span></td>
            <td><span className="whitespace-nowrap font-mono text-[11px] text-ink600">{session.prompt_tokens} / {session.completion_tokens} / <strong>{session.total_tokens}</strong></span></td>
            <td><span className="inline-flex items-center gap-1 whitespace-nowrap text-muted"><Clock3 size={12} />{new Date(session.last_message_at || session.created_at).toLocaleString()}</span></td>
            <td className="px-4 py-3"><div className="flex gap-1.5"><Link className="app-ghost !min-h-[28px] !px-2 !text-[11px]" to={`/chat?session_id=${session.id}`}><Play size={12} />继续对话</Link><Link className="app-ghost !min-h-[28px] !px-2 !text-[11px]" to={`/sessions/${session.id}`}><FileSearch size={12} />详情</Link><button className="app-danger !min-h-[28px] !px-2 !text-[11px]" onClick={() => void remove(session)}><Trash2 size={12} />删除</button></div></td>
          </tr>)}</tbody>
        </table></div> : <div className="p-4"><Empty title={sessions.length ? '没有匹配的 Session' : '暂无 Session'} description="可从对话页面立即新建，首条消息会自动成为标题。" /></div>}
      </section>
    </div>
  );
}

import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import { api } from '../lib/api';
import type { Agent, Page } from '../types';
import { Card, Empty, ErrorText, Field, Modal, PageHeader, Spinner } from '../components/ui';

type StatusTab = 'all' | 'active' | 'inactive' | 'deleted';
const pageSize = 12;

export default function AgentsPage() {
  const navigate = useNavigate();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [tab, setTab] = useState<StatusTab>('all');
  const [keyword, setKeyword] = useState('');
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [deleteAgent, setDeleteAgent] = useState<Agent | null>(null);
  const [deleteMode, setDeleteMode] = useState<'soft' | 'purge'>('soft');
  const [confirmName, setConfirmName] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
      if (tab === 'all') query.set('include_deleted', 'true');
      else query.set('status', tab);
      if (keyword) query.set('keyword', keyword);
      const data = await api<Page<Agent>>(`/api/agents?${query}`);
      setAgents(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, [page, tab, keyword]);

  useEffect(() => { void load(); }, [load]);

  async function create(event?: React.FormEvent) {
    event?.preventDefault();
    try {
      const agent = await api<Agent>('/api/agents', { method: 'POST', body: JSON.stringify({ name, description }) });
      setCreateOpen(false); setName(''); setDescription('');
      navigate(`/agents/${agent.id}`);
    } catch (err) { setError(err instanceof Error ? err.message : '创建失败'); }
  }

  async function runAction(agent: Agent, action: 'toggle' | 'restore' | 'duplicate') {
    setBusyId(agent.id);
    try { await api(`/api/agents/${agent.id}/${action}`, { method: 'POST' }); await load(); }
    catch (err) { setError(err instanceof Error ? err.message : '操作失败'); }
    finally { setBusyId(null); }
  }

  async function confirmDelete() {
    if (!deleteAgent) return;
    if (deleteMode === 'purge' && confirmName.trim() !== deleteAgent.name) {
      setError('名称不匹配，请输入完整 Agent 名称');
      return;
    }
    setBusyId(deleteAgent.id);
    try {
      const suffix = deleteMode === 'purge' ? '?purge=true' : '';
      await api(`/api/agents/${deleteAgent.id}${suffix}`, { method: 'DELETE' });
      setDeleteAgent(null); setConfirmName(''); setDeleteMode('soft');
      await load();
    } catch (err) { setError(err instanceof Error ? err.message : '删除失败'); }
    finally { setBusyId(null); }
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader
        eyebrow="构建 / Agent"
        title="多 Agent 管理"
        description="统一管理 Agent 生命周期、配置与对话入口。"
        actions={<>
          <button className="app-ghost" onClick={() => void load()}><RefreshCw size={14} /> 刷新</button>
          <button className="app-primary" onClick={() => setCreateOpen(true)}>新建 Agent</button>
        </>}
      />
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-lineSoft p-3">
          <div className="flex rounded-[10px] border border-line bg-canvas p-1">
            {(['all', 'active', 'inactive', 'deleted'] as StatusTab[]).map((item) => (
              <button key={item} className={`min-h-7 rounded px-3 text-xs font-semibold transition ${tab === item ? 'bg-white text-brand shadow-card' : 'text-muted'}`} onClick={() => { setTab(item); setPage(1); }}>
                {{ all: '全部', active: '启用', inactive: '停用', deleted: '已删除' }[item]}
              </button>
            ))}
          </div>
          <input className="app-input w-72" value={keyword} onChange={(event) => { setKeyword(event.target.value); setPage(1); }} placeholder="搜索名称 / 描述 / ID" />
        </div>
        <ErrorText error={error} />
        {loading ? <Spinner label="正在加载 Agent…" /> : agents.length ? (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[13px]">
              <thead><tr className="bg-canvas text-left text-[11px] text-muted"><th className="px-4 py-2.5">Agent</th><th className="px-4 py-2.5">描述</th><th className="px-4 py-2.5">更新时间</th><th className="px-4 py-2.5">操作</th></tr></thead>
              <tbody>
                {agents.map((agent) => (
                  <tr key={agent.id} className="border-b border-lineSoft hover:bg-canvas">
                    <td className="px-4 py-2.5">
                      <div className="flex items-center gap-2.5">
                        <span className="grid h-[34px] w-[34px] place-items-center rounded-[10px] bg-gradient-to-br from-indigo-500 to-brand text-[13px] font-bold text-white">{agent.name.slice(0, 1)}</span>
                        <span><Link className="block font-semibold text-ink hover:text-brand" to={`/agents/${agent.id}`}>{agent.name}</Link><code className="text-[10px] text-muted">{agent.agent_key || `agent_${agent.id}`}</code></span>
                      </div>
                    </td>
                    <td className="max-w-[360px] truncate px-4 py-2.5 text-ink600">{agent.description}</td>
                    <td className="px-4 py-2.5 text-muted">{new Date(agent.updated_at).toLocaleString()}</td>
                    <td className="px-4 py-2.5">
                      <div className="flex flex-wrap gap-2">
                        {agent.status === 'deleted' ? <>
                          <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" disabled={busyId === agent.id} onClick={() => void runAction(agent, 'restore')}>{busyId === agent.id ? '处理中…' : '恢复'}</button>
                          <button className="app-danger !min-h-[26px] !px-2 !text-[11px]" disabled={busyId === agent.id} onClick={() => { setDeleteAgent(agent); setDeleteMode('purge'); }}>彻底删除</button>
                        </> : <>
                          <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" onClick={() => navigate(`/agents/${agent.id}`)}>配置</button>
                          <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" disabled={busyId === agent.id} onClick={() => void runAction(agent, 'toggle')}>{agent.status === 'active' ? '停用' : '启用'}</button>
                          <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" disabled={busyId === agent.id} onClick={() => void runAction(agent, 'duplicate')}>复制</button>
                          <button className="app-danger !min-h-[26px] !px-2 !text-[11px]" onClick={() => { setDeleteAgent(agent); setDeleteMode('soft'); }}>删除</button>
                        </>}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <div className="p-4"><Empty title="暂无 Agent" description="当前筛选条件下没有 Agent，可调整筛选或创建第一个 Agent。" action={<button className="app-primary" onClick={() => setCreateOpen(true)}>新建 Agent</button>} /></div>}
        <div className="flex items-center justify-between border-t border-lineSoft px-4 py-3 text-[11px] text-muted">
          <span>{total} 条 / {totalPages} 页 · 每页 {pageSize} 条</span>
          <div className="flex items-center gap-1.5">
            <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>上一页</button>
            <span className={`grid h-[26px] w-[26px] place-items-center rounded-badge ${page ? 'bg-brand text-white' : 'bg-canvas'}`}>{page}</span>
            <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" disabled={page >= totalPages} onClick={() => setPage((value) => value + 1)}>下一页</button>
          </div>
        </div>
      </Card>

      {createOpen ? (
        <Modal title="新建 Agent" subtitle="创建成功后直接进入详情。" onClose={() => setCreateOpen(false)} width="max-w-xl" footer={<>
          <button className="app-ghost" onClick={() => setCreateOpen(false)}>取消</button>
          <button className="app-primary" onClick={() => void create()}>创建并进入详情</button>
        </>}>
          <form className="grid gap-3" onSubmit={create}>
            <Field label="名称"><input className="app-input" value={name} onChange={(event) => setName(event.target.value)} required /></Field>
            <Field label="描述"><textarea className="app-textarea" rows={3} value={description} onChange={(event) => setDescription(event.target.value)} required /></Field>
          </form>
        </Modal>
      ) : null}

      {deleteAgent ? (
        <Modal
          title={`删除 Agent：${deleteAgent.name}`}
          subtitle="选择删除方式。软删除可恢复；彻底删除不可恢复，需要输入完整 Agent 名称确认。"
          onClose={() => { setDeleteAgent(null); setConfirmName(''); setDeleteMode('soft'); }}
          width="max-w-xl"
          footer={<>
            <button className="app-ghost" onClick={() => { setDeleteAgent(null); setConfirmName(''); setDeleteMode('soft'); }}>取消</button>
            <button className="app-danger" disabled={busyId === deleteAgent.id} onClick={() => void confirmDelete()}>{busyId === deleteAgent.id ? '处理中…' : '确认删除'}</button>
          </>}
        >
          <div className="grid gap-3">
            <button className={`app-card p-4 text-left ${deleteMode === 'soft' ? 'border-brand' : ''}`} onClick={() => setDeleteMode('soft')}>
              <strong className="block text-sm">软删除</strong><span className="text-xs text-muted">标记 deleted，保留配置与会话，可恢复</span>
            </button>
            <button className={`app-card p-4 text-left ${deleteMode === 'purge' ? 'border-danger' : ''}`} onClick={() => setDeleteMode('purge')}>
              <strong className="block text-sm text-danger">彻底删除</strong><span className="text-xs text-muted">物理删除 Agent 与所有关联数据，不可恢复</span>
            </button>
            {deleteMode === 'purge' ? <Field label="输入完整 Agent 名称"><input className="app-input" value={confirmName} onChange={(event) => setConfirmName(event.target.value)} /></Field> : null}
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

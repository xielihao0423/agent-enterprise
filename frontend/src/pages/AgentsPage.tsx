import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';
import type { Agent, Page } from '../types';
import { Empty, ErrorText, Field, Panel, StatusPill } from '../components/ui';

export default function AgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const query = new URLSearchParams({ page_size: '100' });
      if (statusFilter) query.set('status', statusFilter);
      else query.set('include_deleted', 'true');
      setAgents((await api<Page<Agent>>(`/api/agents?${query}`)).items);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => { void load(); }, [load]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    try {
      const body = JSON.stringify({ name, description });
      if (editingId) await api(`/api/agents/${editingId}`, { method: 'PUT', body });
      else await api('/api/agents', { method: 'POST', body });
      setName('');
      setDescription('');
      setEditingId(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败');
    }
  }

  async function action(agent: Agent, actionName: 'toggle' | 'restore' | 'duplicate') {
    await api(`/api/agents/${agent.id}/${actionName}`, { method: 'POST' });
    await load();
  }

  async function softDelete(agent: Agent) {
    await api(`/api/agents/${agent.id}`, { method: 'DELETE' });
    await load();
  }

  async function purge(agent: Agent) {
    if (!window.confirm(`确认 purge ${agent.name}？该操作不可恢复。`) || !window.confirm('再次确认：所有关联数据将被物理删除。')) return;
    await api(`/api/agents/${agent.id}?purge=true`, { method: 'DELETE' });
    await load();
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <Panel title={`Agent 列表（${agents.length}）`} action={<button className="app-ghost" onClick={() => void load()}>{loading ? '刷新中…' : '刷新'}</button>}>
        <ErrorText error={error} />
        {agents.length ? (
          <div className="overflow-auto">
            <table className="w-full text-left text-sm">
              <thead><tr><th>名称</th><th>状态</th><th>操作</th></tr></thead>
              <tbody>
                {agents.map((agent) => (
                  <tr key={agent.id} className="border-t" style={{ borderColor: 'var(--brand-color-border)' }}>
                    <td className="py-3"><strong>{agent.name}</strong><div className="text-xs text-muted">{agent.description}</div></td>
                    <td><StatusPill status={agent.status} /></td>
                    <td className="space-x-2 whitespace-nowrap">
                      <button className="app-ghost !px-2 !py-1" onClick={() => { setEditingId(agent.id); setName(agent.name); setDescription(agent.description); }}>编辑</button>
                      {agent.status === 'deleted' ? <button className="app-ghost !px-2 !py-1" onClick={() => void action(agent, 'restore')}>恢复</button> : <button className="app-ghost !px-2 !py-1" onClick={() => void action(agent, 'toggle')}>{agent.status === 'active' ? '停用' : '启用'}</button>}
                      <button className="app-ghost !px-2 !py-1" onClick={() => void action(agent, 'duplicate')}>复制</button>
                      {agent.status !== 'deleted' ? <button className="app-ghost !px-2 !py-1" onClick={() => void softDelete(agent)}>软删除</button> : null}
                      <button className="app-danger !px-2 !py-1" onClick={() => void purge(agent)}>purge</button>
                      <Link className="inline-block px-2 py-1 text-brand" to={`/agents/${agent.id}/roles`}>角色</Link>
                      <Link className="inline-block px-2 py-1 text-brand" to={`/agents/${agent.id}/memories`}>记忆</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <Empty title="暂无 Agent" description="创建第一个 Agent 后配置角色、模型、Skill 与知识库。" />}
      </Panel>
      <Panel title={editingId ? '编辑 Agent' : '创建 Agent'}>
        <form className="space-y-3" onSubmit={submit}>
          <Field label="名称"><input className="app-input" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
          <Field label="描述"><textarea className="app-textarea" rows={4} value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
          <div className="flex gap-2">
            <button className="app-primary">{editingId ? '保存' : '创建'}</button>
            <button className="app-ghost" type="button" onClick={() => { setEditingId(null); setName(''); setDescription(''); }}>取消</button>
          </div>
        </form>
        <Field label="状态筛选">
          <select className="app-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">全部</option><option value="active">active</option><option value="inactive">inactive</option><option value="deleted">deleted</option>
          </select>
        </Field>
      </Panel>
    </div>
  );
}

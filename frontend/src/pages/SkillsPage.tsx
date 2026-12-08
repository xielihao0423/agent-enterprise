import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { Agent, Page, Skill } from '../types';
import { Empty, ErrorText, Field, Panel, StatusPill } from '../components/ui';

export default function SkillsPage() {
  const [skills, setSkills] = useState<Skill[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [agentId, setAgentId] = useState('');
  const [selected, setSelected] = useState<number[]>([]);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [url, setUrl] = useState('');
  const [query, setQuery] = useState('');
  const [hubResult, setHubResult] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setSkills((await api<Page<Skill>>('/api/skills?page_size=100')).items);
      const agentsData = (await api<Page<Agent>>('/api/agents?page_size=100')).items;
      setAgents(agentsData);
      if (agentsData.length && !agentId) setAgentId(String(agentsData[0].id));
    } catch (err) { setError(err instanceof Error ? err.message : '加载失败'); }
  }, [agentId]);

  useEffect(() => { void load(); }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    await api('/api/skills', { method: 'POST', body: JSON.stringify({ name, description, source_type: 'platform' }) });
    setName(''); setDescription(''); await load();
  }

  async function bind() {
    if (!agentId) return;
    await api(`/api/agents/${agentId}/skill-bindings`, { method: 'PUT', body: JSON.stringify({ skill_ids: selected }) });
    window.alert('Skill 绑定已更新');
  }

  async function approve(id: number) { await api(`/api/skills/${id}/approve`, { method: 'POST' }); await load(); }
  async function scan() { await api('/api/skills/scan', { method: 'POST' }); await load(); }
  async function installUrl() {
    if (!url) return;
    await api('/api/skills/install-url', { method: 'POST', body: JSON.stringify({ url }) });
    setUrl(''); await load();
  }
  async function searchHub() {
    const result = await api<{ items: Array<Record<string, unknown>>; configured: boolean; message?: string }>('/api/skills/search', { method: 'POST', body: JSON.stringify({ query }) });
    setHubResult(result.configured ? `找到 ${result.items.length} 个 Skill` : result.message ?? '未配置 SkillHub');
  }

  return (
    <div className="space-y-6">
      <Panel title={`Skill 管理（${skills.length}）`} action={<button className="app-ghost" onClick={() => void scan()}>扫描本机目录</button>}>
        <ErrorText error={error} />
        {skills.length ? (
          <table className="w-full text-left text-sm">
            <thead><tr><th>选择</th><th>名称</th><th>来源</th><th>状态</th><th>版本</th><th>操作</th></tr></thead>
            <tbody>
              {skills.map((skill) => (
                <tr key={skill.id} className="border-t" style={{ borderColor: 'var(--brand-color-border)' }}>
                  <td className="py-2"><input type="checkbox" checked={selected.includes(skill.id)} onChange={(e) => setSelected((prev) => e.target.checked ? [...prev, skill.id] : prev.filter((id) => id !== skill.id))} /></td>
                  <td><strong>{skill.name}</strong><div className="text-xs text-muted">{skill.description}</div></td>
                  <td>{skill.source_type}</td><td><StatusPill status={skill.status} /></td><td>{skill.version}{skill.upgrade_available ? <span className="pill pill-warning ml-1">可升级 {skill.latest_version}</span> : null}</td>
                  <td>{skill.status === 'pending' && skill.source_type === 'external' ? <button className="app-ghost !px-2 !py-1" onClick={() => void approve(skill.id)}>审批</button> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <Empty title="暂无 Skill" description="可创建平台 Skill、扫描本机目录或通过 URL 安装。" />}
      </Panel>
      <div className="grid gap-6 lg:grid-cols-3">
        <Panel title="创建平台 Skill">
          <form className="space-y-3" onSubmit={create}>
            <Field label="名称"><input className="app-input" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
            <Field label="描述"><textarea className="app-textarea" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
            <button className="app-primary w-full">创建</button>
          </form>
        </Panel>
        <Panel title="Agent 显式绑定">
          <div className="space-y-3">
            <Field label="Agent"><select className="app-select" value={agentId} onChange={(e) => setAgentId(e.target.value)}>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></Field>
            <p className="text-xs text-muted">已选择 {selected.length} 个 Skill；保存会覆盖该 Agent 的绑定集合。</p>
            <button className="app-primary w-full" onClick={() => void bind().catch((err) => setError(err instanceof Error ? err.message : '绑定失败'))}>保存绑定</button>
          </div>
        </Panel>
        <Panel title="安装与 SkillHub">
          <div className="space-y-3">
            <Field label="URL 安装"><input className="app-input" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://..." /></Field>
            <button className="app-ghost w-full" onClick={() => void installUrl().catch((err) => setError(err instanceof Error ? err.message : 'URL 安装失败'))}>安装并进入审批</button>
            <Field label="SkillHub 搜索"><input className="app-input" value={query} onChange={(e) => setQuery(e.target.value)} /></Field>
            <button className="app-ghost w-full" onClick={() => void searchHub().catch((err) => setError(err instanceof Error ? err.message : '搜索失败'))}>搜索</button>
            {hubResult ? <p className="text-xs text-muted">{hubResult}</p> : null}
          </div>
        </Panel>
      </div>
    </div>
  );
}

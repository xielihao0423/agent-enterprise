import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api } from '../lib/api';
import type {
  Agent,
  AgentModelBinding,
  FeishuBot,
  KnowledgeBase,
  Memory,
  ModelConfig,
  Page,
  RoleFile,
  RoleVersion,
  Skill,
} from '../types';
import { Card, Empty, ErrorText, Field, PageHeader, Spinner, StatusPill } from '../components/ui';

type Tab = 'overview' | 'roles' | 'model' | 'skills' | 'kb' | 'memory' | 'feishu';

const tabs: Array<{ key: Tab; label: string }> = [
  { key: 'overview', label: '概览' },
  { key: 'roles', label: '角色文件' },
  { key: 'model', label: '模型' },
  { key: 'skills', label: 'Skill' },
  { key: 'kb', label: '知识库' },
  { key: 'memory', label: '记忆' },
  { key: 'feishu', label: '飞书' },
];

const roleTypes = ['Agent.md', 'USER.md', 'IDENTITY.md', 'SOUL.md'];

export default function AgentDetailPage() {
  const { id } = useParams();
  const agentId = Number(id);
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [agent, setAgent] = useState<Agent | null>(null);
  const [models, setModels] = useState<ModelConfig[]>([]);
  const [binding, setBinding] = useState<AgentModelBinding | null>(null);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [skillIds, setSkillIds] = useState<number[]>([]);
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [kbBindings, setKbBindings] = useState<Array<{ knowledge_base_id: number; top_k: number; score_threshold: number; status: string }>>([]);
  const [memories, setMemories] = useState<Memory[]>([]);
  const [bots, setBots] = useState<FeishuBot[]>([]);
  const [roles, setRoles] = useState<RoleFile[]>([]);
  const [currentRole, setCurrentRole] = useState(roleTypes[0]);
  const [roleContent, setRoleContent] = useState('');
  const [versions, setVersions] = useState<RoleVersion[]>([]);
  const [tab, setTab] = useState<Tab>(() => (searchParams.get('tab') as Tab | null) ?? 'overview');
  const [provider, setProvider] = useState<'ARK' | 'OpenAI'>('ARK');
  const [modelId, setModelId] = useState('');
  const [temperature, setTemperature] = useState('0.2');
  const [maxTokens, setMaxTokens] = useState('4096');
  const [topP, setTopP] = useState('0.9');
  const [memoryInput, setMemoryInput] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [modelSaving, setModelSaving] = useState(false);
  const [modelMessage, setModelMessage] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [agentData, modelData, bindingData, skillData, skillBindings, baseData, baseBindings, memoryData, botData, roleData] = await Promise.all([
        api<Agent>(`/api/agents/${agentId}`),
        api<Page<ModelConfig>>('/api/models?page_size=100'),
        api<AgentModelBinding | null>(`/api/agents/${agentId}/model-binding`),
        api<Page<Skill>>('/api/skills?page_size=100'),
        api<Array<{ skill_id: number }>>(`/api/agents/${agentId}/skill-bindings`),
        api<Page<KnowledgeBase>>('/api/knowledge-bases?page_size=100'),
        api<Array<{ knowledge_base_id: number; top_k: number; score_threshold: number; status: string }>>(`/api/agents/${agentId}/kb-bindings`),
        api<Page<Memory>>(`/api/agents/${agentId}/memories?page_size=100`),
        api<Page<FeishuBot>>('/api/feishu-bots?page_size=100'),
        api<RoleFile[]>(`/api/agents/${agentId}/roles`),
      ]);
      setAgent(agentData); setModels(modelData.items); setBinding(bindingData); setSkills(skillData.items);
      setSkillIds(skillBindings.map((item) => item.skill_id)); setBases(baseData.items); setKbBindings(baseBindings);
      setMemories(memoryData.items); setBots(botData.items); setRoles(roleData);
      const role = roleData.find((item) => item.file_type === roleTypes[0]);
      setRoleContent(role?.content ?? '');
      if (bindingData) {
        const selected = modelData.items.find((item) => item.id === bindingData.model_id);
        if (selected) setProvider(selected.provider);
        setModelId(String(bindingData.model_id));
        setTemperature(String(bindingData.temperature)); setMaxTokens(String(bindingData.max_tokens)); setTopP(String(bindingData.top_p));
      }
    } catch (err) { setError(err instanceof Error ? err.message : '加载失败'); }
    finally { setLoading(false); }
  }, [agentId]);

  const loadVersions = useCallback(async (fileType: string) => {
    const data = await api<Page<RoleVersion>>(`/api/agents/${agentId}/roles/${fileType}/versions?page_size=100`);
    setVersions(data.items);
  }, [agentId]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { const queryTab = searchParams.get('tab') as Tab | null; if (queryTab && tabs.some((item) => item.key === queryTab)) setTab(queryTab); }, [searchParams]);
  useEffect(() => { void loadVersions(currentRole).catch(() => undefined); }, [currentRole, loadVersions]);

  const llmModels = useMemo(() => models.filter((item) => item.capabilities.includes('llm')), [models]);
  const providerModels = useMemo(() => llmModels.filter((item) => item.provider === provider), [llmModels, provider]);
  const currentModel = models.find((item) => item.id === binding?.model_id);
  const selectedModel = providerModels.find((item) => item.id === Number(modelId));
  useEffect(() => {
    setModelId((current) => providerModels.some((item) => String(item.id) === current) ? current : String(providerModels[0]?.id ?? ''));
  }, [providerModels]);

  function selectRole(type: string) {
    setCurrentRole(type);
    const role = roles.find((item) => item.file_type === type);
    setRoleContent(role?.content ?? '');
  }

  async function saveRole() {
    await api(`/api/agents/${agentId}/roles/${currentRole}`, { method: 'PUT', body: JSON.stringify({ content: roleContent }) });
    const roleData = await api<RoleFile[]>(`/api/agents/${agentId}/roles`);
    setRoles(roleData); await loadVersions(currentRole);
  }

  async function restoreVersion(versionId: number) {
    await api(`/api/agents/${agentId}/roles/${currentRole}/versions/${versionId}/restore`, { method: 'POST' });
    const roleData = await api<RoleFile[]>(`/api/agents/${agentId}/roles`);
    setRoles(roleData); setRoleContent(roleData.find((item) => item.file_type === currentRole)?.content ?? ''); await loadVersions(currentRole);
  }

  async function saveModel() {
    setError(''); setModelMessage('');
    if (!selectedModel) {
      setError(providerModels.length ? '请选择有效的 LLM 模型' : '当前供应商没有可用的 LLM 模型，请先添加或启用 LLM 配置');
      return;
    }
    setModelSaving(true);
    try {
      const saved = await api<AgentModelBinding>(`/api/agents/${agentId}/model-binding`, { method: 'PUT', body: JSON.stringify({ model_id: selectedModel.id, temperature: Number(temperature), max_tokens: Number(maxTokens), top_p: Number(topP) }) });
      setBinding(saved);
      setModelMessage(`已绑定 ${saved.model_id === selectedModel.id ? selectedModel.name : `模型 ${saved.model_id}`}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : '模型绑定失败');
    } finally { setModelSaving(false); }
  }

  async function saveSkills() {
    await api(`/api/agents/${agentId}/skill-bindings`, { method: 'PUT', body: JSON.stringify({ skill_ids: skillIds }) });
    await load();
  }

  async function saveKbBindings() {
    await api(`/api/agents/${agentId}/kb-bindings`, { method: 'PUT', body: JSON.stringify({ bindings: kbBindings }) });
    await load();
  }

  async function writeMemory() {
    if (!memoryInput.trim()) return;
    await api(`/api/agents/${agentId}/memories`, { method: 'POST', body: JSON.stringify({ scope: 'agent', content: memoryInput, source: 'manual' }) });
    setMemoryInput(''); await load();
  }

  async function clearMemory() {
    await api(`/api/agents/${agentId}/memories?scope=agent`, { method: 'DELETE' }); await load();
  }

  async function bindBot(botId: number | null) {
    const occupied = bots.find((bot) => bot.agent_id === agentId && bot.id !== botId);
    if (occupied) {
      await api(`/api/feishu-bots/${occupied.id}/agent-binding`, { method: 'PUT', body: JSON.stringify({ agent_id: null }) });
    }
    await api(`/api/feishu-bots/${botId}/agent-binding`, { method: 'PUT', body: JSON.stringify({ agent_id: botId ? agentId : null }) });
    await load();
  }

  if (loading) return <div className="mx-auto w-full max-w-[1320px] px-8 py-7"><Spinner /></div>;
  if (!agent) return <div className="mx-auto w-full max-w-[1320px] px-8 py-7"><Empty title="Agent 不存在" /></div>;

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <Link className="app-ghost mb-2.5 inline-flex" to="/agents">← 返回 Agent 列表</Link>
      <PageHeader
        eyebrow="构建 / Agent 详情"
        title={agent.name}
        actions={<>
          <button className="app-primary" onClick={() => navigate('/chat')}>去对话</button>
          <button className="app-ghost" onClick={() => api(`/api/agents/${agentId}/duplicate`, { method: 'POST' }).then(() => navigate('/agents'))}>复制</button>
          <button className="app-ghost" onClick={() => void load()}>刷新</button>
        </>}
      />
      <div className="mb-3 flex flex-wrap items-center gap-2 text-[11px] text-muted">
        <StatusPill status={agent.status} /><code>agent_{agent.id}</code><span>更新时间 {new Date(agent.updated_at).toLocaleString()}</span>
      </div>
      <ErrorText error={error} />
      <Card>
        <div className="flex gap-1 overflow-x-auto border-b border-lineSoft bg-canvas px-3 py-2.5">
          {tabs.map((item) => <button key={item.key} className={`min-h-7 rounded-badge px-3 text-xs font-semibold ${tab === item.key ? 'bg-brand text-white' : 'text-muted hover:text-ink'}`} onClick={() => setTab(item.key)}>{item.label}</button>)}
        </div>

        {tab === 'overview' ? (
          <div className="grid gap-4 p-5">
            <div className="grid gap-3 md:grid-cols-4">
              <div className="app-card p-3.5"><strong className="text-[11px] text-muted">运行状态</strong><div className="mt-2"><StatusPill status={agent.status} /></div></div>
              <div className="app-card p-3.5"><strong className="text-[11px] text-muted">模型绑定</strong><div className="mt-1 text-lg font-semibold">{currentModel ? `${currentModel.provider} ${currentModel.name}` : '未绑定'}</div></div>
              <div className="app-card p-3.5"><strong className="text-[11px] text-muted">Skill 绑定</strong><div className="mt-1 text-lg font-semibold">{skillIds.length}</div></div>
              <div className="app-card p-3.5"><strong className="text-[11px] text-muted">知识库绑定</strong><div className="mt-1 text-lg font-semibold">{kbBindings.length}</div></div>
            </div>
            <div className="app-card p-3.5">
              <strong className="text-xs font-bold">Runtime Tools</strong>
              <p className="mt-1 text-[11px] text-muted">由 veadk Agent 原生工具循环调用，完整输入输出写入对话审计。</p>
              <div className="mt-2 flex flex-wrap gap-2">{['run_shell', 'load_skill', 'install_skill', 'search_knowledge'].map((tool) => <code key={tool} className="rounded bg-brand-soft px-2 py-1 text-[11px] text-brand">{tool}</code>)}</div>
            </div>
            <div className="app-card p-3.5">
              <strong className="text-xs font-bold">配置检查清单</strong>
              <div className="mt-2 grid gap-2">
                <div className="rounded border border-line px-2.5 py-2 text-xs text-ink700">角色文件 {roles.filter((role) => role.content).length} / 4</div>
                <div className="rounded border border-line px-2.5 py-2 text-xs text-ink700">模型绑定 {binding ? '正常' : '待配置'}</div>
                <div className="rounded border border-line px-2.5 py-2 text-xs text-ink700">Skill {skillIds.length} 个</div>
                <div className="rounded border border-line px-2.5 py-2 text-xs text-ink700">知识库 {kbBindings.length} 个</div>
              </div>
            </div>
          </div>
        ) : null}

        {tab === 'roles' ? (
          <div className="grid gap-4 p-5 xl:grid-cols-[180px_minmax(0,1fr)_260px]">
            <div className="grid content-start gap-1.5">
              {roleTypes.map((type) => <button key={type} className={`min-h-9 rounded border px-3 text-left text-xs font-semibold ${currentRole === type ? 'border-brand bg-brand-soft text-brand' : 'border-line bg-white text-ink700'}`} onClick={() => selectRole(type)}>{type}</button>)}
            </div>
            <div className="grid gap-2.5">
              <textarea className="app-textarea min-h-[280px] font-mono" value={roleContent} onChange={(event) => setRoleContent(event.target.value)} />
              <div className="flex gap-2"><button className="app-primary" onClick={() => void saveRole().catch((err) => setError(err instanceof Error ? err.message : '保存失败'))}>保存并生成版本</button><button className="app-ghost" onClick={() => window.alert(roleContent || '暂无内容')}>预览 Markdown</button></div>
            </div>
            <div className="grid content-start gap-2">
              <strong className="text-xs text-ink">版本历史</strong>
              {versions.map((version) => <button key={version.id} className="rounded border border-line p-2.5 text-left text-[11px] text-ink600" onClick={() => void restoreVersion(version.id)}>v{version.version_number} · {new Date(version.created_at).toLocaleString()}<span className="block text-muted">{version.author} · {version.note}</span></button>)}
            </div>
          </div>
        ) : null}

        {tab === 'model' ? (
          <div className="grid gap-4 p-5 xl:grid-cols-[minmax(0,3fr)_280px]">
            <div className="grid gap-3.5">
              <div className="grid gap-3 md:grid-cols-2">
                <Field label="供应商"><select className="app-select" value={provider} onChange={(event) => { const next = event.target.value as 'ARK' | 'OpenAI'; setProvider(next); const first = llmModels.find((item) => item.provider === next); setModelId(first ? String(first.id) : ''); }}>{['ARK', 'OpenAI'].map((item) => <option key={item}>{item}</option>)}</select></Field>
                <Field label="模型"><select className="app-select" value={modelId} onChange={(event) => { setModelId(event.target.value); setModelMessage(''); }}>{providerModels.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>
              </div>
              <div className="grid gap-3 md:grid-cols-3">
                <Field label="temperature"><input className="app-input" value={temperature} onChange={(event) => setTemperature(event.target.value)} /></Field>
                <Field label="max_tokens"><input className="app-input" value={maxTokens} onChange={(event) => setMaxTokens(event.target.value)} /></Field>
                <Field label="top_p"><input className="app-input" value={topP} onChange={(event) => setTopP(event.target.value)} /></Field>
              </div>
              {!providerModels.length ? <p className="rounded border border-warning/30 bg-warningBg px-3 py-2 text-xs text-warning">当前供应商没有 LLM 模型，Embedding-only 配置不能用于 Agent 推理。</p> : null}
              {modelMessage ? <p className="rounded border border-success/30 bg-successBg px-3 py-2 text-xs text-success">{modelMessage}</p> : null}
              <div className="flex gap-2"><button className="app-primary" disabled={modelSaving || !selectedModel} onClick={() => void saveModel()}>{modelSaving ? '保存中…' : '保存模型配置'}</button><button className="app-ghost" disabled={!selectedModel || modelSaving} onClick={() => selectedModel ? void api(`/api/models/${selectedModel.id}/test`, { method: 'POST' }).then(() => window.alert('连接成功')).catch((err) => setError(err instanceof Error ? err.message : String(err))) : undefined}>连接测试</button></div>
            </div>
            <div className="app-card grid content-start gap-2.5 p-4">
              <strong className="text-[11px] text-muted">当前绑定</strong>
              <div className="text-lg font-semibold text-ink">{currentModel ? `${currentModel.provider} ${currentModel.name}` : '未绑定'}</div>
              <div className="text-xs text-ink600">temperature {binding?.temperature ?? temperature} · max_tokens {binding?.max_tokens ?? maxTokens} · top_p {binding?.top_p ?? topP}</div>
              <div className="text-xs text-ink600">Embedding：{currentModel?.embedding_model || '未配置'}</div>
              <div className="flex flex-wrap gap-1.5"><StatusPill status={currentModel?.status ?? 'inactive'} /><span className="pill pill-info">{currentModel?.api_key_masked ?? '—'}</span></div>
            </div>
          </div>
        ) : null}

        {tab === 'skills' ? (
          <div className="p-5">
            <div className="mb-3 flex items-center gap-3 rounded border border-line p-3"><strong className="text-xs">Skill 绑定</strong><span className="text-[11px] text-muted">{skillIds.length} 个</span><button className="app-primary ml-auto" onClick={() => void saveSkills().catch((err) => setError(err instanceof Error ? err.message : String(err)))}>保存绑定</button></div>
            <div className="overflow-x-auto"><table className="w-full text-[13px]"><thead><tr className="text-left text-[11px] text-muted"><th className="py-2">选择</th><th>Skill</th><th>版本</th><th>状态</th></tr></thead><tbody>
              {skills.map((skill) => <tr key={skill.id} className="border-b border-lineSoft"><td className="py-2"><input type="checkbox" checked={skillIds.includes(skill.id)} onChange={(event) => setSkillIds((prev) => event.target.checked ? [...prev, skill.id] : prev.filter((item) => item !== skill.id))} /></td><td className="py-2 font-semibold">{skill.name}<div className="text-[11px] text-muted">{skill.description}</div></td><td>{skill.version}</td><td><StatusPill status={skill.status} /></td></tr>)}
            </tbody></table></div>
          </div>
        ) : null}

        {tab === 'kb' ? (
          <div className="p-5">
            <div className="mb-3 flex items-center gap-3 rounded border border-line p-3"><strong className="text-xs">知识库绑定</strong><span className="text-[11px] text-muted">{kbBindings.length} 个</span><button className="app-primary ml-auto" onClick={() => void saveKbBindings().catch((err) => setError(err instanceof Error ? err.message : String(err)))}>保存绑定</button></div>
            <div className="grid gap-3 lg:grid-cols-2">{bases.map((base) => {
              const index = kbBindings.findIndex((item) => item.knowledge_base_id === base.id);
              const bound = index >= 0;
              return <div key={base.id} className="app-card grid gap-2 p-3.5">
                <div className="flex items-center justify-between gap-2"><strong className="text-sm">{base.name}</strong><StatusPill status={bound ? 'enabled' : 'disabled'} /></div>
                <div className="grid grid-cols-[80px_1fr] items-center gap-2 text-[11px] text-muted">Top-K<input className="app-input" value={bound ? String(kbBindings[index].top_k) : '5'} onChange={(event) => { const value = event.target.value; setKbBindings((prev) => { if (!bound) return [...prev, { knowledge_base_id: base.id, top_k: Number(value), score_threshold: 0.1, status: 'enabled' }]; const next = [...prev]; next[index] = { ...next[index], top_k: Number(value) }; return next; }); }} /></div>
                <div className="grid grid-cols-[80px_1fr] items-center gap-2 text-[11px] text-muted">阈值<input className="app-input" value={bound ? String(kbBindings[index].score_threshold) : '0.1'} onChange={(event) => { const value = event.target.value; setKbBindings((prev) => { if (!bound) return [...prev, { knowledge_base_id: base.id, top_k: 5, score_threshold: Number(value), status: 'enabled' }]; const next = [...prev]; next[index] = { ...next[index], score_threshold: Number(value) }; return next; }); }} /></div>
                <button className={bound ? 'app-ghost' : 'app-primary'} onClick={() => setKbBindings((prev) => bound ? prev.filter((_, itemIndex) => itemIndex !== index) : [...prev, { knowledge_base_id: base.id, top_k: 5, score_threshold: 0.1, status: 'enabled' }])}>{bound ? '解绑' : '绑定'}</button>
              </div>;
            })}</div>
          </div>
        ) : null}

        {tab === 'memory' ? (
          <div className="grid gap-4 p-5 xl:grid-cols-[minmax(0,2fr)_280px]">
            <div>
              <table className="w-full text-[13px]"><thead><tr className="text-left text-[11px] text-muted"><th className="py-2">内容</th><th>作用域</th><th>来源</th></tr></thead><tbody>
                {memories.map((memory) => <tr key={memory.id} className="border-b border-lineSoft"><td className="py-2">{memory.content}</td><td>{memory.scope}</td><td className="text-muted">{memory.source}</td></tr>)}
              </tbody></table>
            </div>
            <div className="grid content-start gap-2.5"><strong className="text-xs">手动写入</strong><textarea className="app-textarea" rows={4} value={memoryInput} onChange={(event) => setMemoryInput(event.target.value)} /><button className="app-primary" onClick={() => void writeMemory().catch((err) => setError(err instanceof Error ? err.message : String(err)))}>写入</button><button className="app-danger" onClick={() => void clearMemory().catch((err) => setError(err instanceof Error ? err.message : String(err)))}>清理 Agent 级记忆</button></div>
          </div>
        ) : null}

        {tab === 'feishu' ? (
          <div className="grid gap-3 p-5 md:grid-cols-2">
            {bots.map((bot) => <div key={bot.id} className="app-card grid gap-2 p-4"><div className="flex items-center justify-between"><strong>{bot.name}</strong><StatusPill status={bot.status} /></div><code className="text-[10px] text-muted">{bot.app_id}</code><div className="text-xs text-ink600">{bot.mode}</div><button className={bot.agent_id === agentId ? 'app-danger' : 'app-primary'} onClick={() => void bindBot(bot.agent_id === agentId ? null : bot.id).catch((err) => setError(err instanceof Error ? err.message : String(err)))}>{bot.agent_id === agentId ? '解绑' : '绑定到当前 Agent'}</button></div>)}
          </div>
        ) : null}
      </Card>
    </div>
  );
}

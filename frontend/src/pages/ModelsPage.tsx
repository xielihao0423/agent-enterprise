import { useCallback, useEffect, useState } from 'react';
import { Cpu, Plus, RefreshCw, ScanSearch, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import type { ModelCapability, ModelConfig, Page } from '../types';
import { Empty, ErrorText, Field, Modal, PageHeader, Panel, StatusPill } from '../components/ui';

type TestKind = 'test' | 'test-embedding';

export default function ModelsPage() {
  const [models, setModels] = useState<ModelConfig[]>([]);
  const [provider, setProvider] = useState<'ARK' | 'OpenAI'>('ARK');
  const [capabilities, setCapabilities] = useState<ModelCapability[]>(['llm']);
  const [name, setName] = useState('');
  const [modelName, setModelName] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  const [embeddingModel, setEmbeddingModel] = useState('');
  const [error, setError] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [testingKey, setTestingKey] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [testResults, setTestResults] = useState<Record<string, { success: boolean; latency_ms: number }>>({});

  const load = useCallback(async () => {
    try { setModels((await api<Page<ModelConfig>>('/api/models?page_size=100')).items); }
    catch (err) { setError(err instanceof Error ? err.message : '加载失败'); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const hasCapability = (model: ModelConfig, capability: ModelCapability) => model.capabilities.includes(capability);
  function toggleCapability(capability: ModelCapability) {
    setCapabilities((previous) => previous.includes(capability)
      ? previous.filter((item) => item !== capability)
      : [...previous, capability]);
  }

  async function create() {
    setError('');
    if (!capabilities.length) { setError('请至少选择 LLM 或 Embedding 中的一种用途'); return; }
    try {
      await api('/api/models', { method: 'POST', body: JSON.stringify({ provider, name, model_name: modelName, api_key: apiKey, base_url: baseUrl, embedding_model: embeddingModel, capabilities }) });
      setCreateOpen(false);
      setName(''); setModelName(''); setApiKey(''); setBaseUrl(''); setEmbeddingModel(''); setCapabilities(['llm']);
      await load();
    } catch (err) { setError(err instanceof Error ? err.message : '创建失败'); }
  }

  async function test(model: ModelConfig, kind: TestKind) {
    const key = `${model.id}:${kind}`;
    setTestingKey(key);
    setError('');
    try {
      const result = await api<{ success: boolean; latency_ms: number }>(`/api/models/${model.id}/${kind}`, { method: 'POST' });
      setTestResults((previous) => ({ ...previous, [key]: result }));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : '测试失败');
    } finally {
      setTestingKey(null);
    }
  }

  async function remove(model: ModelConfig) {
    if (!window.confirm(`确认删除模型 ${model.name}？已被 Agent 或知识库关联的模型无法删除。`)) return;
    setDeletingId(model.id);
    setError('');
    try { await api(`/api/models/${model.id}`, { method: 'DELETE' }); await load(); }
    catch (err) { setError(err instanceof Error ? err.message : '删除失败'); }
    finally { setDeletingId(null); }
  }

  const testButton = (model: ModelConfig, kind: TestKind) => {
    const key = `${model.id}:${kind}`;
    const running = testingKey === key;
    const result = testResults[key];
    return (
      <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" disabled={running} onClick={() => void test(model, kind)}>
        {kind === 'test' ? <Cpu size={12} /> : <ScanSearch size={12} />}
        {running ? '测试中…' : kind === 'test' ? 'LLM 测试' : 'Embedding 测试'}
        {result ? <span className={`ml-1 ${result.success ? 'text-success' : 'text-danger'}`}>{result.latency_ms}ms</span> : null}
      </button>
    );
  };

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="构建 / 模型" title="模型配置" description="LLM 与 Embedding 可分别配置，也可共用同一个凭据。" actions={<>
        <button className="app-ghost" onClick={() => void load()}><RefreshCw size={14} />刷新</button>
        <button className="app-primary" onClick={() => { setError(''); setCreateOpen(true); }}><Plus size={14} />添加模型</button>
      </>} />
      <ErrorText error={error} />
      <Panel title="模型配置">
        {models.length ? (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {models.map((model) => (
              <article key={model.id} className="rounded-card border border-line p-3">
                <div className="flex justify-between"><strong className="inline-flex items-center gap-1.5"><Cpu size={14} />{model.provider} · {model.name}</strong><StatusPill status={model.status} /></div>
                <dl className="mt-2 space-y-1 text-xs text-muted">
                  <div>LLM：{model.model_name || '未配置'}</div>
                  <div>Embedding：{model.embedding_model || '未配置'}</div>
                  <div className="font-mono">API Key：{model.api_key_masked}</div>
                  <div className="font-mono">{model.base_url || '默认 Base URL'}</div>
                </dl>
                <div className="mt-3 flex flex-wrap gap-2">
                  {hasCapability(model, 'llm') ? testButton(model, 'test') : null}
                  {hasCapability(model, 'embedding') ? testButton(model, 'test-embedding') : null}
                  <button className="app-danger !min-h-[26px] !px-2 !text-[11px]" disabled={deletingId === model.id} onClick={() => void remove(model)}><Trash2 size={12} />{deletingId === model.id ? '删除中…' : '删除'}</button>
                </div>
              </article>
            ))}
          </div>
        ) : <div className="p-4"><Empty title="暂无模型" description="可以单独添加 LLM、单独添加 Embedding，或添加同时具备两种能力的模型。" action={<button className="app-primary" onClick={() => setCreateOpen(true)}><Plus size={14} />添加模型</button>} /></div>}
      </Panel>

      {createOpen ? (
        <Modal title="添加模型" subtitle="LLM 与 Embedding 可独立或组合配置。" onClose={() => setCreateOpen(false)} width="max-w-xl" footer={<>
          <button className="app-ghost" onClick={() => setCreateOpen(false)}>取消</button>
          <button className="app-primary" disabled={!name.trim() || !apiKey.trim() || !capabilities.length} onClick={() => void create()}>添加</button>
        </>}>
          <div className="grid gap-3">
            <Field label="供应商"><select className="app-select" value={provider} onChange={(e) => setProvider(e.target.value as 'ARK' | 'OpenAI')}><option value="ARK">ARK</option><option value="OpenAI">OpenAI</option></select></Field>
            <div className="grid gap-2">
              <span className="text-[11px] font-semibold text-ink600">用途（可多选）</span>
              <div className="flex flex-wrap gap-2">
                <label className="inline-flex items-center gap-1.5 text-xs"><input type="checkbox" checked={capabilities.includes('llm')} onChange={() => toggleCapability('llm')} />LLM</label>
                <label className="inline-flex items-center gap-1.5 text-xs"><input type="checkbox" checked={capabilities.includes('embedding')} onChange={() => toggleCapability('embedding')} />Embedding</label>
              </div>
            </div>
            <Field label="配置名称"><input className="app-input" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
            {capabilities.includes('llm') ? <Field label="LLM 模型 ID"><input className="app-input" value={modelName} onChange={(e) => setModelName(e.target.value)} required placeholder="例如 doubao-seed-1-6 / gpt-4o" /></Field> : null}
            {capabilities.includes('embedding') ? <Field label="Embedding 模型"><input className="app-input" value={embeddingModel} onChange={(e) => setEmbeddingModel(e.target.value)} required placeholder="例如 doubao-embedding-large / text-embedding-3-large" /></Field> : null}
            <Field label="API Key"><input className="app-input" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} required /></Field>
            <Field label="Base URL（可选）"><input className="app-input" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} /></Field>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

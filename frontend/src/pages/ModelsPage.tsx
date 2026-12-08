import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { ModelConfig, Page } from '../types';
import { Empty, ErrorText, Field, PageHeader, Panel, StatusPill } from '../components/ui';

type TestKind = 'test' | 'test-embedding';

export default function ModelsPage() {
  const [models, setModels] = useState<ModelConfig[]>([]);
  const [provider, setProvider] = useState<'ARK' | 'OpenAI'>('ARK');
  const [name, setName] = useState('');
  const [modelName, setModelName] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  const [embeddingModel, setEmbeddingModel] = useState('');
  const [error, setError] = useState('');
  const [testingKey, setTestingKey] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [testResults, setTestResults] = useState<Record<string, { success: boolean; latency_ms: number }>>({});

  const load = useCallback(async () => {
    try { setModels((await api<Page<ModelConfig>>('/api/models?page_size=100')).items); }
    catch (err) { setError(err instanceof Error ? err.message : '加载失败'); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    try {
      await api('/api/models', { method: 'POST', body: JSON.stringify({ provider, name, model_name: modelName, api_key: apiKey, base_url: baseUrl, embedding_model: embeddingModel }) });
      setName(''); setModelName(''); setApiKey(''); setBaseUrl(''); setEmbeddingModel('');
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
        {running ? '测试中…' : kind === 'test' ? '连接测试' : 'Embedding 测试'}
        {result ? <span className={`ml-1 ${result.success ? 'text-success' : 'text-danger'}`}>{result.latency_ms}ms</span> : null}
      </button>
    );
  };

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="构建 / 模型" title="模型配置" description="管理 ARK 与 OpenAI 模型，并绑定 Agent 参数。" />
      <ErrorText error={error} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title="模型配置">
          {models.length ? (
            <div className="grid gap-3 md:grid-cols-2">
              {models.map((model) => (
                <article key={model.id} className="rounded-card border border-line p-3">
                  <div className="flex justify-between"><strong>{model.provider} · {model.name}</strong><StatusPill status={model.status} /></div>
                  <dl className="mt-2 space-y-1 text-xs text-muted">
                    <div>模型：{model.model_name}</div>
                    <div>Embedding：{model.embedding_model || '未配置'}</div>
                    <div className="font-mono">API Key：{model.api_key_masked}</div>
                    <div className="font-mono">{model.base_url || '默认 Base URL'}</div>
                  </dl>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {testButton(model, 'test')}
                    {testButton(model, 'test-embedding')}
                    <button className="app-danger !min-h-[26px] !px-2 !text-[11px]" disabled={deletingId === model.id} onClick={() => void remove(model)}>{deletingId === model.id ? '删除中…' : '删除'}</button>
                  </div>
                </article>
              ))}
            </div>
          ) : <Empty title="暂无模型" description="添加 ARK 或 OpenAI 模型后绑定 Agent。" />}
        </Panel>
        <Panel title="添加模型">
          <form className="grid gap-3" onSubmit={create}>
            <Field label="供应商"><select className="app-select" value={provider} onChange={(e) => setProvider(e.target.value as 'ARK' | 'OpenAI')}><option value="ARK">ARK</option><option value="OpenAI">OpenAI</option></select></Field>
            <Field label="名称"><input className="app-input" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
            <Field label="模型 ID"><input className="app-input" value={modelName} onChange={(e) => setModelName(e.target.value)} required /></Field>
            <Field label="API Key"><input className="app-input" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} required /></Field>
            <Field label="Base URL（可选）"><input className="app-input" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} /></Field>
            <Field label="Embedding 模型（必填，独立配置）"><input className="app-input" value={embeddingModel} onChange={(e) => setEmbeddingModel(e.target.value)} required placeholder="doubao-embedding-large / text-embedding-3-large" /></Field>
            <button className="app-primary w-full">添加</button>
          </form>
        </Panel>
      </div>
    </div>
  );
}

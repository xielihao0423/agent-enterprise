import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { Agent, KnowledgeBase, KnowledgeDocument, Page, SearchResult } from '../types';
import { Empty, ErrorText, Field, Panel, StatusPill } from '../components/ui';

export default function KnowledgePage() {
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [selectedBase, setSelectedBase] = useState('');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [agentId, setAgentId] = useState('');
  const [topK, setTopK] = useState('5');
  const [threshold, setThreshold] = useState('0.1');
  const [error, setError] = useState('');

  const loadBases = useCallback(async () => {
    const data = (await api<Page<KnowledgeBase>>('/api/knowledge-bases?page_size=100')).items;
    setBases(data);
    if (data.length && !selectedBase) setSelectedBase(String(data[0].id));
  }, [selectedBase]);
  const loadAgents = useCallback(async () => {
    setAgents((await api<Page<Agent>>('/api/agents?page_size=100')).items);
  }, []);
  useEffect(() => { void loadBases().catch(() => undefined); void loadAgents().catch(() => undefined); }, [loadBases, loadAgents]);

  useEffect(() => {
    if (!selectedBase) return;
    void api<Page<KnowledgeDocument>>(`/api/knowledge-bases/${selectedBase}/documents?page_size=100`).then((data) => setDocuments(data.items)).catch(() => undefined);
  }, [selectedBase]);

  async function createBase(event: React.FormEvent) {
    event.preventDefault();
    await api('/api/knowledge-bases', { method: 'POST', body: JSON.stringify({ name, description, embedding_mode: 'local_hash' }) });
    setName(''); setDescription(''); await loadBases();
  }

  async function upload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !selectedBase) return;
    const form = new FormData();
    form.append('file', file);
    await api(`/api/knowledge-bases/${selectedBase}/documents`, { method: 'POST', body: form });
    const data = await api<Page<KnowledgeDocument>>(`/api/knowledge-bases/${selectedBase}/documents?page_size=100`);
    setDocuments(data.items);
  }

  async function search() {
    const data = await api<SearchResult[]>(`/api/knowledge-bases/${selectedBase}/search`, { method: 'POST', body: JSON.stringify({ query, top_k: Number(topK), score_threshold: Number(threshold) }) });
    setResults(data);
  }
  async function rebuild() { await api(`/api/knowledge-bases/${selectedBase}/rebuild`, { method: 'POST' }); }
  async function bind() {
    await api(`/api/agents/${agentId}/kb-bindings`, { method: 'PUT', body: JSON.stringify({ bindings: [{ knowledge_base_id: Number(selectedBase), top_k: Number(topK), score_threshold: Number(threshold), status: 'enabled' }] }) });
    window.alert('知识库绑定已保存');
  }

  return (
    <div className="space-y-6">
      <Panel title="知识库">
        <ErrorText error={error} />
        <div className="mb-4 flex flex-wrap gap-2">{bases.map((base) => <button key={base.id} className={String(base.id) === selectedBase ? 'app-primary' : 'app-ghost'} onClick={() => setSelectedBase(String(base.id))}>{base.name}</button>)}</div>
        {selectedBase ? (
          <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
            <div className="space-y-3">
              <Field label="上传文档"><input className="app-input" type="file" accept=".pdf,.docx,.txt,.md,.csv" onChange={(event) => void upload(event).catch((err) => setError(err instanceof Error ? err.message : '上传失败'))} /></Field>
              {documents.length ? (
                <table className="w-full text-left text-sm"><thead><tr><th>文件</th><th>状态</th><th>分块</th></tr></thead><tbody>
                  {documents.map((doc) => <tr key={doc.id} className="border-t" style={{ borderColor: 'var(--brand-color-border)' }}><td className="py-2">{doc.filename}{doc.error ? <div className="text-xs text-red-600">{doc.error}</div> : null}</td><td><StatusPill status={doc.status} /></td><td>{doc.chunk_count}</td></tr>)}
                </tbody></table>
              ) : <Empty title="暂无文档" description="上传 PDF/DOCX/TXT/MD/CSV 后自动解析分块。" />}
            </div>
            <div className="space-y-3">
              <button className="app-ghost w-full" onClick={() => void rebuild().catch((err) => setError(err instanceof Error ? err.message : '重建失败'))}>重建索引</button>
              <Field label="试检索"><input className="app-input" value={query} onChange={(e) => setQuery(e.target.value)} /></Field>
              <div className="flex gap-2"><input className="app-input" value={topK} onChange={(e) => setTopK(e.target.value)} aria-label="Top K" /><input className="app-input" value={threshold} onChange={(e) => setThreshold(e.target.value)} aria-label="阈值" /></div>
              <button className="app-primary w-full" onClick={() => void search().catch((err) => setError(err instanceof Error ? err.message : '检索失败'))}>执行混合检索</button>
              <Field label="Agent 绑定"><select className="app-select" value={agentId} onChange={(e) => setAgentId(e.target.value)}>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></Field>
              <button className="app-ghost w-full" onClick={() => void bind().catch((err) => setError(err instanceof Error ? err.message : '绑定失败'))}>保存 Agent 绑定</button>
            </div>
          </div>
        ) : <Empty title="暂无知识库" description="创建知识库后上传文档。" />}
      </Panel>
      <Panel title="检索结果">
        {results.length ? <ul className="space-y-3">{results.map((result) => <li key={result.chunk_id} className="rounded border p-3" style={{ borderColor: 'var(--brand-color-border)' }}><div className="flex justify-between text-xs text-muted"><span>{result.filename}</span><span>score {result.score.toFixed(3)}</span></div><p className="mt-1 text-sm">{result.content}</p></li>)}</ul> : <Empty title="暂无检索结果" />}
      </Panel>
      <Panel title="创建知识库">
        <form className="grid gap-3 md:grid-cols-2" onSubmit={createBase}>
          <Field label="名称"><input className="app-input" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
          <Field label="描述"><input className="app-input" value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
          <button className="app-primary md:col-span-2">创建</button>
        </form>
      </Panel>
    </div>
  );
}

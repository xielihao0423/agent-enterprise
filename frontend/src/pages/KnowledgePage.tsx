import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import type { KnowledgeBase, KnowledgeDocument, ModelConfig, Page, SearchResult } from '../types';
import { Card, Empty, ErrorText, Field, Modal, PageHeader, Spinner, StatusPill, formatSize } from '../components/ui';

export default function KnowledgePage() {
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [models, setModels] = useState<ModelConfig[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [embeddingOpen, setEmbeddingOpen] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [query, setQuery] = useState('');
  const [topK, setTopK] = useState('8');
  const [threshold, setThreshold] = useState('0.72');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [embeddingMode, setEmbeddingMode] = useState('local_hash');
  const [embeddingModelId, setEmbeddingModelId] = useState('');
  const fileRef = useRef<HTMLInputElement | null>(null);
  const current = bases.find((item) => item.id === selected) ?? null;

  const loadBases = useCallback(async () => {
    const data = await api<Page<KnowledgeBase>>('/api/knowledge-bases?page_size=100');
    setBases(data.items);
    setSelected((previous) => previous ?? data.items[0]?.id ?? null);
  }, []);

  const loadDocuments = useCallback(async (id: number) => {
    const data = await api<Page<KnowledgeDocument>>(`/api/knowledge-bases/${id}/documents?page_size=100`);
    setDocuments(data.items);
  }, []);

  useEffect(() => {
    void Promise.all([loadBases(), api<Page<ModelConfig>>('/api/models?page_size=100').then((data) => setModels(data.items))])
      .catch((err) => setError(err instanceof Error ? err.message : '加载失败'))
      .finally(() => setLoading(false));
  }, [loadBases]);

  useEffect(() => { if (selected) void loadDocuments(selected).catch((err) => setError(err instanceof Error ? err.message : String(err))); }, [selected, loadDocuments]);

  async function create(event?: React.FormEvent) {
    event?.preventDefault();
    try {
      const created = await api<KnowledgeBase>('/api/knowledge-bases', { method: 'POST', body: JSON.stringify({ name, description, embedding_mode: 'local_hash' }) });
      setCreateOpen(false); setName(''); setDescription(''); await loadBases(); setSelected(created.id);
    } catch (err) { setError(err instanceof Error ? err.message : '创建失败'); }
  }

  async function upload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !selected) return;
    const form = new FormData(); form.append('file', file);
    try { await api(`/api/knowledge-bases/${selected}/documents`, { method: 'POST', body: form }); await loadDocuments(selected); }
    catch (err) { setError(err instanceof Error ? err.message : '上传失败'); }
    finally { if (fileRef.current) fileRef.current.value = ''; }
  }

  async function search() {
    if (!selected) return;
    try { setResults(await api<SearchResult[]>(`/api/knowledge-bases/${selected}/search`, { method: 'POST', body: JSON.stringify({ query, top_k: Number(topK), score_threshold: Number(threshold) }) })); }
    catch (err) { setError(err instanceof Error ? err.message : '检索失败'); }
  }

  async function rebuild() {
    if (!selected) return;
    try { await api(`/api/knowledge-bases/${selected}/rebuild`, { method: 'POST' }); await loadDocuments(selected); }
    catch (err) { setError(err instanceof Error ? err.message : '重建失败'); }
  }

  async function removeDocument(id: number) {
    if (!selected) return;
    await api(`/api/knowledge-bases/${selected}/documents/${id}`, { method: 'DELETE' }); await loadDocuments(selected);
  }

  async function removeBase() {
    if (!selected || !window.confirm('确认删除当前知识库？')) return;
    await api(`/api/knowledge-bases/${selected}`, { method: 'DELETE' }); setSelected(null); setDocuments([]); await loadBases();
  }

  async function saveEmbedding() {
    if (!selected) return;
    await api(`/api/knowledge-bases/${selected}`, { method: 'PUT', body: JSON.stringify({ embedding_mode: embeddingMode, embedding_model_id: embeddingModelId ? Number(embeddingModelId) : null }) });
    setEmbeddingOpen(false); await loadBases();
  }

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="构建 / 知识库" title="知识库管理" description="文档上传、解析、索引与混合检索。"
        actions={<>
          <button className="app-ghost" onClick={() => fileRef.current?.click()}>上传文档</button>
          <button className="app-primary" onClick={() => setCreateOpen(true)}>新建知识库</button>
        </>} />
      <input ref={fileRef} className="hidden" type="file" accept=".pdf,.docx,.txt,.md,.csv" onChange={(event) => void upload(event)} />
      <ErrorText error={error} />
      {loading ? <Spinner /> : !bases.length ? <Empty title="暂无知识库" description="创建第一个知识库后，可上传 PDF / DOCX / TXT / MD / CSV 文档。" action={<button className="app-primary" onClick={() => setCreateOpen(true)}>新建知识库</button>} /> : (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,3fr)]">
          <div className="grid content-start gap-2.5">
            {bases.map((base) => <button key={base.id} className={`grid gap-1.5 rounded-card border p-3 text-left transition ${base.id === selected ? 'border-brand bg-brand-soft shadow-card' : 'border-line bg-white'}`} onClick={() => setSelected(base.id)}>
              <strong className="text-[13px]">{base.name}</strong>
              <span className="text-[11px] text-muted">{base.description || '暂无描述'}</span>
              <span className={`pill ${base.embedding_mode === 'api' ? 'pill-info' : 'pill-neutral'}`}>{base.embedding_mode === 'api' ? 'API 向量' : '本地哈希'}</span>
            </button>)}
          </div>
          {current ? <Card>
            <header className="flex flex-wrap items-start justify-between gap-3 border-b border-lineSoft px-4 py-4">
              <div><strong className="text-base">{current.name}</strong><p className="mt-1 text-xs text-ink600">{current.description}</p><p className="mt-1 text-[10px] text-muted">下次索引：{current.embedding_mode === 'api' ? models.find((item) => item.id === current.embedding_model_id)?.embedding_model ?? 'API 模型' : '本地哈希'}</p></div>
              <div className="flex flex-wrap gap-1.5">
                <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" onClick={() => setSearchOpen(true)}>试检索</button>
                <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" onClick={() => fileRef.current?.click()}>上传文档</button>
                <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" onClick={() => { setEmbeddingMode(current.embedding_mode); setEmbeddingModelId(current.embedding_model_id ? String(current.embedding_model_id) : ''); setEmbeddingOpen(true); }}>Embedding 设置</button>
                <button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" onClick={() => void rebuild()}>重建索引</button>
                <button className="app-danger !min-h-[26px] !px-2 !text-[11px]" onClick={() => void removeBase()}>删除</button>
              </div>
            </header>
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]"><thead><tr className="bg-canvas text-left text-[11px] text-muted"><th className="px-4 py-2.5">文档</th><th>状态</th><th>向量</th><th>分块</th><th>大小</th><th>操作</th></tr></thead><tbody>
                {documents.map((document) => <tr key={document.id} className="border-b border-lineSoft hover:bg-canvas">
                  <td className="max-w-[220px] px-4 py-2.5"><div className="truncate font-semibold text-ink">{document.filename}</div>{document.error ? <div className="text-[10px] font-mono text-danger">{document.error}</div> : null}</td>
                  <td className="px-4"><StatusPill status={document.status} /></td><td className="px-4 text-muted">{current.embedding_mode === 'api' ? 'API' : '本地'}</td><td className="px-4">{document.chunk_count}</td><td className="px-4">{formatSize(document.file_size)}</td>
                  <td className="px-4"><button className="app-danger !min-h-[26px] !px-2 !text-[11px]" onClick={() => void removeDocument(document.id)}>删除</button></td>
                </tr>)}
              </tbody></table>
            </div>
          </Card> : null}
        </div>
      )}

      {createOpen ? (
        <Modal title="新建知识库" subtitle="创建后可上传文档并绑定 Agent。" onClose={() => setCreateOpen(false)} width="max-w-xl" footer={<><button className="app-ghost" onClick={() => setCreateOpen(false)}>取消</button><button className="app-primary" onClick={() => void create()}>创建</button></>}>
        <form className="grid gap-3" onSubmit={create}><Field label="名称"><input className="app-input" value={name} onChange={(event) => setName(event.target.value)} required /></Field><Field label="描述"><textarea className="app-textarea" rows={3} value={description} onChange={(event) => setDescription(event.target.value)} /></Field></form>
      </Modal>
      ) : null}

      {searchOpen ? (
        <Modal title="知识库试检索" subtitle="混合检索 = 向量相似度 + 关键词匹配。" onClose={() => setSearchOpen(false)} width="max-w-3xl" footer={<><button className="app-ghost" onClick={() => void search()}>重新检索</button><button className="app-primary" onClick={() => setSearchOpen(false)}>关闭</button></>}>
        <div className="grid gap-3"><Field label="查询"><input className="app-input" value={query} onChange={(event) => setQuery(event.target.value)} /></Field>
          <div className="grid gap-3 md:grid-cols-2"><Field label="Top-K"><input className="app-input" value={topK} onChange={(event) => setTopK(event.target.value)} /></Field><Field label="阈值"><input className="app-input" value={threshold} onChange={(event) => setThreshold(event.target.value)} /></Field></div>
          <div className="rounded border border-lineSoft bg-canvas p-3 text-xs text-ink600">命中 {results.length} 条</div>
          {results.map((result) => <div key={result.chunk_id} className="rounded border border-lineSoft bg-white p-3 text-xs"><div className="flex justify-between text-[10px] text-muted"><span>{result.filename}</span><span>score {result.score.toFixed(3)}</span></div><p className="mt-1">{result.content}</p></div>)}
        </div>
      </Modal>
      ) : null}

      {embeddingOpen ? (
        <Modal title="Embedding 设置" subtitle="供应商与模型联动；保存后旧文档需要重建索引。" onClose={() => setEmbeddingOpen(false)} width="max-w-xl" footer={<><button className="app-ghost" onClick={() => setEmbeddingOpen(false)}>取消</button><button className="app-primary" onClick={() => void saveEmbedding()}>保存</button></>}>
        <div className="grid gap-3"><Field label="模式"><select className="app-select" value={embeddingMode} onChange={(event) => setEmbeddingMode(event.target.value)}><option value="local_hash">本地哈希</option><option value="api">API 向量</option></select></Field><Field label="模型"><select className="app-select" value={embeddingModelId} onChange={(event) => setEmbeddingModelId(event.target.value)}><option value="">未选择</option>{models.map((model) => <option key={model.id} value={model.id}>{model.provider} · {model.embedding_model || model.model_name}</option>)}</select></Field></div>
      </Modal>
      ) : null}
    </div>
  );
}

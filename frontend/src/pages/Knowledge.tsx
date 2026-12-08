import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { useToast } from '../components/Toast'
import { Document, KnowledgeBase } from '../types'
import { Button, Card, EmptyState, Input, Modal, PageHeader, StatusBadge } from '../components/ui'

export default function Knowledge() {
  const toast = useToast()
  const [kbs, setKbs] = useState<KnowledgeBase[]>([])
  const [sel, setSel] = useState<KnowledgeBase | null>(null)
  const [docs, setDocs] = useState<Document[]>([])
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Array<{ filename: string; content: string; score: number }>>([])

  const loadKbs = useCallback(async () => { setKbs((await api.get<{ items: KnowledgeBase[] }>('/knowledge-bases')).items) }, [])
  const loadDocs = useCallback(async (id: string) => { setDocs(await api.get<Document[]>(`/knowledge-bases/${id}/documents`)) }, [])
  useEffect(() => { loadKbs() }, [loadKbs])
  useEffect(() => { if (sel) loadDocs(sel.id) }, [sel, loadDocs])

  const create = async () => { try { await api.post('/knowledge-bases', { name }); setOpen(false); setName(''); loadKbs() } catch (e) { toast('error', (e as Error).message) } }
  const upload = async (f: File) => { if (!sel) return; try { await api.upload(`/knowledge-bases/${sel.id}/documents`, f); setTimeout(() => loadDocs(sel.id), 800); toast('success', '已上传，后台索引中') } catch (e) { toast('error', (e as Error).message) } }
  const del = async (id: string) => { if (!sel) return; try { await api.del(`/knowledge-bases/${sel.id}/documents/${id}`); loadDocs(sel.id) } catch (e) { toast('error', (e as Error).message) } }
  const search = async () => { if (!sel) return; try { const r = await api.post<{ hits: Array<{ filename: string; content: string; score: number }> }>('/knowledge-bases/search', { query: q, kb_ids: [sel.id], top_k: 5, similarity_threshold: 0.1 }); setHits(r.hits) } catch (e) { toast('error', (e as Error).message) } }

  return (
    <div>
      <PageHeader title="知识库" actions={<Button onClick={() => setOpen(true)}>+ 新建知识库</Button>} />
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        <Card className="p-2 lg:col-span-1">{kbs.length === 0 ? <EmptyState text="暂无知识库" /> : kbs.map((k) => (
          <div key={k.id} onClick={() => { setSel(k); setHits([]) }} className={`px-2 py-2 rounded cursor-pointer text-sm ${sel?.id === k.id ? 'bg-brand-50 text-brand-700' : 'hover:bg-gray-50'}`}>{k.name}<div className="text-xs text-gray-400">{k.document_count} 文档</div></div>
        ))}</Card>
        <div className="lg:col-span-3 space-y-4">
          {sel ? (<>
            <Card className="p-4">
              <div className="flex items-center justify-between mb-2"><div className="font-medium">{sel.name}</div>
                <label className="text-sm text-brand-600 cursor-pointer">上传文档<input type="file" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} /></label></div>
              {docs.length === 0 ? <EmptyState text="暂无文档" /> : docs.map((d) => (
                <div key={d.id} className="flex justify-between border-b last:border-0 py-1.5 text-sm"><div>{d.filename} <StatusBadge status={d.status} /> <span className="text-xs text-gray-400">{d.chunk_count} 块 · {d.embedding_backend}</span>{d.error_reason && <div className="text-xs text-red-600">{d.error_reason}</div>}</div><button className="text-red-600" onClick={() => del(d.id)}>删除</button></div>
              ))}
            </Card>
            <Card className="p-4">
              <div className="flex gap-2 mb-2"><Input placeholder="试检索…" value={q} onChange={(e) => setQ(e.target.value)} /><Button onClick={search}>检索</Button></div>
              {hits.map((h, i) => <div key={i} className="text-sm border-b last:border-0 py-1.5"><div className="text-xs text-gray-500">{h.filename} · {h.score}</div><div className="whitespace-pre-wrap">{h.content}</div></div>)}
            </Card>
          </>) : <EmptyState text="选择或新建知识库" />}
        </div>
      </div>
      <Modal open={open} title="新建知识库" onClose={() => setOpen(false)}>
        <Input placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
        <div className="text-right"><Button onClick={create}>创建</Button></div>
      </Modal>
    </div>
  )
}

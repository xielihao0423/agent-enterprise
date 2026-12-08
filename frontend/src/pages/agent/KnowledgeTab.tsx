import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { useToast } from '../../components/Toast'
import { KBBinding, KnowledgeBase } from '../../types'
import { Button, Card, EmptyState } from '../../components/ui'

export default function KnowledgeTab({ agentId }: { agentId: string }) {
  const toast = useToast()
  const [bound, setBound] = useState<KBBinding[]>([])
  const [kbs, setKbs] = useState<KnowledgeBase[]>([])
  const [sel, setSel] = useState('')
  const [topk, setTopk] = useState(3)
  const [thr, setThr] = useState(0.1)

  const load = async () => {
    try { setBound(await api.get<KBBinding[]>(`/agents/${agentId}/knowledge-bases`)); const d = await api.get<{ items: KnowledgeBase[] }>('/knowledge-bases'); setKbs(d.items) }
    catch (e) { toast('error', (e as Error).message) }
  }
  useEffect(() => { load() }, [agentId])  // eslint-disable-line

  const bind = async () => { try { await api.post(`/agents/${agentId}/knowledge-bases`, { kb_id: sel, top_k: topk, similarity_threshold: thr }); load(); setSel('') } catch (e) { toast('error', (e as Error).message) } }
  const unbind = async (id: string) => { try { await api.del(`/agents/${agentId}/knowledge-bases/${id}`); load() } catch (e) { toast('error', (e as Error).message) } }
  const boundIds = new Set(bound.map((b) => b.kb_id))

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-2">
          <select className="border rounded-md px-2 py-1.5 text-sm" value={sel} onChange={(e) => setSel(e.target.value)}>
            <option value="">选择知识库</option>
            {kbs.filter((k) => !boundIds.has(k.id)).map((k) => <option key={k.id} value={k.id}>{k.name}（{k.document_count} 文档）</option>)}
          </select>
          <label className="text-xs text-gray-500">top_k <input type="number" className="border rounded px-1 w-16" value={topk} onChange={(e) => setTopk(Number(e.target.value))} /></label>
          <label className="text-xs text-gray-500">阈值 <input type="number" step="0.05" className="border rounded px-1 w-20" value={thr} onChange={(e) => setThr(Number(e.target.value))} /></label>
          <Button onClick={bind} disabled={!sel}>绑定</Button>
        </div>
      </Card>
      <Card className="p-4">
        <div className="text-sm font-medium mb-2">已绑定知识库</div>
        {bound.length === 0 ? <EmptyState text="尚未绑定知识库（当前对话不会检索知识库）" /> : bound.map((b) => (
          <div key={b.id} className="flex items-center justify-between border-b last:border-0 py-2 text-sm">
            <div>{b.kb_name} · top_k={b.top_k} · 阈值={b.similarity_threshold}</div>
            <button className="text-red-600" onClick={() => unbind(b.kb_id)}>解绑</button>
          </div>
        ))}
      </Card>
    </div>
  )
}

import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useToast } from '../components/Toast'
import { Agent } from '../types'
import { Button, Card, EmptyState, Input, Modal, PageHeader, StatusBadge } from '../components/ui'

export default function Agents() {
  const toast = useToast()
  const [items, setItems] = useState<Agent[]>([])
  const [status, setStatus] = useState('all')
  const [name, setName] = useState('')
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ name: '', description: '' })

  const load = useCallback(async () => {
    const qs = new URLSearchParams({ status, page_size: '100' }); if (name) qs.set('name', name)
    const data = await api.get<{ items: Agent[] }>(`/agents?${qs}`); setItems(data.items)
  }, [status, name])
  useEffect(() => { load().catch((e) => toast('error', (e as Error).message)) }, [load, toast])

  const create = async () => {
    try { await api.post('/agents', form); setCreating(false); setForm({ name: '', description: '' }); toast('success', '已创建'); load() }
    catch (e) { toast('error', (e as Error).message) }
  }
  const act = async (id: string, action: string) => {
    try { await api.patch(`/agents/${id}/status`, { action }); toast('success', '已更新'); load() }
    catch (e) { toast('error', (e as Error).message) }
  }
  const del = async (id: string) => {
    if (!confirm('确认删除（软删除）该 Agent？')) return
    try { await api.del(`/agents/${id}`); toast('success', '已删除'); load() }
    catch (e) { toast('error', (e as Error).message) }
  }
  const dup = async (id: string) => {
    try { await api.post(`/agents/${id}/duplicate`); toast('success', '已复制'); load() }
    catch (e) { toast('error', (e as Error).message) }
  }

  return (
    <div>
      <PageHeader title="Agent 管理" actions={<Button onClick={() => setCreating(true)}>+ 新建 Agent</Button>} />
      <div className="flex gap-2 mb-4">
        <Input placeholder="按名称搜索" value={name} onChange={(e) => setName(e.target.value)} className="max-w-xs" />
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="border rounded-md px-2 text-sm">
          <option value="all">全部（不含已删除）</option><option value="draft">draft</option><option value="active">active</option><option value="inactive">inactive</option><option value="deleted">deleted</option>
        </select>
      </div>
      {items.length === 0 ? <EmptyState text="暂无 Agent" /> : (
        <Card>
          <table className="w-full text-sm">
            <thead><tr className="text-left text-gray-500 border-b"><th className="p-3">名称</th><th>状态</th><th>会话数</th><th className="text-right pr-3">操作</th></tr></thead>
            <tbody>
              {items.map((a) => (
                <tr key={a.id} className="border-b last:border-0">
                  <td className="p-3"><Link to={`/agents/${a.id}`} className="text-brand-600">{a.name}</Link><div className="text-xs text-gray-400">{a.description}</div></td>
                  <td><StatusBadge status={a.status} /></td>
                  <td>{a.sessions_count ?? 0}</td>
                  <td className="text-right pr-3 space-x-2">
                    {a.status !== 'active' && a.status !== 'deleted' && <button className="text-emerald-600" onClick={() => act(a.id, 'activate')}>启用</button>}
                    {a.status === 'active' && <button className="text-amber-600" onClick={() => act(a.id, 'deactivate')}>停用</button>}
                    {a.status === 'deleted' ? <button className="text-gray-600" onClick={() => act(a.id, 'restore')}>恢复</button> : <button className="text-gray-600" onClick={() => dup(a.id)}>复制</button>}
                    {a.status !== 'active' && <button className="text-red-600" onClick={() => del(a.id)}>删除</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <Modal open={creating} title="新建 Agent" onClose={() => setCreating(false)}>
        <Input placeholder="名称" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <Input placeholder="描述" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        <div className="text-right"><Button onClick={create}>创建</Button></div>
      </Modal>
    </div>
  )
}

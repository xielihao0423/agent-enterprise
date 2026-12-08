import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { useToast } from '../components/Toast'
import { Provider } from '../types'
import { Button, Card, Field, Input, Modal, PageHeader, StatusBadge } from '../components/ui'

export default function Models() {
  const toast = useToast()
  const [items, setItems] = useState<Provider[]>([])
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ name: '', provider_type: 'ark', api_key: '', base_url: '', available_models: 'doubao-pro-32k', embedding_models: 'text-embedding-3-small' })
  const load = useCallback(async () => { setItems((await api.get<{ items: Provider[] }>('/model-providers')).items) }, [])
  useEffect(() => { load() }, [load])

  const create = async () => {
    try {
      await api.post('/model-providers', { ...form, available_models: form.available_models.split(',').map((s) => s.trim()).filter(Boolean), embedding_models: form.embedding_models.split(',').map((s) => s.trim()).filter(Boolean) })
      setOpen(false); load(); toast('success', '已创建')
    } catch (e) { toast('error', (e as Error).message) }
  }
  const test = async (id: string) => { try { await api.post(`/model-providers/${id}/test`); toast('success', '连接成功'); load() } catch (e) { toast('error', (e as Error).message); load() } }
  const testEmb = async (id: string) => { try { const r = await api.post<{ success: boolean }>(`/model-providers/${id}/test-embedding`); toast(r.success ? 'success' : 'error', r.success ? 'Embedding 正常' : 'Embedding 失败') } catch (e) { toast('error', (e as Error).message) } }

  return (
    <div>
      <PageHeader title="模型配置" actions={<Button onClick={() => setOpen(true)}>+ 新建供应商</Button>} />
      <div className="grid md:grid-cols-2 gap-4">
        {items.map((p) => (
          <Card key={p.id} className="p-4 space-y-1 text-sm">
            <div className="flex justify-between"><span className="font-medium">{p.name}</span><StatusBadge status={p.status} /></div>
            <div className="text-gray-500">{p.provider_type} · {p.api_key_masked || '未配置 Key'}</div>
            <div className="text-xs text-gray-500">对话：{p.available_models.join(', ') || '-'}</div>
            <div className="text-xs text-gray-500">Embedding：{p.embedding_models.join(', ') || '-'}</div>
            {p.last_error && <div className="text-xs text-red-600">{p.last_error}</div>}
            <div className="space-x-2 pt-1"><button className="text-brand-600" onClick={() => test(p.id)}>测试对话</button><button className="text-brand-600" onClick={() => testEmb(p.id)}>测试 Embedding</button></div>
          </Card>
        ))}
      </div>
      <Modal open={open} title="新建模型供应商" onClose={() => setOpen(false)}>
        <Field label="名称"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="类型"><select className="w-full border rounded px-2 py-1.5 text-sm" value={form.provider_type} onChange={(e) => setForm({ ...form, provider_type: e.target.value })}><option value="ark">ark</option><option value="openai">openai</option></select></Field>
        <Field label="API Key"><Input type="password" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} /></Field>
        <Field label="Base URL（可选）"><Input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} /></Field>
        <Field label="对话模型（逗号分隔）"><Input value={form.available_models} onChange={(e) => setForm({ ...form, available_models: e.target.value })} /></Field>
        <Field label="Embedding 模型（逗号分隔）"><Input value={form.embedding_models} onChange={(e) => setForm({ ...form, embedding_models: e.target.value })} /></Field>
        <div className="text-right"><Button onClick={create}>创建</Button></div>
      </Modal>
    </div>
  )
}

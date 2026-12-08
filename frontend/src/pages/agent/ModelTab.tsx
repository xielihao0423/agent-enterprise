import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { useToast } from '../../components/Toast'
import { AgentDetail, ModelBinding, Provider } from '../../types'
import { Button, Card, Field, Input } from '../../components/ui'

export default function ModelTab({ detail, reload }: { detail: AgentDetail; reload: () => void }) {
  const toast = useToast()
  const [providers, setProviders] = useState<Provider[]>([])
  const [form, setForm] = useState({ provider_id: detail.model?.provider_id || '', model_name: detail.model?.model_name || '', temperature: detail.model?.temperature ?? 0.7, max_tokens: detail.model?.max_tokens ?? 4096, top_p: detail.model?.top_p ?? 0.9 })

  useEffect(() => { api.get<{ items: Provider[] }>('/model-providers').then((d) => setProviders(d.items)) }, [])
  const selected = providers.find((p) => p.id === form.provider_id)
  const save = async () => {
    try { await api.put(`/agents/${detail.id}/model`, form); toast('success', '已绑定'); reload() }
    catch (e) { toast('error', (e as Error).message) }
  }
  return (
    <Card className="p-4 max-w-xl space-y-3">
      <Field label="模型供应商">
        <select className="w-full border rounded-md px-2 py-1.5 text-sm" value={form.provider_id} onChange={(e) => setForm({ ...form, provider_id: e.target.value, model_name: '' })}>
          <option value="">请选择</option>
          {providers.map((p) => <option key={p.id} value={p.id}>{p.name}（{p.provider_type}, {p.status}）</option>)}
        </select>
      </Field>
      <Field label="模型名称">
        <select className="w-full border rounded-md px-2 py-1.5 text-sm" value={form.model_name} onChange={(e) => setForm({ ...form, model_name: e.target.value })}>
          <option value="">请选择</option>
          {(selected?.available_models || []).map((m) => <option key={m} value={m}>{m}</option>)}
        </select>
      </Field>
      <div className="grid grid-cols-3 gap-2">
        <Field label="temperature"><Input type="number" step="0.1" value={form.temperature} onChange={(e) => setForm({ ...form, temperature: Number(e.target.value) })} /></Field>
        <Field label="max_tokens"><Input type="number" value={form.max_tokens} onChange={(e) => setForm({ ...form, max_tokens: Number(e.target.value) })} /></Field>
        <Field label="top_p"><Input type="number" step="0.1" value={form.top_p} onChange={(e) => setForm({ ...form, top_p: Number(e.target.value) })} /></Field>
      </div>
      <div className="text-right"><Button onClick={save} disabled={!form.provider_id || !form.model_name}>保存绑定</Button></div>
    </Card>
  )
}

import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { useToast } from '../components/Toast'
import { Agent, FeishuBot } from '../types'
import { Button, Card, EmptyState, Field, Input, Modal, PageHeader, StatusBadge } from '../components/ui'

export default function Feishu() {
  const toast = useToast()
  const [bots, setBots] = useState<FeishuBot[]>([])
  const [agents, setAgents] = useState<Agent[]>([])
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ name: '', app_id: '', app_secret: '', connection_mode: 'long_polling' })

  const load = useCallback(async () => {
    try { setBots(await api.get<FeishuBot[]>('/feishu-bots')); setAgents((await api.get<{ items: Agent[] }>('/agents?page_size=100')).items) }
    catch (e) { toast('error', (e as Error).message) }
  }, [toast])
  useEffect(() => { load() }, [load])

  const create = async () => { try { await api.post('/feishu-bots', form); setOpen(false); load(); toast('success', '已创建') } catch (e) { toast('error', (e as Error).message) } }
  const bind = async (botId: string, agentId: string) => { try { await api.put(`/feishu-bots/${botId}/agent`, { agent_id: agentId || null }); load() } catch (e) { toast('error', (e as Error).message) } }
  const connect = async (botId: string) => { try { const r = await api.post<{ status: string; last_error: string }>(`/feishu-bots/${botId}/connect`); toast(r.status === 'connected' ? 'success' : 'error', r.last_error || '已连接'); load() } catch (e) { toast('error', (e as Error).message) } }
  const disconnect = async (botId: string) => { try { await api.post(`/feishu-bots/${botId}/disconnect`); load() } catch (e) { toast('error', (e as Error).message) } }
  const del = async (botId: string) => { if (!confirm('删除机器人？')) return; try { await api.del(`/feishu-bots/${botId}`); load() } catch (e) { toast('error', (e as Error).message) } }

  return (
    <div>
      <PageHeader title="飞书机器人" actions={<Button onClick={() => setOpen(true)}>+ 新建机器人</Button>} />
      {bots.length === 0 ? <EmptyState text="暂无机器人" /> : <div className="grid md:grid-cols-2 gap-4">{bots.map((b) => (
        <Card key={b.id} className="p-4 space-y-2 text-sm">
          <div className="flex justify-between"><span className="font-medium">{b.name}</span><StatusBadge status={b.status} /></div>
          <div className="text-xs text-gray-500">app_id: {b.app_id} · secret: {b.app_secret_masked || '-'} · {b.connection_mode}</div>
          <div className="flex items-center gap-2">绑定 Agent：
            <select className="border rounded px-2 py-1 text-xs flex-1" value={b.agent_id || ''} onChange={(e) => bind(b.id, e.target.value)}>
              <option value="">未绑定</option>{agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </div>
          {b.connection_mode === 'webhook' && <div className="text-xs text-gray-500">Webhook: /api/v1/feishu/webhook/{b.id}</div>}
          {b.last_error && <div className="text-xs text-red-600">{b.last_error}</div>}
          <div className="space-x-2 pt-1">
            <button className="text-brand-600" onClick={() => connect(b.id)}>连接</button>
            <button className="text-gray-600" onClick={() => disconnect(b.id)}>断开</button>
            <button className="text-red-600" onClick={() => del(b.id)}>删除</button>
          </div>
        </Card>
      ))}</div>}
      <Modal open={open} title="新建飞书机器人" onClose={() => setOpen(false)}>
        <Field label="名称"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="App ID"><Input value={form.app_id} onChange={(e) => setForm({ ...form, app_id: e.target.value })} /></Field>
        <Field label="App Secret"><Input type="password" value={form.app_secret} onChange={(e) => setForm({ ...form, app_secret: e.target.value })} /></Field>
        <Field label="连接方式"><select className="w-full border rounded px-2 py-1.5 text-sm" value={form.connection_mode} onChange={(e) => setForm({ ...form, connection_mode: e.target.value })}><option value="long_polling">长连接</option><option value="webhook">Webhook</option></select></Field>
        <div className="text-right"><Button onClick={create}>创建</Button></div>
      </Modal>
    </div>
  )
}

import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { useToast } from '../../components/Toast'
import { FeishuBot } from '../../types'
import { Button, Card, EmptyState, StatusBadge } from '../../components/ui'

export default function FeishuTab({ detail }: { detail: { id: string; feishu_bot: { id: string; name: string; status: string } | null } }) {
  const toast = useToast()
  const [bots, setBots] = useState<FeishuBot[]>([])
  const load = async () => { try { setBots(await api.get<FeishuBot[]>('/feishu-bots')) } catch (e) { toast('error', (e as Error).message) } }
  useEffect(() => { load() }, [detail.id])  // eslint-disable-line

  const bind = async (botId: string) => { try { await api.put(`/feishu-bots/${botId}/agent`, { agent_id: detail.id }); toast('success', '已绑定'); load() } catch (e) { toast('error', (e as Error).message) } }
  const unbind = async (botId: string) => { try { await api.put(`/feishu-bots/${botId}/agent`, { agent_id: null }); load() } catch (e) { toast('error', (e as Error).message) } }

  return (
    <Card className="p-4">
      <div className="text-sm font-medium mb-2">飞书机器人绑定（1:1）</div>
      {bots.length === 0 ? <EmptyState text="尚未创建机器人，请前往「飞书机器人」页面创建" /> : bots.map((b) => (
        <div key={b.id} className="flex items-center justify-between border-b last:border-0 py-2 text-sm">
          <div>{b.name} <StatusBadge status={b.status} /> {b.agent_id === detail.id && <span className="text-xs text-emerald-600">已绑定本 Agent</span>}</div>
          {b.agent_id === detail.id ? <button className="text-red-600" onClick={() => unbind(b.id)}>解绑</button>
            : <Button variant="ghost" onClick={() => bind(b.id)} disabled={Boolean(b.agent_id)}>绑定</Button>}
        </div>
      ))}
    </Card>
  )
}

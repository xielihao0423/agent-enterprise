import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { useToast } from '../../components/Toast'
import { Skill, SkillBinding } from '../../types'
import { Button, Card, EmptyState, StatusBadge } from '../../components/ui'

export default function SkillsTab({ agentId }: { agentId: string }) {
  const toast = useToast()
  const [bound, setBound] = useState<SkillBinding[]>([])
  const [all, setAll] = useState<Skill[]>([])

  const load = async () => {
    try {
      setBound(await api.get<SkillBinding[]>(`/agents/${agentId}/skills`))
      const d = await api.get<{ items: Skill[] }>('/skills'); setAll(d.items)
    } catch (e) { toast('error', (e as Error).message) }
  }
  useEffect(() => { load() }, [agentId])  // eslint-disable-line

  const bind = async (id: string) => { try { await api.post(`/agents/${agentId}/skills`, { skill_id: id }); load() } catch (e) { toast('error', (e as Error).message) } }
  const unbind = async (id: string) => { try { await api.del(`/agents/${agentId}/skills/${id}`); load() } catch (e) { toast('error', (e as Error).message) } }
  const toggle = async (id: string, enabled: boolean) => { try { await api.patch(`/agents/${agentId}/skills/${id}`, { enabled }); load() } catch (e) { toast('error', (e as Error).message) } }
  const boundIds = new Set(bound.map((b) => b.skill.id))

  return (
    <div className="grid md:grid-cols-2 gap-4">
      <Card className="p-4">
        <div className="text-sm font-medium mb-2">已绑定技能</div>
        {bound.length === 0 ? <EmptyState text="尚未绑定技能" /> : bound.map((b) => (
          <div key={b.id} className="flex items-center justify-between border-b last:border-0 py-2 text-sm">
            <div><div className="font-medium">{b.skill.name}</div><div className="text-xs text-gray-400">{b.skill.description}</div></div>
            <div className="space-x-2">
              <button className="text-amber-600" onClick={() => toggle(b.skill.id, !b.enabled)}>{b.enabled ? '停用' : '启用'}</button>
              <button className="text-red-600" onClick={() => unbind(b.skill.id)}>解绑</button>
            </div>
          </div>
        ))}
      </Card>
      <Card className="p-4">
        <div className="text-sm font-medium mb-2">技能库</div>
        {all.filter((s) => !boundIds.has(s.id)).map((s) => (
          <div key={s.id} className="flex items-center justify-between border-b last:border-0 py-2 text-sm">
            <div><div className="font-medium">{s.name} <StatusBadge status={s.source.split(':')[0]} /></div><div className="text-xs text-gray-400">{s.description}</div></div>
            <Button variant="ghost" onClick={() => bind(s.id)}>绑定</Button>
          </div>
        ))}
      </Card>
    </div>
  )
}

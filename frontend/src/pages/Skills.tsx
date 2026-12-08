import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { useToast } from '../components/Toast'
import { Skill } from '../types'
import { Badge, Button, Card, EmptyState, PageHeader, Tabs } from '../components/ui'

interface Preset { slug: string; name: string; description: string }
interface Discovered { roots: string[]; skills: Array<{ name: string; description: string; path: string; loadable: boolean; reason: string }> }
interface InstallReq { id: string; agent_id: string; skill_slug: string; skill_url: string; status: string; requested_by: string }

export default function Skills() {
  const toast = useToast()
  const [tab, setTab] = useState('library')
  const [skills, setSkills] = useState<Skill[]>([])
  const [presets, setPresets] = useState<Preset[]>([])
  const [disc, setDisc] = useState<Discovered | null>(null)
  const [reqs, setReqs] = useState<InstallReq[]>([])

  const load = useCallback(async () => {
    try {
      setSkills((await api.get<{ items: Skill[] }>('/skills')).items)
      setPresets((await api.get<{ items: Preset[] }>('/skills/presets')).items)
      setDisc(await api.get<Discovered>('/skills/discovered'))
      setReqs(await api.get<InstallReq[]>('/skills/install-requests'))
    } catch (e) { toast('error', (e as Error).message) }
  }, [toast])
  useEffect(() => { load() }, [load])

  const approve = async (id: string) => { try { await api.post(`/skills/install-requests/${id}/approve`); toast('success', '已通过'); load() } catch (e) { toast('error', (e as Error).message) } }
  const reject = async (id: string) => { try { await api.post(`/skills/install-requests/${id}/reject`, { note: '' }); load() } catch (e) { toast('error', (e as Error).message) } }
  const del = async (id: string) => { try { await api.del(`/skills/${id}`); load() } catch (e) { toast('error', (e as Error).message) } }

  return (
    <div>
      <PageHeader title="Skill 库" />
      <Tabs tabs={[{ key: 'library', label: '平台技能' }, { key: 'presets', label: '预置技能' }, { key: 'discovered', label: '本机扫描' }, { key: 'requests', label: '安装申请' }]} active={tab} onChange={setTab} />
      {tab === 'library' && <Card className="p-4 space-y-2">{skills.map((s) => (
        <div key={s.id} className="flex justify-between border-b last:border-0 py-2 text-sm"><div><div className="font-medium">{s.name} <Badge>{s.source}</Badge> <span className="text-xs text-gray-400">v{s.version}</span></div><div className="text-xs text-gray-400">{s.description}</div></div><button className="text-red-600" onClick={() => del(s.id)}>卸载</button></div>
      ))}</Card>}
      {tab === 'presets' && <div className="grid md:grid-cols-2 gap-3">{presets.map((p) => (<Card key={p.slug} className="p-3 text-sm"><div className="font-medium">{p.name}</div><div className="text-xs text-gray-500">{p.description}</div><div className="text-xs text-gray-400 mt-1">在 Agent 详情 → Skill 中安装</div></Card>))}</div>}
      {tab === 'discovered' && <Card className="p-4">{!disc ? <EmptyState text="扫描中" /> : <>{disc.roots.length === 0 ? <EmptyState text="未配置本机技能目录" /> : disc.skills.map((s) => (
        <div key={s.path} className="flex justify-between border-b last:border-0 py-2 text-sm"><div><div className="font-medium">{s.name} {s.loadable ? <Badge tone="green">可加载</Badge> : <Badge tone="red">{s.reason}</Badge>}</div><div className="text-xs text-gray-400">{s.description}</div></div></div>
      ))}</>}</Card>}
      {tab === 'requests' && <Card className="p-4">{reqs.length === 0 ? <EmptyState text="暂无安装申请" /> : reqs.map((r) => (
        <div key={r.id} className="flex justify-between border-b last:border-0 py-2 text-sm"><div>{r.skill_slug || r.skill_url} <Badge>{r.status}</Badge><div className="text-xs text-gray-400">agent={r.agent_id.slice(0, 8)}</div></div>
          {r.status === 'pending' && <div className="space-x-2"><button className="text-emerald-600" onClick={() => approve(r.id)}>通过</button><button className="text-red-600" onClick={() => reject(r.id)}>拒绝</button></div>}</div>
      ))}</Card>}
    </div>
  )
}

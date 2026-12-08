import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, formatTime } from '../api/client'
import { Agent, Session } from '../types'
import { Card, EmptyState, PageHeader, StatusBadge } from '../components/ui'

export default function Sessions() {
  const [agents, setAgents] = useState<Agent[]>([])
  const [agentId, setAgentId] = useState('')
  const [items, setItems] = useState<Session[]>([])
  useEffect(() => { api.get<{ items: Agent[] }>('/agents?page_size=100').then((d) => { setAgents(d.items); if (d.items[0]) setAgentId(d.items[0].id) }) }, [])
  useEffect(() => { if (agentId) api.get<{ items: Session[] }>(`/agents/${agentId}/sessions`).then((d) => setItems(d.items)) }, [agentId])
  return (
    <div>
      <PageHeader title="Session 管理" actions={<select className="border rounded px-2 text-sm" value={agentId} onChange={(e) => setAgentId(e.target.value)}>{agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>} />
      {items.length === 0 ? <EmptyState text="暂无会话" /> : (
        <Card><table className="w-full text-sm"><thead><tr className="text-left text-gray-500 border-b"><th className="p-3">标题</th><th>来源</th><th>状态</th><th>消息</th><th>最近</th></tr></thead>
          <tbody>{items.map((s) => (<tr key={s.id} className="border-b last:border-0"><td className="p-3"><Link className="text-brand-600" to={`/sessions/${s.id}`}>{s.title || s.id.slice(0, 8)}</Link></td><td>{s.source}/{s.chat_type}</td><td><StatusBadge status={s.status} /></td><td>{s.message_count ?? 0}</td><td>{formatTime(s.last_message_at)}</td></tr>))}</tbody>
        </table></Card>
      )}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { Agent } from '../types'
import { Card, EmptyState, PageHeader } from '../components/ui'

export default function Memory() {
  const [agents, setAgents] = useState<Agent[]>([])
  useEffect(() => { api.get<{ items: Agent[] }>('/agents?page_size=100').then((d) => setAgents(d.items)) }, [])
  return (
    <div>
      <PageHeader title="记忆管理" />
      <p className="text-sm text-gray-500 mb-3">记忆按 Agent 隔离，点击进入对应 Agent 的「记忆」Tab 管理作用域与条目。</p>
      {agents.length === 0 ? <EmptyState text="暂无 Agent" /> : <div className="grid md:grid-cols-2 gap-3">{agents.map((a) => (
        <Link key={a.id} to={`/agents/${a.id}`}><Card className="p-3 hover:border-brand-400 text-sm"><div className="font-medium">{a.name}</div><div className="text-xs text-gray-400">{a.description}</div></Card></Link>
      ))}</div>}
    </div>
  )
}

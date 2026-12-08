import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { AgentDetail as AgentDetailT } from '../types'
import { Button, PageHeader, Spinner, Tabs } from '../components/ui'
import OverviewTab from './agent/OverviewTab'
import RoleFilesTab from './agent/RoleFilesTab'
import ModelTab from './agent/ModelTab'
import SkillsTab from './agent/SkillsTab'
import KnowledgeTab from './agent/KnowledgeTab'
import MemoryTab from './agent/MemoryTab'
import FeishuTab from './agent/FeishuTab'

const TABS = [
  { key: 'overview', label: '概览' }, { key: 'role', label: '角色文件' }, { key: 'model', label: '模型' },
  { key: 'skills', label: 'Skill' }, { key: 'kb', label: '知识库' }, { key: 'memory', label: '记忆' }, { key: 'feishu', label: '飞书' },
]

export default function AgentDetail() {
  const { agentId = '' } = useParams()
  const [detail, setDetail] = useState<AgentDetailT | null>(null)
  const [tab, setTab] = useState('overview')
  const load = useCallback(async () => { setDetail(await api.get<AgentDetailT>(`/agents/${agentId}`)) }, [agentId])
  useEffect(() => { load().catch(() => setDetail(null)) }, [load])

  if (!detail) return <Spinner />
  return (
    <div>
      <PageHeader title={`Agent · ${detail.name}`} actions={<Link to="/agents"><Button variant="ghost">返回列表</Button></Link>} />
      <Tabs tabs={TABS} active={tab} onChange={setTab} />
      {tab === 'overview' && <OverviewTab detail={detail} />}
      {tab === 'role' && <RoleFilesTab agentId={agentId} />}
      {tab === 'model' && <ModelTab detail={detail} reload={load} />}
      {tab === 'skills' && <SkillsTab agentId={agentId} />}
      {tab === 'kb' && <KnowledgeTab agentId={agentId} />}
      {tab === 'memory' && <MemoryTab agentId={agentId} />}
      {tab === 'feishu' && <FeishuTab detail={detail} />}
    </div>
  )
}

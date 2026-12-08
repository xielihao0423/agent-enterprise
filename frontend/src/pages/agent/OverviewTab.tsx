import { AgentDetail } from '../../types'
import { Card, StatusBadge } from '../../components/ui'

export default function OverviewTab({ detail }: { detail: AgentDetail }) {
  const rows: Array<[string, string | number]> = [
    ['状态', detail.status], ['会话数', detail.sessions_count ?? 0],
    ['模型', detail.model ? `${detail.model.provider_name} / ${detail.model.model_name}` : '未绑定'],
    ['技能', detail.skills.length], ['知识库', detail.knowledge_bases.length],
    ['记忆', `agent=${detail.memory_config.agent_scope_enabled} user=${detail.memory_config.user_scope_enabled} session=${detail.memory_config.session_scope_enabled}`],
    ['飞书机器人', detail.feishu_bot?.name || '未绑定'],
  ]
  return (
    <Card className="p-4">
      <div className="text-sm font-medium mb-3">{detail.name}</div>
      <div className="text-sm text-gray-600 mb-4">{detail.description || '（无描述）'}</div>
      <dl className="grid grid-cols-2 gap-y-2 text-sm">
        {rows.map(([k, v]) => (<div key={k} className="contents"><dt className="text-gray-500">{k}</dt><dd>{k === '状态' ? <StatusBadge status={String(v)} /> : v}</dd></div>))}
      </dl>
    </Card>
  )
}

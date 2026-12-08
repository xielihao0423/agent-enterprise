import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, formatNumber } from '../api/client'
import { Card, PageHeader, Spinner } from '../components/ui'

interface Overview { agents: Record<string, number>; sessions: Record<string, number>; messages: number; tokens: { input: number; output: number }; errors: number; feishu_bots: Record<string, number> }

export default function Dashboard() {
  const [ov, setOv] = useState<Overview | null>(null)
  useEffect(() => { api.get<Overview>('/metrics/overview').then(setOv).catch(() => setOv(null)) }, [])
  const cards = ov ? [
    { label: 'Agent 总数', value: Object.values(ov.agents).reduce((a, b) => a + b, 0) },
    { label: '活跃 Session', value: ov.sessions.idle || 0 },
    { label: '消息总数', value: ov.messages },
    { label: 'Token（输入/输出）', value: `${formatNumber(ov.tokens.input)} / ${formatNumber(ov.tokens.output)}` },
    { label: '错误数', value: ov.errors },
    { label: '飞书机器人', value: Object.values(ov.feishu_bots).reduce((a, b) => a + b, 0) },
  ] : []
  return (
    <div>
      <PageHeader title="工作台" actions={<Link to="/chat" className="text-sm text-brand-600">进入对话 →</Link>} />
      {!ov ? <Spinner /> : (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          {cards.map((c) => (
            <Card key={c.label} className="p-4">
              <div className="text-xs text-gray-500">{c.label}</div>
              <div className="text-2xl font-semibold mt-1">{c.value}</div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

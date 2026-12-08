import { useEffect, useState } from 'react'
import { api, formatTime } from '../api/client'
import { Card, EmptyState, PageHeader, Tabs } from '../components/ui'

interface AuditLog { id: string; operator: string; action: string; target_type: string; target_id: string; created_at: string }
interface TokenRow { key: string; calls: number; input_tokens: number; output_tokens: number }
interface ErrorRow { error_type: string; count: number }

export default function Audit() {
  const [tab, setTab] = useState('audit')
  const [logs, setLogs] = useState<AuditLog[]>([])
  const [tokens, setTokens] = useState<TokenRow[]>([])
  const [errors, setErrors] = useState<ErrorRow[]>([])

  useEffect(() => {
    api.get<{ items: AuditLog[] }>('/audit-logs?page_size=100').then((d) => setLogs(d.items))
    api.get<{ items: TokenRow[] }>('/metrics/token-usage?group_by=day').then((d) => setTokens(d.items))
    api.get<{ by_type: ErrorRow[] }>('/metrics/errors').then((d) => setErrors(d.by_type))
  }, [])

  return (
    <div>
      <PageHeader title="审计与监控" />
      <Tabs tabs={[{ key: 'audit', label: '审计日志' }, { key: 'token', label: 'Token 用量' }, { key: 'error', label: '错误统计' }]} active={tab} onChange={setTab} />
      {tab === 'audit' && (logs.length === 0 ? <EmptyState text="暂无审计" /> : <Card><table className="w-full text-sm"><thead><tr className="text-left text-gray-500 border-b"><th className="p-3">时间</th><th>操作人</th><th>动作</th><th>对象</th></tr></thead>
        <tbody>{logs.map((l) => <tr key={l.id} className="border-b last:border-0"><td className="p-3">{formatTime(l.created_at)}</td><td>{l.operator}</td><td>{l.action}</td><td>{l.target_type}/{l.target_id.slice(0, 8)}</td></tr>)}</tbody></table></Card>)}
      {tab === 'token' && <Card><table className="w-full text-sm"><thead><tr className="text-left text-gray-500 border-b"><th className="p-3">日期</th><th>调用</th><th>输入</th><th>输出</th></tr></thead>
        <tbody>{tokens.map((t) => <tr key={t.key} className="border-b last:border-0"><td className="p-3">{t.key}</td><td>{t.calls}</td><td>{t.input_tokens}</td><td>{t.output_tokens}</td></tr>)}</tbody></table></Card>}
      {tab === 'error' && <Card>{errors.length === 0 ? <EmptyState text="暂无错误" /> : <table className="w-full text-sm"><thead><tr className="text-left text-gray-500 border-b"><th className="p-3">错误类型</th><th>次数</th></tr></thead>
        <tbody>{errors.map((e) => <tr key={e.error_type} className="border-b last:border-0"><td className="p-3">{e.error_type}</td><td>{e.count}</td></tr>)}</tbody></table>}</Card>}
    </div>
  )
}

import { useState } from 'react'
import { ToolCall } from '../types'

const STATUS: Record<string, { color: string; label: string }> = {
  running: { color: 'text-blue-600', label: '运行中' }, success: { color: 'text-emerald-600', label: '成功' },
  error: { color: 'text-red-600', label: '失败' }, timeout: { color: 'text-amber-600', label: '超时' },
  rejected: { color: 'text-gray-600', label: '已拒绝' }, interrupted: { color: 'text-amber-600', label: '已中断' },
}

export default function ToolCallList({ calls }: { calls: ToolCall[] }) {
  const [open, setOpen] = useState<Record<string, boolean>>({})
  if (!calls.length) return null
  return (
    <div className="space-y-1.5">
      {calls.map((c) => {
        const st = STATUS[c.status] || STATUS.running
        return (
          <div key={c.id} className="border rounded-md text-xs">
            <button className="w-full flex items-center justify-between px-2 py-1.5" onClick={() => setOpen((p) => ({ ...p, [c.id]: !p[c.id] }))}>
              <span className="font-mono">{c.name}</span>
              <span className={`${st.color}`}>{st.label}{typeof c.hits === 'number' && c.status === 'success' ? ` · 命中 ${c.hits}` : ''}{c.duration_ms ? ` · ${c.duration_ms}ms` : ''}</span>
            </button>
            {open[c.id] && (
              <div className="border-t px-2 py-1.5 space-y-1 bg-gray-50">
                <div><span className="text-gray-500">参数：</span><code className="break-all">{JSON.stringify(c.arguments)}</code></div>
                {c.error && <div className="text-red-600">错误：{c.error}</div>}
                {c.result && <div><span className="text-gray-500">结果：</span><code className="break-all">{c.result.slice(0, 400)}</code></div>}
                {c.sources && c.sources.length > 0 && <div className="text-gray-600">来源：{c.sources.map((s) => `${s.filename}(${s.score})`).join('，')}</div>}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

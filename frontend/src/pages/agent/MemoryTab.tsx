import { useEffect, useState } from 'react'
import { api, formatTime } from '../../api/client'
import { useToast } from '../../components/Toast'
import { Memory, MemoryConfig } from '../../types'
import { Button, Card, EmptyState } from '../../components/ui'

export default function MemoryTab({ agentId }: { agentId: string }) {
  const toast = useToast()
  const [cfg, setCfg] = useState<MemoryConfig | null>(null)
  const [items, setItems] = useState<Memory[]>([])
  const [scope, setScope] = useState('agent')

  const load = async () => {
    try { setCfg(await api.get<MemoryConfig>(`/agents/${agentId}/memory-config`)); const d = await api.get<{ items: Memory[] }>(`/agents/${agentId}/memories?scope=${scope}&page_size=100`); setItems(d.items) }
    catch (e) { toast('error', (e as Error).message) }
  }
  useEffect(() => { load() }, [agentId, scope])  // eslint-disable-line

  const saveCfg = async (patch: Partial<MemoryConfig>) => {
    try { const next = await api.put<MemoryConfig>(`/agents/${agentId}/memory-config`, { ...cfg, ...patch }); setCfg(next) }
    catch (e) { toast('error', (e as Error).message) }
  }
  const clear = async () => { if (!confirm(`确认清理 ${scope} 作用域全部记忆？`)) return; try { await api.del(`/agents/${agentId}/memories?scope=${scope}`); load() } catch (e) { toast('error', (e as Error).message) } }

  return (
    <div className="space-y-4">
      {cfg && (
        <Card className="p-4 space-y-2">
          <div className="text-sm font-medium">记忆配置</div>
          {[['agent_scope_enabled', 'Agent 级'], ['user_scope_enabled', '用户级'], ['session_scope_enabled', '会话级']].map(([k, label]) => (
            <label key={k} className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={Boolean((cfg as unknown as Record<string, boolean>)[k])} onChange={(e) => saveCfg({ [k]: e.target.checked } as Partial<MemoryConfig>)} />{label}作用域
            </label>
          ))}
          <label className="flex items-center gap-2 text-sm">写入策略：
            <select className="border rounded px-2 py-1 text-sm" value={cfg.write_strategy} onChange={(e) => saveCfg({ write_strategy: e.target.value })}>
              <option value="auto">auto</option><option value="manual">manual</option>
            </select>
          </label>
        </Card>
      )}
      <Card className="p-4">
        <div className="flex items-center justify-between mb-2">
          <div className="flex gap-2 text-sm">
            {['agent', 'user', 'session'].map((s) => <button key={s} className={scope === s ? 'text-brand-600 font-medium' : 'text-gray-500'} onClick={() => setScope(s)}>{s}</button>)}
          </div>
          <Button variant="ghost" onClick={clear}>清空该作用域</Button>
        </div>
        {items.length === 0 ? <EmptyState text="暂无记忆" /> : items.map((m) => (
          <div key={m.id} className="border-b last:border-0 py-2 text-sm flex justify-between">
            <div>{m.content}<div className="text-xs text-gray-400">{m.source} · {formatTime(m.created_at)}</div></div>
          </div>
        ))}
      </Card>
    </div>
  )
}

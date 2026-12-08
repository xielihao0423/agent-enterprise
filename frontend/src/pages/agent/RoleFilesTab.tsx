import { useEffect, useState } from 'react'
import { api, formatTime } from '../../api/client'
import { useToast } from '../../components/Toast'
import { RoleFile } from '../../types'
import { Card, EmptyState, Textarea } from '../../components/ui'

const TYPES = ['Agent.md', 'USER.md', 'IDENTITY.md', 'SOUL.md']

export default function RoleFilesTab({ agentId }: { agentId: string }) {
  const toast = useToast()
  const [files, setFiles] = useState<Record<string, RoleFile>>({})
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [versions, setVersions] = useState<Record<string, RoleFile[]>>({})

  const load = async () => {
    try { const data = await api.get<Record<string, RoleFile>>(`/agents/${agentId}/role-files`); setFiles(data); const d: Record<string, string> = {}; TYPES.forEach((t) => (d[t] = data[t]?.content || '')); setDrafts(d) }
    catch (e) { toast('error', (e as Error).message) }
  }
  useEffect(() => { load() }, [agentId])  // eslint-disable-line

  const save = async (t: string) => {
    try { await api.put(`/agents/${agentId}/role-files/${encodeURIComponent(t)}`, { content: drafts[t] || '' }); toast('success', `${t} 已保存`); load() }
    catch (e) { toast('error', (e as Error).message) }
  }
  const showVersions = async (t: string) => {
    try { const v = await api.get<RoleFile[]>(`/agents/${agentId}/role-files/${encodeURIComponent(t)}/versions`); setVersions((p) => ({ ...p, [t]: v })) }
    catch (e) { toast('error', (e as Error).message) }
  }
  const restore = async (t: string, version: number) => {
    try { await api.post(`/agents/${agentId}/role-files/${encodeURIComponent(t)}/versions/${version}/restore`); toast('success', '已回溯'); load(); showVersions(t) }
    catch (e) { toast('error', (e as Error).message) }
  }

  return (
    <div className="space-y-4">
      {TYPES.map((t) => (
        <Card key={t} className="p-4">
          <div className="flex items-center justify-between mb-2">
            <div className="text-sm font-medium">{t} <span className="text-xs text-gray-400">v{files[t]?.version || 0} · {formatTime(files[t]?.created_at)}</span></div>
            <div className="space-x-2 text-sm">
              <button className="text-gray-600" onClick={() => showVersions(t)}>历史版本</button>
              <button className="text-brand-600" onClick={() => save(t)}>保存新版本</button>
            </div>
          </div>
          <Textarea rows={5} value={drafts[t] ?? ''} onChange={(e) => setDrafts({ ...drafts, [t]: e.target.value })} />
          {versions[t] && (
            <div className="mt-2 text-xs text-gray-600 border-t pt-2">
              {versions[t].length === 0 ? <span>暂无历史</span> : versions[t].map((v) => (
                <div key={v.version} className="flex justify-between py-0.5"><span>v{v.version} · {formatTime(v.created_at)} · {v.operator}</span>
                  <button className="text-brand-600" onClick={() => restore(t, v.version)}>回溯</button></div>
              ))}
            </div>
          )}
        </Card>
      ))}
    </div>
  )
}

import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, formatTime } from '../api/client'
import { useToast } from '../components/Toast'
import { Message, Session, Trace } from '../types'
import MessageBubble from '../components/MessageBubble'
import { Button, Card, PageHeader, Spinner, StatusBadge } from '../components/ui'

export default function SessionDetail() {
  const { sessionId = '' } = useParams()
  const toast = useToast()
  const [session, setSession] = useState<Session | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [traces, setTraces] = useState<Trace[]>([])
  const load = useCallback(async () => {
    setSession(await api.get<Session>(`/sessions/${sessionId}`))
    setMessages((await api.get<{ items: Message[] }>(`/sessions/${sessionId}/messages?page_size=100`)).items)
    setTraces((await api.get<{ items: Trace[] }>(`/sessions/${sessionId}/traces`)).items)
  }, [sessionId])
  useEffect(() => { load().catch(() => setSession(null)) }, [load])

  const close = async () => { try { await api.patch(`/sessions/${sessionId}/status`, { action: 'close' }); load() } catch (e) { toast('error', (e as Error).message) } }
  const resume = async () => { try { await api.post(`/sessions/${sessionId}/resume`); load() } catch (e) { toast('error', (e as Error).message) } }
  const del = async () => { if (!confirm('确认物理删除该会话？')) return; try { await api.del(`/sessions/${sessionId}`); toast('success', '已删除'); history.back() } catch (e) { toast('error', (e as Error).message) } }

  if (!session) return <Spinner />
  return (
    <div>
      <PageHeader title={`Session · ${session.title || session.id.slice(0, 8)}`} actions={
        <div className="flex gap-2"><Link to="/sessions"><Button variant="ghost">返回</Button></Link>
          {session.status === 'interrupted' && <Button variant="ghost" onClick={resume}>续跑</Button>}
          <Button variant="ghost" onClick={close} disabled={session.status === 'closed'}>关闭</Button>
          <Button variant="danger" onClick={del}>删除</Button></div>} />
      <div className="text-sm text-gray-500 mb-3">状态 <StatusBadge status={session.status} /> · 来源 {session.source} · {session.message_count ?? messages.length} 条消息</div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="p-4 lg:col-span-2 space-y-3 max-h-[70vh] overflow-y-auto">
          {messages.map((m) => <MessageBubble key={m.id} message={m} />)}
        </Card>
        <Card className="p-4">
          <div className="text-sm font-medium mb-2">执行轨迹</div>
          {traces.map((t) => (
            <div key={t.id} className="text-xs border-b last:border-0 py-1.5">
              <div className="flex justify-between"><span>{t.engine} · {t.model_name || '-'}</span><StatusBadge status={t.status} /></div>
              <div className="text-gray-400">{t.input_tokens}/{t.output_tokens} tok · {t.duration_ms}ms · {formatTime(t.created_at)}</div>
              {t.error_message && <div className="text-red-600">{t.error_message}</div>}
            </div>
          ))}
        </Card>
      </div>
    </div>
  )
}

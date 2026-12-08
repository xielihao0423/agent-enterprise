import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { useToast } from '../components/Toast'
import { useSessionStream } from '../hooks/useSessionStream'
import { Agent, Message, Session, ToolCall } from '../types'
import MessageBubble from '../components/MessageBubble'
import { Button, StatusBadge } from '../components/ui'
import { Send, Square, Play, Plus, Paperclip } from 'lucide-react'

export default function Chat() {
  const toast = useToast()
  const [agents, setAgents] = useState<Agent[]>([])
  const [agentId, setAgentId] = useState<string>('')
  const [sessions, setSessions] = useState<Session[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [session, setSession] = useState<Session | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [live, setLive] = useState<Record<string, ToolCall[]>>({})
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [attachments, setAttachments] = useState<Array<{ filename: string; size: number; url: string }>>([])
  const bottomRef = useRef<HTMLDivElement>(null)

  const loadSessions = useCallback(async (aid: string) => {
    const d = await api.get<{ items: Session[] }>(`/agents/${aid}/sessions`); setSessions(d.items)
  }, [])
  const loadMessages = useCallback(async (sid: string) => {
    const [m, s] = await Promise.all([api.get<{ items: Message[] }>(`/sessions/${sid}/messages?page_size=100`), api.get<Session>(`/sessions/${sid}`)])
    setMessages(m.items); setSession(s)
  }, [])

  useEffect(() => { api.get<{ items: Agent[] }>('/agents?status=active').then((d) => { setAgents(d.items); if (d.items[0]) setAgentId(d.items[0].id) }) }, [])
  useEffect(() => { if (agentId) loadSessions(agentId) }, [agentId, loadSessions])
  useEffect(() => { if (sessionId) loadMessages(sessionId) }, [sessionId, loadMessages])
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  const streamState = useSessionStream(sessionId, {
    onPoll: () => { if (sessionId) loadMessages(sessionId) },
    onEvent: (event, data) => {
      if (event === 'snapshot') {
        setSession(data.session as Session); setMessages((data.messages as Message[]) || []); setLive({})
      } else if (event === 'stream_start' || event === 'message') {
        const msg = data.message as Message
        setMessages((prev) => { const idx = prev.findIndex((m) => m.id === msg.id); if (idx >= 0) { const copy = [...prev]; copy[idx] = msg; return copy } return [...prev, msg] })
        if (event === 'message' && msg.token_usage?.tool_calls?.length) setLive((p) => { const c = { ...p }; delete c[msg.id]; return c })
      } else if (event === 'delta') {
        const mid = data.message_id as string; const delta = data.delta as string
        setMessages((prev) => prev.map((m) => m.id === mid ? { ...m, content: m.content + delta } : m))
      } else if (event === 'reasoning_delta') {
        const mid = data.message_id as string; const delta = data.delta as string
        setMessages((prev) => prev.map((m) => {
          if (m.id !== mid) return m
          const tu = { ...(m.token_usage || {}) }; tu.reasoning = (tu.reasoning || '') + delta
          const tl = [...(tu.timeline || [])]
          if (tl.length && tl[tl.length - 1].type === 'reasoning') tl[tl.length - 1] = { ...tl[tl.length - 1], text: (tl[tl.length - 1].text || '') + delta }
          else tl.push({ type: 'reasoning', text: delta })
          tu.timeline = tl
          return { ...m, token_usage: tu }
        }))
      } else if (event === 'tool_call') {
        const mid = data.message_id as string; const call = data.call as ToolCall
        setLive((prev) => { const list = [...(prev[mid] || [])]; const i = list.findIndex((c) => c.id === call.id); if (i >= 0) list[i] = call; else list.push(call); return { ...prev, [mid]: list } })
        setMessages((prev) => prev.map((m) => {
          if (m.id !== mid) return m
          const tu = { ...(m.token_usage || {}) }; const tl = [...(tu.timeline || [])]
          if (!tl.some((n) => n.type === 'tool' && n.id === call.id)) tl.push({ type: 'tool', id: call.id })
          tu.timeline = tl; return { ...m, token_usage: tu }
        }))
      } else if (event === 'status') {
        const s = data.session as Session; setSession(s)
        setSessions((prev) => prev.map((x) => x.id === s.id ? s : x))
      } else if (event === 'deleted') {
        toast('info', '当前会话已被删除'); setSessionId(null); setMessages([])
      }
    },
  }, Boolean(sessionId))

  const newSession = async () => {
    if (!agentId) return
    try { const s = await api.post<Session>(`/agents/${agentId}/sessions`, {}); setSessionId(s.id); loadSessions(agentId) }
    catch (e) { toast('error', (e as Error).message) }
  }
  const upload = async (file: File) => {
    try { const a = await api.upload<{ filename: string; size: number; url: string }>('/uploads', file); setAttachments((p) => [...p, a]) }
    catch (e) { toast('error', (e as Error).message) }
  }
  const send = async () => {
    if (!sessionId || (!input.trim() && !attachments.length)) return
    setSending(true)
    try {
      await api.post(`/sessions/${sessionId}/messages`, { content: input, attachments })
      setInput(''); setAttachments([])
    } catch (e) { toast('error', (e as Error).message) }
    finally { setSending(false) }
  }
  const interrupt = async () => { try { await api.post(`/sessions/${sessionId}/interrupt`) } catch (e) { toast('error', (e as Error).message) } }
  const resume = async () => { try { await api.post(`/sessions/${sessionId}/resume`) } catch (e) { toast('error', (e as Error).message) } }

  return (
    <div className="flex h-[calc(100vh-3rem)] border rounded-lg bg-white overflow-hidden">
      <div className="w-64 border-r flex flex-col shrink-0">
        <div className="p-3 border-b">
          <select className="w-full border rounded px-2 py-1.5 text-sm" value={agentId} onChange={(e) => { setAgentId(e.target.value); setSessionId(null) }}>
            {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </div>
        <div className="p-2"><Button className="w-full" onClick={newSession}><Plus className="w-4 h-4 inline" /> 新建对话</Button></div>
        <div className="flex-1 overflow-y-auto">
          {sessions.map((s) => (
            <div key={s.id} onClick={() => setSessionId(s.id)} className={`px-3 py-2 cursor-pointer text-sm border-b ${sessionId === s.id ? 'bg-brand-50' : 'hover:bg-gray-50'}`}>
              <div className="font-medium truncate">{s.title || `Session ${s.id.slice(0, 6)}`}</div>
              <div className="text-xs text-gray-400 flex gap-1 items-center">{s.message_count ?? 0} 条 · <StatusBadge status={s.status} /></div>
            </div>
          ))}
        </div>
      </div>
      <div className="flex-1 flex flex-col">
        {sessionId ? (
          <>
            <div className="px-4 py-2 border-b flex items-center justify-between">
              <span className="text-sm font-medium">{session?.title} <span className="text-xs text-gray-400">[SSE: {streamState}]</span></span>
              <div className="flex gap-2">
                {session?.status === 'running' && <Button variant="ghost" onClick={interrupt}><Square className="w-3 h-3 inline" /> 中断</Button>}
                {session?.status === 'interrupted' && <Button variant="ghost" onClick={resume}><Play className="w-3 h-3 inline" /> 续跑</Button>}
              </div>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-3">
              {messages.map((m) => <MessageBubble key={m.id} message={m} liveCalls={live[m.id]} />)}
              <div ref={bottomRef} />
            </div>
            {attachments.length > 0 && <div className="px-4 py-1 text-xs text-gray-500">待发送：{attachments.map((a) => a.filename).join('，')}</div>}
            <div className="p-3 border-t flex gap-2">
              <label className="cursor-pointer px-2 py-2 text-gray-500"><Paperclip className="w-4 h-4" /><input type="file" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} /></label>
              <input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && send()} placeholder="输入消息…" className="flex-1 px-3 py-2 border rounded-md text-sm" disabled={sending} />
              <Button onClick={send} disabled={sending}><Send className="w-4 h-4" /></Button>
            </div>
          </>
        ) : (
          <div className="flex-1 flex items-center justify-center text-gray-400"><div className="text-center"><p className="mb-2">选择一个 Session 或新建对话</p><Button onClick={newSession}>新建对话</Button></div></div>
        )}
      </div>
    </div>
  )
}

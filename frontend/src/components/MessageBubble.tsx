import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Message, ToolCall } from '../types'
import ToolCallList from './ToolCallList'

function ReasoningBlock({ text, streaming }: { text: string; streaming: boolean }) {
  const [open, setOpen] = useStateSafe(streaming)
  if (!text) return null
  return (
    <div className="border rounded-md bg-amber-50/60 text-xs mb-2">
      <button className="w-full flex justify-between px-2 py-1" onClick={() => setOpen(!open)}><span>思考过程</span><span className="text-gray-400">{streaming ? '思考中…' : '已完成思考'}</span></button>
      {open && <div className="max-h-64 overflow-y-auto px-2 pb-2 whitespace-pre-wrap text-gray-600">{text}</div>}
    </div>
  )
}

function useStateSafe(init: boolean) { const [v, setV] = useState(init); return [v, setV] as const }

export default function MessageBubble({ message, liveCalls }: { message: Message; liveCalls?: ToolCall[] }) {
  const tu = message.token_usage || {}
  const persisted = (tu.tool_calls || []) as ToolCall[]
  const calls = liveCalls && liveCalls.length ? liveCalls : persisted
  const timeline = tu.timeline || []
  const isUser = message.role === 'user'
  const isError = message.content.startsWith('（生成失败）')
  const endRef = useRef<HTMLDivElement>(null)
  useEffect(() => { if (tu.streaming) endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [message.content, tu.streaming])

  const toolNodes = timeline.filter((n) => n.type === 'tool')
  const orphans = calls.filter((c) => !toolNodes.some((n) => n.id === c.id))

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[76%] px-4 py-2 rounded-lg ${isUser ? 'bg-brand-600 text-white' : isError ? 'bg-red-50 text-red-700 border border-red-200' : 'bg-white border text-gray-800'}`}>
        <div className="text-xs opacity-60 mb-1">{isUser ? '用户' : isError ? '错误' : 'Agent'}{tu.streaming ? ' · 生成中' : ''}</div>
        {!isUser && tu.reasoning && !timeline.length && <ReasoningBlock text={tu.reasoning} streaming={Boolean(tu.streaming)} />}
        {!isUser && timeline.map((node, i) => node.type === 'reasoning'
          ? <ReasoningBlock key={i} text={node.text || ''} streaming={Boolean(tu.streaming)} />
          : <div key={i} className="mb-2">{calls.filter((c) => c.id === node.id).map((c) => <ToolCallList key={c.id} calls={[c]} />)}</div>)}
        {orphans.length > 0 && <div className="mb-2"><ToolCallList calls={orphans} /></div>}
        <div className="text-sm markdown-body">{isUser ? <div className="whitespace-pre-wrap">{message.content}</div> : <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content || (tu.streaming ? '…' : '')}</ReactMarkdown>}</div>
        {message.attachments && message.attachments.length > 0 && <div className="mt-1 text-xs opacity-70">附件：{message.attachments.map((a) => a.filename).join('，')}</div>}
        <div ref={endRef} />
      </div>
    </div>
  )
}

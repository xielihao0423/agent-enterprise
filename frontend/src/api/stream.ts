import { API_BASE, ApiError, getToken } from './client'

export interface SSEMessage { event: string; data: string; id?: string }

export class SSEParser {
  private buffer = ''
  feed(chunk: string): SSEMessage[] {
    this.buffer += chunk
    const out: SSEMessage[] = []
    let idx: number
    while ((idx = this.buffer.indexOf('\n\n')) >= 0) {
      const raw = this.buffer.slice(0, idx); this.buffer = this.buffer.slice(idx + 2)
      const msg = this.parse(raw)
      if (msg) out.push(msg)
    }
    return out
  }
  private parse(raw: string): SSEMessage | null {
    let event = 'message', data = '', id: string | undefined
    for (const line of raw.replace(/\r/g, '').split('\n')) {
      if (!line || line.startsWith(':')) continue
      const ci = line.indexOf(':'); if (ci < 0) continue
      const key = line.slice(0, ci), val = line.slice(ci + 1).replace(/^ /, '')
      if (key === 'event') event = val; else if (key === 'data') data += (data ? '\n' : '') + val; else if (key === 'id') id = val
    }
    return data ? { event, data, id } : null
  }
}

export async function consumeEventStream(
  path: string,
  handlers: { signal?: AbortSignal; onOpen?: () => void; onEvent: (m: SSEMessage) => void },
): Promise<void> {
  const token = getToken()
  const resp = await fetch(`${API_BASE}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {}, signal: handlers.signal })
  if (resp.status === 401) throw new ApiError('登录已失效', 1002)
  if (!resp.ok || !resp.body) throw new ApiError(`SSE 连接失败（${resp.status}）`, resp.status)
  handlers.onOpen?.()
  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  const parser = new SSEParser()
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      for (const m of parser.feed(decoder.decode(value, { stream: true }))) handlers.onEvent(m)
    }
  } finally {
    reader.releaseLock()
  }
}

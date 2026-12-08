import { useEffect, useRef, useState } from 'react'
import { consumeEventStream } from '../api/stream'

const BACKOFF = [1000, 2000, 4000, 8000, 15000]
const HEARTBEAT_TIMEOUT = 35000
const MAX_FAILURES = 3

export type StreamState = 'idle' | 'connecting' | 'connected' | 'reconnecting' | 'polling' | 'paused'

export function useSessionStream(
  sessionId: string | null,
  handlers: {
    onEvent: (event: string, data: Record<string, unknown>) => void
    onPoll?: () => void
  },
  enabled = true,
) {
  const [state, setState] = useState<StreamState>('idle')
  const handlersRef = useRef(handlers)
  handlersRef.current = handlers
  const failRef = useRef(0)

  useEffect(() => {
    if (!sessionId || !enabled) { setState('idle'); return }
    let cancelled = false
    let controller: AbortController | null = null
    let heartbeatTimer: ReturnType<typeof setTimeout> | undefined
    let pollTimer: ReturnType<typeof setInterval> | undefined
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let lastConnect = 0

    const startPolling = () => {
      setState('polling')
      if (pollTimer) return
      pollTimer = setInterval(() => handlersRef.current.onPoll?.(), 2500)
      retryTimer = setTimeout(() => { if (pollTimer) { clearInterval(pollTimer); pollTimer = undefined } connect() }, 15000)
    }

    const connect = async () => {
      if (cancelled) return
      setState(failRef.current ? 'reconnecting' : 'connecting')
      controller = new AbortController()
      const resetHeartbeat = () => { clearTimeout(heartbeatTimer); heartbeatTimer = setTimeout(() => { controller?.abort(); failRef.current += 1; scheduleRetry() }, HEARTBEAT_TIMEOUT) }
      try {
        await consumeEventStream(`/sessions/${sessionId}/events`, {
          signal: controller.signal,
          onOpen: () => { lastConnect = Date.now(); setState('connected'); resetHeartbeat() },
          onEvent: (m) => {
            resetHeartbeat()
            if (m.event === 'ping') return
            try { handlersRef.current.onEvent(m.event, JSON.parse(m.data)) } catch { /* ignore */ }
            if (m.event === 'error') { failRef.current += 1; scheduleRetry() }
          },
        })
        if (!cancelled) { failRef.current += 1; scheduleRetry() }
      } catch {
        if (cancelled) return
        if (Date.now() - lastConnect > 10000) failRef.current = 0
        failRef.current += 1
        scheduleRetry()
      }
    }

    const scheduleRetry = () => {
      if (cancelled) return
      clearTimeout(heartbeatTimer)
      if (failRef.current >= MAX_FAILURES) { startPolling(); return }
      setState('reconnecting')
      const delay = BACKOFF[Math.min(failRef.current, BACKOFF.length - 1)]
      retryTimer = setTimeout(connect, delay)
    }

    const onVisible = () => {
      if (document.visibilityState === 'visible' && !pollTimer) { failRef.current = 0; connect() }
      else if (document.visibilityState === 'hidden') setState('paused')
    }
    document.addEventListener('visibilitychange', onVisible)
    connect()

    return () => {
      cancelled = true
      controller?.abort()
      clearTimeout(heartbeatTimer); clearTimeout(retryTimer)
      if (pollTimer) clearInterval(pollTimer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [sessionId, enabled])

  return state
}

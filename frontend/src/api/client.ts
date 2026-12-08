export const API_BASE = (import.meta as unknown as { env: Record<string, string> }).env?.VITE_API_BASE || '/api/v1'
const TOKEN_KEY = 'agent_platform_token'
const USER_KEY = 'agent_platform_user'

export class ApiError extends Error {
  code: number
  constructor(message: string, code = -1) { super(message); this.code = code }
}

export function getToken(): string { return localStorage.getItem(TOKEN_KEY) || '' }
export function getUser(): unknown { try { return JSON.parse(localStorage.getItem(USER_KEY) || 'null') } catch { return null } }
export function setSession(token: string, user: unknown): void { localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(USER_KEY, JSON.stringify(user)) }
export function clearSession(): void { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(USER_KEY) }

async function request<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...(opts.headers as Record<string, string> | undefined) }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (opts.body && !(opts.body instanceof FormData)) headers['Content-Type'] = 'application/json'
  let resp: Response
  try {
    resp = await fetch(`${API_BASE}${path}`, { ...opts, headers })
  } catch {
    throw new ApiError('无法连接后端服务，请检查服务是否启动')
  }
  if (resp.status === 401) { clearSession(); if (!location.pathname.startsWith('/login')) location.href = '/login'; throw new ApiError('登录已失效', 1002) }
  const payload = await resp.json().catch(() => null)
  if (!payload) throw new ApiError(`请求失败（HTTP ${resp.status}）`, resp.status)
  if (payload.code !== 0) throw new ApiError(payload.message || '请求失败', payload.code)
  return payload.data as T
}

export const api = {
  get: <T>(p: string) => request<T>(p),
  post: <T>(p: string, body?: unknown) => request<T>(p, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }),
  put: <T>(p: string, body?: unknown) => request<T>(p, { method: 'PUT', body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T>(p: string, body?: unknown) => request<T>(p, { method: 'PATCH', body: body === undefined ? undefined : JSON.stringify(body) }),
  del: <T>(p: string) => request<T>(p, { method: 'DELETE' }),
  upload: async <T>(p: string, file: File): Promise<T> => {
    const form = new FormData(); form.append('file', file)
    return request<T>(p, { method: 'POST', body: form })
  },
}

export function formatTime(s?: string | null): string { if (!s) return '-'; const d = new Date(s); return isNaN(d.getTime()) ? s : d.toLocaleString('zh-CN') }
export const formatNumber = (n?: number | null) => (n ?? 0).toLocaleString('zh-CN')
export function formatSize(bytes: number): string { if (bytes < 1024) return `${bytes} B`; if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`; return `${(bytes / 1048576).toFixed(1)} MB` }

import { createContext, useContext, useState, type ReactNode } from 'react'
import { api, clearSession, setSession, getUser, getToken } from '../api/client'

interface User { id: string; username: string; display_name: string; is_admin: boolean }
interface AuthCtx { user: User | null; login: (u: string, p: string) => Promise<void>; logout: () => Promise<void> }
const Ctx = createContext<AuthCtx>({ user: null, login: async () => {}, logout: async () => {} })

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>((getUser() as User) || null)
  const login = async (username: string, password: string) => {
    const data = await api.post<{ access_token: string; user: User }>('/auth/login', { username, password })
    setSession(data.access_token, data.user); setUser(data.user)
  }
  const logout = async () => {
    try { await api.post('/auth/logout') } catch { /* ignore */ }
    clearSession(); setUser(null)
  }
  return <Ctx.Provider value={{ user, login, logout }}>{children}</Ctx.Provider>
}
export const useAuth = () => useContext(Ctx)
export const isLoggedIn = () => Boolean(getToken())

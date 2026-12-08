import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { Button, Card, Field, Input } from '../components/ui'

export default function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [username, setUsername] = useState('admin')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true); setError('')
    try { await login(username, password); nav('/dashboard') } catch (e: unknown) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-100">
      <Card className="w-96 p-6 space-y-4">
        <div className="text-center"><div className="text-xl font-semibold">Agent 平台</div><div className="text-xs text-gray-500">企业级管理台</div></div>
        <Field label="用户名"><Input value={username} onChange={(e) => setUsername(e.target.value)} /></Field>
        <Field label="密码"><Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && submit()} /></Field>
        {error && <div className="text-sm text-red-600">{error}</div>}
        <Button className="w-full" onClick={submit} disabled={busy}>{busy ? '登录中…' : '登录'}</Button>
      </Card>
    </div>
  )
}

import { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import type { User } from '../types';
import { login } from '../lib/api';
import { ErrorText } from '../components/ui';

export default function LoginPage({ onLogin }: { onLogin: (user: User) => void }) {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError('');
    setLoading(true);
    try {
      onLogin(await login(username, password));
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-canvas p-6">
      <div className="grid w-full max-w-[860px] overflow-hidden rounded-card border border-line bg-white shadow-modal md:min-h-[460px] md:grid-cols-[260px_1fr]">
        <aside className="bg-sidebar p-9 text-white">
          <span className="grid h-[42px] w-[42px] place-items-center rounded-[10px] bg-brand font-bold">AE</span>
          <div className="mt-3.5 text-sm font-semibold">agent-ent</div>
          <div className="text-[11px] text-slate-400">企业级 Agent 管理平台</div>
        </aside>
        <form onSubmit={submit} className="grid content-end gap-3.5 p-9">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">登录控制台</h1>
            <p className="mt-1.5 text-[13px] text-muted">统一管理 Agent、知识库、会话与协作能力</p>
          </div>
          <label className="grid gap-1.5 text-[13px] font-semibold text-ink700">
            用户名
            <input className="app-input" value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" required />
          </label>
          <label className="grid gap-1.5 text-[13px] font-semibold text-ink700">
            密码
            <input className="app-input" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required />
          </label>
          <div className="flex items-center gap-2 text-[11px] font-semibold text-success">
            <ShieldCheck size={16} /> 安全登录
          </div>
          <ErrorText error={error} />
          <button className="app-primary w-full" disabled={loading}>{loading ? '登录中…' : '登录'}</button>
        </form>
      </div>
    </div>
  );
}

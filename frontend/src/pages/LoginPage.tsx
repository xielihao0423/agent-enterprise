import { useState } from 'react';
import type { User } from '../types';
import { login } from '../lib/api';
import { ErrorText, Field } from '../components/ui';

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
    <div className="grid min-h-full place-items-center p-6">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 app-card">
        <div>
          <h1 className="text-2xl font-semibold">登录私有化控制台</h1>
          <p className="text-sm text-muted">单租户部署 · veadk-python 1.1.28 · SQLite 默认运行</p>
        </div>
        <Field label="用户名">
          <input className="app-input" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
        </Field>
        <Field label="密码">
          <input className="app-input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </Field>
        <ErrorText error={error} />
        <button className="app-primary w-full" disabled={loading}>{loading ? '登录中…' : '登录'}</button>
        <p className="text-xs text-muted">密码使用 PBKDF2-SHA256 存储，接口使用 JWT 鉴权。</p>
      </form>
    </div>
  );
}

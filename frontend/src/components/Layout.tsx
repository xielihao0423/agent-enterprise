import { NavLink, Outlet } from 'react-router-dom';
import type { ReactNode } from 'react';
import type { User } from '../types';

interface LayoutProps {
  user: User;
  onLogout: () => void;
  children?: ReactNode;
}

const adminLinks = [
  { to: '/agents', label: '多 Agent 管理' },
  { to: '/models', label: '模型配置' },
  { to: '/skills', label: 'Skill 管理' },
  { to: '/knowledge-bases', label: '知识库' },
  { to: '/feishu-bots', label: '飞书机器人' },
  { to: '/audit', label: '运维审计' },
];

export default function Layout({ user, onLogout, children }: LayoutProps) {
  return (
    <div className="flex min-h-full">
      <aside className="hidden w-64 shrink-0 border-r bg-canvas p-4 md:block" style={{ borderColor: 'var(--brand-color-border)' }}>
        <div className="mb-6 flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded bg-brand font-bold text-white">AE</span>
          <div>
            <div className="text-sm font-semibold">agent-ent</div>
            <div className="text-xs text-muted">企业级 Agent 管理平台</div>
          </div>
        </div>
        <nav className="space-y-1">
          <NavLink className={({ isActive }) => `block rounded px-3 py-2 text-sm ${isActive ? 'bg-brand text-white' : 'text-muted hover:bg-brand-surface'}`} to="/">
            概览
          </NavLink>
          <NavLink className={({ isActive }) => `block rounded px-3 py-2 text-sm ${isActive ? 'bg-brand text-white' : 'text-muted hover:bg-brand-surface'}`} to="/chat">
            对话与 Session
          </NavLink>
          {user.role === 'admin' ? adminLinks.map((link) => (
            <NavLink key={link.to} className={({ isActive }) => `block rounded px-3 py-2 text-sm ${isActive ? 'bg-brand text-white' : 'text-muted hover:bg-brand-surface'}`} to={link.to}>
              {link.label}
            </NavLink>
          )) : null}
        </nav>
        <div className="mt-8 rounded border p-3 text-xs text-muted" style={{ borderColor: 'var(--brand-color-border)' }}>
          <strong className="block text-ink">运行时锁定</strong>
          veadk Agent + Runner
          <span className="pill pill-good mt-2">SHELL_ENABLED=false</span>
        </div>
      </aside>
      <main className="flex-1 overflow-hidden">
        <header className="flex items-center justify-between border-b bg-white/80 px-6 py-4" style={{ borderColor: 'var(--brand-color-border)' }}>
          <div>
            <p className="text-xs uppercase text-muted">工作台</p>
            <h1 className="text-xl font-semibold">企业级 Agent 管理平台</h1>
          </div>
          <div className="flex items-center gap-3">
            <span className="pill pill-good">veadk 1.1.28</span>
            <span className="text-sm text-muted">{user.display_name || user.username} · {user.role}</span>
            <button className="app-ghost" onClick={onLogout}>退出</button>
          </div>
        </header>
        <div className="h-[calc(100vh-72px)] overflow-auto p-6">{children ?? <Outlet />}</div>
      </main>
    </div>
  );
}

import { NavLink, Outlet } from 'react-router-dom';
import { useState } from 'react';
import { Bot, BookOpen, BrainCircuit, Cpu, FileSearch, FileText, History, LayoutDashboard, LibraryBig, LogOut, MessagesSquare, Search, Share2, ShieldCheck, Sparkles, UserRound } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import type { User } from '../types';

interface LayoutProps {
  user: User;
  onLogout: () => void;
  children?: ReactNode;
}

interface NavItem {
  to: string;
  label: string;
  adminOnly: boolean;
  icon: LucideIcon;
}

const groups: Array<{ label: string; items: NavItem[] }> = [
  {
    label: '运营',
    items: [
      { to: '/', label: '概览', adminOnly: false, icon: LayoutDashboard },
      { to: '/chat', label: '对话与 Session', adminOnly: false, icon: MessagesSquare },
    ],
  },
  {
    label: '构建',
    items: [
      { to: '/agents', label: '多 Agent 管理', adminOnly: true, icon: Bot },
      { to: '/roles', label: '角色文件', adminOnly: true, icon: FileText },
      { to: '/models', label: '模型配置', adminOnly: true, icon: Cpu },
      { to: '/skills', label: 'Skill 库', adminOnly: true, icon: LibraryBig },
      { to: '/knowledge-bases', label: '知识库', adminOnly: true, icon: BookOpen },
      { to: '/memory', label: '长期记忆', adminOnly: true, icon: BrainCircuit },
      { to: '/feishu-bots', label: '飞书机器人', adminOnly: true, icon: Share2 },
    ],
  },
  {
    label: '运维',
    items: [
      { to: '/sessions', label: 'Session 详情', adminOnly: false, icon: FileSearch },
      { to: '/audit', label: '运维审计', adminOnly: true, icon: History },
    ],
  },
];

export default function Layout({ user, onLogout, children }: LayoutProps) {
  const [navOpen, setNavOpen] = useState(false);

  return (
    <div className="grid min-h-screen lg:grid-cols-[240px_minmax(0,1fr)]">
      <aside className="sticky top-0 z-40 flex h-screen flex-col overflow-y-auto bg-sidebar px-3.5 py-5 lg:border-r lg:border-sidebarHover">
        <div className="mb-6 flex items-center gap-3 text-white">
          <span className="grid h-[34px] w-[34px] place-items-center rounded-[10px] bg-brand text-white"><Sparkles size={18} strokeWidth={2} /></span>
          <span>
            <strong className="block text-sm font-semibold">agent-ent</strong>
            <small className="block text-[11px] text-slate-400">Agent 管理平台</small>
          </span>
        </div>
        <button className="mb-2.5 min-h-8 rounded border border-white/20 px-3 text-xs text-white lg:hidden" onClick={() => setNavOpen((open) => !open)}>导航</button>
        <nav className={`grid content-start gap-1 ${navOpen ? 'grid' : 'hidden'} lg:grid`} aria-label="主导航">
          {groups.map((group) => (
            <div key={group.label}>
              <p className="my-3 ml-2 text-[10px] font-bold uppercase tracking-[0.12em] text-slate-500">{group.label}</p>
              {group.items.map((item) => {
                if (item.adminOnly && user.role !== 'admin') return null;
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={() => setNavOpen(false)}
                    className={({ isActive }) => `flex min-h-9 items-center gap-2.5 rounded px-2.5 text-[13px] font-medium transition ${isActive ? 'bg-brand text-white' : 'text-slate-300 hover:bg-sidebarHover hover:text-white'}`}
                  >
                    <Icon size={16} strokeWidth={1.8} />
                    {item.label}
                  </NavLink>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>

      <main className="min-w-0 bg-canvas">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-4 border-b border-line bg-canvas/95 px-6 backdrop-blur">
          <div>
            <p className="text-[11px] text-muted">工作台</p>
            <h1 className="text-xl font-semibold tracking-tight text-ink">企业级 Agent 管理平台</h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="relative hidden xl:block"><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><input className="w-56 rounded border border-line pl-8 pr-3 py-2 text-[13px]" placeholder="搜索 Agent / 会话 / 审计" aria-label="全局搜索" /></span>
            <span className="hidden items-center gap-1.5 text-sm text-muted md:flex">{user.role === 'admin' ? <ShieldCheck size={16} /> : <UserRound size={16} />}{user.display_name || user.username} · {user.role}</span>
            <button className="app-ghost" onClick={onLogout}><LogOut size={14} /> 退出</button>
          </div>
        </header>
        <div className="min-h-[calc(100vh-56px)]">{children ?? <Outlet />}</div>
      </main>
    </div>
  );
}

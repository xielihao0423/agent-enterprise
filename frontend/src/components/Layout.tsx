import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Activity, Bot, Boxes, Brain, BookOpen, LayoutDashboard, Library, LogOut, MessagesSquare, Server, Wrench } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

const groups = [
  { label: '运营', items: [
    { to: '/dashboard', label: '工作台', icon: LayoutDashboard },
    { to: '/chat', label: '对话', icon: MessagesSquare },
    { to: '/sessions', label: 'Session', icon: Server },
  ] },
  { label: '构建', items: [
    { to: '/agents', label: 'Agent 管理', icon: Bot },
    { to: '/models', label: '模型配置', icon: Boxes },
    { to: '/skills', label: 'Skill 库', icon: Library },
    { to: '/knowledge', label: '知识库', icon: BookOpen },
    { to: '/memory', label: '记忆管理', icon: Brain },
    { to: '/feishu', label: '飞书机器人', icon: Wrench },
  ] },
  { label: '运维', items: [
    { to: '/audit', label: '审计与监控', icon: Activity },
  ] },
]

export default function Layout() {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  return (
    <div className="flex h-screen bg-gray-50">
      <aside className="w-60 bg-gray-900 text-gray-300 flex flex-col shrink-0">
        <div className="px-5 py-4 border-b border-gray-800">
          <div className="text-white font-semibold">Agent 平台</div>
          <div className="text-xs text-gray-500">企业级管理台</div>
        </div>
        <nav className="flex-1 overflow-y-auto py-2">
          {groups.map((g) => (
            <div key={g.label} className="mb-2">
              <div className="px-5 py-1 text-xs text-gray-500">{g.label}</div>
              {g.items.map((it) => (
                <NavLink key={it.to} to={it.to} className={({ isActive }) =>
                  `flex items-center gap-2 px-5 py-2 text-sm hover:bg-gray-800 ${isActive ? 'bg-gray-800 text-white border-l-2 border-brand-400' : ''}`}>
                  <it.icon className="w-4 h-4" />{it.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="px-5 py-3 border-t border-gray-800 flex items-center justify-between text-xs">
          <span>{user?.display_name || user?.username || '未登录'}</span>
          <button onClick={async () => { await logout(); nav('/login') }} className="flex items-center gap-1 hover:text-white"><LogOut className="w-3.5 h-3.5" />退出</button>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-[1320px] mx-auto p-6"><Outlet /></div>
      </main>
    </div>
  )
}

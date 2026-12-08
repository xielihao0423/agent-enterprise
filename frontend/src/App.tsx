import { Navigate, Route, Routes } from 'react-router-dom';
import { useEffect, useState } from 'react';
import type { User } from './types';
import { clearToken, me } from './lib/api';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import OverviewPage from './pages/OverviewPage';
import AgentsPage from './pages/AgentsPage';
import AgentDetailPage from './pages/AgentDetailPage';
import RoleFilesPage from './pages/RoleFilesPage';
import ModelsPage from './pages/ModelsPage';
import SkillsPage from './pages/SkillsPage';
import KnowledgePage from './pages/KnowledgePage';
import MemoryPage from './pages/MemoryPage';
import FeishuPage from './pages/FeishuPage';
import ChatPage from './pages/ChatPage';
import SessionDetailPage from './pages/SessionDetailPage';
import AuditPage from './pages/AuditPage';

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    me().then((current) => { if (!cancelled) setUser(current); })
      .catch(() => clearToken())
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);

  if (loading) return <div className="grid min-h-screen place-items-center text-sm text-muted">正在加载平台…</div>;
  if (!user) return <LoginPage onLogin={setUser} />;

  return (
    <Layout user={user} onLogout={() => { clearToken(); setUser(null); }}>
      <Routes>
        <Route path="/" element={<OverviewPage user={user} />} />
        <Route path="/login" element={<Navigate to="/" replace />} />
        <Route path="/agents" element={<AgentsPage />} />
        <Route path="/agents/:id" element={<AgentDetailPage />} />
        <Route path="/agents/:id/roles" element={<Navigate to="../?tab=roles" replace />} />
        <Route path="/agents/:id/memories" element={<Navigate to="../?tab=memory" replace />} />
        <Route path="/roles" element={<RoleFilesPage />} />
        <Route path="/models" element={<ModelsPage />} />
        <Route path="/skills" element={<SkillsPage />} />
        <Route path="/knowledge-bases" element={<KnowledgePage />} />
        <Route path="/memory" element={<MemoryPage />} />
        <Route path="/feishu-bots" element={<FeishuPage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/sessions" element={<Navigate to="/chat" replace />} />
        <Route path="/sessions/:id" element={<SessionDetailPage />} />
        <Route path="/audit" element={<AuditPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}

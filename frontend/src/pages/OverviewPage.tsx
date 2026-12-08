import { useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { Agent, ChatSession, Page, User } from '../types';
import { Panel, StatusPill } from '../components/ui';

export default function OverviewPage({ user }: { user: User }) {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);

  useEffect(() => {
    if (user.role !== 'admin') return;
    void api<Page<Agent>>('/api/agents?page_size=100').then((data) => setAgents(data.items)).catch(() => undefined);
    void api<Page<ChatSession>>('/api/sessions?page_size=100').then((data) => setSessions(data.items)).catch(() => undefined);
  }, [user.role]);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-4">
        <Panel title="活跃 Agent"><strong className="text-3xl">{agents.filter((agent) => agent.status === 'active').length}</strong></Panel>
        <Panel title="会话"><strong className="text-3xl">{sessions.length}</strong></Panel>
        <Panel title="运行时"><strong className="text-3xl">veadk</strong><p className="text-xs text-muted">无 auto/native/fake 降级</p></Panel>
        <Panel title="安全"><strong className="text-3xl">AES-GCM</strong><p className="text-xs text-muted">JWT · PBKDF2 · CORS 白名单</p></Panel>
      </div>
      <Panel title="最近 Agent">
        {agents.length ? (
          <table className="w-full text-left text-sm">
            <thead><tr><th>名称</th><th>状态</th><th>描述</th><th>更新时间</th></tr></thead>
            <tbody>
              {agents.slice(0, 8).map((agent) => (
                <tr key={agent.id} className="border-t" style={{ borderColor: 'var(--brand-color-border)' }}>
                  <td className="py-2">{agent.name}</td><td><StatusPill status={agent.status} /></td><td className="text-muted">{agent.description}</td><td className="text-muted">{new Date(agent.updated_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="text-sm text-muted">暂无 Agent 数据。</p>}
      </Panel>
    </div>
  );
}

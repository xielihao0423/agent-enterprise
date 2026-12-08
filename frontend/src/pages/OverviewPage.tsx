import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';
import type { Agent, ChatSession, Page, User } from '../types';
import { Card, Empty, Spinner, StatusPill } from '../components/ui';

export default function OverviewPage({ user }: { user: User }) {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (user.role !== 'admin') { setLoading(false); return; }
    void Promise.all([
      api<Page<Agent>>('/api/agents?page_size=100'),
      api<Page<ChatSession>>('/api/sessions?page_size=100'),
    ]).then(([agentData, sessionData]) => { setAgents(agentData.items); setSessions(sessionData.items); })
      .finally(() => setLoading(false));
  }, [user.role]);

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      {loading ? <Spinner /> : <>
        <div className="mb-4 grid gap-4 md:grid-cols-4">
          <Card className="p-4"><span className="text-[11px] font-semibold text-muted">活跃 Agent</span><strong className="mt-2 block text-2xl font-semibold">{agents.filter((agent) => agent.status === 'active').length}</strong></Card>
          <Card className="p-4"><span className="text-[11px] font-semibold text-muted">会话</span><strong className="mt-2 block text-2xl font-semibold">{sessions.length}</strong></Card>
          <Card className="p-4"><span className="text-[11px] font-semibold text-muted">停用 Agent</span><strong className="mt-2 block text-2xl font-semibold">{agents.filter((agent) => agent.status === 'inactive').length}</strong></Card>
          <Card className="p-4"><span className="text-[11px] font-semibold text-muted">已删除</span><strong className="mt-2 block text-2xl font-semibold">{agents.filter((agent) => agent.status === 'deleted').length}</strong></Card>
        </div>
        <Card>
          <div className="flex items-center justify-between border-b border-lineSoft px-4 py-3"><h2 className="text-sm font-semibold">最近 Agent</h2><Link className="app-ghost" to="/agents">查看全部</Link></div>
          {agents.length ? <div className="overflow-x-auto"><table className="w-full text-[13px]"><thead><tr className="bg-canvas text-left text-[11px] text-muted"><th className="px-4 py-2.5">Agent</th><th>状态</th><th>描述</th><th>更新时间</th></tr></thead><tbody>
            {agents.slice(0, 8).map((agent) => <tr key={agent.id} className="border-b border-lineSoft"><td className="px-4 py-2.5 font-semibold"><Link to={`/agents/${agent.id}`}>{agent.name}</Link></td><td className="px-4"><StatusPill status={agent.status} /></td><td className="max-w-[360px] truncate px-4 text-ink600">{agent.description}</td><td className="px-4 text-muted">{new Date(agent.updated_at).toLocaleString()}</td></tr>)}
          </tbody></table></div> : <div className="p-4"><Empty title="暂无 Agent" description="创建 Agent 后，这里会显示最近配置与状态。" /></div>}
        </Card>
      </>}
    </div>
  );
}

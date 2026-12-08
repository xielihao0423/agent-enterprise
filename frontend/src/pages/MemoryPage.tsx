import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';
import type { Agent, Page } from '../types';
import { Empty, PageHeader, Spinner, StatusPill } from '../components/ui';

export default function MemoryPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    void api<Page<Agent>>('/api/agents?page_size=100')
      .then((data) => setAgents(data.items.filter((item) => item.status !== 'deleted')))
      .finally(() => setLoading(false));
  }, []);
  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="构建 / 长期记忆" title="长期记忆" description="选择 Agent 后管理 Agent / 用户 / 会话三级记忆。" />
      {loading ? <Spinner /> : agents.length ? <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{agents.map((agent) => (
        <Link key={agent.id} to={`/agents/${agent.id}?tab=memory`} className="app-card p-4 transition hover:border-brand"><div className="flex items-center justify-between"><strong>{agent.name}</strong><StatusPill status={agent.status} /></div><p className="mt-2 text-xs text-muted">{agent.description}</p></Link>
      ))}</div> : <Empty title="暂无 Agent" description="创建 Agent 后即可管理长期记忆。" />}
    </div>
  );
}

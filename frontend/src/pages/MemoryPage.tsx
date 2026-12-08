import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../lib/api';
import type { Memory, Page } from '../types';
import { Empty, ErrorText, Field, Panel, StatusPill } from '../components/ui';

export default function MemoryPage() {
  const { id } = useParams();
  const agentId = Number(id);
  const [memories, setMemories] = useState<Memory[]>([]);
  const [scope, setScope] = useState('agent');
  const [content, setContent] = useState('');
  const [userId, setUserId] = useState('');
  const [sessionId, setSessionId] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const query = new URLSearchParams({ page_size: '100', scope });
    if (scope === 'user' && userId) query.set('user_id', userId);
    if (scope === 'session' && sessionId) query.set('session_id', sessionId);
    setMemories((await api<Page<Memory>>(`/api/agents/${agentId}/memories?${query}`)).items);
  }, [agentId, scope, userId, sessionId]);
  useEffect(() => { void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败')); }, [load]);

  async function create() {
    await api(`/api/agents/${agentId}/memories`, { method: 'POST', body: JSON.stringify({ scope, content, user_id: userId ? Number(userId) : null, session_id: sessionId ? Number(sessionId) : null, source: 'manual' }) });
    setContent(''); await load();
  }
  async function clear() {
    const query = new URLSearchParams({ scope });
    if (scope === 'user' && userId) query.set('user_id', userId);
    if (scope === 'session' && sessionId) query.set('session_id', sessionId);
    await api(`/api/agents/${agentId}/memories?${query}`, { method: 'DELETE' });
    await load();
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <Panel title={`长期记忆 · Agent ${agentId}`} action={<button className="app-danger" onClick={() => void clear().catch((err) => setError(err instanceof Error ? err.message : '清理失败'))}>按作用域清理</button>}>
        <ErrorText error={error} />
        {memories.length ? <table className="w-full text-left text-sm"><thead><tr><th>作用域</th><th>内容</th><th>来源</th><th>时间</th></tr></thead><tbody>
          {memories.map((memory) => <tr key={memory.id} className="border-t" style={{ borderColor: 'var(--brand-color-border)' }}><td className="py-2"><StatusPill status={memory.scope} /></td><td>{memory.content}</td><td className="text-muted">{memory.source}</td><td className="text-muted">{new Date(memory.created_at).toLocaleString()}</td></tr>)}
        </tbody></table> : <Empty title="暂无记忆" description="手动写入或由运行时自动写入。" />}
      </Panel>
      <Panel title="手动写入">
        <div className="space-y-3">
          <Field label="作用域"><select className="app-select" value={scope} onChange={(e) => setScope(e.target.value)}><option value="agent">Agent</option><option value="user">用户</option><option value="session">会话</option></select></Field>
          {scope === 'user' ? <Field label="用户 ID"><input className="app-input" value={userId} onChange={(e) => setUserId(e.target.value)} /></Field> : null}
          {scope === 'session' ? <Field label="会话 ID"><input className="app-input" value={sessionId} onChange={(e) => setSessionId(e.target.value)} /></Field> : null}
          <Field label="记忆内容"><textarea className="app-textarea" rows={4} value={content} onChange={(e) => setContent(e.target.value)} /></Field>
          <button className="app-primary w-full" onClick={() => void create().catch((err) => setError(err instanceof Error ? err.message : '写入失败'))}>写入</button>
        </div>
      </Panel>
    </div>
  );
}

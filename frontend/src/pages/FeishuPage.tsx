import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { Agent, FeishuBot, Page } from '../types';
import { Empty, ErrorText, Field, PageHeader, Panel, StatusPill } from '../components/ui';

export default function FeishuPage() {
  const [bots, setBots] = useState<FeishuBot[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [name, setName] = useState('');
  const [appId, setAppId] = useState('');
  const [appSecret, setAppSecret] = useState('');
  const [verificationToken, setVerificationToken] = useState('');
  const [mode, setMode] = useState('webhook');
  const [agentId, setAgentId] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setBots((await api<Page<FeishuBot>>('/api/feishu-bots?page_size=100')).items);
    const agentData = (await api<Page<Agent>>('/api/agents?page_size=100')).items.filter((agent) => agent.status !== 'deleted');
    setAgents(agentData);
    if (agentData.length && !agentId) setAgentId(String(agentData[0].id));
  }, [agentId]);
  useEffect(() => { void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败')); }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    await api('/api/feishu-bots', { method: 'POST', body: JSON.stringify({ name, app_id: appId, app_secret: appSecret, verification_token: verificationToken, mode, agent_id: agentId ? Number(agentId) : null }) });
    setName(''); setAppId(''); setAppSecret(''); setVerificationToken(''); await load();
  }

  async function bind(botId: number, newAgentId: string) {
    await api(`/api/feishu-bots/${botId}/agent-binding`, { method: 'PUT', body: JSON.stringify({ agent_id: newAgentId ? Number(newAgentId) : null }) });
    await load();
  }

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="构建 / 飞书" title="飞书机器人" description="管理 Webhook 与长连接机器人，并绑定 Agent。" />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <Panel title="飞书机器人">
        <ErrorText error={error} />
        {bots.length ? <table className="w-full text-left text-sm"><thead><tr><th>名称</th><th>App ID</th><th>模式</th><th>状态</th><th>绑定 Agent</th></tr></thead><tbody>
          {bots.map((bot) => <tr key={bot.id} className="border-t border-line">
            <td className="py-2"><strong>{bot.name}</strong><div className="text-xs text-muted">Secret {bot.app_secret_masked}</div></td><td className="font-mono">{bot.app_id}</td><td>{bot.mode}</td><td><StatusPill status={bot.status} /></td>
            <td><select className="app-select" value={bot.agent_id ? String(bot.agent_id) : ''} onChange={(event) => void bind(bot.id, event.target.value).catch((err) => setError(err instanceof Error ? err.message : '绑定失败'))}><option value="">未绑定</option>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></td>
          </tr>)}
        </tbody></table> : <Empty title="暂无机器人" description="配置飞书应用后可使用 Webhook 或长连接。" />}
      </Panel>
      <Panel title="创建机器人">
        <form className="space-y-3" onSubmit={create}>
          <Field label="名称"><input className="app-input" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
          <Field label="App ID"><input className="app-input" value={appId} onChange={(e) => setAppId(e.target.value)} required /></Field>
          <Field label="App Secret"><input className="app-input" type="password" value={appSecret} onChange={(e) => setAppSecret(e.target.value)} required /></Field>
          <Field label="验证 Token"><input className="app-input" value={verificationToken} onChange={(e) => setVerificationToken(e.target.value)} /></Field>
          <Field label="接入模式"><select className="app-select" value={mode} onChange={(e) => setMode(e.target.value)}><option value="webhook">Webhook</option><option value="long_connection">长连接</option></select></Field>
          <Field label="绑定 Agent"><select className="app-select" value={agentId} onChange={(e) => setAgentId(e.target.value)}>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></Field>
          <button className="app-primary w-full">创建</button>
        </form>
      </Panel>
      </div>
    </div>
  );
}

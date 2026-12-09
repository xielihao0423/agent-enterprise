import { useCallback, useEffect, useState } from 'react';
import { QrCode, RefreshCw, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import type { Agent, FeishuBot, Page } from '../types';
import { Empty, ErrorText, Field, Modal, PageHeader, Panel, StatusPill } from '../components/ui';

export default function FeishuPage() {
  const [bots, setBots] = useState<FeishuBot[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [name, setName] = useState('');
  const [mode, setMode] = useState('long_connection');
  const [agentId, setAgentId] = useState('');
  const [error, setError] = useState('');
  const [scanTarget, setScanTarget] = useState<FeishuBot | null>(null);
  const [scanSvg, setScanSvg] = useState('');
  const [scanCode, setScanCode] = useState('');
  const [scanExpiresAt, setScanExpiresAt] = useState('');
  const [appId, setAppId] = useState('');
  const [appSecret, setAppSecret] = useState('');
  const [verificationToken, setVerificationToken] = useState('');
  const [encryptKey, setEncryptKey] = useState('');
  const [scanBusy, setScanBusy] = useState(false);

  const load = useCallback(async () => {
    setBots((await api<Page<FeishuBot>>('/api/feishu-bots?page_size=100')).items);
    const agentData = (await api<Page<Agent>>('/api/agents?page_size=100')).items.filter((agent) => agent.status !== 'deleted');
    setAgents(agentData);
    if (agentData.length && !agentId) setAgentId(String(agentData[0].id));
  }, [agentId]);
  useEffect(() => { void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败')); }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    await api('/api/feishu-bots', { method: 'POST', body: JSON.stringify({ name, mode, agent_id: agentId ? Number(agentId) : null }) });
    setName(''); await load();
  }

  async function generateScan(bot: FeishuBot) {
    setScanBusy(true); setError('');
    try {
      const result = await api<{ bot_id: number; binding_code: string; qr_svg: string; expires_at: string }>(`/api/feishu-bots/${bot.id}/scan`, { method: 'POST' });
      setScanTarget(bot); setScanSvg(result.qr_svg); setScanCode(result.binding_code); setScanExpiresAt(new Date(result.expires_at).toLocaleString());
    } catch (err) { setError(err instanceof Error ? err.message : '生成二维码失败'); }
    finally { setScanBusy(false); }
  }

  async function confirmScan() {
    if (!scanTarget || !scanCode) return;
    setScanBusy(true); setError('');
    try {
      await api(`/api/feishu-bots/${scanTarget.id}/scan/confirm`, { method: 'POST', body: JSON.stringify({ binding_code: scanCode, app_id: appId, app_secret: appSecret, verification_token: verificationToken, encrypt_key: encryptKey }) });
      setScanTarget(null); setScanSvg(''); setScanCode(''); setAppId(''); setAppSecret(''); setVerificationToken(''); setEncryptKey('');
      await load();
    } catch (err) { setError(err instanceof Error ? err.message : '扫码确认失败'); }
    finally { setScanBusy(false); }
  }

  async function bind(botId: number, newAgentId: string) {
    await api(`/api/feishu-bots/${botId}/agent-binding`, { method: 'PUT', body: JSON.stringify({ agent_id: newAgentId ? Number(newAgentId) : null }) });
    await load();
  }

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="构建 / 飞书" title="飞书机器人" description="创建后生成二维码，由飞书管理员扫码完成授权绑定。" />
      <ErrorText error={error} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title="飞书机器人">
          {bots.length ? <table className="w-full text-left text-sm"><thead><tr><th>名称</th><th>App ID</th><th>模式</th><th>状态</th><th>绑定 Agent</th><th>操作</th></tr></thead><tbody>
            {bots.map((bot) => <tr key={bot.id} className="border-t border-line">
              <td className="py-2"><strong>{bot.name}</strong><div className="text-xs text-muted">Secret {bot.app_secret_masked || '未绑定'}</div></td>
              <td className="font-mono">{bot.app_id || '—'}</td><td>{bot.mode === 'long_connection' ? '长连接' : 'Webhook'}</td><td><StatusPill status={bot.status} /></td>
              <td><select className="app-select" value={bot.agent_id ? String(bot.agent_id) : ''} onChange={(event) => void bind(bot.id, event.target.value).catch((err) => setError(err instanceof Error ? err.message : '绑定失败'))}><option value="">未绑定</option>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></td>
              <td className="space-y-1"><button className="app-primary !min-h-[26px] !px-2 !text-[11px]" disabled={scanBusy} onClick={() => void generateScan(bot)}><QrCode size={12} />扫码绑定</button><button className="app-danger !min-h-[26px] !px-2 !text-[11px]" onClick={() => void api(`/api/feishu-bots/${bot.id}`, { method: 'DELETE' }).then(() => load())}><Trash2 size={12} />删除</button></td>
            </tr>)}
          </tbody></table> : <Empty title="暂无机器人" description="创建机器人后生成二维码，由飞书扫码完成绑定。" />}
        </Panel>
        <Panel title="创建机器人">
          <form className="grid gap-3" onSubmit={create}>
            <Field label="名称"><input className="app-input" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
            <Field label="接入模式"><select className="app-select" value={mode} onChange={(e) => setMode(e.target.value)}><option value="long_connection">长连接</option><option value="webhook">Webhook</option></select></Field>
            <Field label="默认绑定 Agent"><select className="app-select" value={agentId} onChange={(e) => setAgentId(e.target.value)}>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></Field>
            <button className="app-primary w-full">创建</button>
          </form>
        </Panel>
      </div>

      {scanTarget ? (
        <Modal title={`扫码绑定：${scanTarget.name}`} subtitle={`绑定码有效期至 ${scanExpiresAt}`} onClose={() => setScanTarget(null)} width="max-w-3xl" footer={<>
          <button className="app-ghost" onClick={() => void generateScan(scanTarget)}><RefreshCw size={14} />重新生成</button>
          <button className="app-primary" disabled={scanBusy || !appId || !appSecret} onClick={() => void confirmScan()}>{scanBusy ? '确认中…' : '确认绑定完成'}</button>
        </>}>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="grid place-items-center gap-3">
              <div className="w-56 rounded-card border border-line bg-white p-3" dangerouslySetInnerHTML={{ __html: scanSvg }} />
              <code className="break-all text-[10px] text-muted">{scanCode}</code>
              <p className="text-center text-[11px] text-muted">飞书管理员扫码后，填入飞书回调的 App ID / Secret 完成确认。</p>
            </div>
            <div className="grid gap-3">
              <Field label="App ID"><input className="app-input" value={appId} onChange={(e) => setAppId(e.target.value)} required /></Field>
              <Field label="App Secret"><input className="app-input" type="password" value={appSecret} onChange={(e) => setAppSecret(e.target.value)} required /></Field>
              <Field label="Verification Token（可选）"><input className="app-input" value={verificationToken} onChange={(e) => setVerificationToken(e.target.value)} /></Field>
              <Field label="Encrypt Key（可选）"><input className="app-input" value={encryptKey} onChange={(e) => setEncryptKey(e.target.value)} /></Field>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

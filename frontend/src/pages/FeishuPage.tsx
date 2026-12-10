import { useCallback, useEffect, useState } from 'react';
import { ExternalLink, Plus, QrCode, RefreshCw, ShieldCheck, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import type { Agent, FeishuBot, Page } from '../types';
import { Empty, ErrorText, Field, Modal, PageHeader, Panel, StatusPill } from '../components/ui';

type ScanResponse = { bot_id: number; binding_code: string; authorization_url: string; qr_svg: string; expires_at: string };

export default function FeishuPage() {
  const [bots, setBots] = useState<FeishuBot[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [name, setName] = useState('');
  const [mode, setMode] = useState('long_connection');
  const [agentId, setAgentId] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [scanTarget, setScanTarget] = useState<FeishuBot | null>(null);
  const [scanSvg, setScanSvg] = useState('');
  const [scanUrl, setScanUrl] = useState('');
  const [scanExpiresAt, setScanExpiresAt] = useState('');
  const [scanBusy, setScanBusy] = useState(false);

  const load = useCallback(async () => {
    setBots((await api<Page<FeishuBot>>('/api/feishu-bots?page_size=100')).items);
    const agentData = (await api<Page<Agent>>('/api/agents?page_size=100')).items.filter((agent) => agent.status !== 'deleted');
    setAgents(agentData);
    setAgentId((previous) => previous || String(agentData[0]?.id ?? ''));
  }, []);
  useEffect(() => { void load().catch((err) => setError(err instanceof Error ? err.message : '加载失败')); }, [load]);

  async function generateScan(bot: FeishuBot) {
    setScanBusy(true); setError(''); setSuccess('');
    try {
      const result = await api<ScanResponse>(`/api/feishu-bots/${bot.id}/scan`, { method: 'POST' });
      setScanTarget(bot);
      setScanSvg(result.qr_svg);
      setScanUrl(result.authorization_url);
      setScanExpiresAt(new Date(result.expires_at).toLocaleString());
    } catch (err) { setError(err instanceof Error ? err.message : '获取飞书官方二维码失败'); }
    finally { setScanBusy(false); }
  }

  async function create() {
    setError(''); setSuccess('');
    try {
      const bot = await api<FeishuBot>('/api/feishu-bots', { method: 'POST', body: JSON.stringify({ name, mode, agent_id: agentId ? Number(agentId) : null }) });
      setCreateOpen(false); setName('');
      await load();
      await generateScan(bot);
    } catch (err) { setError(err instanceof Error ? err.message : '创建机器人失败'); }
  }

  useEffect(() => {
    if (!scanTarget) return;
    let stopped = false;
    const timer = window.setInterval(async () => {
      try {
        const data = await api<Page<FeishuBot>>('/api/feishu-bots?page_size=100');
        if (stopped) return;
        setBots(data.items);
        const latest = data.items.find((item) => item.id === scanTarget.id);
        if (latest?.status === 'online') {
          setSuccess(`飞书应用 ${latest.app_id} 已创建并完成绑定${latest.mode === 'long_connection' ? '，长连接将在事件路由生效后启动' : ''}`);
          setScanTarget(null);
        } else if (latest?.status === 'scan_failed') {
          setError('飞书扫码创建失败或授权已过期，请重新生成二维码');
          setScanTarget(null);
        }
      } catch { /* Keep the current QR visible during a transient polling error. */ }
    }, 2000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [scanTarget]);

  async function bind(botId: number, newAgentId: string) {
    await api(`/api/feishu-bots/${botId}/agent-binding`, { method: 'PUT', body: JSON.stringify({ agent_id: newAgentId ? Number(newAgentId) : null }) });
    await load();
  }

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader eyebrow="构建 / 飞书" title="飞书机器人" description="使用飞书官方 OAuth Device Flow 扫码创建应用，自动预置机器人权限并安全保存凭据。" actions={<>
        <button className="app-ghost" onClick={() => void load()}><RefreshCw size={14} />刷新</button>
        <button className="app-primary" onClick={() => { setError(''); setSuccess(''); setCreateOpen(true); }}><Plus size={14} />创建机器人</button>
      </>} />
      <ErrorText error={error} />
      {success ? <p className="mb-3 rounded border border-success/30 bg-successBg px-3 py-2 text-xs text-success">{success}</p> : null}
      <Panel title="飞书机器人">
        {bots.length ? <table className="w-full text-left text-sm"><thead><tr><th>名称</th><th>App ID</th><th>模式</th><th>状态</th><th>绑定 Agent</th><th>操作</th></tr></thead><tbody>
          {bots.map((bot) => <tr key={bot.id} className="border-t border-line">
            <td className="py-2"><strong>{bot.name}</strong><div className="text-xs text-muted">Secret {bot.app_secret_masked || '未生成'}</div></td>
            <td className="font-mono">{bot.app_id || '—'}</td><td>{bot.mode === 'long_connection' ? '长连接' : 'Webhook'}</td><td><StatusPill status={bot.status} /></td>
            <td><select className="app-select" value={bot.agent_id ? String(bot.agent_id) : ''} onChange={(event) => void bind(bot.id, event.target.value).catch((err) => setError(err instanceof Error ? err.message : '绑定失败'))}><option value="">未绑定</option>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></td>
            <td className="space-y-1">
              <button className="app-primary !min-h-[26px] !px-2 !text-[11px]" disabled={scanBusy || bot.status === 'online'} onClick={() => void generateScan(bot)}>
                <QrCode size={12} />{bot.app_id ? '重新扫码' : '扫码创建'}
              </button>
              <button className="app-danger !min-h-[26px] !px-2 !text-[11px]" onClick={() => void api(`/api/feishu-bots/${bot.id}`, { method: 'DELETE' }).then(() => load())}><Trash2 size={12} />删除</button>
            </td>
          </tr>)}
        </tbody></table> : <div className="p-4"><Empty title="暂无机器人" description="点击“创建机器人”按钮开始。" action={<button className="app-primary" onClick={() => setCreateOpen(true)}><Plus size={14} />创建机器人</button>} /></div>}
      </Panel>

      {createOpen ? (
        <Modal title="创建飞书机器人" subtitle="创建成功后自动弹出官方扫码页。" onClose={() => setCreateOpen(false)} width="max-w-xl" footer={<>
          <button className="app-ghost" onClick={() => setCreateOpen(false)}>取消</button>
          <button className="app-primary" disabled={scanBusy || !name.trim()} onClick={() => void create()}><QrCode size={14} />创建并扫码</button>
        </>}>
          <div className="grid gap-3">
            <Field label="名称"><input className="app-input" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
            <Field label="接入模式"><select className="app-select" value={mode} onChange={(e) => setMode(e.target.value)}><option value="long_connection">长连接（推荐）</option><option value="webhook">Webhook</option></select></Field>
            <Field label="默认绑定 Agent"><select className="app-select" value={agentId} onChange={(e) => setAgentId(e.target.value)}>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}</select></Field>
            <p className="text-[11px] text-muted">Webhook 回调地址等敏感开发配置不能通过官方 addons 预置，仍需在飞书开发者后台配置。</p>
          </div>
        </Modal>
      ) : null}

      {scanTarget ? (
        <Modal title={`飞书扫码创建：${scanTarget.name}`} subtitle={`请在有效期内完成授权：${scanExpiresAt}`} onClose={() => setScanTarget(null)} width="max-w-xl" footer={<>
          <button className="app-ghost" disabled={scanBusy} onClick={() => void generateScan(scanTarget)}><RefreshCw size={14} />重新生成</button>
          <a className="app-primary" href={scanUrl} target="_blank" rel="noreferrer"><ExternalLink size={14} />打开官方授权页</a>
        </>}>
          <div className="grid justify-items-center gap-4">
            <div className="w-64 rounded-card border border-line bg-white p-4" dangerouslySetInnerHTML={{ __html: scanSvg }} />
            <p className="text-center text-xs text-muted">使用飞书 App 扫码，在官方确认页检查并确认创建。成功后此窗口会自动关闭。</p>
            <div className="w-full rounded-lg border border-lineSoft bg-canvas p-3">
              <strong className="flex items-center gap-1.5 text-xs text-ink"><ShieldCheck size={14} className="text-brand" />预置的最小机器人能力</strong>
              <ul className="mt-2 grid gap-1 font-mono text-[10px] text-ink600">
                <li>im:message:send_as_bot</li><li>im:message.p2p_msg:readonly</li><li>im:message.group_at_msg:readonly</li><li>im:message:readonly</li><li>事件：im.message.receive_v1</li>
              </ul>
            </div>
            <a className="text-[11px] text-brand hover:underline" href="https://open.feishu.cn/document/mcp_open_tools/scan-to-create-an-app-in-one-click" target="_blank" rel="noreferrer">查看飞书官方说明</a>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

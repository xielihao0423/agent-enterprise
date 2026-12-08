import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../lib/api';
import type { Agent, Page, RoleFile, RoleVersion } from '../types';
import { Empty, ErrorText, Panel } from '../components/ui';

const roleTypes = ['Agent.md', 'USER.md', 'IDENTITY.md', 'SOUL.md'];

export default function RoleFilesPage() {
  const { id } = useParams();
  const agentId = Number(id);
  const [agent, setAgent] = useState<Agent | null>(null);
  const [files, setFiles] = useState<RoleFile[]>([]);
  const [currentType, setCurrentType] = useState(roleTypes[0]);
  const [content, setContent] = useState('');
  const [versions, setVersions] = useState<RoleVersion[]>([]);
  const [error, setError] = useState('');

  const loadVersions = useCallback(async (fileType: string) => {
    const data = await api<Page<RoleVersion>>(`/api/agents/${agentId}/roles/${fileType}/versions?page_size=100`);
    setVersions(data.items);
  }, [agentId]);

  useEffect(() => {
    if (!Number.isFinite(agentId)) return;
    void api<Agent>(`/api/agents/${agentId}`).then(setAgent).catch(() => undefined);
    void api<RoleFile[]>(`/api/agents/${agentId}/roles`).then((data) => {
      setFiles(data);
      const current = data.find((file) => file.file_type === currentType);
      setContent(current?.content ?? '');
    }).catch((err) => setError(err instanceof Error ? err.message : '加载失败'));
  }, [agentId, currentType]);

  useEffect(() => { if (Number.isFinite(agentId)) void loadVersions(currentType).catch(() => undefined); }, [agentId, currentType, loadVersions]);

  async function save() {
    const file = files.find((item) => item.file_type === currentType);
    if (file && file.content === content) return;
    await api<RoleFile>(`/api/agents/${agentId}/roles/${currentType}`, { method: 'PUT', body: JSON.stringify({ content }) });
    const data = await api<RoleFile[]>(`/api/agents/${agentId}/roles`);
    setFiles(data);
    await loadVersions(currentType);
  }

  async function restore(versionId: number) {
    await api(`/api/agents/${agentId}/roles/${currentType}/versions/${versionId}/restore`, { method: 'POST' });
    const data = await api<RoleFile[]>(`/api/agents/${agentId}/roles`);
    setFiles(data);
    setContent(data.find((file) => file.file_type === currentType)?.content ?? '');
    await loadVersions(currentType);
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <Panel title={`${agent?.name ?? 'Agent'} 角色文件`}>
        <ErrorText error={error} />
        <div className="mb-3 flex flex-wrap gap-2">
          {roleTypes.map((type) => (
            <button key={type} className={type === currentType ? 'app-primary' : 'app-ghost'} onClick={() => { setCurrentType(type); const target = files.find((file) => file.file_type === type); setContent(target?.content ?? ''); }}>{type}</button>
          ))}
        </div>
        <textarea className="app-textarea" rows={16} value={content} onChange={(event) => setContent(event.target.value)} />
        <div className="mt-3 flex items-center gap-3">
          <button className="app-primary" onClick={() => void save().catch((err) => setError(err instanceof Error ? err.message : '保存失败'))}>保存并生成版本</button>
          <span className="text-xs text-muted">外部 Skill 正文不会进入 system prompt。</span>
        </div>
      </Panel>
      <Panel title="版本历史">
        {versions.length ? (
          <ol className="space-y-3">
            {versions.map((version) => (
              <li key={version.id} className="rounded border p-3" style={{ borderColor: 'var(--brand-color-border)' }}>
                <div className="flex justify-between text-sm"><strong>v{version.version_number}</strong><span className="text-muted">{new Date(version.created_at).toLocaleString()}</span></div>
                <p className="text-xs text-muted">{version.author} · {version.note}</p>
                <button className="app-ghost mt-2 !px-2 !py-1" onClick={() => void restore(version.id)}>回溯此版本</button>
              </li>
            ))}
          </ol>
        ) : <Empty title="暂无版本" description="保存角色文件后自动生成快照。" />}
      </Panel>
    </div>
  );
}

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { FolderSearch, LibraryBig, RefreshCw } from 'lucide-react';
import { api } from '../lib/api';
import type { Page, Skill, SkillDetail, SkillScan } from '../types';
import { Card, Empty, ErrorText, Modal, PageHeader, Spinner, formatSize } from '../components/ui';

export default function SkillsPage() {
  const [skills, setSkills] = useState<Skill[]>([]);
  const [scan, setScan] = useState<SkillScan | null>(null);
  const [keyword, setKeyword] = useState('');
  const [source, setSource] = useState('all');
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [detail, setDetail] = useState<SkillDetail | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const uploadRef = useRef<HTMLInputElement | null>(null);

  const load = useCallback(async () => {
    try {
      const [skillData, scanData] = await Promise.all([
        api<Page<Skill>>('/api/skills?page_size=100'),
        api<SkillScan>('/api/skills/directories'),
      ]);
      setSkills(skillData.items); setScan(scanData);
    } catch (err) { setError(err instanceof Error ? err.message : '加载失败'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const pending = useMemo(() => skills.filter((item) => item.status === 'pending' && item.requires_approval), [skills]);
  const sources = useMemo(() => [...new Set(skills.map((item) => item.source_dir).filter(Boolean))], [skills]);
  const filtered = useMemo(() => {
    const value = keyword.trim().toLowerCase();
    return skills.filter((item) => {
      const sourceMatched = source === 'all' || item.source_dir === source;
      const keywordMatched = !value || [item.name, item.description, item.relative_dir, item.source_dir].some((field) => field.toLowerCase().includes(value));
      return sourceMatched && keywordMatched;
    });
  }, [keyword, skills, source]);

  async function rescan() {
    setScanning(true);
    try { setScan(await api<SkillScan>('/api/skills/scan', { method: 'POST' })); await load(); }
    catch (err) { setError(err instanceof Error ? err.message : '扫描失败'); }
    finally { setScanning(false); }
  }

  async function review(id: number, approved: boolean) {
    setBusyId(id);
    try { await api(`/api/skills/${id}/${approved ? 'approve' : 'reject'}`, { method: 'POST' }); await load(); }
    catch (err) { setError(err instanceof Error ? err.message : '审批失败'); }
    finally { setBusyId(null); }
  }

  async function upload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError('');
    try {
      const form = new FormData();
      form.append('file', file);
      await api('/api/skills/upload', { method: 'POST', body: form });
      setUploadOpen(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : '上传失败');
    } finally {
      setUploading(false);
      if (uploadRef.current) uploadRef.current.value = '';
    }
  }

  async function openDetail(id: number) {
    setBusyId(id);
    try { setDetail(await api<SkillDetail>(`/api/skills/${id}`)); }
    catch (err) { setError(err instanceof Error ? err.message : '加载详情失败'); }
    finally { setBusyId(null); }
  }

  return (
    <div className="mx-auto w-full max-w-[1320px] px-8 py-7">
      <PageHeader
        eyebrow="构建 / Skill"
        title="Skill 库"
        description="统一扫描、审批与查看平台内可用的 Skill。"
        actions={<>
          <button className="app-ghost" onClick={() => setUploadOpen(true)}>上传 Skill</button>
          <button className="app-primary" disabled={scanning} onClick={() => void rescan()}>{scanning ? '扫描中…' : '重新扫描'}</button>
        </>}
      />

      <Card className="mb-4">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-lineSoft px-4 py-3.5">
          <div className="flex items-center gap-3">
            <span className="grid h-[34px] w-[34px] place-items-center rounded-[10px] bg-brand-soft text-brand"><FolderSearch size={18} /></span>
            <div><strong className="block text-[13px]">扫描目录</strong><p className="text-[11px] text-muted">按顺序扫描，同名技能以先扫描到的目录为准。</p></div>
          </div>
          <span className="pill pill-info">{scan ? `${scan.total} 个技能 · ${scan.existing_directories}/${scan.directories.length} 个目录存在` : '加载中…'}</span>
        </div>
        <div className="grid md:grid-cols-2 xl:grid-cols-3">
          {scan?.directories.map((directory) => (
            <div key={directory.path} className={`flex min-h-[52px] items-center justify-between gap-3 border-b border-r border-lineSoft px-4 py-2.5 ${directory.exists ? '' : 'bg-canvas opacity-80'}`}>
              <div className="grid min-w-0 gap-0.5"><code className="overflow-wrap-anywhere text-[11px] text-ink">{directory.path}</code><small className="text-[10px] text-muted">{directory.exists ? `发现 ${directory.discovered} 个 SKILL.md` : '目录不存在'}</small></div>
              <span className={`pill ${directory.exists && directory.accepted ? 'pill-good' : 'pill-neutral'}`}>{directory.exists && directory.accepted ? `计入 ${directory.accepted}` : '未发现'}</span>
            </div>
          ))}
        </div>
      </Card>

      {pending.length ? (
        <Card className="mb-4">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-lineSoft px-4 py-3.5">
            <div><strong className="block text-[13px]">待审批安装申请</strong><p className="text-[11px] text-muted">审批结果会立即生效，无需二次确认。</p></div>
            <span className="pill pill-warning">{pending.length} 项待审批</span>
          </div>
          {pending.map((item) => (
            <div key={item.id} className="flex flex-wrap items-center justify-between gap-4 border-b border-lineSoft px-4 py-3 last:border-b-0">
              <div className="grid min-w-0 gap-0.5"><strong className="text-xs text-ink">{item.name}</strong><span className="text-[10px] text-muted">{item.source_type} · {new Date(item.updated_at).toLocaleString()}</span><p className="text-[10px] text-muted">{item.description}</p></div>
              <div className="flex gap-1.5">
                <button className="app-primary !min-h-[26px] !bg-brand-soft !px-2 !text-[11px] !text-brand" disabled={busyId === item.id} onClick={() => void review(item.id, true)}>{busyId === item.id ? '处理中…' : '通过'}</button>
                <button className="app-danger !min-h-[26px] !px-2 !text-[11px]" disabled={busyId === item.id} onClick={() => void review(item.id, false)}>{busyId === item.id ? '处理中…' : '拒绝'}</button>
              </div>
            </div>
          ))}
        </Card>
      ) : null}

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-lineSoft px-4 py-3.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex w-80 items-center gap-1.5 rounded border border-line px-2.5 text-muted"><span>⌕</span><input className="min-w-0 flex-1 border-0 bg-transparent py-2 text-[13px] text-ink outline-none" value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="搜索名称、描述、目录或来源" aria-label="搜索 Skill" /></div>
            <label className="flex w-[280px] items-center gap-1.5 text-[11px] font-semibold text-muted">来源目录<select className="app-select" value={source} onChange={(event) => setSource(event.target.value)}><option value="all">全部来源</option>{sources.map((item) => <option key={item} value={item}>{item}</option>)}</select></label>
          </div>
          <span className="text-[11px] whitespace-nowrap text-muted">共 {skills.length} 个技能，筛选出 {filtered.length} 个</span>
        </div>
        <ErrorText error={error} />
        {loading ? <Spinner label="正在加载 Skill 库…" /> : filtered.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-[13px]">
              <thead><tr className="bg-canvas text-left text-[11px] text-muted"><th className="px-4 py-2.5">Skill</th><th>版本</th><th>来源目录</th><th>更新时间</th><th>操作</th></tr></thead>
              <tbody>
                {filtered.map((skill) => (
                  <tr key={skill.id} className="border-b border-lineSoft hover:bg-canvas">
                    <td className="px-4 py-2.5">
                      <div className="flex min-w-[220px] items-start gap-2.5">
                        <span className="grid h-[34px] w-[34px] place-items-center rounded-[10px] bg-violetBg text-violet"><LibraryBig size={18} /></span>
                        <div className="min-w-0"><strong className="block text-xs font-semibold text-ink">{skill.name}</strong><code className="block overflow-wrap-anywhere text-[10px] text-muted">{skill.relative_dir || skill.source_type}</code><div className="max-w-[360px] truncate text-[11px] text-ink600">{skill.description}</div></div>
                      </div>
                    </td>
                    <td className="px-4">{skill.version ? <span className="pill pill-violet">v{skill.version}</span> : <span className="text-muted">未标注</span>}</td>
                    <td className="px-4"><code className="overflow-wrap-anywhere text-[10px] text-muted">{skill.source_dir || '平台内置'}</code></td>
                    <td className="px-4 text-muted">{new Date(skill.updated_at).toLocaleString()}</td>
                    <td className="px-4"><button className="app-ghost !min-h-[26px] !px-2 !text-[11px]" disabled={busyId === skill.id} onClick={() => void openDetail(skill.id)}>{busyId === skill.id ? '处理中…' : '查看'}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : skills.length ? <div className="p-4"><Empty title="没有匹配的 Skill" description="请调整搜索关键词或来源目录筛选条件。" /></div> : <div className="p-4"><Empty title="暂无 Skill" description="当前目录中没有发现可用 Skill。" action={<button className="app-primary" disabled={scanning} onClick={() => void rescan()}><RefreshCw size={14} /> 重新扫描</button>} /></div>}
      </Card>

      {uploadOpen ? (
        <Modal
          title="上传 Skill"
          subtitle="支持上传 SKILL.md 或包含一个 SKILL.md 的 ZIP 包；上传后进入待审批状态。"
          onClose={() => setUploadOpen(false)}
          width="max-w-xl"
          footer={<>
            <button className="app-ghost" onClick={() => setUploadOpen(false)}>取消</button>
            <button className="app-primary" disabled={uploading} onClick={() => uploadRef.current?.click()}>{uploading ? '上传中…' : '选择文件并上传'}</button>
          </>}
        >
          <div className="grid gap-3">
            <div className="rounded-card border border-dashed border-line bg-canvas p-4 text-center text-xs text-muted">
              支持格式：SKILL.md、ZIP<br />ZIP 包必须且只能包含一个 SKILL.md，文件不能超过 10MB。
            </div>
            <p className="text-[11px] text-muted">外部与上传 Skill 的正文不会进入 system prompt；审批通过后仅绑定元数据可用。</p>
            <input ref={uploadRef} className="hidden" type="file" accept=".md,.zip" onChange={(event) => void upload(event)} />
          </div>
        </Modal>
      ) : null}

      {detail ? (
        <Modal title={detail.name} subtitle={detail.relative_dir || detail.source_type} onClose={() => setDetail(null)} width="max-w-4xl" footer={<button className="app-primary" onClick={() => setDetail(null)}>关闭</button>}>
          <div className="grid gap-4">
            <div className="grid gap-2.5 rounded-[10px] bg-canvas p-3 md:grid-cols-2">
              <div><span className="block text-[10px] text-muted">来源目录</span><strong className="overflow-wrap-anywhere text-[11px]">{detail.source_dir || '平台内置'}</strong></div>
              <div><span className="block text-[10px] text-muted">技能目录</span><strong className="overflow-wrap-anywhere text-[11px]">{detail.relative_dir || detail.source_type}</strong></div>
              <div><span className="block text-[10px] text-muted">SKILL.md 路径</span><strong className="overflow-wrap-anywhere text-[11px]">{detail.file_path || '—'}</strong></div>
              <div><span className="block text-[10px] text-muted">更新时间 / 大小</span><strong className="text-[11px]">{new Date(detail.updated_at).toLocaleString()} · {formatSize(detail.size)}</strong></div>
            </div>
            {Object.entries(detail.metadata).length ? <div className="flex flex-wrap gap-1.5">{Object.entries(detail.metadata).map(([key, value]) => <span key={key} className="pill pill-neutral">{key}: {Array.isArray(value) ? value.join(', ') : String(value)}</span>)}</div> : null}
            <div className="grid gap-2"><strong className="text-xs text-ink">SKILL.md</strong><pre className="max-h-[420px] overflow-auto rounded-[10px] border border-lineSoft bg-canvas p-3 text-[11px] whitespace-pre-wrap text-ink700">{detail.skill_md || '暂无内容'}</pre></div>
            <div className="grid gap-2"><strong className="text-xs text-ink">目录文件</strong>{detail.files.map((file) => <div key={file.path} className="flex justify-between gap-3 rounded border border-lineSoft bg-white px-2.5 py-2 text-[11px] text-ink600"><code>{file.path}</code><span>{formatSize(file.size)}</span></div>)}</div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

import type { ReactNode } from 'react';

interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({ children, className = '' }: CardProps) {
  return <section className={`app-card ${className}`}>{children}</section>;
}

export function Panel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <Card>
      <div className="flex items-center justify-between gap-3 border-b border-lineSoft px-4 py-3">
        <h2 className="text-sm font-semibold text-ink">{title}</h2>
        {action}
      </div>
      <div className="p-4">{children}</div>
    </Card>
  );
}

export function PageHeader({ eyebrow, title, description, actions }: { eyebrow: string; title: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
      <div>
        <p className="text-[11px] font-medium text-muted">{eyebrow}</p>
        <h2 className="mt-0.5 text-xl font-semibold tracking-tight text-ink">{title}</h2>
        {description ? <p className="mt-1 text-xs text-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

const statusMap: Record<string, { className: string; label: string }> = {
  active: { className: 'pill-good', label: '运行中' },
  inactive: { className: 'pill-warning', label: '已停用' },
  deleted: { className: 'pill-error', label: '已删除' },
  ready: { className: 'pill-good', label: 'Ready' },
  parsing: { className: 'pill-info', label: 'Parsing' },
  failed: { className: 'pill-error', label: 'Failed' },
  enabled: { className: 'pill-good', label: 'Enabled' },
  disabled: { className: 'pill-warning', label: 'Disabled' },
  pending: { className: 'pill-warning', label: '待审批' },
  online: { className: 'pill-good', label: 'Online' },
  scan_pending: { className: 'pill-info', label: '等待扫码' },
  scan_failed: { className: 'pill-error', label: '扫码失败' },
  offline: { className: 'pill-error', label: 'Offline' },
  success: { className: 'pill-good', label: '成功' },
  running: { className: 'pill-info', label: '进行中' },
  interrupted: { className: 'pill-warning', label: '已中断' },
  error: { className: 'pill-error', label: 'Error' },
  closed: { className: 'pill-error', label: '已关闭' },
  final: { className: 'pill-good', label: 'Final' },
  draft: { className: 'pill-info', label: 'Draft' },
  approved: { className: 'pill-good', label: '已通过' },
  rejected: { className: 'pill-warning', label: '已拒绝' },
};

export function StatusPill({ status }: { status: string }) {
  const item = statusMap[status] ?? { className: 'pill-neutral', label: status };
  return <span className={`pill ${item.className}`}>{item.label}</span>;
}

export function Empty({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="grid justify-items-center gap-2 rounded-card border border-dashed border-line bg-white px-6 py-10 text-center">
      <strong className="text-sm text-ink">{title}</strong>
      {description ? <p className="max-w-md text-xs text-muted">{description}</p> : null}
      {action}
    </div>
  );
}

export function ErrorText({ error }: { error?: string | null }) {
  if (!error) return null;
  return <p className="rounded border border-danger/30 bg-dangerBg px-3 py-2 text-xs font-semibold text-danger">{error}</p>;
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="grid gap-1 text-[11px] font-semibold text-ink600">
      <span>{label}</span>
      {children}
    </label>
  );
}

export function Modal({ title, subtitle, onClose, children, footer, width = 'max-w-3xl' }: { title: string; subtitle?: string; onClose: () => void; children: ReactNode; footer?: ReactNode; width?: string }) {
  return (
    <div className="fixed inset-0 z-[70] grid place-items-center bg-sidebar/50 p-5 backdrop-blur-[2px]">
      <div className={`relative w-full ${width} max-h-[88vh] overflow-auto rounded-card border border-line bg-white p-6 shadow-modal`}>
        <h2 className="text-xl font-semibold tracking-tight text-ink">{title}</h2>
        {subtitle ? <p className="mt-1 text-xs text-muted">{subtitle}</p> : null}
        <div className="mt-4">{children}</div>
        <div className="mt-5 flex justify-end gap-2">{footer}</div>
        <button className="absolute right-4 top-4 text-muted hover:text-ink" onClick={onClose} aria-label="关闭">×</button>
      </div>
    </div>
  );
}

export function Spinner({ label = '加载中…' }: { label?: string }) {
  return (
    <div className="grid place-items-center gap-2 py-10 text-xs text-muted">
      <span className="h-6 w-6 animate-spin rounded-full border-2 border-line border-t-brand" />
      {label}
    </div>
  );
}

export function formatSize(size: number): string {
  if (!Number.isFinite(size) || size <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const index = Math.min(units.length - 1, Math.floor(Math.log(size) / Math.log(1024)));
  const value = size / 1024 ** index;
  return `${value >= 10 || index === 0 ? Math.round(value) : value.toFixed(1)} ${units[index]}`;
}

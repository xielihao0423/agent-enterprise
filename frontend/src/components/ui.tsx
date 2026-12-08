import type { ReactNode } from 'react';

export function Panel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="app-card">
      <div className="mb-4 flex items-center justify-between gap-4">
        <h2 className="text-base font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function StatusPill({ status }: { status: string }) {
  const cls = status === 'active' || status === 'success' || status === 'ready' || status === 'enabled' || status === 'online' ? 'pill-good' : status === 'error' || status === 'failed' || status === 'deleted' ? 'pill-error' : 'pill-warning';
  return <span className={`pill ${cls}`}>{status}</span>;
}

export function Empty({ title, description }: { title: string; description?: string }) {
  return (
    <div className="rounded border border-dashed p-8 text-center" style={{ borderColor: 'var(--brand-color-border)' }}>
      <strong>{title}</strong>
      {description ? <p className="mt-1 text-sm text-muted">{description}</p> : null}
    </div>
  );
}

export function ErrorText({ error }: { error?: string | null }) {
  if (!error) return null;
  return <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>;
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="text-sm text-muted">{label}</span>
      {children}
    </label>
  );
}

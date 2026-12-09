import { useState } from 'react';
import { Check, ChevronRight, Copy, Wrench } from 'lucide-react';
import type { ToolCall } from '../types';
import { StatusPill } from './ui';

export function sessionKey(id: number, value?: string): string {
  return value || `sess_${String(id).padStart(6, '0')}`;
}

export function CopySessionKey({ id, value, compact = false }: { id: number; value?: string; compact?: boolean }) {
  const [copied, setCopied] = useState(false);
  const label = sessionKey(id, value);
  async function copy() {
    try {
      await navigator.clipboard.writeText(label);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1200);
    } catch {
      setCopied(false);
    }
  }
  return (
    <button
      type="button"
      className={`inline-flex max-w-full items-center gap-1 rounded font-mono text-[10px] text-muted transition hover:bg-brand-soft hover:text-brand ${compact ? 'px-1 py-0.5' : 'px-1.5 py-1'}`}
      onClick={(event) => { event.stopPropagation(); void copy(); }}
      title="复制 Session ID"
    >
      {copied ? <Check size={11} className="shrink-0 text-success" /> : <Copy size={11} className="shrink-0" />}
      <span className="truncate">{copied ? '已复制' : label}</span>
    </button>
  );
}

export function PayloadBlock({ label, value }: { label: string; value: unknown }) {
  return (
    <div className="min-w-0">
      <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-muted">{label}</p>
      <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-all rounded-lg border border-lineSoft bg-slate-950 p-3 font-mono text-[11px] leading-5 text-slate-100">{JSON.stringify(value ?? {}, null, 2)}</pre>
    </div>
  );
}

export function ToolCallDetails({ call, defaultOpen = false }: { call: ToolCall; defaultOpen?: boolean }) {
  return (
    <details className="group overflow-hidden rounded-xl border border-lineSoft bg-white shadow-sm" open={defaultOpen}>
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-3 py-2.5 text-xs hover:bg-canvas/70">
        <ChevronRight size={13} className="text-muted transition group-open:rotate-90" />
        <span className="grid h-6 w-6 place-items-center rounded-md bg-violetBg text-violet"><Wrench size={13} /></span>
        <strong className="font-mono text-ink">#{call.id} {call.tool_name}</strong>
        <StatusPill status={call.status} />
        <span className="ml-auto text-[10px] text-muted">{call.duration_ms}ms · ToolCall ID {call.id}</span>
      </summary>
      <div className="grid gap-3 border-t border-lineSoft bg-canvas/40 p-3 lg:grid-cols-2">
        <PayloadBlock label="Input / 输入参数" value={call.input} />
        <PayloadBlock label="Output / 输出结果" value={call.output} />
      </div>
    </details>
  );
}

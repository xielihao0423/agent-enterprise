import { useState } from 'react';
import { Brain, Check, ChevronRight, Copy, MessageSquareText, Wrench } from 'lucide-react';
import type { ToolCall, Trace } from '../types';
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

export function ToolCallDetails({ call, callIndex, defaultOpen = false }: { call: ToolCall; callIndex: number; defaultOpen?: boolean }) {
  return (
    <details className="group overflow-hidden rounded-xl border border-lineSoft bg-white shadow-sm" open={defaultOpen}>
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-3 py-2.5 text-xs hover:bg-canvas/70">
        <ChevronRight size={13} className="text-muted transition group-open:rotate-90" />
        <span className="grid h-6 w-6 place-items-center rounded-md bg-violetBg text-violet"><Wrench size={13} /></span>
        <strong className="font-mono text-ink">#{callIndex} {call.tool_name}</strong>
        <StatusPill status={call.status} />
        <span className="ml-auto text-[10px] text-muted">{call.duration_ms}ms</span>
      </summary>
      <div className="grid grid-cols-1 gap-3 border-t border-lineSoft bg-canvas/40 p-3">
        <PayloadBlock label="Input / 输入参数" value={call.input} />
        <PayloadBlock label="Output / 输出结果" value={call.output} />
      </div>
    </details>
  );
}

export function ThoughtDetails({ event, defaultOpen = false }: { event: Record<string, unknown>; defaultOpen?: boolean }) {
  const at = typeof event.at === 'number' ? new Date(event.at * 1000).toLocaleTimeString() : '';
  return (
    <details className="group overflow-hidden rounded-xl border border-violet/15 bg-violetBg/35" open={defaultOpen}>
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 text-xs text-violet hover:bg-violetBg/50">
        <ChevronRight size={13} className="transition group-open:rotate-90" />
        <Brain size={14} />
        <strong>思考过程</strong>
        <span className="ml-auto text-[10px] opacity-70">{at}</span>
      </summary>
      <p className="whitespace-pre-wrap break-words border-t border-violet/10 px-3 py-3 text-xs leading-6 text-ink600">{String(event.content ?? '')}</p>
    </details>
  );
}

export function TextSegmentDetails({ content, defaultOpen = false }: { content: string; defaultOpen?: boolean }) {
  return (
    <details className="group overflow-hidden rounded-xl border border-brand/15 bg-brand-soft/30" open={defaultOpen}>
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 text-xs text-brand hover:bg-brand-soft/40">
        <ChevronRight size={13} className="transition group-open:rotate-90" />
        <MessageSquareText size={14} />
        <strong>阶段性输出</strong>
      </summary>
      <div className="whitespace-pre-wrap break-words border-t border-brand/10 px-3 py-3 text-xs leading-6 text-ink600">{content}</div>
    </details>
  );
}

export function TraceTimeline({ trace, defaultOpen = false }: { trace: Trace; defaultOpen?: boolean }) {
  const toolByRecord = new Map(trace.tool_calls.map((call, index) => [index, call]));
  const usedCalls = new Set<number>();
  const items: Array<{ key: string; sequence: number; at: number; event?: Record<string, unknown>; call?: ToolCall }> = [];

  trace.events.forEach((event, index) => {
    const sequence = Number(event.sequence ?? Number.MAX_SAFE_INTEGER);
    const at = Number(event.at ?? 0);
    if (event.type === 'thought') {
      items.push({ key: `thought-${index}`, sequence, at, event });
    }
    if (event.type === 'text_segment') {
      items.push({ key: `text-segment-${index}`, sequence, at, event });
    }
    if (event.type === 'tool_call') {
      const recordIndex = Number(event.record_index);
      const call = toolByRecord.get(recordIndex);
      if (call) {
        usedCalls.add(call.id);
        items.push({ key: `tool-event-${index}`, sequence, at, call });
      }
    }
  });
  trace.tool_calls.forEach((call, index) => {
    if (!usedCalls.has(call.id)) {
      items.push({ key: `tool-${call.id}`, sequence: Number.MAX_SAFE_INTEGER + index, at: 0, call });
    }
  });
  items.sort((left, right) => left.sequence - right.sequence || left.at - right.at);

  if (!items.length) return null;
  let callIndex = 0;
  return <div className="grid w-full gap-2">{items.map((item) => {
    if (item.event?.type === 'text_segment') {
      return <TextSegmentDetails key={item.key} content={String(item.event.content ?? '')} defaultOpen />;
    }
    if (item.event) return <ThoughtDetails key={item.key} event={item.event} defaultOpen />;
    callIndex += 1;
    return <ToolCallDetails key={item.key} call={item.call!} callIndex={callIndex} defaultOpen={defaultOpen} />;
  })}</div>;
}

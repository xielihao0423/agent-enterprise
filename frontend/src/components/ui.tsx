import type { ReactNode, ButtonHTMLAttributes, InputHTMLAttributes, TextareaHTMLAttributes } from 'react'

export function Button({ variant = 'primary', className = '', children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'ghost' | 'danger' }) {
  const base = 'px-3 py-1.5 rounded-md text-sm font-medium transition disabled:opacity-50'
  const styles = { primary: 'bg-brand-600 text-white hover:bg-brand-700', ghost: 'border text-gray-700 hover:bg-gray-50', danger: 'bg-red-600 text-white hover:bg-red-700' }
  return <button className={`${base} ${styles[variant]} ${className}`} {...rest}>{children}</button>
}
export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`bg-white rounded-lg border shadow-card ${className}`}>{children}</div>
}
export function Badge({ children, tone = 'gray' }: { children: ReactNode; tone?: 'gray' | 'green' | 'red' | 'blue' | 'yellow' }) {
  const tones = { gray: 'bg-gray-100 text-gray-700', green: 'bg-emerald-100 text-emerald-700', red: 'bg-red-100 text-red-700', blue: 'bg-blue-100 text-blue-700', yellow: 'bg-amber-100 text-amber-700' }
  return <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs ${tones[tone]}`}>{children}</span>
}
export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, 'gray' | 'green' | 'red' | 'blue' | 'yellow'> = {
    active: 'green', idle: 'green', ready: 'green', verified: 'green', connected: 'green', approved: 'green', success: 'green',
    running: 'blue', connected2: 'blue', draft: 'gray', uploading: 'gray', disconnected: 'gray', unconfigured: 'gray',
    interrupted: 'yellow', parsing: 'yellow', indexing: 'yellow', pending: 'yellow', inactive: 'gray',
    failed: 'red', error: 'red', closed: 'gray', deleted: 'red', rejected: 'red', unsupported: 'yellow',
  }
  return <Badge tone={map[status] || 'gray'}>{status}</Badge>
}
export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`w-full px-3 py-1.5 border rounded-md text-sm ${props.className || ''}`} />
}
export function Textarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`w-full px-3 py-1.5 border rounded-md text-sm font-mono ${props.className || ''}`} />
}
export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block space-y-1"><span className="text-sm text-gray-600">{label}</span>{children}</label>
}
export function Tabs({ tabs, active, onChange }: { tabs: Array<{ key: string; label: string }>; active: string; onChange: (k: string) => void }) {
  return <div className="flex gap-1 border-b mb-4 overflow-x-auto">{tabs.map((t) => (
    <button key={t.key} onClick={() => onChange(t.key)} className={`px-3 py-2 text-sm whitespace-nowrap border-b-2 -mb-px ${active === t.key ? 'border-brand-600 text-brand-700' : 'border-transparent text-gray-500 hover:text-gray-700'}`}>{t.label}</button>
  ))}</div>
}
export function Modal({ open, title, children, onClose }: { open: boolean; title: string; children: ReactNode; onClose: () => void }) {
  if (!open) return null
  return <div className="fixed inset-0 bg-black/30 z-40 flex items-center justify-center p-4" onClick={onClose}>
    <div className="bg-white rounded-lg w-full max-w-lg max-h-[85vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
      <div className="px-4 py-3 border-b font-medium">{title}</div>
      <div className="p-4 space-y-3">{children}</div>
    </div>
  </div>
}
export function Spinner() { return <div className="text-sm text-gray-400 py-6 text-center">加载中…</div> }
export function EmptyState({ text }: { text: string }) { return <div className="text-sm text-gray-400 py-10 text-center">{text}</div> }
export function PageHeader({ title, actions }: { title: string; actions?: ReactNode }) {
  return <div className="flex items-center justify-between mb-4"><h1 className="text-lg font-semibold text-gray-800">{title}</h1><div className="flex gap-2">{actions}</div></div>
}

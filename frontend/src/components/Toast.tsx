import { createContext, useContext, useState, useCallback, type ReactNode } from 'react'

interface ToastItem { id: number; type: 'success' | 'error' | 'info'; text: string }
const ToastCtx = createContext<(type: ToastItem['type'], text: string) => void>(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const push = useCallback((type: ToastItem['type'], text: string) => {
    const id = Date.now() + Math.random()
    setItems((prev) => [...prev, { id, type, text }])
    setTimeout(() => setItems((prev) => prev.filter((i) => i.id !== id)), 4000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed top-4 right-4 z-50 space-y-2">
        {items.map((i) => (
          <div key={i.id} className={`px-4 py-2 rounded shadow-card text-sm text-white ${i.type === 'error' ? 'bg-red-600' : i.type === 'success' ? 'bg-emerald-600' : 'bg-gray-700'}`}>{i.text}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

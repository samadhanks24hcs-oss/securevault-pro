import { CheckCircle2, XCircle } from 'lucide-react'
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from 'react'

interface T { id: number; kind: 'success' | 'error'; text: string }
const Ctx = createContext<{ success: (m: string) => void; error: (m: string) => void } | null>(null)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<T[]>([])
  const n = useRef(0)
  const push = useCallback((kind: T['kind'], text: string) => {
    const id = ++n.current
    setItems((x) => [...x, { id, kind, text }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 5000)
  }, [])
  const api = useRef({ success: (m: string) => push('success', m), error: (m: string) => push('error', m) })
  return (
    <Ctx.Provider value={api.current}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} role={t.kind === 'error' ? 'alert' : 'status'}
            className="pointer-events-auto flex max-w-md items-center gap-2.5 rounded-lg border border-line bg-surface px-4 py-3 text-sm shadow-card">
            {t.kind === 'success' ? <CheckCircle2 size={18} className="text-ok" aria-hidden /> : <XCircle size={18} className="text-danger" aria-hidden />}
            {t.text}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}

export function useToast() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useToast must be used inside ToastProvider')
  return c
}

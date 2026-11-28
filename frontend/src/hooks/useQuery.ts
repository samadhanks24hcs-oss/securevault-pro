import { useCallback, useEffect, useRef, useState } from 'react'

/** Re-fetches whenever `deps` change. Keeps the previous data on screen while reloading and ignores stale responses. */
export function useQuery<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data: T | null; error: Error | null; loading: boolean }>({ data: null, error: null, loading: true })
  const latest = useRef(0)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(() => {
    const mine = ++latest.current
    setState((s) => ({ ...s, loading: true, error: null }))
    fn().then(
      (data) => { if (latest.current === mine) setState({ data, error: null, loading: false }) },
      (error: unknown) => { if (latest.current === mine) setState((s) => ({ ...s, error: error instanceof Error ? error : new Error('Request failed'), loading: false })) },
    )
  }, deps)
  useEffect(() => { run(); return () => { latest.current++ } }, [run])
  return { ...state, reload: run }
}

export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t) }, [value, ms])
  return v
}

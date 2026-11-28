import { useCallback, useEffect, useRef, useState } from 'react'

export function useAsync<T>(fn: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [loading, setLoading] = useState(true)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const alive = useRef(true)

  const run = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await fnRef.current()
      if (alive.current) setData(r)
    } catch (e) {
      if (alive.current) setError(e instanceof Error ? e : new Error('Request failed'))
    } finally {
      if (alive.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    alive.current = true
    void run()
    return () => { alive.current = false }
  }, [run])

  return { data, error, loading, reload: run }
}

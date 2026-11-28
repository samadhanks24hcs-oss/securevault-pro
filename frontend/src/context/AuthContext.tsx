import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import * as api from '../services/api'
import type { User } from '../types/api'

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous' | 'expired'

interface AuthValue {
  user: User | null
  status: AuthStatus
  login: (email: string, password: string) => Promise<User>
  logout: () => Promise<void>
  setUser: (u: User) => void
}
const Ctx = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<User | null>(null)
  const [status, setStatus] = useState<AuthStatus>('loading')

  useEffect(() => {
    // Any API call that finds the session gone flips the whole app to signed-out.
    api.setUnauthorizedHandler((e) => {
      api.setCsrfToken(null)
      setUserState(null)
      setStatus(e.code === 'SESSION_EXPIRED' ? 'expired' : 'anonymous')
    })
    let cancelled = false
    api.auth.session()
      .then((u) => { if (!cancelled) { setUserState(u); setStatus('authenticated') } })
      .catch((e: unknown) => {
        if (cancelled) return
        setStatus(e instanceof api.ApiError && e.code === 'SESSION_EXPIRED' ? 'expired' : 'anonymous')
      })
    return () => { cancelled = true; api.setUnauthorizedHandler(null) }
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const u = await api.auth.login(email, password)
    setUserState(u)
    setStatus('authenticated')
    return u
  }, [])

  const logout = useCallback(async () => {
    try { await api.auth.logout() } catch { /* the cookie may already be invalid; sign out locally regardless */ }
    setUserState(null)
    setStatus('anonymous')
  }, [])

  const value = useMemo<AuthValue>(
    () => ({ user, status, login, logout, setUser: setUserState }), [user, status, login, logout])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useAuth must be used inside AuthProvider')
  return c
}

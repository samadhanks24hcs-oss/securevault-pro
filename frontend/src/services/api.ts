import type { Activity, ActivitySeries, AdminUser, AdminUserDetail, AuditLog, Overview, Page, Role, SecurityEventsPage,
  EventInfo, SessionItem, User } from '../types/api'

/**
 * API client. Authentication is the HttpOnly session cookie (invisible to JavaScript).
 * The CSRF token lives only in this module's memory: never localStorage/sessionStorage.
 */
let csrfToken: string | null = null
export const setCsrfToken = (t: string | null) => { csrfToken = t }

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: { field: string; message: string }[] = [],
    public retryAfter: number | null = null,
  ) {
    super(message)
  }
}

type Handler = (e: ApiError) => void
let unauthorizedHandler: Handler | null = null
export const setUnauthorizedHandler = (h: Handler | null) => { unauthorizedHandler = h }

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (method !== 'GET' && csrfToken) headers['X-CSRF-Token'] = csrfToken

  let res: Response
  try {
    res = await fetch(`/api/v1${path}`, {
      method, headers, credentials: 'same-origin',
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Unable to reach the server. Check your connection and try again.')
  }
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) throw failure(res, data)
  return data as T
}

function failure(res: Response, data: { error?: { code?: string; message?: string; details?: { field: string; message: string }[] } } | null): ApiError {
  const e = data?.error
  const ra = res.headers.get('Retry-After')
  const err = new ApiError(res.status, e?.code ?? 'UNKNOWN', e?.message ?? 'Something went wrong. Please try again.',
    e?.details ?? [], ra ? Number(ra) : null)
  if (res.status === 401 && (err.code === 'SESSION_EXPIRED' || err.code === 'NOT_AUTHENTICATED')) unauthorizedHandler?.(err)
  return err
}

const get = <T>(p: string) => request<T>('GET', p)
const post = <T>(p: string, b?: unknown) => request<T>('POST', p, b)
const patch = <T>(p: string, b: unknown) => request<T>('PATCH', p, b)
const del = <T>(p: string) => request<T>('DELETE', p)

function qs(params: Record<string, string | number | undefined | null>): string {
  const u = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') u.set(k, String(v))
  const s = u.toString()
  return s ? `?${s}` : ''
}

export const auth = {
  register: (b: { full_name: string; email: string; password: string; confirm_password: string }) =>
    post<User>('/auth/register', b),
  async login(email: string, password: string) {
    const r = await post<{ user: User; csrf_token: string }>('/auth/login', { email, password })
    setCsrfToken(r.csrf_token)
    return r.user
  },
  async logout() {
    try { await post<void>('/auth/logout') } finally { setCsrfToken(null) }
  },
  forgotPassword: (email: string) => post<{ message: string }>('/auth/forgot-password', { email }),
  resetPassword: (b: { token: string; new_password: string; confirm_password: string }) =>
    post<{ message: string }>('/auth/reset-password', b),
  async session() {
    const r = await get<{ user: User; csrf_token: string }>('/auth/session')
    setCsrfToken(r.csrf_token)
    return r.user
  },
}

export const users = {
  me: () => get<User>('/users/me'),
  updateMe: (b: { full_name?: string; phone?: string | null }) => patch<User>('/users/me', b),
  async changePassword(b: { current_password: string; new_password: string; confirm_password: string }) {
    const r = await post<{ message: string; csrf_token: string }>('/users/change-password', b)
    setCsrfToken(r.csrf_token) // the session was rotated, so the token changed too
    return r.message
  },
  sessions: () => get<SessionItem[]>('/users/me/sessions'),
  revokeSession: (id: number) => del<void>(`/users/me/sessions/${id}`),
  revokeOtherSessions: () => del<{ revoked: number }>('/users/me/sessions'),
  activity: () => get<Activity>('/users/me/activity'),
}

export interface UserQuery { q?: string; role?: Role | ''; status?: string; sort_by?: string; order?: 'asc' | 'desc'; page?: number; page_size?: number }
export interface LogQuery { q?: string; event_type?: string; date_from?: string; date_to?: string; page?: number; page_size?: number }

export const admin = {
  overview: () => get<Overview>('/admin/overview'),
  activity: (days = 7) => get<ActivitySeries>(`/admin/activity${qs({ days })}`),
  users: (p: UserQuery) => get<Page<AdminUser>>(`/admin/users${qs({ ...p })}`),
  user: (id: number) => get<AdminUserDetail>(`/admin/users/${id}`),
  setRole: (id: number, role: Role) => patch<AdminUser>(`/admin/users/${id}/role`, { role }),
  setStatus: (id: number, status: 'ACTIVE' | 'SUSPENDED', reason?: string) =>
    patch<AdminUser>(`/admin/users/${id}/status`, reason ? { status, reason } : { status }),
  revokeSessions: (id: number) => del<{ revoked: number }>(`/admin/users/${id}/sessions`),
  eventTypes: () => get<EventInfo[]>('/admin/event-types'),
  async exportAuditLogs(p: LogQuery) {
    // A file download, not JSON. GET needs no CSRF token; the session cookie authorises it.
    let res: Response
    try { res = await fetch(`/api/v1/admin/audit-logs/export${qs({ q: p.q, event_type: p.event_type, date_from: p.date_from, date_to: p.date_to })}`, { credentials: 'same-origin' }) }
    catch { throw new ApiError(0, 'NETWORK_ERROR', 'Unable to reach the server. Check your connection and try again.') }
    if (!res.ok) throw failure(res, await res.json().catch(() => null))
    const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'audit-log.csv'
    return { blob: await res.blob(), filename: name, rows: Number(res.headers.get('X-Export-Rows') ?? 0),
      truncated: res.headers.get('X-Export-Truncated') === 'true' }
  },
  auditLogs: (p: LogQuery) => get<Page<AuditLog>>(`/admin/audit-logs${qs({ ...p })}`),
  securityEvents: (p: LogQuery) => get<SecurityEventsPage>(`/admin/security-events${qs({ ...p })}`),
}

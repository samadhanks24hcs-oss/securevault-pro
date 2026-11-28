import axe from 'axe-core'
import { cloneElement, type ReactElement } from 'react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { ToastProvider } from '../components/Toast'
import { AuthProvider } from '../context/AuthContext'
import { ThemeProvider } from '../context/ThemeContext'
import * as api from '../services/api'
import type { AdminUser, User } from '../types/api'

vi.mock('recharts', async () => {
  const actual = await vi.importActual<typeof import('recharts')>('recharts')
  return { ...actual, ResponsiveContainer: ({ children }: { children: ReactElement }) =>
    <div style={{ width: 600, height: 240 }}>{cloneElement(children, { width: 600, height: 240 } as object)}</div> }
})
vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api')
  const fn = () => vi.fn()
  return { ...actual,
    auth: { session: fn(), login: fn(), logout: fn(), register: fn(), forgotPassword: fn(), resetPassword: fn() },
    users: { me: fn(), updateMe: fn(), changePassword: fn(), sessions: fn(), revokeSession: fn(), revokeOtherSessions: fn(), activity: fn() },
    admin: { overview: fn(), activity: fn(), users: fn(), user: fn(), setRole: fn(), setStatus: fn(), revokeSessions: fn(), auditLogs: fn(), securityEvents: fn(), eventTypes: fn(), exportAuditLogs: fn() } }
})
const A = vi.mocked(api.auth), U = vi.mocked(api.users), D = vi.mocked(api.admin)

const EVIL = '<img src=x onerror="window.__pwned=1"> <script>window.__pwned=2</script>'
const mkUser = (o: Partial<User> = {}): User => ({ id: 1, full_name: 'Ada Admin', email: 'ada@example.com', role: 'ADMIN', account_status: 'ACTIVE',
  created_at: '2026-01-05T10:00:00Z', last_login: null, phone: null, password_changed_at: new Date().toISOString(), ...o })
const row = (o: Partial<AdminUser>): AdminUser => ({ id: 2, full_name: 'Carol', email: 'carol@example.com', role: 'USER', account_status: 'ACTIVE',
  created_at: '2026-03-01T00:00:00Z', updated_at: '2026-03-01T00:00:00Z', last_login: null, ...o })

function renderApp(path: string) {
  return render(<ThemeProvider><MemoryRouter initialEntries={[path]}><ToastProvider><AuthProvider><App /></AuthProvider></ToastProvider></MemoryRouter></ThemeProvider>)
}
beforeEach(() => {
  vi.clearAllMocks(); delete (window as unknown as Record<string, unknown>).__pwned
  A.session.mockRejectedValue(new api.ApiError(401, 'NOT_AUTHENTICATED', 'x'))
  U.activity.mockResolvedValue({ successful_logins: [], failed_logins: [] }); U.sessions.mockResolvedValue([])
  D.overview.mockResolvedValue({ total_users: 1, active_accounts: 1, suspended_accounts: 0, administrators: 1, recent_registrations_7d: 1, failed_logins_24h: 0, active_sessions: 1, security_events_24h: 0 })
  D.activity.mockResolvedValue({ days: [{ date: '2026-11-20', successful_logins: 1, failed_logins: 0, registrations: 1 }], events: [{ event_type: 'LOGIN_SUCCESS', count: 1 }] })
  D.securityEvents.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 15, repeated_failures: [] })
  D.auditLogs.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 15 }); D.eventTypes.mockResolvedValue([])
  D.users.mockResolvedValue({ items: [row({ full_name: EVIL, email: 'x@example.com' })], total: 1, page: 1, page_size: 10 })
})

// ---------- XSS: hostile data is shown as text, never parsed as HTML ----------
describe('XSS: hostile data renders as inert text', () => {
  const assertInert = (container: HTMLElement) => {
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('script')).toBeNull()
    expect((window as unknown as Record<string, unknown>).__pwned).toBeUndefined()
  }
  it('admin user table', async () => {
    A.session.mockResolvedValue(mkUser()); const { container } = renderApp('/admin/users')
    expect(await screen.findByText(EVIL, { exact: false })).toBeInTheDocument()
    assertInert(container)
  })
  it('admin user details panel and its confirmation dialogs', async () => {
    A.session.mockResolvedValue(mkUser())
    D.user.mockResolvedValue({ ...row({ full_name: EVIL }), active_sessions: 0, failed_logins_24h: 0 })
    const { container } = renderApp('/admin/users')
    await userEvent.click(await screen.findByRole('button', { name: /Manage/ }))
    const d = await screen.findByRole('dialog', { name: 'User details' })
    await userEvent.click(await within(d).findByRole('button', { name: 'Suspend account' }))
    expect(screen.getByRole('dialog', { name: 'Suspend this account?' })).toHaveTextContent('<script>')
    assertInert(document.body); assertInert(container)
  })
  it('dashboard greeting, profile fields and sidebar', async () => {
    A.session.mockResolvedValue(mkUser({ role: 'USER', full_name: EVIL, email: 'evil@example.com' }))
    const { container } = renderApp('/dashboard/profile')
    expect(await screen.findByDisplayValue(EVIL)).toBeInTheDocument()
    assertInert(container)
  })
  it('audit metadata, event user email and IP cells', async () => {
    A.session.mockResolvedValue(mkUser())
    D.securityEvents.mockResolvedValue({ total: 1, page: 1, page_size: 15, repeated_failures: [{ email_identifier: EVIL, count: 5, last_seen: '2026-11-20T10:00:00Z' }],
      items: [{ id: 5, user_id: 2, user_email: EVIL, event_type: 'LOGIN_FAILED', ip_address: EVIL, metadata: { x: EVIL }, created_at: '2026-11-20T10:00:00Z' }] })
    const { container } = renderApp('/admin/security')
    await userEvent.click(await screen.findByRole('button', { name: /Show details for event 5/ }))
    expect(container.textContent).toContain('window.__pwned')
    assertInert(container)
  })
  it('server error messages shown in alerts and toasts', async () => {
    A.login.mockRejectedValue(new api.ApiError(401, 'INVALID_CREDENTIALS', EVIL)); const { container } = renderApp('/login')
    await userEvent.type(await screen.findByLabelText('Email address'), 'a@b.co')
    await userEvent.type(screen.getByLabelText('Password'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('<script>')
    assertInert(container)
  })
})

// ---------- Accessibility (structural rules; colour contrast needs a real browser) ----------
async function violations(container: HTMLElement) {
  const r = await axe.run(container, { rules: { 'color-contrast': { enabled: false }, region: { enabled: false } } })
  return r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`)
}

describe('accessibility (axe-core, structural rules)', () => {
  const pages: [string, string, User | null][] = [
    ['landing page', '/', null], ['login', '/login', null], ['register', '/register', null], ['forgot password', '/forgot-password', null],
    ['reset password', '/reset-password?token=abcdefghijklmnopqrstuvwxyz', null], ['session expired', '/session-expired', null],
    ['access denied', '/access-denied', null], ['not found', '/nope', null],
    ['user overview', '/dashboard', mkUser({ role: 'USER' })], ['user profile', '/dashboard/profile', mkUser({ role: 'USER' })],
    ['security center', '/dashboard/security', mkUser({ role: 'USER' })], ['admin overview', '/admin', mkUser()],
    ['admin users', '/admin/users', mkUser()], ['admin security', '/admin/security', mkUser()],
  ]
  it.each(pages)('%s has no violations', async (_n, path, user) => {
    if (user) A.session.mockResolvedValue(user)
    const { container } = renderApp(path)
    await screen.findAllByRole('heading', {}, { timeout: 3000 })
    await new Promise((r) => setTimeout(r, 150)) // let async data render
    expect(await violations(container)).toEqual([])
  })
  it('the confirmation dialog is exposed as a modal dialog', async () => {
    A.session.mockResolvedValue(mkUser())
    D.user.mockResolvedValue({ ...row({}), active_sessions: 1, failed_logins_24h: 0 })
    const { container } = renderApp('/admin/users')
    await userEvent.click(await screen.findByRole('button', { name: /Manage/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'Revoke all sessions' }))
    const dlg = screen.getByRole('dialog', { name: 'Revoke all sessions?' })
    expect(dlg).toHaveAttribute('aria-modal', 'true')
    expect(await violations(container)).toEqual([])
  })
  it('every form control on the auth pages has an accessible name', async () => {
    renderApp('/register')
    for (const label of ['Full name', 'Email address', 'Confirm password']) expect(await screen.findByLabelText(label)).toBeInTheDocument()
    expect(screen.getByLabelText('Password', { selector: 'input' })).toBeInTheDocument()
  })
})

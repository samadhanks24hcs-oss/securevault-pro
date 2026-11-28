import { cloneElement, type ReactElement } from 'react'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { ToastProvider } from '../components/Toast'
import { AuthProvider } from '../context/AuthContext'
import { ThemeProvider } from '../context/ThemeContext'
import * as api from '../services/api'
import type { ActivitySeries, AdminUser, AdminUserDetail, AuditLog, Overview, User } from '../types/api'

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

const mkUser = (o: Partial<User> = {}): User => ({ id: 1, full_name: 'Ada Admin', email: 'ada@example.com', role: 'ADMIN', account_status: 'ACTIVE',
  created_at: '2026-01-05T10:00:00Z', last_login: '2026-11-19T09:00:00Z', phone: null, password_changed_at: new Date().toISOString(), ...o })
const admin = mkUser(), regular = mkUser({ id: 9, full_name: 'Bob Jones', email: 'bob@x.com', role: 'USER' })

const row = (o: Partial<AdminUser>): AdminUser => ({ id: 2, full_name: 'Carol White', email: 'carol@example.com', role: 'USER', account_status: 'ACTIVE',
  created_at: '2026-03-01T00:00:00Z', updated_at: '2026-03-01T00:00:00Z', last_login: null, ...o })
const people = [row({}), row({ id: 3, full_name: 'Dave Black', email: 'dave@example.com', account_status: 'SUSPENDED', last_login: '2026-11-01T08:00:00Z' }),
  row({ id: 1, full_name: 'Ada Admin', email: 'ada@example.com', role: 'ADMIN' })]
const page = (items: AdminUser[], total = items.length) => ({ items, total, page: 1, page_size: 10 })
const detail = (o: Partial<AdminUserDetail> = {}): AdminUserDetail => ({ ...row({}), active_sessions: 2, failed_logins_24h: 1, ...o })

const overview: Overview = { total_users: 1284, active_accounts: 1270, suspended_accounts: 14, administrators: 3, recent_registrations_7d: 41,
  failed_logins_24h: 17, active_sessions: 212, security_events_24h: 29 }
const today = new Date().toISOString().slice(0, 10)
const series: ActivitySeries = { days: [{ date: today, successful_logins: 5, failed_logins: 2, registrations: 3 }],
  events: [{ event_type: 'LOGIN_FAILED', count: 2 }, { event_type: 'LOGIN_SUCCESS', count: 5 }] }
const log = (o: Partial<AuditLog> = {}): AuditLog => ({ id: 10, user_id: 2, user_email: 'carol@example.com', event_type: 'LOGIN_FAILED', ip_address: '203.0.113.9',
  metadata: { email: 'carol@example.com', reason: '<img src=x onerror=alert(1)>' }, created_at: '2026-11-19T10:00:00Z', ...o })

function renderApp(path: string) {
  return render(<ThemeProvider><MemoryRouter initialEntries={[path]}><ToastProvider><AuthProvider><App /></AuthProvider></ToastProvider></MemoryRouter></ThemeProvider>)
}

beforeEach(() => {
  vi.clearAllMocks()
  A.session.mockResolvedValue(admin)
  D.overview.mockResolvedValue(overview); D.activity.mockResolvedValue(series)
  D.securityEvents.mockResolvedValue({ items: [log()], total: 1, page: 1, page_size: 15, repeated_failures: [{ email_identifier: 'carol@example.com', count: 4, last_seen: '2026-11-19T10:00:00Z' }] })
  D.auditLogs.mockResolvedValue({ items: [log({ id: 11, event_type: 'ROLE_CHANGED' })], total: 1, page: 1, page_size: 15 })
  D.users.mockResolvedValue(page(people)); D.user.mockResolvedValue(detail())
  U.activity.mockResolvedValue({ successful_logins: [], failed_logins: [] }); U.sessions.mockResolvedValue([])
  D.eventTypes.mockResolvedValue([{ event_type: 'LOGIN_FAILED', description: 'A sign-in failed: wrong credentials or a suspended account.', severity: 'warning',
    security_relevant: true, metadata_keys: ['email', 'reason'], actor: 'The matching account' }])
})

describe('admin access control (UX layer)', () => {
  it('shows access denied to a standard user and never calls the admin API', async () => {
    A.session.mockResolvedValue(regular); renderApp('/admin/users')
    expect(await screen.findByRole('heading', { name: 'Access denied' })).toBeInTheDocument()
    expect(D.users).not.toHaveBeenCalled()
  })
  it('sends anonymous visitors to sign in', async () => {
    A.session.mockRejectedValue(new api.ApiError(401, 'NOT_AUTHENTICATED', 'x')); renderApp('/admin')
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
  })
  it('sends administrators to the admin console after sign-in', async () => {
    A.session.mockRejectedValue(new api.ApiError(401, 'NOT_AUTHENTICATED', 'x')); A.login.mockResolvedValue(admin); renderApp('/login')
    await userEvent.type(await screen.findByLabelText('Email address'), 'ada@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ng!Passphrase#1')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Administration overview' })).toBeInTheDocument()
  })
  it('only admins see the admin console link', async () => {
    renderApp('/dashboard')
    expect(await screen.findByRole('link', { name: 'Admin console' })).toHaveAttribute('href', '/admin')
  })
  it('standard users have no admin link', async () => {
    A.session.mockResolvedValue(regular); renderApp('/dashboard')
    await screen.findByRole('heading', { name: 'Welcome, Bob' })
    expect(screen.queryByRole('link', { name: 'Admin console' })).not.toBeInTheDocument()
  })
})

describe('admin overview', () => {
  it('shows every KPI from the API', async () => {
    renderApp('/admin')
    await screen.findByText('1,284')
    for (const [label, value] of [['Active accounts', '1,270'], ['Suspended accounts', '14'], ['Administrators', '3'], ['Registrations (7 days)', '41'],
      ['Failed logins (24 h)', '17'], ['Active sessions', '212'], ['Security events (24 h)', '29']]) {
      expect(screen.getByText(label).closest('section')).toHaveTextContent(value)
    }
  })
  it('renders charts with an accessible data table', async () => {
    renderApp('/admin')
    const table = await screen.findByRole('table', { name: 'Sign-ins per day' })
    expect(within(table).getByRole('rowheader', { name: today })).toBeInTheDocument()
    expect(within(table).getAllByRole('cell').map((c) => c.textContent)).toEqual(['5', '2'])
    expect(screen.getByRole('img', { name: /Bar chart of successful and failed sign-ins/ })).toBeInTheDocument()
  })
  it('lists the event breakdown and latest security events', async () => {
    renderApp('/admin')
    expect(await screen.findByText('Latest security events')).toBeInTheDocument()
    expect(await screen.findAllByText('login failed')).not.toHaveLength(0)
    expect(screen.getByText(/203\.0\.113\.9/)).toBeInTheDocument()
  })
  it('shows an error state with retry', async () => {
    D.overview.mockRejectedValueOnce(new api.ApiError(500, 'INTERNAL_ERROR', 'boom')); renderApp('/admin')
    expect(await screen.findByText('We couldn’t load the overview.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('1,284')).toBeInTheDocument()
  })
})

describe('user management table', () => {
  it('shows all required columns and rows', async () => {
    renderApp('/admin/users')
    expect(await screen.findByText('Carol White')).toBeInTheDocument()
    const heads = screen.getAllByRole('columnheader').map((h) => h.textContent?.trim())
    expect(heads).toEqual(['User ID', 'Full name', 'Email', 'Role', 'Status', 'Registered', 'Last login', 'Actions'])
    expect(screen.getAllByText('Never')).toHaveLength(2)
    expect(screen.getByText('Showing 1–3 of 3')).toBeInTheDocument()
  })
  it('searches after a debounce and resets to page 1', async () => {
    renderApp('/admin/users'); await screen.findByText('Carol White')
    await userEvent.type(screen.getByRole('searchbox'), 'dave')
    await waitFor(() => expect(D.users).toHaveBeenLastCalledWith(expect.objectContaining({ q: 'dave', page: 1 })))
    expect(D.users.mock.calls.filter(([p]) => p.q === 'd').length).toBe(0) // debounced, no per-keystroke requests
  })
  it('filters by role and status', async () => {
    renderApp('/admin/users'); await screen.findByText('Carol White')
    await userEvent.selectOptions(screen.getByLabelText('Role'), 'ADMIN')
    await waitFor(() => expect(D.users).toHaveBeenLastCalledWith(expect.objectContaining({ role: 'ADMIN' })))
    await userEvent.selectOptions(screen.getByLabelText('Status'), 'SUSPENDED')
    await waitFor(() => expect(D.users).toHaveBeenLastCalledWith(expect.objectContaining({ role: 'ADMIN', status: 'SUSPENDED' })))
  })
  it('sorts by column and toggles direction', async () => {
    renderApp('/admin/users'); await screen.findByText('Carol White')
    await userEvent.click(screen.getByRole('button', { name: /Email/ }))
    await waitFor(() => expect(D.users).toHaveBeenLastCalledWith(expect.objectContaining({ sort_by: 'email', order: 'asc' })))
    expect(screen.getByRole('columnheader', { name: /Email/ })).toHaveAttribute('aria-sort', 'ascending')
    await userEvent.click(screen.getByRole('button', { name: /Email/ }))
    await waitFor(() => expect(D.users).toHaveBeenLastCalledWith(expect.objectContaining({ sort_by: 'email', order: 'desc' })))
  })
  it('paginates', async () => {
    D.users.mockResolvedValue(page(people, 25)); renderApp('/admin/users')
    await screen.findByText('Showing 1–10 of 25')
    expect(screen.getByRole('button', { name: 'Previous page' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Next page' }))
    await waitFor(() => expect(D.users).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 })))
  })
  it('shows an empty state when filters match nothing', async () => {
    D.users.mockResolvedValue(page([])); renderApp('/admin/users')
    await userEvent.type(await screen.findByRole('searchbox'), 'zzz')
    expect(await screen.findByText('No users match your filters')).toBeInTheDocument()
  })
  it('shows an error state with retry', async () => {
    D.users.mockRejectedValueOnce(new api.ApiError(500, 'INTERNAL_ERROR', 'boom')); renderApp('/admin/users')
    expect(await screen.findByText('We couldn’t load users.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Carol White')).toBeInTheDocument()
  })
})

describe('user actions (always confirmed)', () => {
  const open = async () => {
    renderApp('/admin/users')
    await userEvent.click(await screen.findByRole('button', { name: 'Manage Carol White' }))
    return screen.findByRole('dialog', { name: 'User details' })
  }
  it('shows details with real counts', async () => {
    const d = await open()
    expect(await within(d).findByText('carol@example.com')).toBeInTheDocument()
    expect(within(d).getByText('Active sessions').nextSibling).toHaveTextContent('2')
  })
  it('suspends only after confirmation and sends the reason', async () => {
    D.setStatus.mockResolvedValue(row({ account_status: 'SUSPENDED' }))
    const d = await open()
    await userEvent.click(await within(d).findByRole('button', { name: 'Suspend account' }))
    const dlg = screen.getByRole('dialog', { name: 'Suspend this account?' })
    expect(D.setStatus).not.toHaveBeenCalled()
    await userEvent.type(within(dlg).getByLabelText(/Reason/), 'phishing report')
    await userEvent.click(within(dlg).getByRole('button', { name: 'Suspend account' }))
    await waitFor(() => expect(D.setStatus).toHaveBeenCalledWith(2, 'SUSPENDED', 'phishing report'))
    expect(await screen.findByText('Account suspended and sessions revoked')).toBeInTheDocument()
  })
  it('cancelling does nothing', async () => {
    const d = await open()
    await userEvent.click(await within(d).findByRole('button', { name: 'Revoke all sessions' }))
    await userEvent.click(within(screen.getByRole('dialog', { name: 'Revoke all sessions?' })).getByRole('button', { name: 'Cancel' }))
    expect(D.revokeSessions).not.toHaveBeenCalled()
  })
  it('revokes sessions after confirmation', async () => {
    D.revokeSessions.mockResolvedValue({ revoked: 2 })
    const d = await open()
    await userEvent.click(await within(d).findByRole('button', { name: 'Revoke all sessions' }))
    await userEvent.click(within(screen.getByRole('dialog', { name: 'Revoke all sessions?' })).getByRole('button', { name: 'Revoke sessions' }))
    await waitFor(() => expect(D.revokeSessions).toHaveBeenCalledWith(2))
    expect(await screen.findByText('2 sessions revoked')).toBeInTheDocument()
  })
  it('changes role after confirmation', async () => {
    D.setRole.mockResolvedValue(row({ role: 'ADMIN' }))
    const d = await open()
    await userEvent.click(await within(d).findByRole('button', { name: 'Make administrator' }))
    await userEvent.click(within(screen.getByRole('dialog', { name: 'Change role?' })).getByRole('button', { name: 'Change role' }))
    await waitFor(() => expect(D.setRole).toHaveBeenCalledWith(2, 'ADMIN'))
  })
  it('reactivates a suspended account', async () => {
    D.user.mockResolvedValue(detail({ id: 3, full_name: 'Dave Black', account_status: 'SUSPENDED' })); D.setStatus.mockResolvedValue(row({ id: 3 }))
    renderApp('/admin/users')
    await userEvent.click(await screen.findByRole('button', { name: 'Manage Dave Black' }))
    const d = await screen.findByRole('dialog', { name: 'User details' })
    await userEvent.click(await within(d).findByRole('button', { name: 'Reactivate account' }))
    await userEvent.click(within(screen.getByRole('dialog', { name: 'Reactivate this account?' })).getByRole('button', { name: 'Reactivate' }))
    await waitFor(() => expect(D.setStatus).toHaveBeenCalledWith(3, 'ACTIVE'))
  })
  it('surfaces the server’s last-administrator protection', async () => {
    D.user.mockResolvedValue(detail({ id: 1, full_name: 'Ada Admin', role: 'ADMIN' }))
    D.setRole.mockRejectedValue(new api.ApiError(409, 'LAST_ADMIN', 'At least one active administrator must remain.'))
    renderApp('/admin/users')
    await userEvent.click(await screen.findByRole('button', { name: 'Manage Ada Admin' }))
    const d = await screen.findByRole('dialog', { name: 'User details' })
    await userEvent.click(await within(d).findByRole('button', { name: 'Make standard user' }))
    await userEvent.click(within(screen.getByRole('dialog', { name: 'Change role?' })).getByRole('button', { name: 'Change role' }))
    expect(await screen.findByText('At least one active administrator must remain.')).toBeInTheDocument()
  })
  it('prevents suspending your own account in the UI', async () => {
    D.user.mockResolvedValue(detail({ id: 1, full_name: 'Ada Admin', role: 'ADMIN' }))
    renderApp('/admin/users')
    await userEvent.click(await screen.findByRole('button', { name: 'Manage Ada Admin' }))
    const d = await screen.findByRole('dialog', { name: 'User details' })
    expect(await within(d).findByRole('button', { name: 'Suspend account' })).toBeDisabled()
  })
})

describe('security monitoring', () => {
  it('shows repeated failures and security events', async () => {
    renderApp('/admin/security')
    expect(await screen.findByText('4 failures', { exact: false })).toBeInTheDocument()
    expect(await screen.findByText('203.0.113.9')).toBeInTheDocument()
  })
  it('filters by event type and searches (debounced)', async () => {
    renderApp('/admin/security'); await screen.findByText('203.0.113.9')
    await userEvent.selectOptions(screen.getByLabelText('Event type'), 'ACCOUNT_SUSPENDED')
    await waitFor(() => expect(D.securityEvents).toHaveBeenLastCalledWith(expect.objectContaining({ event_type: 'ACCOUNT_SUSPENDED' })))
    await userEvent.type(screen.getByRole('searchbox'), '203.0')
    await waitFor(() => expect(D.securityEvents).toHaveBeenLastCalledWith(expect.objectContaining({ q: '203.0' })))
  })
  it('sends date filters as full-day UTC ranges', async () => {
    renderApp('/admin/security'); await screen.findByText('203.0.113.9')
    await userEvent.type(screen.getByLabelText('From'), '2026-11-01')
    await userEvent.type(screen.getByLabelText('To'), '2026-11-19')
    await waitFor(() => expect(D.securityEvents).toHaveBeenLastCalledWith(expect.objectContaining({ date_from: '2026-11-01T00:00:00Z', date_to: '2026-11-19T23:59:59Z' })))
  })
  it('expands event details and renders metadata as inert text', async () => {
    renderApp('/admin/security')
    await userEvent.click(await screen.findByRole('button', { name: 'Show details for event 10' }))
    const pre = screen.getByText(/onerror/)
    expect(pre.tagName).toBe('PRE')
    expect(document.querySelector('img')).toBeNull() // payload was not interpreted as HTML
    expect(screen.getByText('Event ID').nextSibling).toHaveTextContent('10')
  })
  it('switches to the audit log tab', async () => {
    renderApp('/admin/security'); await screen.findByText('203.0.113.9')
    await userEvent.click(screen.getByRole('tab', { name: 'Audit log' }))
    await waitFor(() => expect(D.auditLogs).toHaveBeenCalled())
    expect(await screen.findByText('role changed')).toBeInTheDocument()
    expect(screen.queryByText('Repeated login failures')).not.toBeInTheDocument()
  })
  it('shows an empty state', async () => {
    D.securityEvents.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 15, repeated_failures: [] }); renderApp('/admin/security')
    expect(await screen.findByText('No events match')).toBeInTheDocument()
    expect(screen.getByText('No repeated failures')).toBeInTheDocument()
  })
  it('shows an error state with retry', async () => {
    D.securityEvents.mockRejectedValueOnce(new api.ApiError(500, 'INTERNAL_ERROR', 'boom')); renderApp('/admin/security')
    expect(await screen.findByText('We couldn’t load events.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('203.0.113.9')).toBeInTheDocument()
  })
})


describe('audit export and event catalogue', () => {
  let click: ReturnType<typeof vi.spyOn>
  beforeEach(() => {
    URL.createObjectURL = vi.fn(() => 'blob:fake'); URL.revokeObjectURL = vi.fn()
    click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  })
  afterEach(() => click.mockRestore())
  const openAudit = async () => {
    renderApp('/admin/security'); await screen.findByText('203.0.113.9')
    await userEvent.click(screen.getByRole('tab', { name: 'Audit log' }))
    return screen.findByRole('button', { name: 'Export CSV' })
  }

  it('offers export only on the audit log tab', async () => {
    renderApp('/admin/security'); await screen.findByText('203.0.113.9')
    expect(screen.queryByRole('button', { name: 'Export CSV' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'Audit log' }))
    expect(await screen.findByRole('button', { name: 'Export CSV' })).toBeInTheDocument()
  })
  it('exports with the active filters and saves the file', async () => {
    D.exportAuditLogs.mockResolvedValue({ blob: new Blob(['x']), filename: 'audit-log-20261120T101500Z.csv', rows: 2, truncated: false })
    const btn = await openAudit()
    await userEvent.selectOptions(screen.getByLabelText('Event type'), 'ROLE_CHANGED')
    await userEvent.type(screen.getByLabelText('From'), '2026-11-01')
    await userEvent.click(btn)
    await waitFor(() => expect(D.exportAuditLogs).toHaveBeenCalledWith(expect.objectContaining({ event_type: 'ROLE_CHANGED', date_from: '2026-11-01T00:00:00Z' })))
    expect(URL.createObjectURL).toHaveBeenCalled()
    expect(click).toHaveBeenCalled()
    expect(await screen.findByText('Exported 2 events')).toBeInTheDocument()
  })
  it('says when the export was capped', async () => {
    D.exportAuditLogs.mockResolvedValue({ blob: new Blob(['x']), filename: 'a.csv', rows: 10000, truncated: true })
    await userEvent.click(await openAudit())
    expect(await screen.findByText(/Capped at 10,000 rows/)).toBeInTheDocument()
  })
  it('reports a failed export without downloading anything', async () => {
    D.exportAuditLogs.mockRejectedValue(new api.ApiError(403, 'FORBIDDEN', 'You do not have permission to perform this action.'))
    await userEvent.click(await openAudit())
    expect(await screen.findByText('You do not have permission to perform this action.')).toBeInTheDocument()
    expect(click).not.toHaveBeenCalled()
  })
  it('shows the catalogue description in event details', async () => {
    renderApp('/admin/security')
    await userEvent.click(await screen.findByRole('button', { name: 'Show details for event 10' }))
    expect(await screen.findByText(/wrong credentials or a suspended account/)).toBeInTheDocument()
  })
  it('still works when the catalogue cannot be loaded', async () => {
    D.eventTypes.mockRejectedValue(new api.ApiError(500, 'INTERNAL_ERROR', 'boom'))
    renderApp('/admin/security')
    await userEvent.click(await screen.findByRole('button', { name: 'Show details for event 10' }))
    expect(screen.getByText('Event ID')).toBeInTheDocument()
  })
})

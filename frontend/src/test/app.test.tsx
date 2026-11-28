import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import App from '../App'
import { ToastProvider } from '../components/Toast'
import { AuthProvider } from '../context/AuthContext'
import { ThemeProvider } from '../context/ThemeContext'
import { ProtectedRoute } from '../routes/guards'
import * as api from '../services/api'
import type { Activity, SessionItem, User } from '../types/api'

const h = vi.hoisted(() => ({ handler: null as null | ((e: unknown) => void) }))
vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api')
  return {
    ...actual,
    setUnauthorizedHandler: (fn: ((e: unknown) => void) | null) => { h.handler = fn },
    auth: { session: vi.fn(), login: vi.fn(), logout: vi.fn(), register: vi.fn(), forgotPassword: vi.fn(), resetPassword: vi.fn() },
    users: { me: vi.fn(), updateMe: vi.fn(), changePassword: vi.fn(), sessions: vi.fn(), revokeSession: vi.fn(),
      revokeOtherSessions: vi.fn(), activity: vi.fn() },
  }
})
const A = vi.mocked(api.auth)
const U = vi.mocked(api.users)

const alice: User = { id: 1, full_name: 'Alice Smith', email: 'alice@example.com', role: 'USER', account_status: 'ACTIVE',
  created_at: '2026-01-05T10:00:00Z', last_login: '2026-11-19T09:00:00Z', phone: null, password_changed_at: new Date().toISOString() }
const ts = (minsAgo: number) => new Date(Date.now() - minsAgo * 60_000).toISOString()
const sess = (id: number, current: boolean): SessionItem => ({ id, is_current: current, created_at: ts(60), last_activity: ts(5), expires_at: ts(-55) })
const activity: Activity = {
  successful_logins: [{ event_type: 'LOGIN_SUCCESS', ip_address: '10.0.0.1', created_at: ts(1) },
    { event_type: 'LOGIN_SUCCESS', ip_address: '10.0.0.9', created_at: ts(600) }],
  failed_logins: [],
}

function renderApp(path = '/') {
  return render(
    <ThemeProvider><MemoryRouter initialEntries={[path]}><ToastProvider><AuthProvider><App /></AuthProvider></ToastProvider></MemoryRouter></ThemeProvider>)
}
const signedIn = (user: User = alice) => A.session.mockResolvedValue(user)
const signedOut = () => A.session.mockRejectedValue(new api.ApiError(401, 'NOT_AUTHENTICATED', 'Authentication required.'))

beforeEach(() => {
  vi.clearAllMocks()
  U.activity.mockResolvedValue(activity)
  U.sessions.mockResolvedValue([sess(1, true)])
})

describe('landing page', () => {
  it('shows the headline and both calls to action', async () => {
    signedOut(); renderApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: /Secure Every Identity\.\s*Control Every Access\./ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Get Started/ })).toHaveAttribute('href', '/register')
    expect(screen.getByRole('link', { name: 'Explore Security Features' })).toHaveAttribute('href', '#features')
  })
})

describe('route protection', () => {
  it('sends anonymous visitors to sign in', async () => {
    signedOut(); renderApp('/dashboard/security')
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
  })
  it('shows the session-expired page when the session has ended', async () => {
    A.session.mockRejectedValue(new api.ApiError(401, 'SESSION_EXPIRED', 'expired'))
    renderApp('/dashboard')
    expect(await screen.findByRole('heading', { name: 'Your session has ended' })).toBeInTheDocument()
  })
  it('lets a signed-in user in and keeps them out of the auth pages', async () => {
    signedIn(); renderApp('/login')
    expect(await screen.findByRole('heading', { name: 'Welcome, Alice' })).toBeInTheDocument()
  })
  it('denies a role the user does not have', async () => {
    signedIn()
    render(<ThemeProvider><MemoryRouter initialEntries={['/admin']}><AuthProvider>
      <Routes><Route element={<ProtectedRoute role="ADMIN" />}><Route path="/admin" element={<p>secret admin page</p>} /></Route></Routes>
    </AuthProvider></MemoryRouter></ThemeProvider>)
    expect(await screen.findByRole('heading', { name: 'Access denied' })).toBeInTheDocument()
    expect(screen.queryByText('secret admin page')).not.toBeInTheDocument()
  })
  it('allows the matching role', async () => {
    signedIn({ ...alice, role: 'ADMIN' })
    render(<ThemeProvider><MemoryRouter initialEntries={['/admin']}><AuthProvider>
      <Routes><Route element={<ProtectedRoute role="ADMIN" />}><Route path="/admin" element={<p>admin page</p>} /></Route></Routes>
    </AuthProvider></MemoryRouter></ThemeProvider>)
    expect(await screen.findByText('admin page')).toBeInTheDocument()
  })
  it('flips to the expired page when the API reports the session is gone mid-use', async () => {
    signedIn(); renderApp('/dashboard')
    await screen.findByRole('heading', { name: 'Welcome, Alice' })
    act(() => h.handler?.(new api.ApiError(401, 'SESSION_EXPIRED', 'expired')))
    expect(await screen.findByRole('heading', { name: 'Your session has ended' })).toBeInTheDocument()
  })
  it('shows a not-found page', async () => {
    signedOut(); renderApp('/nope')
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
  })
})

describe('login form', () => {
  it('validates on the client before calling the API', async () => {
    signedOut(); renderApp('/login')
    await userEvent.click(await screen.findByRole('button', { name: 'Sign in' }))
    expect(screen.getByText('Email is required.')).toBeInTheDocument()
    expect(screen.getByText('Password is required.')).toBeInTheDocument()
    expect(A.login).not.toHaveBeenCalled()
  })
  it('signs in and lands on the dashboard', async () => {
    signedOut(); A.login.mockResolvedValue(alice); renderApp('/login')
    await userEvent.type(await screen.findByLabelText('Email address'), '  alice@example.com ')
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ng!Passphrase#1')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(A.login).toHaveBeenCalledWith('alice@example.com', 'Str0ng!Passphrase#1')
    expect(await screen.findByRole('heading', { name: 'Welcome, Alice' })).toBeInTheDocument()
    expect(Object.keys(localStorage).filter((k) => k !== 'sv-theme')).toEqual([])
  })
  it('shows the server’s generic error and clears the password', async () => {
    signedOut(); A.login.mockRejectedValue(new api.ApiError(401, 'INVALID_CREDENTIALS', 'Invalid email or password.')); renderApp('/login')
    await userEvent.type(await screen.findByLabelText('Email address'), 'alice@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.')
    expect(screen.getByLabelText('Password')).toHaveValue('')
  })
  it('explains throttling with a wait time', async () => {
    signedOut(); A.login.mockRejectedValue(new api.ApiError(429, 'TOO_MANY_ATTEMPTS', 'Too many', [], 300)); renderApp('/login')
    await userEvent.type(await screen.findByLabelText('Email address'), 'alice@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('5 minutes')
  })
  it('can reveal and hide the password', async () => {
    signedOut(); renderApp('/login')
    const input = await screen.findByLabelText('Password')
    expect(input).toHaveAttribute('type', 'password')
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(input).toHaveAttribute('type', 'text')
  })
})

describe('registration form', () => {
  const fill = async (over: Partial<Record<string, string>> = {}) => {
    const v = { name: 'Bob Jones', email: 'bob@example.com', pw: 'Str0ng!Passphrase#1', confirm: 'Str0ng!Passphrase#1', ...over }
    await userEvent.type(await screen.findByLabelText('Full name'), v.name)
    await userEvent.type(screen.getByLabelText('Email address'), v.email)
    await userEvent.type(screen.getByLabelText('Password', { selector: 'input' }), v.pw)
    await userEvent.type(screen.getByLabelText('Confirm password'), v.confirm)
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
  }
  it('offers no way to choose a role', async () => {
    signedOut(); renderApp('/register')
    await screen.findByLabelText('Full name')
    expect(screen.queryByLabelText(/role/i)).not.toBeInTheDocument()
  })
  it('catches mismatched and weak passwords before submitting', async () => {
    signedOut(); renderApp('/register')
    await fill({ pw: 'weak', confirm: 'different' })
    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(screen.getAllByText(/Needs/).length).toBeGreaterThan(0)
    expect(A.register).not.toHaveBeenCalled()
  })
  it('shows a live password checklist', async () => {
    signedOut(); renderApp('/register')
    await userEvent.type(await screen.findByLabelText('Password', { selector: 'input' }), 'abc')
    const list = screen.getByRole('list')
    expect(within(list).getByText(/A lowercase letter/)).toHaveTextContent('(met)')
    expect(within(list).getByText(/An uppercase letter/)).toHaveTextContent('(not met)')
  })
  it('registers (sending no role) and returns to sign in', async () => {
    signedOut(); A.register.mockResolvedValue(alice); renderApp('/register')
    await fill()
    expect(A.register).toHaveBeenCalledWith({ full_name: 'Bob Jones', email: 'bob@example.com',
      password: 'Str0ng!Passphrase#1', confirm_password: 'Str0ng!Passphrase#1' })
    expect(await screen.findByText('Account created. Sign in to continue.')).toBeInTheDocument()
  })
  it('shows a duplicate-email error on the email field', async () => {
    signedOut(); A.register.mockRejectedValue(new api.ApiError(409, 'EMAIL_EXISTS', 'An account with this email already exists.')); renderApp('/register')
    await fill()
    expect(await screen.findByText('An account with this email already exists.')).toBeInTheDocument()
  })
})

describe('password recovery pages', () => {
  it('forgot-password shows the neutral message and the dev-mode notice', async () => {
    signedOut(); A.forgotPassword.mockResolvedValue({ message: 'ok' }); renderApp('/forgot-password')
    await userEvent.type(await screen.findByLabelText('Email address'), 'ghost@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Generate reset link' }))
    expect(await screen.findByText(/If an account exists/)).toBeInTheDocument()
    expect(screen.getByText(/nothing is emailed/)).toBeInTheDocument()
  })
  it('reset-password without a token asks for a link', async () => {
    signedOut(); renderApp('/reset-password')
    expect(await screen.findByText(/needs a reset link/)).toBeInTheDocument()
  })
  it('reset-password submits the token and password', async () => {
    signedOut(); A.resetPassword.mockResolvedValue({ message: 'ok' }); renderApp('/reset-password?token=abc123')
    await userEvent.type(await screen.findByLabelText('New password', { selector: 'input' }), 'An0ther!Strong#Pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'An0ther!Strong#Pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))
    expect(A.resetPassword).toHaveBeenCalledWith({ token: 'abc123', new_password: 'An0ther!Strong#Pass', confirm_password: 'An0ther!Strong#Pass' })
    expect(await screen.findByText(/Password updated/)).toBeInTheDocument()
  })
  it('reset-password surfaces an expired-link error', async () => {
    signedOut(); A.resetPassword.mockRejectedValue(new api.ApiError(400, 'INVALID_RESET_TOKEN', 'This reset link is invalid or has expired.')); renderApp('/reset-password?token=abc')
    await userEvent.type(await screen.findByLabelText('New password', { selector: 'input' }), 'An0ther!Strong#Pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'An0ther!Strong#Pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('invalid or has expired')
  })
})

describe('user dashboard', () => {
  it('shows skeletons first, then real data', async () => {
    signedIn(); renderApp('/dashboard')
    await screen.findByRole('heading', { name: 'Welcome, Alice' })
    expect(await screen.findByText('Good')).toBeInTheDocument()
    expect(screen.getAllByText('Successful sign-in', { selector: 'span' })).toHaveLength(2)
    expect(screen.getByRole('progressbar', { name: 'Profile completion' })).toHaveAttribute('aria-valuenow', '67')
    expect(screen.getByText(/10\.0\.0\.9/, { selector: 'p' })).toBeInTheDocument()  // previous login, not the current one
  })
  it('shows an error state with retry when loading fails', async () => {
    signedIn(); U.activity.mockRejectedValueOnce(new api.ApiError(500, 'INTERNAL_ERROR', 'boom'))
    renderApp('/dashboard')
    expect(await screen.findByText('We couldn’t load your account activity.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Good')).toBeInTheDocument()
  })
  it('shows a meaningful empty state', async () => {
    signedIn(); U.activity.mockResolvedValue({ successful_logins: [], failed_logins: [] })
    renderApp('/dashboard')
    expect(await screen.findByText('No activity yet')).toBeInTheDocument()
    expect(screen.getByText('This is your first sign-in')).toBeInTheDocument()
  })
  it('signs out', async () => {
    signedIn(); A.logout.mockResolvedValue(undefined); renderApp('/dashboard')
    await userEvent.click(await screen.findByRole('button', { name: /Sign out/ }))
    expect(A.logout).toHaveBeenCalled()
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
  })
})

describe('profile', () => {
  it('blocks an invalid phone number client-side', async () => {
    signedIn(); renderApp('/dashboard/profile')
    await userEvent.type(await screen.findByLabelText('Phone number'), 'abc')
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(screen.getByText(/valid phone number/)).toBeInTheDocument()
    expect(U.updateMe).not.toHaveBeenCalled()
  })
  it('saves trimmed values and cannot edit email or role', async () => {
    signedIn(); U.updateMe.mockResolvedValue({ ...alice, phone: '+91 98765 43210' }); renderApp('/dashboard/profile')
    expect(await screen.findByLabelText('Email address')).toHaveAttribute('readonly')
    await userEvent.type(screen.getByLabelText('Phone number'), ' +91 98765 43210 ')
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(U.updateMe).toHaveBeenCalledWith({ full_name: 'Alice Smith', phone: '+91 98765 43210' })
    expect(await screen.findByText('Profile updated')).toBeInTheDocument()
  })
  it('validates and submits a password change', async () => {
    signedIn(); U.changePassword.mockResolvedValue('Password changed.'); renderApp('/dashboard/profile')
    await userEvent.type(await screen.findByLabelText('Current password'), 'Str0ng!Passphrase#1')
    await userEvent.type(screen.getByLabelText('New password', { selector: 'input' }), 'An0ther!Strong#Pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'mismatch')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))
    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(U.changePassword).not.toHaveBeenCalled()
    await userEvent.clear(screen.getByLabelText('Confirm new password'))
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'An0ther!Strong#Pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))
    expect(U.changePassword).toHaveBeenCalledWith({ current_password: 'Str0ng!Passphrase#1', new_password: 'An0ther!Strong#Pass', confirm_password: 'An0ther!Strong#Pass' })
    expect(await screen.findByText('Password changed.')).toBeInTheDocument()
  })
})

describe('security center', () => {
  beforeEach(() => { U.sessions.mockResolvedValue([sess(1, true), sess(2, false), sess(3, false)]) })

  it('lists the current session separately from the others', async () => {
    signedIn(); renderApp('/dashboard/security')
    expect(await screen.findByText('This device')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /End session started/ })).toHaveLength(2)
    expect(screen.getByText(/2 other active sessions/)).toBeInTheDocument()
  })
  it('asks for confirmation before ending a session, and cancel does nothing', async () => {
    signedIn(); renderApp('/dashboard/security')
    await userEvent.click((await screen.findAllByRole('button', { name: /End session started/ }))[0])
    const dlg = screen.getByRole('dialog')
    expect(within(dlg).getByText('End this session?')).toBeInTheDocument()
    expect(U.revokeSession).not.toHaveBeenCalled()
    await userEvent.click(within(dlg).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(U.revokeSession).not.toHaveBeenCalled()
  })
  it('ends the chosen session after confirming and refreshes the list', async () => {
    signedIn(); renderApp('/dashboard/security')
    U.revokeSession.mockResolvedValue(undefined)
    await userEvent.click((await screen.findAllByRole('button', { name: /End session started/ }))[0])
    U.sessions.mockResolvedValue([sess(1, true), sess(3, false)])
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'End session' }))
    await waitFor(() => expect(U.revokeSession).toHaveBeenCalledWith(2))
    expect(await screen.findByText('Session ended')).toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByRole('button', { name: /End session started/ })).toHaveLength(1))
  })
  it('signs out all other sessions after confirming', async () => {
    signedIn(); renderApp('/dashboard/security'); U.revokeOtherSessions.mockResolvedValue({ revoked: 2 })
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out all other sessions' }))
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Sign out all others' }))
    await waitFor(() => expect(U.revokeOtherSessions).toHaveBeenCalled())
    expect(await screen.findByText('2 sessions ended')).toBeInTheDocument()
  })
  it('reports a failure to end a session', async () => {
    signedIn(); renderApp('/dashboard/security'); U.revokeSession.mockRejectedValue(new api.ApiError(404, 'NOT_FOUND', 'Session not found.'))
    await userEvent.click((await screen.findAllByRole('button', { name: /End session started/ }))[0])
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'End session' }))
    expect(await screen.findByText('Session not found.')).toBeInTheDocument()
  })
  it('lists failed attempts and raises a recommendation', async () => {
    signedIn(); U.activity.mockResolvedValue({ ...activity, failed_logins: [{ event_type: 'LOGIN_FAILED', ip_address: '203.0.113.7', created_at: ts(30) }] })
    renderApp('/dashboard/security')
    expect(await screen.findByText('203.0.113.7')).toBeInTheDocument()
    expect(screen.getByText(/Failed sign-in attempts detected/)).toBeInTheDocument()
  })
  it('Escape closes the confirmation dialog', async () => {
    signedIn(); renderApp('/dashboard/security')
    await userEvent.click((await screen.findAllByRole('button', { name: /End session started/ }))[0])
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})

describe('responsive layout and theme', () => {
  it('mobile navigation drawer opens, navigates and closes', async () => {
    signedIn(); renderApp('/dashboard')
    await userEvent.click(await screen.findByRole('button', { name: 'Open navigation' }))
    const dlg = screen.getByRole('dialog', { name: 'Navigation' })
    await userEvent.click(within(dlg).getByRole('link', { name: 'My profile' }))
    expect(await screen.findByRole('heading', { name: 'My profile' })).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Navigation' })).not.toBeInTheDocument()
  })
  it('public mobile menu toggles', async () => {
    signedOut(); renderApp('/')
    await userEvent.click(await screen.findByRole('button', { name: 'Open menu' }))
    expect(screen.getByRole('navigation', { name: 'Mobile' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Close menu' }))
    expect(screen.queryByRole('navigation', { name: 'Mobile' })).not.toBeInTheDocument()
  })
  it('theme toggle switches modes and remembers the choice', async () => {
    signedOut(); renderApp('/login')
    const before = document.documentElement.classList.contains('dark')
    await userEvent.click((await screen.findAllByRole('button', { name: /Switch to (light|dark) mode/ }))[0])
    expect(document.documentElement.classList.contains('dark')).toBe(!before)
    expect(localStorage.getItem('sv-theme')).toBe(before ? 'light' : 'dark')
  })
})

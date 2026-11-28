import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Field, PasswordField } from '../components/forms'
import { Alert, Button } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { ApiError } from '../services/api'
import { AuthLayout } from '../layouts/AuthLayout'
import { emailProblem } from '../utils/validation'

/** Only same-site absolute paths: "//evil.example" and "/\\evil" are protocol-relative tricks, not paths. */
export const safeRedirect = (p: unknown): string | null =>
  typeof p === 'string' && /^\/(?![/\\])/.test(p) ? p : null

export function loginErrorMessage(e: unknown): string {
  if (!(e instanceof ApiError)) return 'Something went wrong. Please try again.'
  if (e.code === 'TOO_MANY_ATTEMPTS') {
    return e.retryAfter ? `Too many failed attempts. Try again in ${Math.ceil(e.retryAfter / 60) > 1 ? `${Math.ceil(e.retryAfter / 60)} minutes` : 'about a minute'}.`
      : 'Too many failed attempts. Please try again later.'
  }
  return e.message
}

export default function Login() {
  useDocumentTitle('Sign in')
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const state = location.state as { from?: string; registered?: boolean; reset?: boolean } | null
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<{ email?: string; password?: string }>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const next = { email: emailProblem(email) ?? undefined, password: password ? undefined : 'Password is required.' }
    setErrors(next)
    setServerError(null)
    if (next.email || next.password) return
    setBusy(true)
    try {
      const u = await login(email.trim(), password)
      const home = u.role === 'ADMIN' ? '/admin' : '/dashboard'
      navigate(safeRedirect(state?.from) ?? home, { replace: true })
    } catch (err) {
      setServerError(loginErrorMessage(err))
      setPassword('')
    } finally { setBusy(false) }
  }

  return (
    <AuthLayout title="Welcome back" subtitle="Sign in to manage your account and sessions."
      footer={<>New to SecureVault Pro? <Link to="/register" className="font-medium text-accent hover:underline">Create an account</Link></>}>
      <form onSubmit={submit} noValidate className="space-y-4">
        {state?.registered && <Alert kind="success">Account created. Sign in to continue.</Alert>}
        {state?.reset && <Alert kind="success">Password updated. Sign in with your new password.</Alert>}
        {serverError && <Alert kind="error">{serverError}</Alert>}
        <Field label="Email address" type="email" autoComplete="email" value={email}
          onChange={(e) => setEmail(e.target.value)} error={errors.email} />
        <PasswordField label="Password" autoComplete="current-password" value={password}
          onChange={(e) => setPassword(e.target.value)} error={errors.password} />
        <div className="text-right"><Link to="/forgot-password" className="text-sm text-accent hover:underline">Forgot password?</Link></div>
        <Button type="submit" loading={busy} className="w-full">Sign in</Button>
      </form>
    </AuthLayout>
  )
}

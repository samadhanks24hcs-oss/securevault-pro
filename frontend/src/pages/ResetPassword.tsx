import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { PasswordField, PasswordRules } from '../components/forms'
import { Alert, Button } from '../components/ui'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { AuthLayout } from '../layouts/AuthLayout'
import * as api from '../services/api'
import { passwordProblems } from '../utils/validation'

export default function ResetPassword() {
  useDocumentTitle('Choose a new password')
  const [params] = useSearchParams()
  // Keep the token in memory and strip it from the address bar so it doesn't linger in history,
  // screenshots or (despite no-referrer) anything that reads the URL.
  const [token] = useState(() => params.get('token') ?? '')
  const navigate = useNavigate()
  useEffect(() => { if (params.has('token')) navigate('/reset-password', { replace: true }) }, [params, navigate])
  const [pw, setPw] = useState('')
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState<{ pw?: string; confirm?: string }>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (!token) {
    return (
      <AuthLayout title="Reset link needed" footer={<Link to="/login" className="font-medium text-accent hover:underline">Back to sign in</Link>}>
        <Alert kind="error">This page needs a reset link. <Link to="/forgot-password" className="underline">Request a new one</Link>.</Alert>
      </AuthLayout>
    )
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setServerError(null)
    const next = { pw: passwordProblems(pw)[0], confirm: pw !== confirm ? 'Passwords do not match.' : undefined }
    setErrors(next)
    if (next.pw || next.confirm) return
    setBusy(true)
    try {
      await api.auth.resetPassword({ token, new_password: pw, confirm_password: confirm })
      navigate('/login', { replace: true, state: { reset: true } })
    } catch (err) {
      setServerError(err instanceof api.ApiError ? err.message : 'Something went wrong. Please try again.')
    } finally { setBusy(false) }
  }

  return (
    <AuthLayout title="Choose a new password" subtitle="You’ll be signed out of all devices once it’s changed."
      footer={<Link to="/forgot-password" className="text-accent hover:underline">Need a new link?</Link>}>
      <form onSubmit={submit} noValidate className="space-y-4">
        {serverError && <Alert kind="error">{serverError}</Alert>}
        <PasswordField label="New password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} error={errors.pw} />
        <PasswordRules password={pw} />
        <PasswordField label="Confirm new password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} error={errors.confirm} />
        <Button type="submit" loading={busy} className="w-full">Update password</Button>
      </form>
    </AuthLayout>
  )
}

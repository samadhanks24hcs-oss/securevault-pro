import { MailCheck } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Field } from '../components/forms'
import { Alert, Button } from '../components/ui'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { AuthLayout } from '../layouts/AuthLayout'
import * as api from '../services/api'
import { emailProblem } from '../utils/validation'

export default function ForgotPassword() {
  useDocumentTitle('Reset password')
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const p = emailProblem(email)
    setError(p)
    if (p) return
    setBusy(true)
    try { await api.auth.forgotPassword(email.trim()); setSent(true) }
    catch (err) { setError(err instanceof api.ApiError ? err.message : 'Something went wrong. Please try again.') }
    finally { setBusy(false) }
  }

  return (
    <AuthLayout title="Reset your password" subtitle="Enter your email and we’ll generate a reset link."
      footer={<Link to="/login" className="font-medium text-accent hover:underline">Back to sign in</Link>}>
      {sent ? (
        <div className="space-y-4">
          <Alert kind="success"><span className="flex items-center gap-1.5"><MailCheck size={16} aria-hidden />If an account exists for that email, a reset link has been generated.</span></Alert>
          <Alert kind="warning">
            <strong>Development build:</strong> no email provider is connected, so nothing is emailed. The reset link is printed in the
            server console. The link expires in 15 minutes and works once.
          </Alert>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="space-y-4">
          <Field label="Email address" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={error} />
          <Button type="submit" loading={busy} className="w-full">Generate reset link</Button>
        </form>
      )}
    </AuthLayout>
  )
}

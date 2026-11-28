import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Field, PasswordField, PasswordRules } from '../components/forms'
import { Alert, Button } from '../components/ui'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { AuthLayout } from '../layouts/AuthLayout'
import * as api from '../services/api'
import { emailProblem, nameProblem, passwordProblems } from '../utils/validation'

type Errors = Partial<Record<'full_name' | 'email' | 'password' | 'confirm_password', string>>

export default function Register() {
  useDocumentTitle('Create account')
  const navigate = useNavigate()
  const [f, setF] = useState({ full_name: '', email: '', password: '', confirm_password: '' })
  const [errors, setErrors] = useState<Errors>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF((s) => ({ ...s, [k]: e.target.value }))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setServerError(null)
    const pw = passwordProblems(f.password, { email: f.email, name: f.full_name })
    const next: Errors = {
      full_name: nameProblem(f.full_name) ?? undefined,
      email: emailProblem(f.email) ?? undefined,
      password: pw[0],
      confirm_password: f.password !== f.confirm_password ? 'Passwords do not match.' : undefined,
    }
    setErrors(next)
    if (Object.values(next).some(Boolean)) return
    setBusy(true)
    try {
      await api.auth.register({ ...f, full_name: f.full_name.trim(), email: f.email.trim() })
      navigate('/login', { state: { registered: true } })
    } catch (err) {
      if (err instanceof api.ApiError) {
        if (err.code === 'EMAIL_EXISTS') setErrors({ email: err.message })
        else if (err.code === 'VALIDATION_ERROR' && err.details.length) setServerError(err.details.map((d) => d.message).join(' '))
        else setServerError(err.message)
      } else setServerError('Something went wrong. Please try again.')
    } finally { setBusy(false) }
  }

  return (
    <AuthLayout title="Create your account" subtitle="New accounts start with standard user access."
      footer={<>Already registered? <Link to="/login" className="font-medium text-accent hover:underline">Sign in</Link></>}>
      <form onSubmit={submit} noValidate className="space-y-4">
        {serverError && <Alert kind="error">{serverError}</Alert>}
        <Field label="Full name" autoComplete="name" value={f.full_name} onChange={set('full_name')} error={errors.full_name} />
        <Field label="Email address" type="email" autoComplete="email" value={f.email} onChange={set('email')} error={errors.email} />
        <PasswordField label="Password" autoComplete="new-password" value={f.password} onChange={set('password')} error={errors.password} />
        <PasswordRules password={f.password} />
        <PasswordField label="Confirm password" autoComplete="new-password" value={f.confirm_password}
          onChange={set('confirm_password')} error={errors.confirm_password} />
        <Button type="submit" loading={busy} className="w-full">Create account</Button>
      </form>
    </AuthLayout>
  )
}

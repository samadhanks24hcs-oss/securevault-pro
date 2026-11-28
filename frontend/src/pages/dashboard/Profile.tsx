import { useState, type FormEvent } from 'react'
import { Field, PasswordField, PasswordRules } from '../../components/forms'
import { useToast } from '../../components/Toast'
import { Alert, Badge, Button, Card, CardHeader } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useDocumentTitle } from '../../hooks/useDocumentTitle'
import * as api from '../../services/api'
import { formatDate, formatDateTime } from '../../utils/format'
import { nameProblem, passwordProblems, phoneProblem } from '../../utils/validation'

function ProfileForm() {
  const { user, setUser } = useAuth()
  const toast = useToast()
  const [name, setName] = useState(user?.full_name ?? '')
  const [phone, setPhone] = useState(user?.phone ?? '')
  const [errors, setErrors] = useState<{ name?: string; phone?: string }>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  if (!user) return null
  const dirty = name.trim() !== user.full_name || phone.trim() !== (user.phone ?? '')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setServerError(null)
    const next = { name: nameProblem(name) ?? undefined, phone: phoneProblem(phone) ?? undefined }
    setErrors(next)
    if (next.name || next.phone) return
    setBusy(true)
    try {
      setUser(await api.users.updateMe({ full_name: name.trim(), phone: phone.trim() || null }))
      toast.success('Profile updated')
    } catch (err) { setServerError(err instanceof api.ApiError ? err.details[0]?.message ?? err.message : 'Update failed.') }
    finally { setBusy(false) }
  }

  return (
    <Card>
      <CardHeader title="Personal information" description="Your email and role can’t be edited here." />
      <form onSubmit={submit} noValidate className="space-y-4 p-5">
        {serverError && <Alert kind="error">{serverError}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name" value={name} onChange={(e) => setName(e.target.value)} error={errors.name} autoComplete="name" />
          <Field label="Phone number" value={phone} onChange={(e) => setPhone(e.target.value)} error={errors.phone} autoComplete="tel" hint="Optional" />
          <Field label="Email address" value={user.email} readOnly aria-readonly hint="Contact an administrator to change this." />
          <div><span className="mb-1.5 block text-sm font-medium">Role</span><div className="flex h-[42px] items-center"><Badge tone="info">{user.role}</Badge></div></div>
        </div>
        <div className="flex items-center justify-between border-t border-line pt-4">
          <p className="text-xs text-muted">Account created {formatDate(user.created_at)}</p>
          <Button type="submit" loading={busy} disabled={!dirty}>Save changes</Button>
        </div>
      </form>
    </Card>
  )
}

function PasswordForm() {
  const { user } = useAuth()
  const toast = useToast()
  const empty = { current: '', next: '', confirm: '' }
  const [f, setF] = useState(empty)
  const [errors, setErrors] = useState<Partial<typeof empty>>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof empty) => (e: React.ChangeEvent<HTMLInputElement>) => setF((s) => ({ ...s, [k]: e.target.value }))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setServerError(null)
    const next: Partial<typeof empty> = {
      current: f.current ? undefined : 'Enter your current password.',
      next: passwordProblems(f.next, { email: user?.email, name: user?.full_name })[0],
      confirm: f.next !== f.confirm ? 'Passwords do not match.' : undefined,
    }
    setErrors(next)
    if (Object.values(next).some(Boolean)) return
    setBusy(true)
    try {
      toast.success(await api.users.changePassword({ current_password: f.current, new_password: f.next, confirm_password: f.confirm }))
      setF(empty)
    } catch (err) {
      if (err instanceof api.ApiError && err.code === 'TOO_MANY_ATTEMPTS') setServerError('Too many incorrect attempts. Please wait a few minutes and try again.')
      else setServerError(err instanceof api.ApiError ? err.message : 'Password change failed.')
    } finally { setBusy(false) }
  }

  return (
    <Card>
      <CardHeader title="Change password" description={`Last changed ${formatDateTime(user?.password_changed_at)}. Other devices will be signed out.`} />
      <form onSubmit={submit} noValidate className="space-y-4 p-5">
        {serverError && <Alert kind="error">{serverError}</Alert>}
        <PasswordField label="Current password" autoComplete="current-password" value={f.current} onChange={set('current')} error={errors.current} />
        <PasswordField label="New password" autoComplete="new-password" value={f.next} onChange={set('next')} error={errors.next} />
        <PasswordRules password={f.next} />
        <PasswordField label="Confirm new password" autoComplete="new-password" value={f.confirm} onChange={set('confirm')} error={errors.confirm} />
        <div className="flex justify-end border-t border-line pt-4"><Button type="submit" loading={busy}>Update password</Button></div>
      </form>
    </Card>
  )
}

export default function Profile() {
  useDocumentTitle('My profile')
  return (
    <div className="space-y-6">
      <div><h1 className="text-2xl font-semibold tracking-tight">My profile</h1>
        <p className="mt-1 text-sm text-muted">Manage your personal details and password.</p></div>
      <ProfileForm />
      <PasswordForm />
    </div>
  )
}

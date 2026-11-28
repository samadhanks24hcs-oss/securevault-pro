import { CheckCircle2, KeyRound, Laptop, LogIn, ShieldAlert, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { useToast } from '../../components/Toast'
import { Alert, Badge, Button, Card, CardHeader, EmptyState, ErrorState, Skeleton } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useAsync } from '../../hooks/useAsync'
import { useDocumentTitle } from '../../hooks/useDocumentTitle'
import * as api from '../../services/api'
import type { ActivityItem, SessionItem } from '../../types/api'
import { formatDateTime, timeAgo } from '../../utils/format'
import { recommendations } from '../../utils/security'

type Pending = { kind: 'one'; session: SessionItem } | { kind: 'others' } | null

function ActivityList({ items, empty, ok }: { items: ActivityItem[]; empty: string; ok: boolean }) {
  if (!items.length) return <EmptyState icon={ok ? LogIn : ShieldCheck} title={empty} />
  return (
    <ul className="divide-y divide-line">
      {items.map((a, i) => (
        <li key={i} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
          <span className="flex items-center gap-2">{ok ? <CheckCircle2 size={15} className="text-ok" aria-hidden /> : <ShieldAlert size={15} className="text-danger" aria-hidden />}{formatDateTime(a.created_at)}</span>
          <span className="font-mono text-xs text-muted">{a.ip_address ?? 'unknown'}</span>
        </li>
      ))}
    </ul>
  )
}

export default function SecurityCenter() {
  useDocumentTitle('Security center')
  const { user } = useAuth()
  const toast = useToast()
  const { data, error, loading, reload } = useAsync(async () => {
    const [sessions, activity] = await Promise.all([api.users.sessions(), api.users.activity()])
    return { sessions, activity }
  })
  const [pending, setPending] = useState<Pending>(null)
  const [busy, setBusy] = useState(false)

  const confirm = async () => {
    if (!pending) return
    setBusy(true)
    try {
      if (pending.kind === 'one') { await api.users.revokeSession(pending.session.id); toast.success('Session ended') }
      else { const r = await api.users.revokeOtherSessions(); toast.success(`${r.revoked} session${r.revoked === 1 ? '' : 's'} ended`) }
      setPending(null)
      await reload()
    } catch (e) {
      toast.error(e instanceof api.ApiError ? e.message : 'Could not end the session.')
      setPending(null)
    } finally { setBusy(false) }
  }

  if (!user) return null
  const current = data?.sessions.find((s) => s.is_current)
  const others = data?.sessions.filter((s) => !s.is_current) ?? []
  const recs = data ? recommendations(user, data.sessions, data.activity) : []

  return (
    <div className="space-y-6">
      <div><h1 className="text-2xl font-semibold tracking-tight">Security center</h1>
        <p className="mt-1 text-sm text-muted">Review where you’re signed in and what’s happened on your account.</p></div>

      {error ? <Card><ErrorState message="We couldn’t load your security information." onRetry={reload} /></Card> : (
        <>
          <Card>
            <CardHeader title="Security recommendations" />
            <div className="space-y-3 p-5">
              {loading ? <Skeleton className="h-14" /> : recs.length === 0
                ? <Alert kind="success">No open recommendations. Your account looks healthy.</Alert>
                : recs.map((r) => <Alert key={r.id} kind={r.level === 'warn' ? 'warning' : 'info'}><strong>{r.title}.</strong> {r.detail}</Alert>)}
            </div>
          </Card>

          <Card>
            <CardHeader title="Active sessions" description="Devices currently signed in to your account."
              action={others.length > 0 && <Button variant="secondary" onClick={() => setPending({ kind: 'others' })}>Sign out all other sessions</Button>} />
            {loading ? <div className="space-y-3 p-5"><Skeleton className="h-14" /><Skeleton className="h-14" /></div> : (
              <ul className="divide-y divide-line">
                {current && (
                  <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
                    <div className="flex items-center gap-3"><Laptop size={20} className="text-accent" aria-hidden />
                      <div><p className="flex items-center gap-2 text-sm font-medium">Current session <Badge tone="ok">This device</Badge></p>
                        <p className="text-xs text-muted">Started {formatDateTime(current.created_at)} · active {timeAgo(current.last_activity)}</p></div></div>
                    <span className="text-xs text-muted">Expires {formatDateTime(current.expires_at)}</span>
                  </li>
                )}
                {others.map((s) => (
                  <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
                    <div className="flex items-center gap-3"><Laptop size={20} className="text-muted" aria-hidden />
                      <div><p className="text-sm font-medium">Other session</p>
                        <p className="text-xs text-muted">Started {formatDateTime(s.created_at)} · active {timeAgo(s.last_activity)}</p></div></div>
                    <Button variant="secondary" onClick={() => setPending({ kind: 'one', session: s })} aria-label={`End session started ${formatDateTime(s.created_at)}`}>End session</Button>
                  </li>
                ))}
                {others.length === 0 && <li className="px-5 py-4 text-sm text-muted">No other active sessions.</li>}
              </ul>
            )}
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card><CardHeader title="Recent successful logins" />
              {loading ? <div className="p-5"><Skeleton className="h-24" /></div> : <ActivityList items={data!.activity.successful_logins} empty="No sign-ins recorded" ok /> }</Card>
            <Card><CardHeader title="Recent failed attempts" />
              {loading ? <div className="p-5"><Skeleton className="h-24" /></div> : <ActivityList items={data!.activity.failed_logins} empty="No failed attempts" ok={false} />}</Card>
          </div>

          <Card className="flex items-center gap-4 p-5">
            <KeyRound size={20} className="text-pop" aria-hidden />
            <div><p className="text-sm font-medium">Password last changed</p><p className="text-sm text-muted">{formatDateTime(user.password_changed_at)}</p></div>
          </Card>
        </>
      )}

      <ConfirmDialog open={!!pending} busy={busy} danger confirmLabel={pending?.kind === 'others' ? 'Sign out all others' : 'End session'}
        title={pending?.kind === 'others' ? 'Sign out all other sessions?' : 'End this session?'}
        onCancel={() => setPending(null)} onConfirm={confirm}>
        {pending?.kind === 'others' ? 'Every other device will be signed out immediately. This device stays signed in.'
          : 'The device using this session will be signed out immediately.'}
      </ConfirmDialog>
    </div>
  )
}

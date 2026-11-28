import { Activity, CheckCircle2, MonitorSmartphone, ShieldAlert, ShieldCheck, UserCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Skeleton } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useAsync } from '../../hooks/useAsync'
import { useDocumentTitle } from '../../hooks/useDocumentTitle'
import * as api from '../../services/api'
import { formatDate, formatDateTime, timeAgo } from '../../utils/format'
import { profileCompletion, recommendations, securityLevel } from '../../utils/security'

export default function Overview() {
  useDocumentTitle('Overview')
  const { user } = useAuth()
  const { data, error, loading, reload } = useAsync(async () => {
    const [activity, sessions] = await Promise.all([api.users.activity(), api.users.sessions()])
    return { activity, sessions }
  })
  if (!user) return null
  const completion = profileCompletion(user)
  const recs = data ? recommendations(user, data.sessions, data.activity) : []
  const level = securityLevel(recs)
  // The newest LOGIN_SUCCESS is this sign-in; the one before it is the previous visit.
  const previous = data?.activity.successful_logins[1]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Welcome, {user.full_name.split(' ')[0]}</h1>
        <p className="mt-1 text-sm text-muted">Here’s the current state of your account.</p>
      </div>

      {error ? <Card><ErrorState message="We couldn’t load your account activity." onRetry={reload} /></Card> : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-5"><p className="flex items-center gap-2 text-sm text-muted"><UserCheck size={16} aria-hidden />Account status</p>
              <div className="mt-3"><Badge tone={user.account_status === 'ACTIVE' ? 'ok' : 'danger'}>{user.account_status === 'ACTIVE' ? 'Active' : 'Suspended'}</Badge></div>
              <p className="mt-2 text-xs text-muted">Member since {formatDate(user.created_at)}</p></Card>

            <Card className="p-5"><p className="flex items-center gap-2 text-sm text-muted">{level === 'good' ? <ShieldCheck size={16} aria-hidden /> : <ShieldAlert size={16} aria-hidden />}Security status</p>
              {loading ? <Skeleton className="mt-3 h-6 w-28" /> : <div className="mt-3"><Badge tone={level === 'good' ? 'ok' : 'warn'}>{level === 'good' ? 'Good' : 'Needs attention'}</Badge></div>}
              <p className="mt-2 text-xs text-muted">{loading ? <Skeleton className="h-3 w-32" /> : recs.length ? `${recs.length} recommendation${recs.length > 1 ? 's' : ''}` : 'No open recommendations'}</p></Card>

            <Card className="p-5"><p className="flex items-center gap-2 text-sm text-muted"><Activity size={16} aria-hidden />Last successful login</p>
              {loading ? <Skeleton className="mt-3 h-6 w-36" /> : <p className="mt-3 text-sm font-medium">{previous ? formatDateTime(previous.created_at) : 'This is your first sign-in'}</p>}
              {previous && <p className="mt-2 text-xs text-muted">{previous.ip_address ? `From ${previous.ip_address}` : ''} · {timeAgo(previous.created_at)}</p>}</Card>

            <Card className="p-5"><p className="flex items-center gap-2 text-sm text-muted"><MonitorSmartphone size={16} aria-hidden />Active sessions</p>
              {loading ? <Skeleton className="mt-3 h-8 w-10" /> : <p className="mt-2 text-3xl font-semibold">{data?.sessions.length ?? 0}</p>}
              <Link to="/dashboard/security" className="mt-1 inline-block text-xs text-accent hover:underline">Manage sessions</Link></Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
            <Card>
              <CardHeader title="Recent login activity" description="Successful and failed sign-ins on your account." />
              {loading ? <div className="space-y-3 p-5"><Skeleton className="h-10" /><Skeleton className="h-10" /><Skeleton className="h-10" /></div> : (() => {
                const rows = [...(data?.activity.successful_logins ?? []).map((a) => ({ ...a, ok: true })),
                  ...(data?.activity.failed_logins ?? []).map((a) => ({ ...a, ok: false }))]
                  .sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 6)
                return rows.length === 0 ? <EmptyState icon={Activity} title="No activity yet" description="Sign-ins will appear here." /> : (
                  <ul className="divide-y divide-line">
                    {rows.map((r, i) => (
                      <li key={i} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                        <span className="flex items-center gap-2.5">{r.ok ? <CheckCircle2 size={16} className="text-ok" aria-hidden /> : <ShieldAlert size={16} className="text-danger" aria-hidden />}
                          {r.ok ? 'Successful sign-in' : 'Failed sign-in attempt'}</span>
                        <span className="text-right text-xs text-muted">{formatDateTime(r.created_at)}{r.ip_address ? ` · ${r.ip_address}` : ''}</span>
                      </li>
                    ))}
                  </ul>
                )
              })()}
            </Card>

            <Card>
              <CardHeader title="Profile completion" />
              <div className="p-5">
                <div className="flex items-end justify-between"><span className="text-3xl font-semibold">{completion.percent}%</span><span className="text-xs text-muted">{completion.missing.length ? `Missing: ${completion.missing.join(', ')}` : 'Complete'}</span></div>
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-raised" role="progressbar" aria-valuenow={completion.percent} aria-valuemin={0} aria-valuemax={100} aria-label="Profile completion">
                  <div className="h-full bg-accent transition-all" style={{ width: `${completion.percent}%` }} /></div>
                {completion.missing.length > 0 && <Link to="/dashboard/profile"><Button variant="secondary" className="mt-4 w-full">Complete profile</Button></Link>}
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}

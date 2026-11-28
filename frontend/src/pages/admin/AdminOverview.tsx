import { Activity, Ban, KeyRound, ScrollText, ShieldAlert, UserCheck, UserPlus, Users, type LucideIcon } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { chartColors, EventBadge, tooltipStyle } from '../../components/adminParts'
import { Card, CardHeader, EmptyState, ErrorState, Skeleton } from '../../components/ui'
import { useDocumentTitle } from '../../hooks/useDocumentTitle'
import { useQuery } from '../../hooks/useQuery'
import * as api from '../../services/api'
import type { DayPoint } from '../../types/api'
import { formatDateTime } from '../../utils/format'

function Kpi({ icon: Icon, label, value, loading }: { icon: LucideIcon; label: string; value?: number; loading: boolean }) {
  return (
    <Card className="p-5">
      <p className="flex items-center gap-2 text-sm text-muted"><Icon size={16} aria-hidden />{label}</p>
      {loading ? <Skeleton className="mt-3 h-8 w-16" /> : <p className="mt-2 text-3xl font-semibold tabular-nums">{value?.toLocaleString()}</p>}
    </Card>
  )
}

const shortDay = (d: string) => new Date(`${d}T00:00:00Z`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' })

/** Charts are visual only, so each ships a visually hidden table with the same numbers for screen readers. */
function SeriesTable({ caption, days, cols }: { caption: string; days: DayPoint[]; cols: [keyof DayPoint, string][] }) {
  return (
    <table className="sr-only"><caption>{caption}</caption>
      <thead><tr><th scope="col">Date</th>{cols.map(([, l]) => <th key={l} scope="col">{l}</th>)}</tr></thead>
      <tbody>{days.map((d) => <tr key={d.date}><th scope="row">{d.date}</th>{cols.map(([k]) => <td key={k}>{d[k]}</td>)}</tr>)}</tbody>
    </table>
  )
}

export default function AdminOverview() {
  useDocumentTitle('Admin overview')
  const { data, error, loading, reload } = useQuery(async () => {
    const [overview, activity, events] = await Promise.all([api.admin.overview(), api.admin.activity(7), api.admin.securityEvents({ page_size: 5 })])
    return { overview, activity, events }
  }, [])
  const o = data?.overview
  const days = data?.activity.days ?? []
  const breakdown = data?.activity.events ?? []

  return (
    <div className="space-y-6">
      <div><h1 className="text-2xl font-semibold tracking-tight">Administration overview</h1>
        <p className="mt-1 text-sm text-muted">Live figures from the database.</p></div>

      {error && !data ? <Card><ErrorState message="We couldn’t load the overview." onRetry={reload} /></Card> : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Kpi icon={Users} label="Registered users" value={o?.total_users} loading={loading && !o} />
            <Kpi icon={UserCheck} label="Active accounts" value={o?.active_accounts} loading={loading && !o} />
            <Kpi icon={Ban} label="Suspended accounts" value={o?.suspended_accounts} loading={loading && !o} />
            <Kpi icon={KeyRound} label="Administrators" value={o?.administrators} loading={loading && !o} />
            <Kpi icon={UserPlus} label="Registrations (7 days)" value={o?.recent_registrations_7d} loading={loading && !o} />
            <Kpi icon={ShieldAlert} label="Failed logins (24 h)" value={o?.failed_logins_24h} loading={loading && !o} />
            <Kpi icon={Activity} label="Active sessions" value={o?.active_sessions} loading={loading && !o} />
            <Kpi icon={ScrollText} label="Security events (24 h)" value={o?.security_events_24h} loading={loading && !o} />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader title="Sign-in activity" description="Successful and failed sign-ins, last 7 days (UTC)" />
              <div className="p-4" role="img" aria-label="Bar chart of successful and failed sign-ins per day">
                {loading && !data ? <Skeleton className="h-60" /> : (
                  <ResponsiveContainer width="100%" height={240}>
                    <BarChart data={days} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                      <CartesianGrid stroke={chartColors.grid} vertical={false} />
                      <XAxis dataKey="date" tickFormatter={shortDay} tick={{ fill: chartColors.tick, fontSize: 12 }} stroke={chartColors.grid} />
                      <YAxis allowDecimals={false} tick={{ fill: chartColors.tick, fontSize: 12 }} stroke={chartColors.grid} />
                      <Tooltip contentStyle={tooltipStyle} labelFormatter={(l) => shortDay(String(l))} cursor={{ fill: 'rgb(var(--raised))' }} />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="successful_logins" name="Successful" stackId="a" fill={chartColors.accent} radius={[0, 0, 0, 0]} />
                      <Bar dataKey="failed_logins" name="Failed" stackId="a" fill={chartColors.danger} radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
              <SeriesTable caption="Sign-ins per day" days={days} cols={[['successful_logins', 'Successful'], ['failed_logins', 'Failed']]} />
            </Card>

            <Card>
              <CardHeader title="New registrations" description="Accounts created per day, last 7 days (UTC)" />
              <div className="p-4" role="img" aria-label="Line chart of new registrations per day">
                {loading && !data ? <Skeleton className="h-60" /> : (
                  <ResponsiveContainer width="100%" height={240}>
                    <LineChart data={days} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                      <CartesianGrid stroke={chartColors.grid} vertical={false} />
                      <XAxis dataKey="date" tickFormatter={shortDay} tick={{ fill: chartColors.tick, fontSize: 12 }} stroke={chartColors.grid} />
                      <YAxis allowDecimals={false} tick={{ fill: chartColors.tick, fontSize: 12 }} stroke={chartColors.grid} />
                      <Tooltip contentStyle={tooltipStyle} labelFormatter={(l) => shortDay(String(l))} />
                      <Line type="monotone" dataKey="registrations" name="Registrations" stroke={chartColors.cyan} strokeWidth={2.5} dot={{ r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </div>
              <SeriesTable caption="Registrations per day" days={days} cols={[['registrations', 'Registrations']]} />
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader title="Events by type" description="Audit events, last 7 days" />
              {loading && !data ? <div className="p-5"><Skeleton className="h-40" /></div> : breakdown.length === 0
                ? <EmptyState icon={ScrollText} title="No events yet" /> : (
                  <ul className="divide-y divide-line">
                    {breakdown.map((e) => (
                      <li key={e.event_type} className="flex items-center justify-between px-5 py-3 text-sm">
                        <EventBadge type={e.event_type} /><span className="font-medium tabular-nums">{e.count.toLocaleString()}</span>
                      </li>
                    ))}
                  </ul>
                )}
            </Card>

            <Card>
              <CardHeader title="Latest security events" />
              {loading && !data ? <div className="p-5"><Skeleton className="h-40" /></div> : (data?.events.items.length ?? 0) === 0
                ? <EmptyState icon={ShieldAlert} title="No security events" description="Failed sign-ins, suspensions and role changes will appear here." /> : (
                  <ul className="divide-y divide-line">
                    {data!.events.items.map((e) => (
                      <li key={e.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                        <div className="min-w-0"><EventBadge type={e.event_type} /><p className="mt-1 truncate text-xs text-muted">{e.user_email ?? 'Unknown user'}{e.ip_address ? ` · ${e.ip_address}` : ''}</p></div>
                        <span className="shrink-0 text-xs text-muted">{formatDateTime(e.created_at)}</span>
                      </li>
                    ))}
                  </ul>
                )}
            </Card>
          </div>
        </>
      )}
    </div>
  )
}

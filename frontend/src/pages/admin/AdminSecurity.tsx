import { ChevronDown, ChevronRight, Download, ScrollText, Search, ShieldAlert } from 'lucide-react'
import { Fragment, useState } from 'react'
import { EventBadge, Pagination, Select } from '../../components/adminParts'
import { useToast } from '../../components/Toast'
import { Button, Card, CardHeader, EmptyState, ErrorState, Skeleton } from '../../components/ui'
import { useDocumentTitle } from '../../hooks/useDocumentTitle'
import { useDebounced, useQuery } from '../../hooks/useQuery'
import * as api from '../../services/api'
import { EVENT_TYPES, SECURITY_EVENT_TYPES, type AuditLog, type EventInfo } from '../../types/api'
import { saveBlob } from '../../utils/download'
import { formatDateTime } from '../../utils/format'

const PAGE_SIZE = 15

function LogPanel({ mode, catalogue }: { mode: 'security' | 'audit'; catalogue: Record<string, EventInfo> }) {
  const toast = useToast()
  const [exporting, setExporting] = useState(false)
  const [search, setSearch] = useState('')
  const q = useDebounced(search, 300)
  const [type, setType] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<number | null>(null)
  const types = mode === 'security' ? SECURITY_EVENT_TYPES : EVENT_TYPES

  const { data, error, loading, reload } = useQuery(async () => {
    const p = { q, event_type: type, date_from: from ? `${from}T00:00:00Z` : '', date_to: to ? `${to}T23:59:59Z` : '', page, page_size: PAGE_SIZE }
    return mode === 'security' ? api.admin.securityEvents(p) : { ...(await api.admin.auditLogs(p)), repeated_failures: [] }
  }, [mode, q, type, from, to, page])

  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1) }

  const exportCsv = async () => {
    setExporting(true)
    try {
      const r = await api.admin.exportAuditLogs({ q, event_type: type, date_from: from ? `${from}T00:00:00Z` : '', date_to: to ? `${to}T23:59:59Z` : '' })
      saveBlob(r.blob, r.filename)
      toast.success(`Exported ${r.rows.toLocaleString()} event${r.rows === 1 ? '' : 's'}${r.truncated ? '. Capped at 10,000 rows, so narrow the filters for the rest' : ''}`)
    } catch (e) { toast.error(e instanceof api.ApiError ? e.message : 'The export failed.') }
    finally { setExporting(false) }
  }

  return (
    <div className="space-y-6">
      {mode === 'security' && (
        <Card>
          <CardHeader title="Repeated login failures" description="Accounts with 3 or more failed sign-ins in the last 24 hours" />
          {loading && !data ? <div className="p-5"><Skeleton className="h-16" /></div> : (data?.repeated_failures.length ?? 0) === 0
            ? <EmptyState icon={ShieldAlert} title="No repeated failures" description="Nothing suspicious in the last 24 hours." /> : (
              <ul className="divide-y divide-line">
                {data!.repeated_failures.map((r) => (
                  <li key={r.email_identifier} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                    <span className="truncate font-medium">{r.email_identifier}</span>
                    <span className="shrink-0 text-xs text-muted"><span className="font-semibold text-danger">{r.count} failures</span> · last {formatDateTime(r.last_seen)}</span>
                  </li>))}
              </ul>)}
        </Card>
      )}

      <Card>
        <div className="grid gap-4 border-b border-line p-5 sm:grid-cols-2 lg:grid-cols-[1fr_14rem_9rem_9rem]">
          <label className="block text-sm"><span className="mb-1.5 block font-medium">Search</span>
            <span className="relative block"><Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
              <input type="search" className="input pl-9" placeholder="Email, IP address or detail" value={search} onChange={(e) => reset(setSearch)(e.target.value)} /></span></label>
          <Select label="Event type" value={type} onChange={reset(setType)}><option value="">All events</option>{types.map((t) => <option key={t} value={t}>{t}</option>)}</Select>
          <label className="block text-sm"><span className="mb-1.5 block font-medium">From</span><input type="date" className="input" value={from} onChange={(e) => reset(setFrom)(e.target.value)} /></label>
          <label className="block text-sm"><span className="mb-1.5 block font-medium">To</span><input type="date" className="input" value={to} onChange={(e) => reset(setTo)(e.target.value)} /></label>
        </div>

        {mode === 'audit' && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
            <p className="text-xs text-muted">Exports use the filters above and are recorded in the audit log.</p>
            <Button variant="secondary" onClick={exportCsv} loading={exporting}><Download size={16} aria-hidden />Export CSV</Button>
          </div>
        )}

        {error && !data ? <ErrorState message="We couldn’t load events." onRetry={reload} /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[44rem] text-left text-sm">
              <caption className="sr-only">{mode === 'security' ? 'Security events' : 'Audit log'}</caption>
              <thead className="border-b border-line text-sm font-bold text-muted">
                <tr><th scope="col" className="w-10 px-4 py-3"><span className="sr-only">Details</span></th><th scope="col" className="px-4 py-3 font-medium">Time</th>
                  <th scope="col" className="px-4 py-3 font-medium">Event</th><th scope="col" className="px-4 py-3 font-medium">User</th><th scope="col" className="px-4 py-3 font-medium">IP address</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {!data ? Array.from({ length: 5 }, (_, i) => <tr key={i}><td colSpan={5} className="px-4 py-3"><Skeleton className="h-6" /></td></tr>)
                  : data.items.map((e: AuditLog) => (
                    <Fragment key={e.id}>
                      <tr className={loading ? 'opacity-60' : undefined}>
                        <td className="px-4 py-3"><button type="button" className="rounded p-1 text-muted hover:text-ink" aria-expanded={open === e.id}
                          aria-label={`${open === e.id ? 'Hide' : 'Show'} details for event ${e.id}`} onClick={() => setOpen(open === e.id ? null : e.id)}>
                          {open === e.id ? <ChevronDown size={16} aria-hidden /> : <ChevronRight size={16} aria-hidden />}</button></td>
                        <td className="whitespace-nowrap px-4 py-3 text-muted">{formatDateTime(e.created_at)}</td>
                        <td className="px-4 py-3"><EventBadge type={e.event_type} /></td>
                        <td className="px-4 py-3">{e.user_email ?? <span className="text-muted">—</span>}</td>
                        <td className="px-4 py-3 font-mono text-xs text-muted">{e.ip_address ?? '—'}</td>
                      </tr>
                      {open === e.id && (
                        <tr className="bg-raised/50"><td />
                          <td colSpan={4} className="px-4 py-3">
                            <dl className="grid gap-x-6 gap-y-1 text-xs sm:grid-cols-3"><div><dt className="text-muted">Event ID</dt><dd className="font-mono">{e.id}</dd></div>
                              <div><dt className="text-muted">User ID</dt><dd className="font-mono">{e.user_id ?? '—'}</dd></div><div><dt className="text-muted">Type</dt><dd className="font-mono">{e.event_type}</dd></div></dl>
                            {catalogue[e.event_type] && <p className="mt-2 text-xs text-muted">{catalogue[e.event_type].description}</p>}
                            <p className="mt-2 text-xs text-muted">Metadata</p>
                            {/* Rendered as text by React: audit content can never execute as markup. */}
                            <pre className="mt-1 overflow-x-auto rounded-md border border-line bg-bg p-3 font-mono text-xs">{e.metadata && Object.keys(e.metadata).length ? JSON.stringify(e.metadata, null, 2) : 'No additional details'}</pre>
                          </td></tr>)}
                    </Fragment>))}
              </tbody>
            </table>
            {data && data.items.length === 0 && <EmptyState icon={ScrollText} title="No events match" description="Adjust the search, event type or dates." />}
          </div>
        )}
        {data && <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />}
      </Card>
    </div>
  )
}

export default function AdminSecurity() {
  useDocumentTitle('Security monitoring')
  const [tab, setTab] = useState<'security' | 'audit'>('security')
  // Descriptions come from the server's event catalogue. If it fails to load, the log still works without them.
  const { data: info } = useQuery(() => api.admin.eventTypes().catch(() => [] as EventInfo[]), [])
  const catalogue = Object.fromEntries((info ?? []).map((i) => [i.event_type, i]))
  const tabs = [['security', 'Security events'], ['audit', 'Audit log']] as const
  return (
    <div className="space-y-6">
      <div><h1 className="text-2xl font-semibold tracking-tight">Security monitoring</h1>
        <p className="mt-1 text-sm text-muted">Authentication failures, account changes and the full audit trail. The audit log is read-only.</p></div>
      <div role="tablist" aria-label="Monitoring views" className="inline-flex rounded-lg border border-line bg-surface p-1">
        {tabs.map(([k, l]) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`rounded-md px-4 py-1.5 text-sm font-medium transition-colors ${tab === k ? 'bg-accent text-white' : 'text-muted hover:text-ink'}`}>{l}</button>))}
      </div>
      <div role="tabpanel" aria-label={tab === 'security' ? 'Security events' : 'Audit log'}><LogPanel key={tab} mode={tab} catalogue={catalogue} /></div>
    </div>
  )
}

import { ArrowDown, ArrowUp, ArrowUpDown, Search, UserX, Users, X } from 'lucide-react'
import { useState } from 'react'
import { Pagination, Select } from '../../components/adminParts'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { useToast } from '../../components/Toast'
import { Badge, Button, Card, EmptyState, ErrorState, Skeleton } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useDocumentTitle } from '../../hooks/useDocumentTitle'
import { useDebounced, useQuery } from '../../hooks/useQuery'
import * as api from '../../services/api'
import type { AdminUser, Role } from '../../types/api'
import { formatDate, formatDateTime } from '../../utils/format'

const PAGE_SIZE = 10
type SortKey = 'id' | 'full_name' | 'email' | 'role' | 'account_status' | 'created_at' | 'last_login'
type Action = { kind: 'role'; role: Role } | { kind: 'suspend' } | { kind: 'reactivate' } | { kind: 'sessions' } | null

const columns: [SortKey | null, string][] = [['id', 'User ID'], ['full_name', 'Full name'], ['email', 'Email'], ['role', 'Role'],
  ['account_status', 'Status'], ['created_at', 'Registered'], ['last_login', 'Last login'], [null, 'Actions']]

function UserDrawer({ userId, onClose, onChanged }: { userId: number; onClose: () => void; onChanged: () => void }) {
  const { user: me, setUser } = useAuth()
  const toast = useToast()
  const { data: u, error, loading, reload } = useQuery(() => api.admin.user(userId), [userId])
  const [action, setAction] = useState<Action>(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const isSelf = u?.id === me?.id

  const run = async () => {
    if (!u || !action) return
    setBusy(true)
    try {
      if (action.kind === 'role') {
        await api.admin.setRole(u.id, action.role)
        toast.success(`${u.full_name} is now ${action.role === 'ADMIN' ? 'an administrator' : 'a standard user'}`)
        if (isSelf && action.role !== 'ADMIN') setUser(await api.users.me()) // lose the admin console immediately
      } else if (action.kind === 'suspend') {
        await api.admin.setStatus(u.id, 'SUSPENDED', reason.trim() || undefined)
        toast.success('Account suspended and sessions revoked')
      } else if (action.kind === 'reactivate') {
        await api.admin.setStatus(u.id, 'ACTIVE')
        toast.success('Account reactivated')
      } else {
        const r = await api.admin.revokeSessions(u.id)
        toast.success(`${r.revoked} session${r.revoked === 1 ? '' : 's'} revoked`)
      }
      setAction(null); setReason('')
      reload(); onChanged()
    } catch (e) {
      toast.error(e instanceof api.ApiError ? e.message : 'The action failed.')
      setAction(null)
    } finally { setBusy(false) }
  }

  const titles: Record<string, string> = { role: 'Change role?', suspend: 'Suspend this account?', reactivate: 'Reactivate this account?', sessions: 'Revoke all sessions?' }
  const labels: Record<string, string> = { role: 'Change role', suspend: 'Suspend account', reactivate: 'Reactivate', sessions: 'Revoke sessions' }

  return (
    <div className="fixed inset-0 z-40">
      <div className="absolute inset-0 bg-black/60" onClick={onClose} aria-hidden />
      <div role="dialog" aria-modal="true" aria-label="User details" className="absolute inset-y-0 right-0 flex w-full max-w-md flex-col overflow-y-auto border-l border-line bg-surface shadow-card">
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="text-base font-semibold">User details</h2>
          <button type="button" className="btn-ghost !p-2" aria-label="Close details" onClick={onClose}><X size={18} aria-hidden /></button>
        </div>
        {error && !u ? <ErrorState message="We couldn’t load this user." onRetry={reload} /> : loading && !u ? <div className="space-y-3 p-5"><Skeleton className="h-6 w-40" /><Skeleton className="h-32" /></div> : u && (
          <div className="space-y-6 p-5">
            <div>
              <p className="text-lg font-semibold">{u.full_name}</p><p className="text-sm text-muted">{u.email}</p>
              <div className="mt-2 flex gap-2"><Badge tone="info">{u.role}</Badge><Badge tone={u.account_status === 'ACTIVE' ? 'ok' : 'danger'}>{u.account_status === 'ACTIVE' ? 'Active' : 'Suspended'}</Badge>{isSelf && <Badge>You</Badge>}</div>
            </div>
            <dl className="grid grid-cols-2 gap-4 text-sm">
              {[['User ID', u.id], ['Registered', formatDate(u.created_at)], ['Last login', formatDateTime(u.last_login)], ['Updated', formatDateTime(u.updated_at)],
                ['Active sessions', u.active_sessions], ['Failed logins (24 h)', u.failed_logins_24h]].map(([k, v]) => (
                <div key={String(k)}><dt className="text-xs text-muted">{k}</dt><dd className="mt-0.5 font-medium">{v}</dd></div>
              ))}
            </dl>
            <div className="space-y-2 border-t border-line pt-5">
              <h3 className="text-sm font-semibold">Actions</h3>
              <Button variant="secondary" className="w-full justify-start" onClick={() => setAction({ kind: 'role', role: u.role === 'ADMIN' ? 'USER' : 'ADMIN' })}>
                {u.role === 'ADMIN' ? 'Make standard user' : 'Make administrator'}</Button>
              {u.account_status === 'ACTIVE'
                ? <Button variant="secondary" className="w-full justify-start" disabled={isSelf} onClick={() => setAction({ kind: 'suspend' })}>Suspend account</Button>
                : <Button variant="secondary" className="w-full justify-start" onClick={() => setAction({ kind: 'reactivate' })}>Reactivate account</Button>}
              {isSelf && <p className="text-xs text-muted">You can’t suspend your own account.</p>}
              <Button variant="secondary" className="w-full justify-start" onClick={() => setAction({ kind: 'sessions' })}>Revoke all sessions</Button>
            </div>
          </div>
        )}
      </div>

      <ConfirmDialog open={!!action} busy={busy} danger={action?.kind !== 'reactivate'} confirmLabel={action ? labels[action.kind] : ''}
        title={action ? titles[action.kind] : ''} onCancel={() => { setAction(null); setReason('') }} onConfirm={run}>
        {action?.kind === 'role' && <>This changes {u?.full_name}’s permissions to <strong>{action.role}</strong>. Their sessions are revoked so the change applies immediately.</>}
        {action?.kind === 'suspend' && (
          <div className="space-y-3"><p>{u?.full_name} will be signed out everywhere and unable to sign in until reactivated.</p>
            <label className="block"><span className="mb-1 block text-xs font-medium text-ink">Reason (optional, recorded in the audit log)</span>
              <input className="input" value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} /></label></div>
        )}
        {action?.kind === 'reactivate' && <>{u?.full_name} will be able to sign in again.</>}
        {action?.kind === 'sessions' && <>Every active session for {u?.full_name} ends immediately.</>}
      </ConfirmDialog>
    </div>
  )
}

export default function AdminUsers() {
  useDocumentTitle('Users')
  const [search, setSearch] = useState('')
  const q = useDebounced(search, 300)
  const [role, setRole] = useState('')
  const [status, setStatus] = useState('')
  const [sortBy, setSortBy] = useState<SortKey>('created_at')
  const [order, setOrder] = useState<'asc' | 'desc'>('desc')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<number | null>(null)

  const { data, error, loading, reload } = useQuery(
    () => api.admin.users({ q, role: role as Role | '', status, sort_by: sortBy, order, page, page_size: PAGE_SIZE }),
    [q, role, status, sortBy, order, page])

  const sort = (k: SortKey) => {
    if (k === sortBy) setOrder((o) => (o === 'asc' ? 'desc' : 'asc')); else { setSortBy(k); setOrder('asc') }
    setPage(1)
  }
  const filtered = !!(q || role || status)

  return (
    <div className="space-y-6">
      <div><h1 className="text-2xl font-semibold tracking-tight">User management</h1>
        <p className="mt-1 text-sm text-muted">Search, review and manage accounts.</p></div>

      <Card>
        <div className="grid gap-4 border-b border-line p-5 sm:grid-cols-[1fr_10rem_10rem]">
          <label className="block text-sm"><span className="mb-1.5 block font-medium">Search</span>
            <span className="relative block"><Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
              <input type="search" className="input pl-9" placeholder="Name or email" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} /></span></label>
          <Select label="Role" value={role} onChange={(v) => { setRole(v); setPage(1) }}><option value="">All roles</option><option value="ADMIN">Admin</option><option value="USER">User</option></Select>
          <Select label="Status" value={status} onChange={(v) => { setStatus(v); setPage(1) }}><option value="">All statuses</option><option value="ACTIVE">Active</option><option value="SUSPENDED">Suspended</option></Select>
        </div>

        {error && !data ? <ErrorState message="We couldn’t load users." onRetry={reload} /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[56rem] text-left text-sm">
              <caption className="sr-only">Registered users</caption>
              <thead className="border-b border-line text-sm font-bold text-muted">
                <tr>{columns.map(([key, label]) => (
                  <th key={label} scope="col" className="px-4 py-3 font-medium" aria-sort={key && key === sortBy ? (order === 'asc' ? 'ascending' : 'descending') : undefined}>
                    {key ? <button type="button" onClick={() => sort(key)} className="inline-flex items-center gap-1 hover:text-ink">
                      {label}{key === sortBy ? (order === 'asc' ? <ArrowUp size={12} aria-hidden /> : <ArrowDown size={12} aria-hidden />) : <ArrowUpDown size={12} className="opacity-40" aria-hidden />}</button> : label}
                  </th>))}</tr>
              </thead>
              <tbody className="divide-y divide-line">
                {!data ? Array.from({ length: 5 }, (_, i) => <tr key={i}><td colSpan={8} className="px-4 py-3"><Skeleton className="h-6" /></td></tr>)
                  : data.items.map((u: AdminUser) => (
                    <tr key={u.id} className={loading ? 'opacity-60' : undefined}>
                      <td className="px-4 py-3 font-mono text-xs text-muted">#{u.id}</td>
                      <td className="px-4 py-3 font-medium">{u.full_name}</td>
                      <td className="px-4 py-3 text-muted">{u.email}</td>
                      <td className="px-4 py-3"><Badge tone={u.role === 'ADMIN' ? 'info' : 'neutral'}>{u.role}</Badge></td>
                      <td className="px-4 py-3"><Badge tone={u.account_status === 'ACTIVE' ? 'ok' : 'danger'}>{u.account_status === 'ACTIVE' ? 'Active' : 'Suspended'}</Badge></td>
                      <td className="px-4 py-3 text-muted">{formatDate(u.created_at)}</td>
                      <td className="px-4 py-3 text-muted">{u.last_login ? formatDateTime(u.last_login) : 'Never'}</td>
                      <td className="px-4 py-3"><Button variant="secondary" className="!px-3 !py-1.5" onClick={() => setSelected(u.id)} aria-label={`Manage ${u.full_name}`}>Manage</Button></td>
                    </tr>))}
              </tbody>
            </table>
            {data && data.items.length === 0 && (
              <EmptyState icon={filtered ? UserX : Users} title={filtered ? 'No users match your filters' : 'No users yet'}
                description={filtered ? 'Try a different search or clear the filters.' : 'Registered accounts will appear here.'} />)}
          </div>
        )}
        {data && <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />}
      </Card>

      {selected !== null && <UserDrawer userId={selected} onClose={() => setSelected(null)} onChanged={reload} />}
    </div>
  )
}

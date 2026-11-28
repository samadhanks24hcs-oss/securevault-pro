import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { Badge, Button } from './ui'

const TONES: Record<string, 'ok' | 'warn' | 'danger' | 'info' | 'neutral'> = {
  LOGIN_FAILED: 'danger', UNAUTHORIZED_ACCESS_ATTEMPT: 'danger',
  ACCOUNT_SUSPENDED: 'warn', ROLE_CHANGED: 'warn', SESSION_REVOKED: 'warn', PASSWORD_RESET_REQUESTED: 'warn',
  LOGIN_SUCCESS: 'ok', ACCOUNT_REACTIVATED: 'ok', PASSWORD_RESET_COMPLETED: 'ok', PASSWORD_CHANGED: 'info',
  USER_REGISTERED: 'info', LOGOUT: 'neutral',
}
export const EventBadge = ({ type }: { type: string }) => <Badge tone={TONES[type] ?? 'neutral'}>{type.replace(/_/g, ' ').toLowerCase()}</Badge>

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1
  const to = Math.min(total, page * pageSize)
  return (
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3 text-sm">
      <p className="text-muted" aria-live="polite">Showing {from}–{to} of {total}</p>
      <div className="flex items-center gap-2">
        <Button variant="secondary" className="!px-2.5" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page"><ChevronLeft size={16} aria-hidden /></Button>
        <span className="text-muted">Page {page} of {pages}</span>
        <Button variant="secondary" className="!px-2.5" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page"><ChevronRight size={16} aria-hidden /></Button>
      </div>
    </nav>
  )
}

export function Select({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1.5 block font-medium">{label}</span>
      <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>{children}</select>
    </label>
  )
}

export const chartColors = { accent: 'rgb(var(--pop))', cyan: 'rgb(var(--accent))', danger: 'rgb(var(--danger))', ok: 'rgb(var(--ok))', grid: 'rgb(var(--line))', tick: 'rgb(var(--muted))' }
export const tooltipStyle = { background: 'rgb(var(--surface))', border: '1px solid rgb(var(--line))', borderRadius: 6, color: 'rgb(var(--ink))', fontSize: 12 }

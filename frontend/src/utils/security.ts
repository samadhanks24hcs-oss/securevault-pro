import type { Activity, SessionItem, User } from '../types/api'

export interface Recommendation { id: string; level: 'warn' | 'info'; title: string; detail: string }

const DAY = 86_400_000
export const PASSWORD_MAX_AGE_DAYS = 90

/** Derived only from real account data, never hardcoded. */
export function recommendations(user: User, sessions: SessionItem[], activity: Activity, now = Date.now()): Recommendation[] {
  const out: Recommendation[] = []
  if (user.password_changed_at && now - new Date(user.password_changed_at).getTime() > PASSWORD_MAX_AGE_DAYS * DAY) {
    out.push({ id: 'old-password', level: 'warn', title: 'Update your password',
      detail: `Your password is older than ${PASSWORD_MAX_AGE_DAYS} days.` })
  }
  const recentFailures = activity.failed_logins.filter((f) => now - new Date(f.created_at).getTime() < DAY)
  if (recentFailures.length > 0) {
    out.push({ id: 'failed-logins', level: 'warn', title: 'Failed sign-in attempts detected',
      detail: `${recentFailures.length} failed attempt${recentFailures.length > 1 ? 's' : ''} in the last 24 hours. If that wasn't you, change your password.` })
  }
  const others = sessions.filter((s) => !s.is_current).length
  if (others > 0) {
    out.push({ id: 'other-sessions', level: 'info', title: `${others} other active session${others > 1 ? 's' : ''}`,
      detail: 'Sign out of any device you no longer use or recognise.' })
  }
  return out
}

export const securityLevel = (recs: Recommendation[]) =>
  recs.some((r) => r.level === 'warn') ? ('attention' as const) : ('good' as const)

export function profileCompletion(user: User): { percent: number; missing: string[] } {
  const items: [string, boolean][] = [['Full name', !!user.full_name.trim()], ['Email address', !!user.email],
    ['Phone number', !!user.phone]]
  const done = items.filter(([, ok]) => ok).length
  return { percent: Math.round((done / items.length) * 100), missing: items.filter(([, ok]) => !ok).map(([n]) => n) }
}

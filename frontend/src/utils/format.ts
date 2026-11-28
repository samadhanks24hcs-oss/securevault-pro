const dt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const d = new Intl.DateTimeFormat(undefined, { dateStyle: 'long' })

export const formatDateTime = (iso: string | null | undefined) => (iso ? dt.format(new Date(iso)) : '—')
export const formatDate = (iso: string | null | undefined) => (iso ? d.format(new Date(iso)) : '—')

export function timeAgo(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  const units: [number, string][] = [[86400, 'day'], [3600, 'hour'], [60, 'minute']]
  for (const [secs, name] of units) {
    if (s >= secs) { const n = Math.floor(s / secs); return `${n} ${name}${n > 1 ? 's' : ''} ago` }
  }
  return 'just now'
}

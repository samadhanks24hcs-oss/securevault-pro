/** Client-side validation. Convenience only: the server enforces the same rules and is authoritative. */
export const PASSWORD_MIN = 12
export const PASSWORD_MAX = 128

export interface PasswordRule { id: string; label: string; ok: boolean }

export function passwordRules(pw: string): PasswordRule[] {
  return [
    { id: 'len', label: `At least ${PASSWORD_MIN} characters`, ok: pw.length >= PASSWORD_MIN },
    { id: 'lower', label: 'A lowercase letter', ok: /[a-z]/.test(pw) },
    { id: 'upper', label: 'An uppercase letter', ok: /[A-Z]/.test(pw) },
    { id: 'digit', label: 'A digit', ok: /\d/.test(pw) },
    { id: 'symbol', label: 'A symbol', ok: /[^A-Za-z0-9]/.test(pw) },
  ]
}

export function passwordProblems(pw: string, ctx: { email?: string; name?: string } = {}): string[] {
  const out = passwordRules(pw).filter((r) => !r.ok).map((r) => `Needs ${r.label.toLowerCase()}.`)
  if (pw.length > PASSWORD_MAX) out.push(`Must be at most ${PASSWORD_MAX} characters.`)
  const low = pw.toLowerCase()
  const local = ctx.email?.split('@')[0]?.toLowerCase() ?? ''
  if (local.length >= 4 && low.includes(local)) out.push('Must not contain your email name.')
  if (ctx.name?.toLowerCase().split(/\s+/).some((p) => p.length >= 4 && low.includes(p))) out.push('Must not contain your name.')
  return out
}

export const emailProblem = (e: string): string | null =>
  !e.trim() ? 'Email is required.' : /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e.trim()) ? null : 'Enter a valid email address.'

export const nameProblem = (n: string): string | null =>
  n.trim().length < 2 ? 'Enter your full name (at least 2 characters).' : n.trim().length > 100 ? 'Name is too long.' : null

export function phoneProblem(p: string): string | null {
  if (!p.trim()) return null
  const digits = p.replace(/\D/g, '')
  return /^\+?[0-9 ()-]+$/.test(p.trim()) && digits.length >= 7 && digits.length <= 15 && p.trim().length <= 20
    ? null : 'Enter a valid phone number (7-15 digits).'
}

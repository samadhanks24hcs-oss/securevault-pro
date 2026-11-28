import { emailProblem, nameProblem, passwordProblems, passwordRules, phoneProblem } from '../utils/validation'
import { profileCompletion, recommendations, securityLevel } from '../utils/security'
import { timeAgo } from '../utils/format'
import type { Activity, SessionItem, User } from '../types/api'

const user: User = { id: 1, full_name: 'Alice Smith', email: 'alice@example.com', role: 'USER', account_status: 'ACTIVE',
  created_at: '2026-01-01T00:00:00Z', last_login: null, phone: null, password_changed_at: new Date().toISOString() }
const none: Activity = { successful_logins: [], failed_logins: [] }

describe('password policy (mirrors the server)', () => {
  it('accepts a strong password', () => expect(passwordProblems('Str0ng!Passphrase#1')).toEqual([]))
  it('lists every missing requirement', () => {
    expect(passwordProblems('short')).toHaveLength(4)
    expect(passwordRules('abc').filter((r) => r.ok).map((r) => r.id)).toEqual(['lower'])
  })
  it('rejects passwords containing the email name or the person’s name', () => {
    expect(passwordProblems('johndoe!Aa1234567', { email: 'johndoe@example.com' })).toContain('Must not contain your email name.')
    expect(passwordProblems('Alice!Smith#2024x', { name: 'Alice Smith' })).toContain('Must not contain your name.')
  })
  it('enforces the exact length boundaries (11 fails, 12 passes, 128 passes, 129 fails)', () => {
    expect(passwordProblems('Aa1!aaaaaaa')).toEqual(['Needs at least 12 characters.'])
    expect(passwordProblems('Aa1!aaaaaaaa')).toEqual([])
    expect(passwordProblems('Aa1!' + 'a'.repeat(124))).toEqual([])
    expect(passwordProblems('Aa1!' + 'a'.repeat(125))).toEqual(['Must be at most 128 characters.'])
  })
  it('rejects over-long passwords', () => expect(passwordProblems('Aa1!' + 'x'.repeat(130)).join()).toMatch(/at most 128/))
})

describe('field validation', () => {
  it('email', () => {
    expect(emailProblem('')).toBeTruthy()
    expect(emailProblem('nope')).toBeTruthy()
    expect(emailProblem('a@b')).toBeTruthy()
    expect(emailProblem(' a@b.co ')).toBeNull()
  })
  it('name', () => { expect(nameProblem('A')).toBeTruthy(); expect(nameProblem('Al')).toBeNull() })
  it('phone is optional but strict when present', () => {
    expect(phoneProblem('')).toBeNull()
    expect(phoneProblem('+91 98765-43210')).toBeNull()
    for (const bad of ['abc', '12', '<script>1234567</script>', '1'.repeat(21)]) expect(phoneProblem(bad)).toBeTruthy()
  })
})

describe('security recommendations come from real data', () => {
  const sess = (current: boolean, id = 1): SessionItem => ({ id, is_current: current, created_at: '', last_activity: '', expires_at: '' })
  it('is clean for a healthy account', () => {
    const r = recommendations(user, [sess(true)], none)
    expect(r).toEqual([]); expect(securityLevel(r)).toBe('good')
  })
  it('flags an old password', () => {
    const old = { ...user, password_changed_at: new Date(Date.now() - 100 * 86_400_000).toISOString() }
    const r = recommendations(old, [sess(true)], none)
    expect(r[0].id).toBe('old-password'); expect(securityLevel(r)).toBe('attention')
  })
  it('flags recent failures but not old ones', () => {
    const recent = { event_type: 'LOGIN_FAILED', ip_address: null, created_at: new Date().toISOString() }
    const old = { ...recent, created_at: new Date(Date.now() - 3 * 86_400_000).toISOString() }
    expect(recommendations(user, [], { successful_logins: [], failed_logins: [recent] })[0].id).toBe('failed-logins')
    expect(recommendations(user, [], { successful_logins: [], failed_logins: [old] })).toEqual([])
  })
  it('mentions other sessions as info only', () => {
    const r = recommendations(user, [sess(true), sess(false, 2)], none)
    expect(r[0]).toMatchObject({ id: 'other-sessions', level: 'info' }); expect(securityLevel(r)).toBe('good')
  })
  it('profile completion', () => {
    expect(profileCompletion(user)).toMatchObject({ percent: 67, missing: ['Phone number'] })
    expect(profileCompletion({ ...user, phone: '+1 5551234567' }).percent).toBe(100)
  })
})

describe('timeAgo', () => {
  const now = Date.parse('2026-06-01T12:00:00Z')
  it('formats', () => {
    expect(timeAgo('2026-06-01T11:59:50Z', now)).toBe('just now')
    expect(timeAgo('2026-06-01T11:30:00Z', now)).toBe('30 minutes ago')
    expect(timeAgo('2026-06-01T11:00:00Z', now)).toBe('1 hour ago')
    expect(timeAgo('2026-05-30T12:00:00Z', now)).toBe('2 days ago')
  })
})

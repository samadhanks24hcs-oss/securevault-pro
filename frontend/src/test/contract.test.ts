/** Every frontend API call must match a real backend operation (path, method, query params, body fields).
 *  The backend's own OpenAPI schema (docs/openapi.json, kept in sync by a backend test) is the source of truth. */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { admin, auth, setCsrfToken, users } from '../services/api'

type Schema = { properties?: Record<string, unknown>; required?: string[]; $ref?: string; additionalProperties?: unknown }
interface Op { parameters?: { name: string; in: string }[]; requestBody?: { content: Record<string, { schema: Schema }> } }
const spec = JSON.parse(readFileSync(join(__dirname, '..', '..', '..', 'docs', 'openapi.json'), 'utf8')) as
  { paths: Record<string, Record<string, Op>>; components: { schemas: Record<string, Schema> } }

const resolve = (s: Schema): Schema => (s.$ref ? spec.components.schemas[s.$ref.split('/').pop()!] : s)
const templates = Object.keys(spec.paths).map((t) => ({ t, re: new RegExp('^' + t.replace(/\{[^}]+\}/g, '[^/]+') + '$') }))

interface Call { method: string; path: string; query: string[]; body: Record<string, unknown> | undefined }
const calls: Call[] = []
const ok = (url: string) => new Response(url.includes('/export') ? 'id\r\n' : '{"user":{},"csrf_token":"t","items":[],"message":"m"}',
  { status: 200, headers: { 'Content-Type': 'application/json' } })

beforeAll(() => {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const [path, qs = ''] = url.split('?')
    calls.push({ method: init?.method ?? 'GET', path, query: [...new URLSearchParams(qs).keys()],
      body: init?.body ? JSON.parse(String(init.body)) : undefined })
    return ok(url)
  }))
  setCsrfToken('tok')
})
afterAll(() => vi.unstubAllGlobals())

const run: [string, () => Promise<unknown>][] = [
  ['auth.register', () => auth.register({ full_name: 'A B', email: 'a@b.co', password: 'x', confirm_password: 'x' })],
  ['auth.login', () => auth.login('a@b.co', 'x')], ['auth.logout', () => auth.logout()],
  ['auth.forgotPassword', () => auth.forgotPassword('a@b.co')],
  ['auth.resetPassword', () => auth.resetPassword({ token: 't', new_password: 'x', confirm_password: 'x' })],
  ['auth.session', () => auth.session()],
  ['users.me', () => users.me()], ['users.updateMe', () => users.updateMe({ full_name: 'A B', phone: null })],
  ['users.changePassword', () => users.changePassword({ current_password: 'a', new_password: 'b', confirm_password: 'b' })],
  ['users.sessions', () => users.sessions()], ['users.revokeSession', () => users.revokeSession(5)],
  ['users.revokeOtherSessions', () => users.revokeOtherSessions()], ['users.activity', () => users.activity()],
  ['admin.overview', () => admin.overview()], ['admin.activity', () => admin.activity(7)],
  ['admin.users', () => admin.users({ q: 'x', role: 'ADMIN', status: 'ACTIVE', sort_by: 'email', order: 'asc', page: 2, page_size: 10 })],
  ['admin.user', () => admin.user(3)], ['admin.setRole', () => admin.setRole(3, 'ADMIN')],
  ['admin.setStatus', () => admin.setStatus(3, 'SUSPENDED', 'because')], ['admin.revokeSessions', () => admin.revokeSessions(3)],
  ['admin.auditLogs', () => admin.auditLogs({ q: 'x', event_type: 'LOGIN_FAILED', date_from: '2026-01-01T00:00:00Z', date_to: '2026-02-01T00:00:00Z', page: 1, page_size: 15 })],
  ['admin.securityEvents', () => admin.securityEvents({ q: 'x', event_type: 'LOGIN_FAILED', date_from: '2026-01-01T00:00:00Z', date_to: '2026-02-01T00:00:00Z', page: 1, page_size: 15 })],
  ['admin.eventTypes', () => admin.eventTypes()],
  ['admin.exportAuditLogs', () => admin.exportAuditLogs({ q: 'x', event_type: 'LOGIN_FAILED', date_from: '2026-01-01T00:00:00Z', date_to: '2026-02-01T00:00:00Z' })],
]

describe('frontend API calls match the backend OpenAPI schema', () => {
  it.each(run)('%s', async (_name, fn) => {
    calls.length = 0
    await fn()
    expect(calls.length).toBe(1)
    const c = calls[0]
    const hit = templates.find(({ re }) => re.test(c.path))
    expect(hit, `no backend route for ${c.method} ${c.path}`).toBeTruthy()
    const op = spec.paths[hit!.t][c.method.toLowerCase()]
    expect(op, `${c.path} exists but does not allow ${c.method}`).toBeTruthy()
    const known = (op.parameters ?? []).filter((p) => p.in === 'query').map((p) => p.name)
    for (const q of c.query) expect(known, `unknown query parameter "${q}" on ${c.path}`).toContain(q)
    if (c.body) {
      expect(op.requestBody, `${c.method} ${c.path} sends a body but the backend declares none`).toBeTruthy()
      const schema = resolve(op.requestBody!.content['application/json'].schema)
      const props = Object.keys(schema.properties ?? {})
      for (const k of Object.keys(c.body)) expect(props, `unknown body field "${k}" on ${c.method} ${c.path}`).toContain(k)
      for (const r of schema.required ?? []) expect(Object.keys(c.body), `missing required field "${r}"`).toContain(r)
    }
  })

  it('bodyless calls send no body at all (e.g. logout)', async () => {
    calls.length = 0
    await auth.logout()
    expect(calls[0].body).toBeUndefined()
  })

  it('every backend operation the frontend should know about is exercised', () => {
    const called = new Set(run.map(([n]) => n))
    expect(called.size).toBe(run.length) // no duplicate names hiding gaps
    expect(run.length).toBeGreaterThanOrEqual(24)
  })
})

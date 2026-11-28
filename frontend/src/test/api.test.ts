import { admin, ApiError, auth, setCsrfToken, setUnauthorizedHandler, users } from '../services/api'

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(body === null ? null : JSON.stringify(body), { status, headers })
const user = { id: 1, full_name: 'A B', email: 'a@b.co', role: 'USER' }

let fetchMock: ReturnType<typeof vi.fn>
beforeEach(() => { fetchMock = vi.fn(); vi.stubGlobal('fetch', fetchMock); setCsrfToken(null); setUnauthorizedHandler(null) })
afterEach(() => vi.unstubAllGlobals())

const lastInit = () => fetchMock.mock.calls[fetchMock.mock.calls.length - 1][1] as RequestInit & { headers: Record<string, string> }

describe('API client', () => {
  it('sends the CSRF token on state-changing requests only, from memory', async () => {
    fetchMock.mockResolvedValueOnce(json(200, { user, csrf_token: 'tok-123' }))
    await auth.login('a@b.co', 'pw')
    fetchMock.mockResolvedValueOnce(json(200, []))
    await users.sessions()
    expect(lastInit().headers['X-CSRF-Token']).toBeUndefined()           // GET
    fetchMock.mockResolvedValueOnce(json(204, null))
    await users.revokeSession(5)
    expect(lastInit().headers['X-CSRF-Token']).toBe('tok-123')           // DELETE
    expect(lastInit().method).toBe('DELETE')
  })

  it('never writes tokens to web storage', async () => {
    fetchMock.mockResolvedValueOnce(json(200, { user, csrf_token: 'secret-csrf' }))
    await auth.login('a@b.co', 'pw')
    const dump = JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage })
    expect(dump).not.toContain('secret-csrf')
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })

  it('uses same-origin credentials and versioned paths', async () => {
    fetchMock.mockResolvedValueOnce(json(200, []))
    await users.sessions()
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/users/me/sessions')
    expect(lastInit().credentials).toBe('same-origin')
  })

  it('turns the server error format into ApiError (with retry-after)', async () => {
    fetchMock.mockResolvedValueOnce(json(429, { error: { code: 'TOO_MANY_ATTEMPTS', message: 'Slow down.' } }, { 'Retry-After': '120' }))
    const e = await auth.login('a@b.co', 'x').catch((x) => x)
    expect(e).toBeInstanceOf(ApiError)
    expect(e).toMatchObject({ status: 429, code: 'TOO_MANY_ATTEMPTS', message: 'Slow down.', retryAfter: 120 })
  })

  it('keeps validation details', async () => {
    fetchMock.mockResolvedValueOnce(json(422, { error: { code: 'VALIDATION_ERROR', message: 'bad', details: [{ field: 'email', message: 'nope' }] } }))
    const e = await auth.register({ full_name: 'a', email: 'b', password: 'c', confirm_password: 'c' }).catch((x) => x)
    expect(e.details).toEqual([{ field: 'email', message: 'nope' }])
  })

  it('reports network failures in plain language', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    const e = await users.sessions().catch((x) => x)
    expect(e).toMatchObject({ code: 'NETWORK_ERROR', status: 0 })
  })

  it('notifies the app when the session is gone', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    fetchMock.mockResolvedValueOnce(json(401, { error: { code: 'SESSION_EXPIRED', message: 'expired' } }))
    await users.sessions().catch(() => {})
    expect(handler).toHaveBeenCalledWith(expect.objectContaining({ code: 'SESSION_EXPIRED' }))
  })

  it('does not treat wrong-password 401s as session loss', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    fetchMock.mockResolvedValueOnce(json(401, { error: { code: 'INVALID_CREDENTIALS', message: 'Invalid email or password.' } }))
    await auth.login('a@b.co', 'x').catch(() => {})
    expect(handler).not.toHaveBeenCalled()
  })

  it('adopts the rotated CSRF token after a password change', async () => {
    setCsrfToken('old')
    fetchMock.mockResolvedValueOnce(json(200, { message: 'ok', csrf_token: 'new' }))
    await users.changePassword({ current_password: 'a', new_password: 'b', confirm_password: 'b' })
    fetchMock.mockResolvedValueOnce(json(204, null))
    await users.revokeSession(1)
    expect(lastInit().headers['X-CSRF-Token']).toBe('new')
  })

  it('downloads the audit export as a file, reading the metadata headers', async () => {
    fetchMock.mockResolvedValueOnce(new Response('id,x\r\n', { status: 200, headers: {
      'Content-Disposition': 'attachment; filename="audit-log-1.csv"', 'X-Export-Rows': '7', 'X-Export-Truncated': 'true' } }))
    const r = await admin.exportAuditLogs({ q: 'bob', event_type: 'LOGIN_FAILED', page: 3 })
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/admin/audit-logs/export?q=bob&event_type=LOGIN_FAILED')  // no paging params
    expect(lastInit().method).toBeUndefined()
    expect(r).toMatchObject({ filename: 'audit-log-1.csv', rows: 7, truncated: true })
    expect(await r.blob.text()).toBe('id,x\r\n')
  })

  it('reports export errors in the standard format', async () => {
    fetchMock.mockResolvedValueOnce(json(403, { error: { code: 'FORBIDDEN', message: 'No.' } }))
    expect(await admin.exportAuditLogs({}).catch((x) => x)).toMatchObject({ status: 403, code: 'FORBIDDEN' })
  })
})

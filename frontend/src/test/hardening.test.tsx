import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { ThemeProvider } from '../context/ThemeContext'
import ResetPassword from '../pages/ResetPassword'
import { safeRedirect } from '../pages/Login'
import * as api from '../services/api'

vi.mock('../services/api', async () => {
  const actual = await vi.importActual<typeof import('../services/api')>('../services/api')
  return { ...actual, auth: { ...actual.auth, resetPassword: vi.fn() } }
})

const root = join(__dirname, '..', '..')
const stripComments = (src: string) => src.replace(/\/\*[\s\S]*?\*\/|(^|[^:])\/\/.*$/gm, '$1')
const code = (f: string) => stripComments(readFileSync(f, 'utf8'))
const walk = (dir: string): string[] =>
  readdirSync(dir).flatMap((f: string) => { const p = join(dir, f); return statSync(p).isDirectory() ? walk(p) : [p] })
const sources = walk(join(root, 'src')).filter((f: string) => /\.(ts|tsx)$/.test(f) && !f.includes('/test/'))

describe('strict Content-Security-Policy compatibility', () => {
  const html = readFileSync(join(root, 'index.html'), 'utf8')
  it('index.html has no inline scripts', () => {
    const scripts = [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)]
    expect(scripts.length).toBeGreaterThan(0)
    for (const [, attrs, body] of scripts) { expect(attrs).toMatch(/\bsrc=/); expect(body.trim()).toBe('') }
    expect(html).not.toMatch(/\son[a-z]+\s*=/i) // no inline event handlers
  })
  it('sends no referrer', () => expect(html).toContain('<meta name="referrer" content="no-referrer"'))
  it('the theme script is a separate file', () => expect(readFileSync(join(root, 'public/theme-init.js'), 'utf8')).toContain('sv-theme'))
  it('loads nothing from third-party hosts', () => expect(html).not.toMatch(/(src|href)=["']https?:\/\//))
})

describe('dangerous patterns are absent from the source', () => {
  const forbidden: [string, RegExp][] = [
    ['dangerouslySetInnerHTML', /dangerouslySetInnerHTML/], ['innerHTML', /\.innerHTML\b/], ['outerHTML', /\.outerHTML\b/],
    ['document.write', /document\.write\(/], ['eval', /\beval\(/], ['new Function', /new Function\(/],
    ['inline javascript: URL', /javascript:/i], ['window.open without noopener', /window\.open\(/],
  ]
  it.each(forbidden)('no %s', (_n, re) => {
    expect(sources.filter((f: string) => re.test(code(f))).map((f: string) => f.replace(root, ''))).toEqual([])
  })
  it('browser storage is used only for the theme preference', () => {
    const users = sources.filter((f: string) => /localStorage|sessionStorage/.test(code(f))).map((f: string) => f.replace(root + '/', ''))
    expect(users).toEqual(['src/context/ThemeContext.tsx'])
    expect(readFileSync(join(root, 'src/context/ThemeContext.tsx'), 'utf8').match(/Item\('([^']+)'/g)).toEqual(["Item('sv-theme'", "Item('sv-theme'"])
  })
  it('external links, if any, carry rel=noopener', () => {
    for (const f of sources) {
      for (const m of readFileSync(f, 'utf8').matchAll(/<a\b[^>]*target="_blank"[^>]*>/g)) expect(m[0]).toMatch(/rel="[^"]*noopener/)
    }
  })
})

describe('redirect safety', () => {
  it.each(['/dashboard', '/admin/users', '/dashboard/security'])('allows %s', (p) => expect(safeRedirect(p)).toBe(p))
  it.each(['//evil.example', '/\\evil.example', 'https://evil.example', 'javascript:alert(1)', '', undefined, null, 42, 'dashboard'])('rejects %s', (p) =>
    expect(safeRedirect(p)).toBeNull())
})

describe('password-reset token handling', () => {
  function Where() { const l = useLocation(); return <p data-testid="where">{l.pathname + l.search}</p> }
  it('removes the token from the URL but still uses it', async () => {
    vi.mocked(api.auth.resetPassword).mockResolvedValue({ message: 'ok' })
    render(<ThemeProvider><MemoryRouter initialEntries={['/reset-password?token=abc-secret-token-123456']}><Where /><ResetPassword /></MemoryRouter></ThemeProvider>)
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent(/^\/reset-password$/))
    await userEvent.type(screen.getByLabelText('New password', { selector: 'input' }), 'An0ther!Strong#Pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'An0ther!Strong#Pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))
    expect(api.auth.resetPassword).toHaveBeenCalledWith(expect.objectContaining({ token: 'abc-secret-token-123456' }))
  })
})

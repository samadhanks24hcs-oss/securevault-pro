import { Activity, ArrowRight, Ban, Database, FileClock, Fingerprint, KeyRound, Lock, MonitorSmartphone, ServerCog, ShieldCheck, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { PublicLayout } from '../layouts/PublicLayout'

function DashboardPreview() {
  const bars = [38, 52, 44, 61, 49, 72, 58, 66, 80, 64, 74, 90]
  return (
    <figure className="relative mx-auto mt-14 max-w-4xl" aria-label="Illustrative dashboard preview">
      <span className="absolute -right-3 -top-6 z-10 hidden -rotate-6 rounded-md bg-ok px-3 py-1 font-display text-sm font-bold text-bg sm:block" aria-hidden>Access granted</span>
      <div className="card overflow-hidden" aria-hidden>
        <div className="flex items-center gap-1.5 border-b border-line bg-raised px-4 py-2.5">
          <span className="h-2.5 w-2.5 rounded-full bg-danger/70" /><span className="h-2.5 w-2.5 rounded-full bg-warn/70" /><span className="h-2.5 w-2.5 rounded-full bg-ok/70" />
          <span className="ml-3 rounded bg-bg px-3 py-0.5 font-mono text-[10px] text-muted">securevault.pro/admin</span>
        </div>
        <div className="grid gap-px bg-line sm:grid-cols-[11rem_1fr]">
          <div className="hidden bg-surface p-4 sm:block">
            {['Overview', 'Users', 'Security', 'Audit log'].map((n, i) => (
              <div key={n} className={`mb-1 rounded-md px-2.5 py-2 text-xs ${i === 0 ? 'bg-accent/15 text-accent' : 'text-muted'}`}>{n}</div>
            ))}
          </div>
          <div className="bg-surface p-4 sm:p-5">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[['Users', '1,284'], ['Active sessions', '212'], ['Failed logins', '17'], ['Suspended', '6']].map(([k, v]) => (
                <div key={k} className="rounded-lg border border-line bg-bg p-3"><p className="text-[11px] font-semibold text-muted">{k}</p><p className="mt-1 text-lg font-semibold">{v}</p></div>
              ))}
            </div>
            <div className="mt-3 rounded-lg border border-line bg-bg p-3">
              <p className="text-[11px] font-semibold text-muted">Authentication activity</p>
              <div className="mt-3 flex h-24 items-end gap-1.5">
                {bars.map((h, i) => <span key={i} style={{ height: `${h}%` }} className="flex-1 rounded-t bg-accent" />)}
              </div>
            </div>
          </div>
        </div>
      </div>
      <figcaption className="mt-3 text-center text-xs text-muted">Illustrative preview with sample data. The real dashboards read live database records.</figcaption>
    </figure>
  )
}

const features = [
  { icon: KeyRound, title: 'Argon2id password hashing', text: 'Memory-hard hashing with automatic upgrades. Plaintext passwords are never stored or logged.' },
  { icon: MonitorSmartphone, title: 'Server-side sessions', text: 'Random 256-bit identifiers, stored hashed, with idle and absolute expiry, rotation and instant revocation.' },
  { icon: ShieldCheck, title: 'CSRF and origin checks', text: 'Every state-changing request needs a session-bound token and an allow-listed origin.' },
  { icon: Ban, title: 'Progressive throttling', text: 'Per-account and per-IP delays that grow with failures but are capped to avoid locking real users out.' },
  { icon: Fingerprint, title: 'Safe password recovery', text: 'Single-use, short-lived reset tokens stored only as hashes. A reset signs out every device.' },
  { icon: FileClock, title: 'Tamper-resistant audit trail', text: 'Sensitive actions are recorded centrally. Secrets are never written to logs.' },
]

const permissions: [string, boolean, boolean][] = [
  ['View and edit own profile', true, true], ['Change own password', true, true], ['Review and end own sessions', true, true],
  ['View own sign-in activity', true, true], ['Search and view all accounts', false, true], ['Change roles', false, true],
  ['Suspend and reactivate accounts', false, true], ['Revoke any user’s sessions', false, true], ['Read audit logs', false, true],
]

const events = ['LOGIN_FAILED', 'UNAUTHORIZED_ACCESS_ATTEMPT', 'ACCOUNT_SUSPENDED', 'ROLE_CHANGED', 'SESSION_REVOKED', 'PASSWORD_RESET_REQUESTED']

export default function Landing() {
  useDocumentTitle('Identity & Access Management')
  return (
    <PublicLayout>
      <main>
        <section className="bg-hero relative overflow-hidden px-5 pb-24 pt-16 sm:pt-24">
          <div className="mx-auto max-w-4xl text-center">
            <p className="mx-auto inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3.5 py-1.5 text-xs font-medium text-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-ok" aria-hidden /> Identity &amp; access management platform
            </p>
            <h1 className="mt-6 text-5xl leading-[1.04] tracking-tighter sm:text-7xl">
              Secure Every Identity.<br /><span className="stamp mt-3">Control Every Access.</span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-base text-muted sm:text-lg">
              SecureVault Pro centralises authentication, authorisation, account administration and security monitoring, so you always know who has access and what they’re doing.
            </p>
            <div className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <Link to="/register" className="btn-primary !px-6 !py-3">Get Started <ArrowRight size={16} aria-hidden /></Link>
              <a href="#features" className="btn-secondary !px-6 !py-3">Explore Security Features</a>
            </div>
          </div>
          <DashboardPreview />
        </section>
        <div className="hazard" aria-hidden />

        <section id="overview" className="mx-auto max-w-6xl scroll-mt-20 px-5 py-20">
          <h2 className="text-4xl tracking-tighter">One platform, three guarantees</h2>
          <p className="mt-3 max-w-2xl text-muted">Everything revolves around proving who someone is, limiting what they can do, and keeping a record of it.</p>
          <div className="mt-10 grid gap-5 md:grid-cols-3">
            {[[Lock, 'Authenticate', 'Verified sign-in with hashed credentials, throttling and expiring sessions.'],
              [Users, 'Authorise', 'Roles and permissions enforced by the server on every request, denying by default.'],
              [Activity, 'Audit', 'A searchable history of security-relevant events for administrators.']].map(([I, t, d]) => {
              const Icon = I as typeof Lock
              return (
                <div key={t as string} className="card p-6">
                  <span className="grid h-11 w-11 place-items-center rounded-md bg-accent/15 text-accent"><Icon size={20} aria-hidden /></span>
                  <h3 className="mt-4 font-semibold">{t as string}</h3><p className="mt-1.5 text-sm text-muted">{d as string}</p>
                </div>
              )
            })}
          </div>
        </section>

        <section id="features" className="scroll-mt-20 border-y border-line bg-surface px-5 py-20">
          <div className="mx-auto max-w-6xl">
            <h2 className="text-4xl tracking-tighter">Security features</h2>
            <p className="mt-3 max-w-2xl text-muted">Real controls, each covered by automated tests.</p>
            <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {features.map(({ icon: Icon, title, text }) => (
                <div key={title} className="card p-6 transition-colors hover:border-accent/60">
                  <Icon size={20} className="text-pop" aria-hidden /><h3 className="mt-3 font-semibold">{title}</h3><p className="mt-1.5 text-sm text-muted">{text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="architecture" className="mx-auto max-w-6xl scroll-mt-20 px-5 py-20">
          <h2 className="text-4xl tracking-tighter">Authentication architecture</h2>
          <p className="mt-3 max-w-2xl text-muted">The browser holds only an opaque cookie it can’t read. All state lives on the server.</p>
          <ol className="mt-10 grid gap-3 md:grid-cols-4">
            {[[Fingerprint, 'Browser', 'HttpOnly cookie plus CSRF token kept in memory'], [ServerCog, 'API', 'Origin check, CSRF check, permission check'],
              [MonitorSmartphone, 'Session store', 'Hashed identifiers, expiry, revocation'], [Database, 'Database', 'Argon2id hashes, audit events']].map(([I, t, d], i) => {
              const Icon = I as typeof Lock
              return (
                <li key={t as string} className="card relative p-5">
                  <span className="font-mono text-xs text-muted">0{i + 1}</span>
                  <Icon size={20} className="mt-2 text-accent" aria-hidden /><h3 className="mt-2 font-semibold">{t as string}</h3><p className="mt-1 text-sm text-muted">{d as string}</p>
                </li>
              )
            })}
          </ol>
        </section>

        <section id="rbac" className="scroll-mt-20 border-y border-line bg-surface px-5 py-20">
          <div className="mx-auto max-w-4xl">
            <h2 className="text-4xl tracking-tighter">Role-based access control</h2>
            <p className="mt-3 text-muted">Routes check permissions, not role names, so new roles can be added without rewriting them.</p>
            <div className="card mt-8 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <caption className="sr-only">Permissions by role</caption>
                <thead className="border-b border-line text-sm font-bold text-muted">
                  <tr><th scope="col" className="px-5 py-3">Capability</th><th scope="col" className="px-5 py-3 text-center">User</th><th scope="col" className="px-5 py-3 text-center">Admin</th></tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {permissions.map(([n, u, a]) => (
                    <tr key={n}><td className="px-5 py-3">{n}</td>
                      {[u, a].map((v, i) => <td key={i} className="px-5 py-3 text-center">{v ? <span className="text-ok" aria-label="Allowed">✓</span> : <span className="text-muted" aria-label="Not allowed">—</span>}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        <section id="monitoring" className="mx-auto max-w-6xl scroll-mt-20 px-5 py-20">
          <div className="grid items-center gap-10 md:grid-cols-2">
            <div>
              <h2 className="text-4xl tracking-tighter">Security monitoring</h2>
              <p className="mt-3 text-muted">Administrators see failed sign-ins, repeated failures, suspensions, session revocations, password resets and permission changes, each with a timestamp, source address and actor.</p>
            </div>
            <div className="card p-5">
              <p className="mb-3 text-sm font-bold text-muted">Recorded event types</p>
              <ul className="flex flex-wrap gap-2">{events.map((e) => <li key={e} className="rounded-md border border-line bg-bg px-2.5 py-1 font-mono text-xs">{e}</li>)}</ul>
            </div>
          </div>
        </section>

        <section className="border-t border-line bg-surface px-5 py-20">
          <div className="mx-auto max-w-6xl">
            <h2 className="text-4xl tracking-tighter">Why SecureVault Pro?</h2>
            <div className="mt-10 grid gap-5 sm:grid-cols-2">
              {[['Secure by design', 'Deny-by-default authorisation, parameterised queries and no secrets in logs.'],
                ['Honest about limits', 'Documented known limitations. Passing tests is evidence, not a guarantee.'],
                ['Built to extend', 'Permission-based roles, versioned API and migrations make growth straightforward.'],
                ['Verifiable', 'Every claim here maps to code and an automated test you can read.']].map(([t, d]) => (
                <div key={t} className="card p-6"><h3 className="font-semibold">{t}</h3><p className="mt-1.5 text-sm text-muted">{d}</p></div>
              ))}
            </div>
            <div className="mt-12 text-center"><Link to="/register" className="btn-primary !px-6 !py-3">Create your account <ArrowRight size={16} aria-hidden /></Link></div>
          </div>
        </section>
      </main>
    </PublicLayout>
  )
}

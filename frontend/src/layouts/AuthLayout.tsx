import { Lock } from 'lucide-react'
import type { ReactNode } from 'react'
import { Logo } from '../components/Logo'
import { ThemeToggle } from '../components/ThemeToggle'

export function AuthLayout({ title, subtitle, children, footer }:
  { title: string; subtitle?: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1.05fr]">
      <main className="flex flex-col px-5 py-6 sm:px-10">
        <div className="flex items-center justify-between"><Logo /><ThemeToggle /></div>
        <div className="mx-auto flex w-full max-w-[26rem] flex-1 flex-col justify-center py-10">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm text-muted">{subtitle}</p>}
          <div className="mt-7">{children}</div>
          {footer && <div className="mt-6 text-center text-sm text-muted">{footer}</div>}
        </div>
      </main>
      <aside className="bg-hero relative hidden border-l border-line bg-surface lg:flex lg:flex-col lg:justify-center lg:px-14" aria-hidden>
        <Lock className="mb-6 text-pop" size={34} />
        <p className="max-w-md font-display text-3xl font-extrabold leading-tight tracking-tight">
          Every sign-in is verified, every session is tracked, every change is recorded.
        </p>
        <ul className="mt-8 space-y-3 text-sm text-muted">
          <li>Passwords hashed with Argon2id, never stored in plain text</li>
          <li>Server-side sessions you can review and revoke</li>
          <li>Role-based access enforced on the server</li>
        </ul>
      </aside>
    </div>
  )
}

import { Menu, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { ThemeToggle } from '../components/ThemeToggle'
import { useAuth } from '../context/AuthContext'

const links = [['Overview', '#overview'], ['Features', '#features'], ['Architecture', '#architecture'],
  ['Access control', '#rbac'], ['Monitoring', '#monitoring']] as const

export function PublicLayout({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const { status } = useAuth()
  const signedIn = status === 'authenticated'
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b border-line bg-bg/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
          <Logo />
          <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
            {links.map(([l, h]) => <a key={h} href={h} className="rounded-md px-3 py-2 text-sm text-muted hover:text-ink">{l}</a>)}
          </nav>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            {signedIn
              ? <Link to="/dashboard" className="btn-primary hidden sm:inline-flex">Open dashboard</Link>
              : <>
                  <Link to="/login" className="btn-ghost hidden sm:inline-flex">Sign in</Link>
                  <Link to="/register" className="btn-primary hidden sm:inline-flex">Get started</Link>
                </>}
            <button type="button" className="btn-ghost !p-2 md:hidden" aria-label={open ? 'Close menu' : 'Open menu'}
              aria-expanded={open} onClick={() => setOpen((o) => !o)}>
              {open ? <X size={20} aria-hidden /> : <Menu size={20} aria-hidden />}
            </button>
          </div>
        </div>
        {open && (
          <nav aria-label="Mobile" className="border-t border-line px-5 py-3 md:hidden">
            {links.map(([l, h]) => <a key={h} href={h} onClick={() => setOpen(false)} className="block rounded-md px-3 py-2.5 text-sm">{l}</a>)}
            <div className="mt-2 flex gap-2">
              {signedIn
                ? <Link to="/dashboard" className="btn-primary flex-1">Open dashboard</Link>
                : <><Link to="/login" className="btn-secondary flex-1">Sign in</Link><Link to="/register" className="btn-primary flex-1">Get started</Link></>}
            </div>
          </nav>
        )}
      </header>
      {children}
      <footer className="border-t border-line">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-12 sm:grid-cols-[1.4fr_1fr_1fr]">
          <div>
            <Logo />
            <p className="mt-3 max-w-xs text-sm text-muted">Identity and access management built security-first. An MCA academic project and portfolio piece, not a commercial service.</p>
          </div>
          <div><h3 className="text-sm font-semibold">Product</h3>
            <ul className="mt-3 space-y-2 text-sm text-muted">
              {links.map(([l, h]) => <li key={h}><a href={h} className="hover:text-ink">{l}</a></li>)}
            </ul></div>
          <div><h3 className="text-sm font-semibold">Account</h3>
            <ul className="mt-3 space-y-2 text-sm text-muted">
              <li><Link to="/login" className="hover:text-ink">Sign in</Link></li>
              <li><Link to="/register" className="hover:text-ink">Create account</Link></li>
              <li><Link to="/forgot-password" className="hover:text-ink">Reset password</Link></li>
            </ul></div>
        </div>
        <p className="border-t border-line py-5 text-center text-xs text-muted">© {new Date().getFullYear()} SecureVault Pro</p>
      </footer>
    </div>
  )
}

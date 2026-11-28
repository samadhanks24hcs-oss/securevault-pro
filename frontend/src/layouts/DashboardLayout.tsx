import { LayoutDashboard, LogOut, Menu, ScrollText, ShieldCheck, ShieldEllipsis, UserCog, UserRound, Users, X, type LucideIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { ThemeToggle } from '../components/ThemeToggle'
import { Badge } from '../components/ui'
import { useAuth } from '../context/AuthContext'

interface Item { to: string; label: string; icon: LucideIcon; end?: boolean }

const userNav: Item[] = [
  { to: '/dashboard', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/dashboard/profile', label: 'My profile', icon: UserRound },
  { to: '/dashboard/security', label: 'Security center', icon: ShieldCheck },
]
const adminNav: Item[] = [
  { to: '/admin', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/admin/users', label: 'Users', icon: Users },
  { to: '/admin/security', label: 'Security monitoring', icon: ScrollText },
]

function NavItems({ items, onNavigate }: { items: Item[]; onNavigate?: () => void }) {
  return (
    <nav aria-label="Dashboard" className="space-y-1">
      {items.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} onClick={onNavigate}
          className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
            isActive ? 'bg-accent/15 text-accent' : 'text-muted hover:bg-raised hover:text-ink'}`}>
          <Icon size={18} aria-hidden />{label}
        </NavLink>
      ))}
    </nav>
  )
}

export function DashboardLayout({ variant = 'user' }: { variant?: 'user' | 'admin' }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [drawer, setDrawer] = useState(false)
  useEffect(() => setDrawer(false), [pathname])

  const home = variant === 'admin' ? '/admin' : '/dashboard'
  // The link is a convenience; the server enforces admin access regardless.
  const items = variant === 'admin'
    ? [...adminNav, { to: '/dashboard', label: 'My account', icon: UserCog }]
    : user?.role === 'ADMIN' ? [...userNav, { to: '/admin', label: 'Admin console', icon: ShieldEllipsis }] : userNav
  const signOut = async () => { await logout(); navigate('/login', { replace: true }) }

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[16rem_1fr]">
      <aside className="hidden border-r border-line bg-surface lg:flex lg:flex-col" aria-label="Sidebar">
        <div className="flex h-16 items-center px-5"><Logo to={home} /></div>
        <div className="flex-1 px-3 py-2"><NavItems items={items} /></div>
        <div className="border-t border-line p-4 text-xs text-muted">Signed in as<br /><span className="text-ink">{user?.email}</span></div>
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-line bg-bg/85 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-2 lg:hidden">
            <button type="button" className="btn-ghost !p-2" aria-label="Open navigation" aria-expanded={drawer} onClick={() => setDrawer(true)}>
              <Menu size={20} aria-hidden />
            </button>
            <Logo to={home} compact />
          </div>
          <div className="hidden text-sm text-muted lg:block">
            {variant === 'admin' ? <span className="font-medium text-ink">Administration</span>
              : <>Welcome back, <span className="font-medium text-ink">{user?.full_name.split(' ')[0]}</span></>}
          </div>
          <div className="flex items-center gap-2">
            <Badge tone="info">{user?.role}</Badge>
            <ThemeToggle />
            <button type="button" onClick={signOut} className="btn-secondary !px-3"><LogOut size={16} aria-hidden /><span className="hidden sm:inline">Sign out</span><span className="sr-only sm:hidden">Sign out</span></button>
          </div>
        </header>
        <main className={`mx-auto w-full flex-1 px-4 py-6 sm:px-6 sm:py-8 ${variant === 'admin' ? 'max-w-7xl' : 'max-w-5xl'}`}><Outlet /></main>
      </div>

      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/70" onClick={() => setDrawer(false)} aria-hidden />
          <div role="dialog" aria-modal="true" aria-label="Navigation" className="absolute inset-y-0 left-0 w-72 bg-surface p-4 shadow-card">
            <div className="mb-4 flex items-center justify-between"><Logo to={home} />
              <button type="button" className="btn-ghost !p-2" aria-label="Close navigation" onClick={() => setDrawer(false)}><X size={20} aria-hidden /></button></div>
            <NavItems items={items} onNavigate={() => setDrawer(false)} />
          </div>
        </div>
      )}
    </div>
  )
}

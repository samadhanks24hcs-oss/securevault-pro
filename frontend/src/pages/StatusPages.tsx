import { Clock, SearchX, ShieldAlert, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '../components/Logo'
import { ThemeToggle } from '../components/ThemeToggle'
import { useDocumentTitle } from '../hooks/useDocumentTitle'

export function StatusScreen({ icon: Icon, tone, code, title, children, actions }: {
  icon: LucideIcon; tone: string; code: string; title: string
  children: ReactNode; actions: ReactNode
}) {
  return (
    <div className="bg-hero flex min-h-screen flex-col px-5 py-6">
      <div className="flex items-center justify-between"><Logo /><ThemeToggle /></div>
      <main className="mx-auto flex max-w-md flex-1 flex-col items-center justify-center text-center">
        <span className={`mb-5 grid h-14 w-14 place-items-center rounded-2xl ${tone}`}><Icon size={26} aria-hidden /></span>
        <p className="font-mono text-xs tracking-widest text-muted">{code}</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-2 text-sm text-muted">{children}</p>
        <div className="mt-7 flex flex-wrap justify-center gap-2">{actions}</div>
      </main>
    </div>
  )
}

export function AccessDeniedView() {
  useDocumentTitle('Access denied')
  return (
    <StatusScreen icon={ShieldAlert} tone="bg-danger/15 text-danger" code="403" title="Access denied"
      actions={<><Link to="/dashboard" className="btn-primary">Go to my dashboard</Link><Link to="/" className="btn-secondary">Home</Link></>}>
      Your account doesn’t have permission to view this page. If you think this is a mistake, contact an administrator.
    </StatusScreen>
  )
}

export function SessionExpiredPage() {
  useDocumentTitle('Session expired')
  return (
    <StatusScreen icon={Clock} tone="bg-warn/15 text-warn" code="SESSION EXPIRED" title="Your session has ended"
      actions={<Link to="/login" className="btn-primary">Sign in again</Link>}>
      For your security, sessions end after a period of inactivity or when they’re revoked. Please sign in to continue.
    </StatusScreen>
  )
}

export function NotFoundPage() {
  useDocumentTitle('Page not found')
  return (
    <StatusScreen icon={SearchX} tone="bg-accent/15 text-accent" code="404" title="Page not found"
      actions={<Link to="/" className="btn-primary">Back to home</Link>}>
      The page you’re looking for doesn’t exist or has moved.
    </StatusScreen>
  )
}

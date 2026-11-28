import { ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'

export function Logo({ to = '/', compact = false }: { to?: string; compact?: boolean }) {
  return (
    <Link to={to} className="inline-flex items-center gap-2.5 font-display text-lg font-extrabold tracking-tight" aria-label="SecureVault Pro home">
      <span className="grid h-8 w-8 place-items-center rounded-md bg-accent text-on-accent">
        <ShieldCheck size={18} strokeWidth={2.4} aria-hidden />
      </span>
      {!compact && <span>SecureVault <span className="text-pop">Pro</span></span>}
    </Link>
  )
}

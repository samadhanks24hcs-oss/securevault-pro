import { Check, Eye, EyeOff, X } from 'lucide-react'
import { useId, useState, type InputHTMLAttributes } from 'react'
import { passwordRules } from '../utils/validation'

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> { label: string; error?: string | null; hint?: string }

export function Field({ label, error, hint, id, ...rest }: FieldProps) {
  const auto = useId()
  const fid = id ?? auto
  const msg = `${fid}-msg`
  return (
    <div>
      <label htmlFor={fid} className="mb-1.5 block text-sm font-medium">{label}</label>
      <input id={fid} className="input" aria-invalid={!!error} aria-describedby={error || hint ? msg : undefined} {...rest} />
      {error ? <p id={msg} className="mt-1.5 text-xs text-danger">{error}</p>
        : hint ? <p id={msg} className="mt-1.5 text-xs text-muted">{hint}</p> : null}
    </div>
  )
}

export function PasswordField({ label, error, hint, id, ...rest }: FieldProps) {
  const auto = useId()
  const fid = id ?? auto
  const [show, setShow] = useState(false)
  const msg = `${fid}-msg`
  return (
    <div>
      <label htmlFor={fid} className="mb-1.5 block text-sm font-medium">{label}</label>
      <div className="relative">
        <input id={fid} className="input pr-11" type={show ? 'text' : 'password'} aria-invalid={!!error}
          aria-describedby={error || hint ? msg : undefined} {...rest} />
        <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? 'Hide password' : 'Show password'}
          className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded-md p-2 text-muted hover:text-ink">
          {show ? <EyeOff size={16} aria-hidden /> : <Eye size={16} aria-hidden />}
        </button>
      </div>
      {error ? <p id={msg} className="mt-1.5 text-xs text-danger">{error}</p>
        : hint ? <p id={msg} className="mt-1.5 text-xs text-muted">{hint}</p> : null}
    </div>
  )
}

/** Live checklist of the actual policy (the server enforces it too). Not a guarantee of a strong password. */
export function PasswordRules({ password }: { password: string }) {
  const rules = passwordRules(password)
  const met = rules.filter((r) => r.ok).length
  return (
    <div aria-live="polite">
      <div className="mb-2 flex gap-1" aria-hidden>
        {rules.map((r, i) => (
          <span key={r.id} className={`h-1 flex-1 rounded-full ${i < met ? (met === rules.length ? 'bg-ok' : 'bg-warn') : 'bg-line'}`} />
        ))}
      </div>
      <ul className="grid gap-1 text-xs sm:grid-cols-2">
        {rules.map((r) => (
          <li key={r.id} className={`flex items-center gap-1.5 ${r.ok ? 'text-ok' : 'text-muted'}`}>
            {r.ok ? <Check size={13} aria-hidden /> : <X size={13} aria-hidden />}
            <span>{r.label}<span className="sr-only">{r.ok ? ' (met)' : ' (not met)'}</span></span>
          </li>
        ))}
      </ul>
    </div>
  )
}

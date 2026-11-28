export type Role = 'ADMIN' | 'USER'

export interface User {
  id: number
  full_name: string
  email: string
  role: Role
  account_status: 'ACTIVE' | 'SUSPENDED'
  created_at: string
  last_login: string | null
  phone: string | null
  password_changed_at: string | null
}

export interface SessionItem {
  id: number
  created_at: string
  last_activity: string
  expires_at: string
  is_current: boolean
}

export interface ActivityItem {
  event_type: string
  ip_address: string | null
  created_at: string
}

export interface Activity {
  successful_logins: ActivityItem[]
  failed_logins: ActivityItem[]
}

export interface AdminUser {
  id: number
  full_name: string
  email: string
  role: Role
  account_status: 'ACTIVE' | 'SUSPENDED'
  created_at: string
  updated_at: string
  last_login: string | null
}
export interface AdminUserDetail extends AdminUser { active_sessions: number; failed_logins_24h: number }

export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export interface AuditLog {
  id: number
  user_id: number | null
  user_email: string | null
  event_type: string
  ip_address: string | null
  metadata: Record<string, unknown> | null
  created_at: string
}
export interface RepeatedFailure { email_identifier: string; count: number; last_seen: string }
export interface SecurityEventsPage extends Page<AuditLog> { repeated_failures: RepeatedFailure[] }

export interface Overview {
  total_users: number
  active_accounts: number
  suspended_accounts: number
  administrators: number
  recent_registrations_7d: number
  failed_logins_24h: number
  active_sessions: number
  security_events_24h: number
}
export interface DayPoint { date: string; successful_logins: number; failed_logins: number; registrations: number }
export interface EventCount { event_type: string; count: number }
export interface ActivitySeries { days: DayPoint[]; events: EventCount[] }

export const EVENT_TYPES = ['USER_REGISTERED', 'LOGIN_SUCCESS', 'LOGIN_FAILED', 'LOGOUT', 'PASSWORD_CHANGED',
  'PASSWORD_RESET_REQUESTED', 'PASSWORD_RESET_COMPLETED', 'SESSION_REVOKED', 'ACCOUNT_SUSPENDED',
  'ACCOUNT_REACTIVATED', 'ROLE_CHANGED', 'UNAUTHORIZED_ACCESS_ATTEMPT', 'AUDIT_EXPORTED'] as const
export const SECURITY_EVENT_TYPES = ['LOGIN_FAILED', 'UNAUTHORIZED_ACCESS_ATTEMPT', 'ACCOUNT_SUSPENDED',
  'ACCOUNT_REACTIVATED', 'SESSION_REVOKED', 'PASSWORD_RESET_REQUESTED', 'PASSWORD_RESET_COMPLETED', 'ROLE_CHANGED',
  'PASSWORD_CHANGED', 'AUDIT_EXPORTED'] as const

export interface EventInfo {
  event_type: string
  description: string
  severity: 'info' | 'notice' | 'warning' | 'critical'
  security_relevant: boolean
  metadata_keys: string[]
  actor: string
}

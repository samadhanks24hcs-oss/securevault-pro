import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { Skeleton } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import AccessDenied from '../pages/AccessDenied'
import type { Role } from '../types/api'

function FullPageLoading() {
  return (
    <div className="mx-auto max-w-5xl space-y-4 p-8" role="status" aria-label="Loading">
      <Skeleton className="h-8 w-56" /><Skeleton className="h-32 w-full" /><Skeleton className="h-32 w-full" />
    </div>
  )
}

/**
 * UX-only guard. The backend independently enforces authentication and authorization on every request;
 * hiding a page here never grants or denies real access.
 */
export function ProtectedRoute({ role }: { role?: Role }) {
  const { status, user } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <FullPageLoading />
  if (status === 'expired') return <Navigate to="/session-expired" replace />
  if (status !== 'authenticated' || !user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (role && user.role !== role) return <AccessDenied />
  return <Outlet />
}

export function PublicOnlyRoute() {
  const { status, user } = useAuth()
  if (status === 'loading') return <FullPageLoading />
  if (status === 'authenticated') return <Navigate to={user?.role === 'ADMIN' ? '/admin' : '/dashboard'} replace />
  return <Outlet />
}

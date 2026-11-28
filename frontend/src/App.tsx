import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { Skeleton } from './components/ui'
import { DashboardLayout } from './layouts/DashboardLayout'
import ForgotPassword from './pages/ForgotPassword'
import Landing from './pages/Landing'
import Login from './pages/Login'
import Register from './pages/Register'
import ResetPassword from './pages/ResetPassword'
import { AccessDeniedView, NotFoundPage, SessionExpiredPage } from './pages/StatusPages'
import Overview from './pages/dashboard/Overview'
import Profile from './pages/dashboard/Profile'
import SecurityCenter from './pages/dashboard/SecurityCenter'
import { ProtectedRoute, PublicOnlyRoute } from './routes/guards'

// Admin screens (and the charting library) load on demand, so regular users never download them.
const AdminOverview = lazy(() => import('./pages/admin/AdminOverview'))
const AdminSecurity = lazy(() => import('./pages/admin/AdminSecurity'))
const AdminUsers = lazy(() => import('./pages/admin/AdminUsers'))
const Loading = () => <div className="space-y-4" role="status" aria-label="Loading"><Skeleton className="h-8 w-56" /><Skeleton className="h-40" /></div>

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route element={<PublicOnlyRoute />}>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
      </Route>
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/access-denied" element={<AccessDeniedView />} />
      <Route path="/session-expired" element={<SessionExpiredPage />} />

      <Route element={<ProtectedRoute />}>
        <Route path="/dashboard" element={<DashboardLayout />}>
          <Route index element={<Overview />} />
          <Route path="profile" element={<Profile />} />
          <Route path="security" element={<SecurityCenter />} />
        </Route>
      </Route>

      <Route element={<ProtectedRoute role="ADMIN" />}>
        <Route path="/admin" element={<DashboardLayout variant="admin" />}>
          <Route index element={<Suspense fallback={<Loading />}><AdminOverview /></Suspense>} />
          <Route path="users" element={<Suspense fallback={<Loading />}><AdminUsers /></Suspense>} />
          <Route path="security" element={<Suspense fallback={<Loading />}><AdminSecurity /></Suspense>} />
        </Route>
      </Route>

      <Route path="/home" element={<Navigate to="/" replace />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}

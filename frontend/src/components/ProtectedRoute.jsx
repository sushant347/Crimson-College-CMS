/**
 * Route guard.
 *
 * Mirrors the backend's RBAC: an unauthenticated visitor is sent to /login,
 * and a visitor whose role is not in `allow` gets a clear 403 screen rather
 * than a blank page. The server enforces the same rule independently — this
 * is purely for user experience, never the only line of defence.
 */
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { Loader } from './Common'

export default function ProtectedRoute({ allow, children }) {
  const { isAuthenticated, role, loading } = useAuth()
  const location = useLocation()

  if (loading) return <Loader label="Checking your session…" />
  if (!isAuthenticated) return <Navigate to="/login" state={{ from: location }} replace />

  if (allow && !allow.includes(role)) {
    return (
      <div className="page">
        <div className="card-flat">
          <div className="card-head">Access denied</div>
          <div className="card-body">
            <p className="mb-1">
              Your role (<b className="text-crimson">{role}</b>) does not have permission
              to open this page.
            </p>
            <p className="small-muted mb-0">
              Required: {allow.join(', ')}
            </p>
          </div>
        </div>
      </div>
    )
  }
  return children
}

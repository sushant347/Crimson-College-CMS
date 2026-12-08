import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { Alert } from '../components/Common'
import { useAppearance } from '../context/AppearanceContext'
import { useAuth } from '../context/AuthContext'

// These must be accounts the seeder actually creates. They previously named
// `teacher1@`, `faculty@` and `student1@`, none of which have ever existed —
// so anyone following the panel could only sign in as the admin. The addresses
// below are the stable ones `scripts/seed_db.py` publishes: two role addresses
// per department, and a student whose address is their roll number without the
// dashes.
const DEMO_ACCOUNTS = [
  ['Admin', 'admin@crimson.edu.np'],
  ['Faculty · head of BCA', 'hod.bca@crimson.edu.np'],
  ['Teacher · BCA', 'teacher.bca@crimson.edu.np'],
  ['Student · BCSIT sem 5', 'bcsit2081f001@crimson.edu.np'],
]

const DEPARTMENT_SLUGS = [
  'bcsit', 'bca', 'bcs', 'bit', 'bba',
  'bpharm', 'mlt', 'nursing', 'bph', 'bns',
]

export default function Login() {
  const { login, isAuthenticated, loading } = useAuth()
  const appearance = useAppearance()
  const navigate = useNavigate()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (!loading && isAuthenticated) return <Navigate to="/dashboard" replace />

  const submit = async (event) => {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await login(form.email.trim(), form.password)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(errorMessage(err, 'Login failed.'))
    } finally {
      setBusy(false)
    }
  }

  const useDemo = (email) => setForm({ email, password: 'Campus@123' })

  return (
    <div className="auth-shell">
      <section className="auth-brand">
        <h1>{appearance.site_name}</h1>
        <p className="lead-sub">
          {appearance.login_message} <strong>{appearance.institution}</strong>
        </p>
        <ul>
          <li>Attendance, results and performance in one place</li>
          <li>Complaints tracked end to end with QR receipts</li>
          <li>Event registration with QR check-in verification</li>
          <li>Role-targeted notices and lost &amp; found</li>
        </ul>
      </section>

      <section className="auth-panel">
        <div className="auth-box">
          <h2>Sign in</h2>
          <p className="auth-hint">Use your college account to continue.</p>

          {appearance.announcement && <div className="campus-banner mb-3">{appearance.announcement}</div>}
          <Alert onClose={() => setError('')}>{error}</Alert>

          <form onSubmit={submit}>
            <div className="mb-3">
              <label className="form-label" htmlFor="login-email-address-8">Email address</label>
              <input id="login-email-address-8" type="email" className="form-control" required autoFocus
                     placeholder="you@crimson.edu.np" value={form.email}
                     onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </div>
            <div className="mb-3">
              <label className="form-label" htmlFor="login-password-9">Password</label>
              <input id="login-password-9" type="password" className="form-control" required
                     placeholder="••••••••" value={form.password}
                     onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </div>
            <button type="submit" className="btn btn-crimson w-100" disabled={busy}>
              {busy ? 'Signing in…' : 'Sign in'}
            </button>
          </form>

          <p className="small-muted mt-3 mb-1">
            <Link to="/forgot-password">Forgotten your password?</Link>
          </p>
          <p className="small-muted mb-0">
            No account yet? <Link to="/register">Register as a student</Link>
          </p>

          <div className="demo-creds">
            <div className="mb-1"><b>Demo accounts</b> — password <b>Campus@123</b></div>
            {DEMO_ACCOUNTS.map(([label, email]) => (
              <div key={email} className="d-flex justify-content-between align-items-center">
                <span>{label} · {email}</span>
                <button type="button" className="btn btn-ghost btn-sm-flat"
                        onClick={() => useDemo(email)}>use</button>
              </div>
            ))}
            <div className="mt-2">
              Every department has its own head and teacher —{' '}
              <code>hod.&lt;dept&gt;@</code> and <code>teacher.&lt;dept&gt;@</code>, for{' '}
              {DEPARTMENT_SLUGS.join(', ')}.
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}

/**
 * ResetPassword — redeem a link and choose a new password.
 *
 * The token arrives in the query string, which is the only place it exists: the
 * server stores a digest and cannot reproduce it. If the user loses the link
 * they must request another.
 *
 * Validation is mirrored from the backend rather than left to a server round
 * trip, so the user learns the rule while typing instead of after submitting.
 */
import { useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { authApi } from '../api/endpoints'
import { Alert } from '../components/Common'

/** Same rule the API enforces: at least 8 characters, a letter and a digit. */
function passwordProblem(password) {
  if (password.length < 8) return 'At least 8 characters.'
  if (!/[a-zA-Z]/.test(password)) return 'Must contain a letter.'
  if (!/\d/.test(password)) return 'Must contain a digit.'
  return ''
}

export default function ResetPassword() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const token = params.get('token') || ''

  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  const problem = useMemo(() => (password ? passwordProblem(password) : ''), [password])
  const mismatch = confirm.length > 0 && password !== confirm

  const submit = async (event) => {
    event.preventDefault()
    if (problem || mismatch) return
    setBusy(true)
    setError('')
    try {
      await authApi.resetPassword(token, password)
      setDone(true)
      // Give the confirmation a moment to be read before moving on.
      window.setTimeout(() => navigate('/login', { replace: true }), 2500)
    } catch (err) {
      setError(errorMessage(err, 'Could not reset your password.'))
    } finally {
      setBusy(false)
    }
  }

  // No token at all — the user reached this page directly.
  if (!token) {
    return (
      <div className="auth-shell">
        <section className="auth-panel">
          <div className="auth-box">
            <h2>Link missing</h2>
            <p className="auth-hint">
              This page needs a reset link. Open the one sent to your email, or
              request a new one.
            </p>
            <Link className="btn btn-crimson w-100" to="/forgot-password">
              Request a reset link
            </Link>
          </div>
        </section>
      </div>
    )
  }

  return (
    <div className="auth-shell">
      <section className="auth-brand">
        <h1>Choose a new password</h1>
        <p className="lead-sub">
          Once you set it, every device currently signed in to this account will
          be signed out.
        </p>
      </section>

      <section className="auth-panel">
        <div className="auth-box">
          {done ? (
            <>
              <h2>Password changed</h2>
              <div className="alert-flat alert-flat-ok">
                You can now sign in with your new password. Taking you there…
              </div>
              <Link className="btn btn-crimson w-100 mt-3" to="/login">
                Sign in now
              </Link>
            </>
          ) : (
            <>
              <h2>New password</h2>
              <p className="auth-hint">This link can be used once.</p>

              <Alert onClose={() => setError('')}>{error}</Alert>

              <form onSubmit={submit}>
                <div className="mb-3">
                  <label className="form-label" htmlFor="reset-password">
                    New password
                  </label>
                  <input
                    id="reset-password"
                    type="password"
                    className="form-control"
                    required
                    autoFocus
                    autoComplete="new-password"
                    aria-describedby="reset-password-hint"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <div className="small-muted mt-1" id="reset-password-hint">
                    {problem || 'At least 8 characters, with a letter and a digit.'}
                  </div>
                </div>

                <div className="mb-3">
                  <label className="form-label" htmlFor="reset-confirm">
                    Confirm new password
                  </label>
                  <input
                    id="reset-confirm"
                    type="password"
                    className="form-control"
                    required
                    autoComplete="new-password"
                    value={confirm}
                    onChange={(e) => setConfirm(e.target.value)}
                  />
                  {mismatch && (
                    <div className="small-muted mt-1 text-crimson">
                      The two passwords do not match.
                    </div>
                  )}
                </div>

                <button
                  type="submit"
                  className="btn btn-crimson w-100"
                  disabled={busy || Boolean(problem) || mismatch || !confirm}
                >
                  {busy ? 'Setting…' : 'Set new password'}
                </button>
              </form>

              <p className="small-muted mt-3 mb-0">
                <Link to="/login">Back to sign in</Link>
              </p>
            </>
          )}
        </div>
      </section>
    </div>
  )
}

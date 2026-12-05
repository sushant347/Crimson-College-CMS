/**
 * ForgotPassword — request a reset link.
 *
 * The screen deliberately gives the **same confirmation** whether or not the
 * address is registered, mirroring the API. Telling a visitor "no such account"
 * would turn this form into a way to discover which addresses exist.
 *
 * So the success state is phrased conditionally — "if an account exists" — which
 * is honest rather than misleading: it does not claim an email was sent.
 */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { authApi } from '../api/endpoints'
import { Alert } from '../components/Common'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await authApi.forgotPassword(email.trim())
      setSent(true)
    } catch (err) {
      // A 429 is the only error worth surfacing — everything else is answered
      // with a success to avoid leaking whether the account exists.
      setError(errorMessage(err, 'Could not send the reset link.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-shell">
      <section className="auth-brand">
        <h1>Forgotten your password?</h1>
        <p className="lead-sub">
          Enter the email address on your account and we will send a link to
          choose a new password.
        </p>
        <ul>
          <li>The link works once and expires in 30 minutes</li>
          <li>Using it signs you out of every other device</li>
          <li>Your current password keeps working until you use the link</li>
        </ul>
      </section>

      <section className="auth-panel">
        <div className="auth-box">
          {sent ? (
            <>
              <h2>Check your email</h2>
              <p className="auth-hint">
                If an account exists for <b>{email}</b>, a reset link is on its
                way. It expires in 30 minutes.
              </p>
              <div className="alert-flat alert-flat-ok">
                Not arrived? Check the spam folder, then request another link.
              </div>
              <div className="d-flex gap-2 mt-3">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => { setSent(false); setError('') }}
                >
                  Send another
                </button>
                <Link className="btn btn-crimson" to="/login">Back to sign in</Link>
              </div>
            </>
          ) : (
            <>
              <h2>Reset your password</h2>
              <p className="auth-hint">We will email you a link.</p>

              <Alert onClose={() => setError('')}>{error}</Alert>

              <form onSubmit={submit}>
                <div className="mb-3">
                  <label className="form-label" htmlFor="forgot-email">
                    Email address
                  </label>
                  <input
                    id="forgot-email"
                    type="email"
                    className="form-control"
                    required
                    autoFocus
                    autoComplete="email"
                    placeholder="you@crimson.edu.np"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
                <button type="submit" className="btn btn-crimson w-100" disabled={busy}>
                  {busy ? 'Sending…' : 'Send reset link'}
                </button>
              </form>

              <p className="small-muted mt-3 mb-0">
                Remembered it? <Link to="/login">Sign in</Link>
              </p>
            </>
          )}
        </div>
      </section>
    </div>
  )
}

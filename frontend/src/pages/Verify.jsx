/**
 * QR verification console (Staff).
 *
 * Read-only lookup of a complaint tracking receipt: paste or scan the token and
 * the ticket's current status is reported. Nothing is mutated, so scanning a
 * receipt at the office desk can never accidentally close a case.
 *
 * Event tickets are handled in EventsPanel instead, because a door scan both
 * verifies *and* admits — a different operation with different consequences.
 */
import { useState } from 'react'
import { errorMessage } from '../api/client'
import { complaintApi } from '../api/endpoints'
import { Alert, Card, Field, PageHead } from '../components/Common'
import { formatDateTime } from '../utils/format'

export default function Verify() {
  const [token, setToken] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [history, setHistory] = useState([])

  const submit = async (event) => {
    event.preventDefault()
    if (!token.trim()) return
    setBusy(true); setError(''); setResult(null)
    try {
      const { data } = await complaintApi.verify(token.trim())
      setResult(data)
      setHistory((prev) => [{ token: token.trim(), ...data, at: new Date() }, ...prev].slice(0, 12))
      setToken('')
    } catch (err) { setError(errorMessage(err)) } finally { setBusy(false) }
  }

  return (
    <>
      <PageHead title="Complaint receipt lookup"
                subtitle="Scan or paste a complaint token to read its current status" />

      <Alert onClose={() => setError('')}>{error}</Alert>

      <div className="row g-3">
        <div className="col-lg-6">
          <Card title="Scanner input">
            <div className="alert-flat mb-3">
              This console looks up complaint receipts. Event tickets are scanned
              from <b>Events &rarr; QR scanner</b>, where a scan also admits the
              attendee.
            </div>

            <form onSubmit={submit}>
              <Field label="Token"
                     hint="Most USB QR scanners type the token and press Enter automatically.">
                <input className="form-control" autoFocus value={token}
                       onChange={(e) => setToken(e.target.value)}
                       placeholder="CMP-…"
                       style={{ fontFamily: 'Courier New, monospace' }} />
              </Field>
              <button type="submit" className="btn btn-crimson w-100" disabled={busy || !token.trim()}>
                {busy ? 'Verifying…' : 'Look up complaint'}
              </button>
            </form>

            {result && (
              <div className={result.valid ? 'alert-flat alert-flat-ok mt-3' : 'alert-flat mt-3'}>
                <div style={{ fontWeight: 700, marginBottom: 4 }}>
                  {result.valid ? '✓ ' : '✕ '}{result.message}
                </div>
                {result.student_name && <div>{result.student_name} ({result.roll_no})</div>}
                {result.event_title && <div>{result.event_title}</div>}
                {result.checked_in_at && (
                  <div className="small-muted">Checked in {formatDateTime(result.checked_in_at)}</div>
                )}
              </div>
            )}
          </Card>
        </div>

        <div className="col-lg-6">
          <Card title="Session log">
            {history.length === 0 ? (
              <p className="small-muted mb-0">Verifications performed in this session appear here.</p>
            ) : (
              <div className="table-wrap">
                <table className="table-flat">
                  <thead><tr><th>Result</th><th>Detail</th><th>Time</th></tr></thead>
                  <tbody>
                    {history.map((h, index) => (
                      <tr key={`${h.token}-${index}`}>
                        <td>
                          <span className={h.valid ? 'pill pill-ok' : 'pill pill-crimson'}>
                            {h.valid ? 'Valid' : 'Rejected'}
                          </span>
                        </td>
                        <td>
                          {h.student_name || h.message}
                          <br /><span className="small-muted">{h.message}</span>
                        </td>
                        <td className="small-muted">{h.at.toLocaleTimeString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      </div>
    </>
  )
}

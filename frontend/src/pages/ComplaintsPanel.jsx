/**
 * ComplaintsPanel — the complaint module for every role.
 *
 *   Student → submission form, plus a printable QR receipt for each ticket.
 *   Staff   → management table with a status dropdown and the dated audit trail.
 *
 * The QR code is rendered client-side with `qrcode.react` from the token the
 * backend generated (UUIDv4 + timestamp hash). Rendering locally rather than
 * using the server's PNG keeps the ticket sharp at any print size and avoids a
 * second round trip; the token itself is always server-issued, never derived in
 * the browser.
 *
 * UI rules: crimson `#C8102E` on white, `border-radius: 0`, 1px solid borders,
 * and zero shadows, gradients, transitions or animations. `QRCodeCanvas` is
 * given explicit crimson/white colours and `level="M"` error correction so a
 * creased paper receipt still scans.
 */
import { QRCodeCanvas } from 'qrcode.react'
import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { complaintApi, userApi } from '../api/endpoints'
import { Alert, Card, Empty, Field, Loader, Modal, PageHead, Stat, useConfirm } from '../components/Common'
import { useAppearance } from '../context/AppearanceContext'
import { useAuth } from '../context/AuthContext'
import { COMPLAINT_CATEGORIES, COMPLAINT_STATUSES, formatDateTime } from '../utils/format'


/** Transitions the backend permits, mirrored so the dropdown only offers valid moves. */
const ALLOWED_TRANSITIONS = {
  Pending: ['In Progress', 'Resolved'],
  'In Progress': ['Pending', 'Resolved'],
  Resolved: ['In Progress'],
}

function statusPill(status) {
  if (status === 'Resolved') return 'pill pill-ok'
  if (status === 'In Progress') return 'pill pill-info'
  return 'pill pill-warn'
}

/* ═══════════════════════════════════════════════════════════════════════════
   Printable flat ticket
   ═══════════════════════════════════════════════════════════════════════════ */
function ComplaintTicket({ receipt, complaint }) {
  const appearance = useAppearance()
  if (!receipt) return null
  return (
    <div className="ticket">
      <div className="ticket-head">
        <div className="t-title">COMPLAINT RECEIPT</div>
        <div className="t-sub">{appearance.site_name} · {appearance.institution}</div>
      </div>

      <div className="ticket-body">
        <div className="text-center mb-3">
          <div className="ticket-qr">
            {/* Flat, high-contrast, no image smoothing artefacts at print size. */}
            <QRCodeCanvas
              value={receipt.qr_token}
              size={172}
              level="M"
              includeMargin={false}
              fgColor={appearance.accent}
              bgColor="#FFFFFF"
            />
          </div>
          <div className="ticket-token">{receipt.qr_token}</div>
        </div>

        <table className="ticket-meta">
          <tbody>
            <tr>
              <td>Reference</td>
              <td><b>#{receipt.complaint_id}</b></td>
            </tr>
            <tr>
              <td>Status</td>
              <td><span className={statusPill(receipt.status)}>{receipt.status}</span></td>
            </tr>
            <tr>
              <td>Filed</td>
              <td>{formatDateTime(receipt.created_at)}</td>
            </tr>
            {complaint?.category && (
              <tr>
                <td>Category</td>
                <td>{complaint.category}</td>
              </tr>
            )}
            {complaint?.title && (
              <tr>
                <td>Subject</td>
                <td>{complaint.title}</td>
              </tr>
            )}
          </tbody>
        </table>

        <div className="ticket-perf">
          Present this receipt at the administration desk to check progress.
          <br />
          Keep it safe — the token is the only proof of submission.
        </div>
      </div>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   Audit trail
   ═══════════════════════════════════════════════════════════════════════════ */
function AuditTrail({ history }) {
  if (!history) return <Loader label="Loading history…" />
  return (
    <>
      <table className="ticket-meta mb-3">
        <tbody>
          <tr>
            <td>Token</td>
            <td style={{ fontFamily: 'Courier New, monospace', fontSize: 11 }}>
              {history.qr_token}
            </td>
          </tr>
          <tr>
            <td>Status</td>
            <td>
              <span className={statusPill(history.current_status)}>
                {history.current_status}
              </span>
            </td>
          </tr>
          {history.turnaround_hours !== null && history.turnaround_hours !== undefined && (
            <tr>
              <td>Turnaround</td>
              <td>{history.turnaround_hours} hours</td>
            </tr>
          )}
        </tbody>
      </table>

      <ul className="trail">
        {history.entries.map((entry, index) => (
          <li key={`${entry.at}-${index}`}>
            <div className="trail-event">{entry.event}</div>
            <div className="trail-when">
              {formatDateTime(entry.at)}
              {entry.actor ? ` · ${entry.actor}` : ''}
            </div>
            {entry.detail && <div className="trail-detail">{entry.detail}</div>}
          </li>
        ))}
      </ul>
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   MAIN COMPONENT
   ═══════════════════════════════════════════════════════════════════════════ */
export default function ComplaintsPanel() {
  const confirm = useConfirm()
  const { isStudent, isStaff, isAdmin, isFaculty } = useAuth()

  const [rows, setRows] = useState([])
  const [staff, setStaff] = useState([])
  const [filters, setFilters] = useState({ status: '', category: '', assigned_to_me: false })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')

  const [formOpen, setFormOpen] = useState(false)
  const [receipt, setReceipt] = useState(null)
  const [receiptFor, setReceiptFor] = useState(null)
  const [history, setHistory] = useState(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [manage, setManage] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      if (filters.status) params.status = filters.status
      if (filters.category) params.category = filters.category
      if (filters.assigned_to_me) params.assigned_to_me = true

      const { data } = await complaintApi.list(params)
      setRows(data)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => { load() }, [load])

  // Assignable staff list, fetched once for the management dropdown.
  useEffect(() => {
    if (!isStaff) return
    userApi
      .teachers()
      .then((response) => setStaff(response.data))
      .catch(() => setStaff([]))
  }, [isStaff])

  const openReceipt = async (complaint) => {
    setError('')
    try {
      const { data } = await complaintApi.receipt(complaint.complaint_id)
      setReceipt(data)
      setReceiptFor(complaint)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const openHistory = async (complaint) => {
    setHistory(null)
    setHistoryOpen(true)
    try {
      const { data } = await complaintApi.history(complaint.complaint_id)
      setHistory(data)
    } catch (err) {
      setHistoryOpen(false)
      setError(errorMessage(err))
    }
  }

  const withdraw = async (complaint) => {
    if (!await confirm({
      title: 'Withdraw complaint', message: `Withdraw complaint #${complaint.complaint_id}?`,
      confirmLabel: 'Withdraw',
    })) return
    try {
      const { data } = await complaintApi.remove(complaint.complaint_id)
      setOk(data.detail)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const counts = COMPLAINT_STATUSES.map((status) => ({
    status,
    value: rows.filter((row) => row.status === status).length,
  }))

  return (
    <>
      <PageHead
        title="Complaints"
        subtitle={
          isStudent
            ? 'File a grievance and track it with your QR receipt'
            : 'Triage, assign and resolve complaints from your department'
        }
        actions={
          <>
            <select
              className="form-select"
              style={{ width: 155 }}
              value={filters.status}
              onChange={(event) => setFilters({ ...filters, status: event.target.value })}
            >
              <option value="">All statuses</option>
              {COMPLAINT_STATUSES.map((status) => (
                <option key={status} value={status}>{status}</option>
              ))}
            </select>
            <select
              className="form-select"
              style={{ width: 165 }}
              value={filters.category}
              onChange={(event) => setFilters({ ...filters, category: event.target.value })}
            >
              <option value="">All categories</option>
              {COMPLAINT_CATEGORIES.map((category) => (
                <option key={category} value={category}>{category}</option>
              ))}
            </select>
            {isStaff && (
              <button
                type="button"
                className={filters.assigned_to_me ? 'btn btn-crimson' : 'btn btn-ghost'}
                onClick={() =>
                  setFilters({ ...filters, assigned_to_me: !filters.assigned_to_me })
                }
              >
                My queue
              </button>
            )}
            {isStudent && (
              <button type="button" className="btn btn-crimson" onClick={() => setFormOpen(true)}>
                File a complaint
              </button>
            )}
          </>
        }
      />

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      <div className="row g-3 mb-3">
        <div className="col-6 col-lg-3"><Stat label="Visible tickets" value={rows.length} /></div>
        {counts.map((count) => (
          <div className="col-6 col-lg-3" key={count.status}>
            <Stat label={count.status} value={count.value} />
          </div>
        ))}
      </div>

      {loading ? (
        <Loader />
      ) : rows.length === 0 ? (
        <Empty>
          {isStudent
            ? 'You have not filed any complaints yet.'
            : 'No complaints match this filter.'}
        </Empty>
      ) : (
        <Card title="Complaint register">
          <div className="table-wrap">
            <table className="table-flat">
              <thead>
                <tr>
                  <th style={{ width: 56 }}>#</th>
                  <th>Complaint</th>
                  <th style={{ width: 120 }}>Category</th>
                  {!isStudent && <th style={{ width: 150 }}>Student</th>}
                  <th style={{ width: 110 }}>Status</th>
                  <th style={{ width: 150 }}>Handler</th>
                  <th style={{ width: 140 }}>Filed</th>
                  <th style={{ width: 210 }} />
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.complaint_id}>
                    <td><b>{row.complaint_id}</b></td>
                    <td>
                      {row.title}
                      <br />
                      <span className="small-muted">
                        {row.description.slice(0, 70)}
                        {row.description.length > 70 ? '…' : ''}
                      </span>
                    </td>
                    <td>{row.category}</td>
                    {!isStudent && (
                      <td>
                        {row.student?.roll_no}
                        <br />
                        <span className="small-muted">
                          {row.student?.full_name}
                          {row.student?.department ? ` · ${row.student.department}` : ''}
                        </span>
                      </td>
                    )}
                    <td><span className={statusPill(row.status)}>{row.status}</span></td>
                    <td className="small-muted">
                      {row.assignee?.email || <span className="pill pill-muted">Unassigned</span>}
                    </td>
                    <td className="small-muted">{formatDateTime(row.created_at)}</td>
                    <td>
                      <div className="d-flex gap-1 flex-wrap">
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm-flat"
                          onClick={() => openReceipt(row)}
                        >
                          Receipt
                        </button>
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm-flat"
                          onClick={() => openHistory(row)}
                        >
                          Trail
                        </button>
                        {isStaff && (
                          <button
                            type="button"
                            className="btn btn-outline-crimson btn-sm-flat"
                            onClick={() =>
                              setManage({
                                ...row,
                                nextStatus: ALLOWED_TRANSITIONS[row.status][0],
                                note: row.resolution_note || '',
                                assignee: row.assigned_to || '',
                              })
                            }
                          >
                            Update
                          </button>
                        )}
                        {isStudent && row.status === 'Pending' && (
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm-flat"
                            onClick={() => withdraw(row)}
                          >
                            Withdraw
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <SubmissionForm
        open={formOpen}
        onClose={() => setFormOpen(false)}
        onFiled={(data) => {
          setReceipt(data)
          setReceiptFor(null)
          setFormOpen(false)
          load()
        }}
        setError={setError}
      />

      {/* Printable QR ticket */}
      <Modal
        open={Boolean(receipt)}
        title="Complaint tracking receipt"
        onClose={() => { setReceipt(null); setReceiptFor(null) }}
        footer={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => window.print()}>
              Print receipt
            </button>
            <button
              type="button"
              className="btn btn-crimson"
              onClick={() => { setReceipt(null); setReceiptFor(null) }}
            >
              Done
            </button>
          </>
        }
      >
        <div className="d-flex justify-content-center">
          <ComplaintTicket receipt={receipt} complaint={receiptFor} />
        </div>
      </Modal>

      {/* Audit trail */}
      <Modal
        open={historyOpen}
        title={history ? `Audit trail — complaint #${history.complaint_id}` : 'Audit trail'}
        onClose={() => { setHistoryOpen(false); setHistory(null) }}
        footer={
          <button
            type="button"
            className="btn btn-crimson"
            onClick={() => { setHistoryOpen(false); setHistory(null) }}
          >
            Close
          </button>
        }
      >
        <AuditTrail history={history} />
      </Modal>

      {/* Staff management */}
      <ManageDialog
        complaint={manage}
        staff={staff}
        canReopen={isFaculty || isAdmin}
        onChange={setManage}
        onClose={() => setManage(null)}
        onSaved={(message) => { setOk(message); setManage(null); load() }}
        setError={setError}
      />
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   Student submission form
   ═══════════════════════════════════════════════════════════════════════════ */
function SubmissionForm({ open, onClose, onFiled, setError }) {
  const [form, setForm] = useState({ category: 'Infrastructure', title: '', description: '' })
  const [busy, setBusy] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { data } = await complaintApi.file({
        category: form.category,
        title: form.title.trim(),
        description: form.description.trim(),
      })
      setForm({ category: 'Infrastructure', title: '', description: '' })
      onFiled(data)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      title="File a complaint"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            form="complaint-submission"
            className="btn btn-crimson"
            disabled={busy}
          >
            {busy ? 'Submitting…' : 'Submit complaint'}
          </button>
        </>
      }
    >
      <form id="complaint-submission" onSubmit={submit}>
        <Field label="Category">
          <select
            className="form-select"
            value={form.category}
            onChange={(event) => setForm({ ...form, category: event.target.value })}
          >
            {COMPLAINT_CATEGORIES.map((category) => (
              <option key={category} value={category}>{category}</option>
            ))}
          </select>
        </Field>

        <Field label="Subject" hint="One short line describing the issue.">
          <input
            className="form-control"
            required
            maxLength={200}
            value={form.title}
            placeholder="Projector not working in Room 203"
            onChange={(event) => setForm({ ...form, title: event.target.value })}
          />
        </Field>

        <Field
          label="Description"
          hint="A QR receipt is issued on submission — keep it to track progress."
        >
          <textarea
            className="form-control"
            rows={5}
            required
            minLength={5}
            value={form.description}
            placeholder="Describe when the problem started, where it is, and who it affects."
            onChange={(event) => setForm({ ...form, description: event.target.value })}
          />
        </Field>
      </form>
    </Modal>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   Staff status/assignment dialog
   ═══════════════════════════════════════════════════════════════════════════ */
function ManageDialog({ complaint, staff, canReopen, onChange, onClose, onSaved, setError }) {
  const [busy, setBusy] = useState(false)
  if (!complaint) return null

  const options = ALLOWED_TRANSITIONS[complaint.status] || []
  const blockedReopen = complaint.status === 'Resolved' && !canReopen
  const needsNote = complaint.nextStatus === 'Resolved' && !complaint.note.trim()

  const save = async () => {
    setBusy(true)
    setError('')
    try {
      await complaintApi.setStatus(complaint.complaint_id, {
        status: complaint.nextStatus,
        resolution_note: complaint.note.trim() || null,
        assigned_to: complaint.assignee ? Number(complaint.assignee) : null,
      })
      onSaved(`Complaint #${complaint.complaint_id} is now ${complaint.nextStatus}.`)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      open
      title={`Complaint #${complaint.complaint_id}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-crimson"
            disabled={busy || blockedReopen || needsNote || options.length === 0}
            onClick={save}
          >
            {busy ? 'Saving…' : 'Save transition'}
          </button>
        </>
      }
    >
      <p className="mb-1"><b>{complaint.title}</b></p>
      <p style={{ fontSize: 13 }}>{complaint.description}</p>
      <p className="small-muted">
        {complaint.category} · filed {formatDateTime(complaint.created_at)}
        {complaint.student
          ? ` by ${complaint.student.full_name} (${complaint.student.roll_no}, ${complaint.student.department})`
          : ''}
      </p>

      <hr />

      <Field
        label="Move status to"
        hint={`Current status: ${complaint.status}. Only valid transitions are listed.`}
      >
        <select
          className="form-select"
          value={complaint.nextStatus}
          onChange={(event) => onChange({ ...complaint, nextStatus: event.target.value })}
        >
          {options.map((option) => (
            <option key={option} value={option}>{option}</option>
          ))}
        </select>
      </Field>

      <Field label="Assign to">
        <select
          className="form-select"
          value={complaint.assignee}
          onChange={(event) => onChange({ ...complaint, assignee: event.target.value })}
        >
          <option value="">Unassigned</option>
          {staff.map((member) => (
            <option key={member.user_id} value={member.user_id}>
              {member.email} ({member.role}
              {member.department ? `, ${member.department}` : ''})
            </option>
          ))}
        </select>
      </Field>

      <Field
        label="Resolution note"
        hint="Required when resolving — this is what the student is emailed."
      >
        <textarea
          className="form-control"
          rows={3}
          value={complaint.note}
          onChange={(event) => onChange({ ...complaint, note: event.target.value })}
        />
      </Field>

      {blockedReopen && (
        <div className="alert-flat">
          Reopening a resolved complaint requires Faculty privileges.
        </div>
      )}
      {needsNote && (
        <div className="alert-flat">
          A resolution note is required before this ticket can be resolved.
        </div>
      )}
    </Modal>
  )
}

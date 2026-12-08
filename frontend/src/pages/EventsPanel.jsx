/**
 * EventsPanel — event registration (students) and QR check-in (organizers).
 *
 * The component renders one of two experiences from the same route, chosen by
 * the caller's role, exactly mirroring how the backend scopes the endpoints:
 *
 *   Student   → a flat list of events with a Register action, and a printable
 *               "Admit One" ticket carrying the QR code produced by the backend
 *               token.
 *   Organizer → a dashboard of registration counts against capacity, a scanner
 *               input that posts a token to /events/verify-checkin, and a
 *               per-event attendee list and door log.
 *
 * The scanner deliberately reads a *typed or pasted* token. Most USB barcode
 * scanners behave as keyboards — they type the payload and press Enter — so a
 * plain focused text input is the correct integration for real hardware, and it
 * also lets staff key a token by hand when a code will not scan.
 *
 * UI rules: crimson `#C8102E` on white, `border-radius: 0`, 1px/2px solid
 * borders, and zero shadows, gradients, transitions or animations. Verdicts use
 * hard red and green text against flat tinted panels.
 */
import { QRCodeCanvas } from 'qrcode.react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { errorMessage } from '../api/client'
import { eventApi } from '../api/endpoints'
import { Alert, Card, Empty, Field, Loader, Modal, PageHead, Stat, useConfirm } from '../components/Common'
import { useAppearance } from '../context/AppearanceContext'
import { useAuth } from '../context/AuthContext'
import { formatDate, formatDateTime, isoDateTimeLocal } from '../utils/format'


export default function EventsPanel() {
  const { isStudent } = useAuth()
  return isStudent ? <StudentEvents /> : <OrganizerEvents />
}

/* ═══════════════════════════════════════════════════════════════════════════
   PRINTABLE "ADMIT ONE" TICKET
   ═══════════════════════════════════════════════════════════════════════════ */
function AdmitOneTicket({ ticket }) {
  const appearance = useAppearance()
  if (!ticket) return null
  return (
    <div className="admit-ticket">
      <div className="admit-stub">
        <span className="admit-word">ADMIT ONE</span>
        <span className="admit-org">{appearance.site_name.toUpperCase()}</span>
      </div>

      <div className="admit-body">
        <div className="admit-event-title">{ticket.event_title}</div>
        <div className="admit-event-meta">
          {formatDateTime(ticket.event_date)}
          <br />
          {ticket.venue}
        </div>

        <div className="admit-perf" />

        <div className="text-center">
          <div className="admit-qr">
            {/* Rendered client-side from the server-issued token so the code
                stays crisp at any print size. level="M" survives a crease. */}
            <QRCodeCanvas
              value={ticket.qr_token}
              size={176}
              level="M"
              includeMargin={false}
              fgColor={appearance.accent}
              bgColor="#FFFFFF"
            />
          </div>
          <div className="admit-token">{ticket.qr_token}</div>
        </div>

        <div className="admit-holder">
          <div className="h-label">Ticket holder</div>
          <div>
            <b>{ticket.student_name || '—'}</b>
            {ticket.roll_no ? ` · ${ticket.roll_no}` : ''}
          </div>
          <div className="h-label mt-2">Reference</div>
          <div>#{ticket.reg_id}</div>
        </div>
      </div>

      {ticket.checked_in ? (
        <div className="admit-used">USED — ALREADY CHECKED IN</div>
      ) : (
        <div className="admit-note">
          Valid for one entry. Present this code at the venue.
        </div>
      )}
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   Square capacity meter: checked-in / registered / free
   ═══════════════════════════════════════════════════════════════════════════ */
function CapacityMeter({ capacity, seatsTaken, checkedIn }) {
  const total = Math.max(capacity, 1)
  const inPct = Math.min((checkedIn / total) * 100, 100)
  const regPct = Math.min((Math.max(seatsTaken - checkedIn, 0) / total) * 100, 100 - inPct)

  return (
    <>
      <div className="cap-meter" title={`${seatsTaken} of ${capacity} seats taken`}>
        <div className="cap-in" style={{ width: `${inPct}%` }} />
        <div className="cap-reg" style={{ width: `${regPct}%` }} />
      </div>
      <div className="cap-legend">
        <i className="k-in" /> {checkedIn} arrived &nbsp;
        <i className="k-reg" /> {Math.max(seatsTaken - checkedIn, 0)} registered &nbsp;
        <i className="k-free" /> {Math.max(capacity - seatsTaken, 0)} free
      </div>
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   STUDENT VIEW
   ═══════════════════════════════════════════════════════════════════════════ */
function StudentEvents() {
  const confirm = useConfirm()
  const [events, setEvents] = useState([])
  const [registrations, setRegistrations] = useState([])
  const [upcomingOnly, setUpcomingOnly] = useState(true)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')
  const [ticket, setTicket] = useState(null)
  const [busyId, setBusyId] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [eventsRes, regsRes] = await Promise.all([
        eventApi.list(upcomingOnly ? { upcoming_only: true } : {}),
        eventApi.myRegistrations(),
      ])
      setEvents(eventsRes.data)
      setRegistrations(regsRes.data)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [upcomingOnly])

  useEffect(() => { load() }, [load])

  const register = async (event) => {
    setBusyId(event.event_id)
    setError('')
    setOk('')
    try {
      const { data } = await eventApi.register(event.event_id)
      setTicket(data)          // show the ticket immediately
      load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusyId(null)
    }
  }

  const openTicket = async (regId) => {
    setError('')
    try {
      const { data } = await eventApi.ticket(regId)
      setTicket(data)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const cancel = async (event) => {
    if (!await confirm({
      title: 'Cancel registration', message: `Cancel your registration for "${event.title}"?`, confirmLabel: 'Cancel registration',
    })) return
    try {
      const { data } = await eventApi.cancel(event.event_id)
      setOk(data.detail)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const attended = registrations.filter((registration) => registration.checked_in).length

  return (
    <>
      <PageHead
        title="Campus events"
        subtitle="Register for an event and present your QR ticket at the venue"
        actions={
          <button
            type="button"
            className={upcomingOnly ? 'btn btn-crimson' : 'btn btn-ghost'}
            onClick={() => setUpcomingOnly((value) => !value)}
          >
            Upcoming only
          </button>
        }
      />

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      <div className="row g-3 mb-3">
        <div className="col-6 col-lg-3"><Stat label="Events listed" value={events.length} /></div>
        <div className="col-6 col-lg-3">
          <Stat label="My registrations" value={registrations.length} />
        </div>
        <div className="col-6 col-lg-3">
          <Stat label="Attended" value={attended} note="Tickets already scanned" />
        </div>
        <div className="col-6 col-lg-3">
          <Stat
            label="Seats available"
            value={events.reduce((sum, event) => sum + (event.seats_left || 0), 0)}
          />
        </div>
      </div>

      {loading ? (
        <Loader />
      ) : events.length === 0 ? (
        <Empty>No events have been published yet.</Empty>
      ) : (
        <Card title="Event list" className="mb-3">
          <div className="table-wrap">
            <table className="table-flat">
              <thead>
                <tr>
                  <th>Event</th>
                  <th style={{ width: 165 }}>When</th>
                  <th style={{ width: 140 }}>Venue</th>
                  <th style={{ width: 210 }}>Seats</th>
                  <th style={{ width: 220 }} />
                </tr>
              </thead>
              <tbody>
                {events.map((event) => (
                  <tr key={event.event_id}>
                    <td>
                      <b>{event.title}</b>
                      {event.description && (
                        <>
                          <br />
                          <span className="small-muted">{event.description}</span>
                        </>
                      )}
                    </td>
                    <td>
                      {formatDate(event.event_date)}
                      <br />
                      <span className="small-muted">
                        {new Date(event.event_date).toLocaleTimeString('en-GB', {
                          hour: '2-digit', minute: '2-digit',
                        })}
                      </span>
                    </td>
                    <td>{event.venue}</td>
                    <td>
                      <CapacityMeter
                        capacity={event.capacity}
                        seatsTaken={event.seats_taken}
                        checkedIn={event.checked_in_count}
                      />
                    </td>
                    <td>
                      <div className="d-flex gap-1 flex-wrap align-items-center">
                        {event.is_registered ? (
                          <>
                            <span className={event.my_checked_in ? 'pill pill-ok' : 'pill pill-outline'}>
                              {event.my_checked_in ? 'Attended' : 'Registered'}
                            </span>
                            <button
                              type="button"
                              className="btn btn-crimson btn-sm-flat"
                              onClick={() => openTicket(event.my_reg_id)}
                            >
                              My ticket
                            </button>
                            {!event.my_checked_in && !event.is_past && (
                              <button
                                type="button"
                                className="btn btn-ghost btn-sm-flat"
                                onClick={() => cancel(event)}
                              >
                                Cancel
                              </button>
                            )}
                          </>
                        ) : event.is_past ? (
                          <span className="pill pill-muted">Event over</span>
                        ) : event.is_full ? (
                          <span className="pill pill-muted">Full</span>
                        ) : !event.is_open ? (
                          <span className="pill pill-muted">Registration closed</span>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-crimson btn-sm-flat"
                            disabled={busyId === event.event_id}
                            onClick={() => register(event)}
                          >
                            {busyId === event.event_id ? 'Registering…' : 'Register'}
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

      {registrations.length > 0 && (
        <Card title={`My tickets (${registrations.length})`}>
          <div className="table-wrap">
            <table className="table-flat">
              <thead>
                <tr>
                  <th>Event</th>
                  <th style={{ width: 165 }}>Registered</th>
                  <th style={{ width: 140 }}>Entry status</th>
                  <th style={{ width: 130 }} />
                </tr>
              </thead>
              <tbody>
                {registrations.map((registration) => (
                  <tr key={registration.reg_id}>
                    <td>
                      <b>{registration.event?.title}</b>
                      <br />
                      <span className="small-muted">
                        {formatDateTime(registration.event?.event_date)} ·{' '}
                        {registration.event?.venue}
                      </span>
                    </td>
                    <td className="small-muted">{formatDateTime(registration.registered_at)}</td>
                    <td>
                      {registration.checked_in ? (
                        <>
                          <span className="pill pill-ok">Checked in</span>
                          <br />
                          <span className="small-muted">
                            {formatDateTime(registration.checked_in_at)}
                          </span>
                        </>
                      ) : (
                        <span className="pill pill-warn">Not yet used</span>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-outline-crimson btn-sm-flat"
                        onClick={() => openTicket(registration.reg_id)}
                      >
                        Show QR
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal
        open={Boolean(ticket)}
        title="Your event ticket"
        onClose={() => setTicket(null)}
        footer={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => window.print()}>
              Print ticket
            </button>
            <button type="button" className="btn btn-crimson" onClick={() => setTicket(null)}>
              Done
            </button>
          </>
        }
      >
        <div className="event-ticket-print d-flex justify-content-center">
          <AdmitOneTicket ticket={ticket} />
        </div>
      </Modal>
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   ORGANIZER VIEW
   ═══════════════════════════════════════════════════════════════════════════ */
const BLANK_EVENT = {
  title: '', description: '', event_date: isoDateTimeLocal(), venue: '', capacity: 100,
}

function OrganizerEvents() {
  const { isFaculty, isAdmin } = useAuth()
  const confirm = useConfirm()
  const canManage = isFaculty || isAdmin

  const [tab, setTab] = useState('dashboard')
  const [events, setEvents] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [form, setForm] = useState(BLANK_EVENT)
  const [drill, setDrill] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const { data } = await eventApi.list()
      setEvents(data)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const create = async (submitEvent) => {
    submitEvent.preventDefault()
    setError('')
    try {
      await eventApi.create({
        ...form,
        capacity: Number(form.capacity),
        description: form.description || null,
      })
      setOk(`Event "${form.title}" created.`)
      setForm(BLANK_EVENT)
      setCreateOpen(false)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const toggleRegistration = async (event) => {
    try {
      await eventApi.setRegistration(event.event_id, !event.is_open)
      setOk(
        `Registration ${event.is_open ? 'closed' : 'reopened'} for "${event.title}".`,
      )
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const remove = async (event) => {
    if (!await confirm({
      title: 'Delete event',
      message: `Delete "${event.title}"? Its ${event.seats_taken} registration(s) will be discarded.`,
      confirmLabel: 'Delete',
    })) return
    try {
      const { data } = await eventApi.remove(event.event_id)
      setOk(data.detail)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const totals = useMemo(() => ({
    events: events.length,
    seats: events.reduce((sum, event) => sum + event.capacity, 0),
    taken: events.reduce((sum, event) => sum + event.seats_taken, 0),
    arrived: events.reduce((sum, event) => sum + event.checked_in_count, 0),
  }), [events])

  return (
    <>
      <PageHead
        title="Event management"
        subtitle="Registration figures, capacity and QR check-in at the door"
        actions={
          canManage && (
            <button type="button" className="btn btn-crimson" onClick={() => setCreateOpen(true)}>
              Create event
            </button>
          )
        }
      />

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      <div className="flat-tabs">
        <button
          type="button"
          className={tab === 'dashboard' ? 'active' : ''}
          onClick={() => setTab('dashboard')}
        >
          Registration dashboard
        </button>
        <button
          type="button"
          className={tab === 'scanner' ? 'active' : ''}
          onClick={() => setTab('scanner')}
        >
          QR scanner
        </button>
      </div>

      {tab === 'scanner' ? (
        <DoorScanner canUndo={canManage} onChanged={load} />
      ) : loading ? (
        <Loader />
      ) : (
        <>
          <div className="row g-3 mb-3">
            <div className="col-6 col-lg-3"><Stat label="Events" value={totals.events} /></div>
            <div className="col-6 col-lg-3">
              <Stat label="Total capacity" value={totals.seats} />
            </div>
            <div className="col-6 col-lg-3">
              <Stat
                label="Seats issued"
                value={totals.taken}
                note={totals.seats ? `${Math.round((totals.taken / totals.seats) * 100)}% filled` : ''}
              />
            </div>
            <div className="col-6 col-lg-3">
              <Stat
                label="Checked in"
                value={totals.arrived}
                note={totals.taken ? `${Math.round((totals.arrived / totals.taken) * 100)}% turnout` : ''}
              />
            </div>
          </div>

          {events.length === 0 ? (
            <Empty>No events have been created yet.</Empty>
          ) : (
            <Card title="Registrations against capacity">
              <div className="table-wrap">
                <table className="table-flat">
                  <thead>
                    <tr>
                      <th>Event</th>
                      <th style={{ width: 155 }}>When</th>
                      <th style={{ width: 100 }}>Registered</th>
                      <th style={{ width: 90 }}>Arrived</th>
                      <th style={{ width: 210 }}>Capacity</th>
                      <th style={{ width: 120 }}>State</th>
                      <th style={{ width: 200 }} />
                    </tr>
                  </thead>
                  <tbody>
                    {events.map((event) => (
                      <tr key={event.event_id}>
                        <td>
                          <b>{event.title}</b>
                          <br />
                          <span className="small-muted">{event.venue}</span>
                        </td>
                        <td>{formatDateTime(event.event_date)}</td>
                        <td>
                          <b>{event.seats_taken}</b>
                          <span className="small-muted"> / {event.capacity}</span>
                        </td>
                        <td>{event.checked_in_count}</td>
                        <td>
                          <CapacityMeter
                            capacity={event.capacity}
                            seatsTaken={event.seats_taken}
                            checkedIn={event.checked_in_count}
                          />
                        </td>
                        <td>
                          {event.is_past ? (
                            <span className="pill pill-muted">Over</span>
                          ) : event.is_full ? (
                            <span className="pill pill-crimson">Full</span>
                          ) : event.is_open ? (
                            <span className="pill pill-ok">Open</span>
                          ) : (
                            <span className="pill pill-warn">Closed</span>
                          )}
                        </td>
                        <td>
                          <div className="d-flex gap-1 flex-wrap">
                            <button
                              type="button"
                              className="btn btn-outline-crimson btn-sm-flat"
                              onClick={() => setDrill(event)}
                            >
                              Attendees
                            </button>
                            {canManage && (
                              <>
                                <button
                                  type="button"
                                  className="btn btn-ghost btn-sm-flat"
                                  onClick={() => toggleRegistration(event)}
                                >
                                  {event.is_open ? 'Close' : 'Reopen'}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-ghost btn-sm-flat"
                                  onClick={() => remove(event)}
                                >
                                  Delete
                                </button>
                              </>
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
        </>
      )}

      <Modal
        open={createOpen}
        title="Create an event"
        onClose={() => setCreateOpen(false)}
        footer={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => setCreateOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="event-create" className="btn btn-crimson">
              Create event
            </button>
          </>
        }
      >
        <form id="event-create" onSubmit={create}>
          <Field label="Title">
            <input
              className="form-control"
              required
              maxLength={200}
              value={form.title}
              placeholder="Annual Tech Fest 2026"
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
          </Field>
          <Field label="Description">
            <textarea
              className="form-control"
              rows={3}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </Field>
          <div className="row">
            <div className="col-sm-7">
              <Field label="Date and time" hint="Must be in the future.">
                <input
                  type="datetime-local"
                  className="form-control"
                  required
                  value={form.event_date}
                  onChange={(e) => setForm({ ...form, event_date: e.target.value })}
                />
              </Field>
            </div>
            <div className="col-sm-5">
              <Field label="Capacity" hint="Hard limit — registration stops here.">
                <input
                  type="number"
                  min={1}
                  className="form-control"
                  required
                  value={form.capacity}
                  onChange={(e) => setForm({ ...form, capacity: e.target.value })}
                />
              </Field>
            </div>
          </div>
          <Field label="Venue">
            <input
              className="form-control"
              required
              value={form.venue}
              placeholder="Main Auditorium"
              onChange={(e) => setForm({ ...form, venue: e.target.value })}
            />
          </Field>
        </form>
      </Modal>

      <AttendeeDrawer
        event={drill}
        canUndo={canManage}
        onClose={() => setDrill(null)}
        onChanged={load}
        setError={setError}
        setOk={setOk}
      />
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   DOOR SCANNER
   ═══════════════════════════════════════════════════════════════════════════ */
function DoorScanner({ canUndo, onChanged }) {
  const confirm = useConfirm()
  const [token, setToken] = useState('')
  const [verdict, setVerdict] = useState(null)
  const [log, setLog] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const inputRef = useRef(null)

  // Keep focus in the field: a hardware scanner types straight into it, so
  // losing focus silently drops scans.
  useEffect(() => { inputRef.current?.focus() }, [verdict])

  const submit = async (submitEvent, preview = false) => {
    submitEvent?.preventDefault()
    const value = token.trim()
    if (!value) return

    setBusy(true)
    setError('')
    try {
      const { data } = preview
        ? await eventApi.previewTicket(value)
        : await eventApi.verifyCheckIn(value)
      setVerdict(data)
      if (!preview) {
        setLog((previous) => [{ ...data, at: new Date() }, ...previous].slice(0, 15))
        if (data.valid) onChanged?.()
      }
      setToken('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const undo = async (regId) => {
    if (!await confirm({
      title: 'Undo check-in', message: `Reverse the check-in for registration #${regId}?`, confirmLabel: 'Undo check-in',
    })) return
    try {
      await eventApi.undoCheckIn(regId)
      setVerdict(null)
      onChanged?.()
      setLog((previous) => previous.filter((entry) => entry.reg_id !== regId))
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const approvedCount = log.filter((entry) => entry.valid).length
  const rejectedCount = log.length - approvedCount

  return (
    <div className="row g-3">
      <div className="col-lg-6">
        <Card title="Ticket scanner">
          <Alert onClose={() => setError('')}>{error}</Alert>

          <form onSubmit={submit}>
            <Field
              label="Scan or type the ticket token"
              hint="A USB QR scanner types the token and presses Enter automatically."
            >
              <input
                ref={inputRef}
                className="scanner-input"
                value={token}
                autoComplete="off"
                spellCheck="false"
                placeholder="EVT-…"
                onChange={(e) => setToken(e.target.value)}
              />
            </Field>

            <div className="d-flex gap-2">
              <button
                type="submit"
                className="btn btn-crimson w-100"
                disabled={busy || !token.trim()}
              >
                {busy ? 'Verifying…' : 'Verify & admit'}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={busy || !token.trim()}
                onClick={(e) => submit(e, true)}
                title="Check the ticket without spending it"
              >
                Look up only
              </button>
            </div>
          </form>

          {verdict && (
            <div className={verdict.valid ? 'verdict verdict-approved' : 'verdict verdict-rejected'}>
              <div className="verdict-word">
                {verdict.valid ? 'APPROVED' : 'REJECTED'}
              </div>
              <div className="verdict-msg">{verdict.message}</div>

              {verdict.student_name && (
                <>
                  <div className="verdict-person">{verdict.student_name}</div>
                  <div className="verdict-meta">
                    {verdict.roll_no}
                    {verdict.department ? ` · ${verdict.department}` : ''}
                  </div>
                </>
              )}
              {verdict.event_title && (
                <div className="verdict-meta">
                  {verdict.event_title}
                  {verdict.event_venue ? ` · ${verdict.event_venue}` : ''}
                </div>
              )}
              {verdict.checked_in_at && (
                <div className="verdict-meta">
                  {verdict.valid ? 'Admitted' : 'First used'}{' '}
                  {formatDateTime(verdict.checked_in_at)}
                </div>
              )}
              {verdict.checked_in_count !== null && verdict.checked_in_count !== undefined && (
                <div className="verdict-meta">
                  Door count: {verdict.checked_in_count} of {verdict.seats_taken} registered
                  {verdict.capacity ? ` (capacity ${verdict.capacity})` : ''}
                </div>
              )}
              {canUndo && verdict.valid && verdict.reg_id && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm-flat mt-2"
                  onClick={() => undo(verdict.reg_id)}
                >
                  Undo this check-in
                </button>
              )}
            </div>
          )}
        </Card>
      </div>

      <div className="col-lg-6">
        <Card
          title="Session log"
          actions={
            log.length > 0 && (
              <span className="small-muted">
                {approvedCount} approved · {rejectedCount} rejected
              </span>
            )
          }
        >
          {log.length === 0 ? (
            <p className="small-muted mb-0">
              Scans performed in this session appear here. The log is not stored —
              the permanent record is each event&apos;s door log.
            </p>
          ) : (
            <div className="table-wrap">
              <table className="table-flat">
                <thead>
                  <tr>
                    <th style={{ width: 96 }}>Verdict</th>
                    <th>Attendee</th>
                    <th style={{ width: 88 }}>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {log.map((entry, index) => (
                    <tr key={`${entry.reg_id || 'x'}-${index}`}>
                      <td>
                        <span className={entry.valid ? 'pill pill-ok' : 'pill pill-crimson'}>
                          {entry.valid ? 'Admitted' : 'Rejected'}
                        </span>
                      </td>
                      <td>
                        {entry.student_name || <span className="small-muted">Unknown ticket</span>}
                        <br />
                        <span className="small-muted">
                          {entry.roll_no ? `${entry.roll_no} · ` : ''}
                          {entry.reason.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="small-muted">{entry.at.toLocaleTimeString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   ATTENDEE LIST + DOOR LOG for one event
   ═══════════════════════════════════════════════════════════════════════════ */
function AttendeeDrawer({ event, canUndo, onClose, onChanged, setError, setOk }) {
  const confirm = useConfirm()
  const [attendees, setAttendees] = useState([])
  const [stats, setStats] = useState(null)
  const [doorLog, setDoorLog] = useState([])
  const [loading, setLoading] = useState(false)
  const [filter, setFilter] = useState('all')
  const [checkingInId, setCheckingInId] = useState(null)

  const load = useCallback(async () => {
    if (!event) return
    setLoading(true)
    try {
      const [attendeeRes, statsRes, logRes] = await Promise.all([
        eventApi.attendees(event.event_id),
        eventApi.stats(event.event_id),
        eventApi.checkInLog(event.event_id),
      ])
      setAttendees(attendeeRes.data)
      setStats(statsRes.data)
      setDoorLog(logRes.data)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [event, setError])

  useEffect(() => { load() }, [load])

  if (!event) return null

  const undo = async (regId) => {
    if (!await confirm({
      title: 'Undo check-in', message: `Reverse the check-in for registration #${regId}?`, confirmLabel: 'Undo check-in',
    })) return
    try {
      const { data } = await eventApi.undoCheckIn(regId)
      setOk(data.detail)
      load()
      onChanged?.()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const markArrived = async (row) => {
    if (!await confirm({
      title: 'Mark attendee as arrived',
      message: `Mark ${row.student?.full_name || 'this attendee'} as arrived?`,
      confirmLabel: 'Mark arrived',
    })) return
    setCheckingInId(row.reg_id)
    try {
      const { data } = await eventApi.verifyCheckIn(row.qr_token)
      if (!data.valid) {
        setError(data.message)
        return
      }
      setOk(`${row.student?.full_name || 'Attendee'} marked as arrived.`)
      load()
      onChanged?.()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setCheckingInId(null)
    }
  }

  const visible = attendees.filter((row) => {
    if (filter === 'arrived') return row.checked_in
    if (filter === 'pending') return !row.checked_in
    return true
  })

  return (
    <Modal
      open
      size="modal-lg"
      title={`${event.title} — attendees`}
      onClose={onClose}
      footer={
        <button type="button" className="btn btn-crimson" onClick={onClose}>
          Close
        </button>
      }
    >
      {loading ? (
        <Loader />
      ) : (
        <>
          {stats && (
            <>
              <div className="row g-2 mb-3">
                <div className="col-3"><Stat label="Registered" value={stats.seats_taken} /></div>
                <div className="col-3"><Stat label="Arrived" value={stats.checked_in_count} /></div>
                <div className="col-3"><Stat label="No-show" value={stats.not_arrived_count} /></div>
                <div className="col-3">
                  <Stat label="Turnout" value={`${stats.attendance_rate}%`} />
                </div>
              </div>

              <div className="mb-3">
                <CapacityMeter
                  capacity={stats.capacity}
                  seatsTaken={stats.seats_taken}
                  checkedIn={stats.checked_in_count}
                />
              </div>

              {stats.registrations_by_department.length > 0 && (
                <p className="small-muted">
                  By department:{' '}
                  {stats.registrations_by_department
                    .map((point) => `${point.label} ${point.value}`)
                    .join(' · ')}
                  {stats.registrations_by_semester.length > 0 && (
                    <>
                      <br />
                      By semester:{' '}
                      {stats.registrations_by_semester
                        .map((point) => `${point.label} ${point.value}`)
                        .join(' · ')}
                    </>
                  )}
                </p>
              )}
            </>
          )}

          <div className="flat-toggle mb-2">
            {[['all', 'All'], ['arrived', 'Arrived'], ['pending', 'Not arrived']].map(
              ([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={filter === key ? 'on' : ''}
                  onClick={() => setFilter(key)}
                >
                  {label}
                </button>
              ),
            )}
          </div>

          {visible.length === 0 ? (
            <Empty>No registrations match this filter.</Empty>
          ) : (
            <div className="table-wrap" style={{ maxHeight: 300, overflowY: 'auto' }}>
              <table className="table-flat">
                <thead>
                  <tr>
                    <th style={{ width: 120 }}>Roll no</th>
                    <th>Name</th>
                    <th style={{ width: 100 }}>Dept</th>
                    <th style={{ width: 150 }}>Entry</th>
                    <th style={{ width: 80 }} />
                  </tr>
                </thead>
                <tbody>
                  {visible.map((row) => (
                    <tr key={row.reg_id}>
                      <td><b>{row.student?.roll_no}</b></td>
                      <td>{row.student?.full_name}</td>
                      <td>{row.student?.department}</td>
                      <td>
                        {row.checked_in ? (
                          <>
                            <span className="pill pill-ok">Arrived</span>
                            <br />
                            <span className="small-muted">
                              {formatDateTime(row.checked_in_at)}
                            </span>
                          </>
                        ) : (
                          <span className="pill pill-warn">Not arrived</span>
                        )}
                      </td>
                      <td>
                        {!row.checked_in && (
                          <button
                            type="button"
                            className="btn btn-crimson btn-sm-flat"
                            disabled={checkingInId === row.reg_id}
                            onClick={() => markArrived(row)}
                          >
                            {checkingInId === row.reg_id ? 'Marking…' : 'Mark arrived'}
                          </button>
                        )}
                        {canUndo && row.checked_in && (
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm-flat"
                            onClick={() => undo(row.reg_id)}
                          >
                            Undo
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {doorLog.length > 0 && (
            <>
              <h6 className="mt-3 mb-2" style={{ fontSize: 13 }}>
                Door log ({doorLog.length})
              </h6>
              <ul className="trail">
                {doorLog.slice(0, 12).map((entry, index) => (
                  <li key={`${entry.at}-${index}`}>
                    <div className="trail-event">
                      {entry.student_name} <span className="small-muted">({entry.roll_no})</span>
                    </div>
                    <div className="trail-when">
                      {entry.action} · {formatDateTime(entry.at)}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </Modal>
  )
}

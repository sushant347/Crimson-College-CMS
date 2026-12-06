/**
 * LostFoundPanel — report, browse and match lost or found belongings.
 *
 * Layout is a plain Bootstrap column grid (`row g-3` / `col-md-6 col-xl-4`) with
 * 1px bordered tiles. No cards, no shadows, no hover lift — the border does the
 * separating.
 *
 * The posting form is an ordinary HTML `<form>` submitted as
 * `multipart/form-data`, using a bare `<input type="file">`. There is no drag
 * zone, no cropper and no upload progress ring: a file input is the control the
 * platform already provides, every browser and screen reader understands it, and
 * it works with no JavaScript beyond the submit handler.
 *
 * When a listing is posted the backend returns any plausible counterpart
 * listings in the same response, so those appear immediately rather than
 * requiring the user to go looking.
 *
 * UI rules: crimson `#C8102E` on white, `border-radius: 0`, 1px solid borders,
 * zero shadows, gradients, transitions or animations.
 */
import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { lostFoundApi } from '../api/endpoints'
import { Alert, Empty, Field, Loader, Modal, PageHead, Stat, useConfirm } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { formatDate, isoDate } from '../utils/format'

const CATEGORIES = [
  'Electronics', 'Documents', 'Personal', 'Clothing', 'Books', 'Stationery', 'Other',
]
const STATUSES = ['Open', 'Claimed', 'Returned', 'Closed']

const BLANK = {
  type: 'Lost',
  title: '',
  category: 'Electronics',
  description: '',
  location: '',
  reportedDate: isoDate(),
  image: null,
}

function statusPill(status) {
  if (status === 'Returned') return 'pill pill-ok'
  if (status === 'Claimed') return 'pill pill-info'
  if (status === 'Closed') return 'pill pill-muted'
  return 'pill pill-warn'
}

/* ═══════════════════════════════════════════════════════════════════════════
   A single item tile — flat bordered block inside a Bootstrap column.
   ═══════════════════════════════════════════════════════════════════════════ */
function ItemTile({ item, canModify, onMatches, onStatus, onDelete }) {
  return (
    <div
      style={{
        border: '1px solid var(--border)',
        // Amber for lost, teal for found — two different situations, not a
        // good one and a bad one, so neither gets a warning colour.
        borderTop: `3px solid ${item.type === 'Lost' ? 'var(--cat-2)' : 'var(--cat-5)'}`,
        borderRadius: 0,
        background: 'var(--white)',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      <div
        className="d-flex justify-content-between align-items-center"
        style={{ padding: '8px 12px', borderBottom: '1px solid var(--border)' }}
      >
        <span
          style={{
            fontSize: 11,
            fontWeight: 700,
            letterSpacing: '0.8px',
            color: item.type === 'Lost' ? 'var(--cat-2)' : 'var(--cat-5)',
          }}
        >
          {item.type.toUpperCase()}
        </span>
        <span className={statusPill(item.status)}>{item.status}</span>
      </div>

      {item.image_url && (
        <img
          src={item.image_url}
          alt={item.title}
          style={{
            width: '100%',
            height: 150,
            objectFit: 'cover',
            display: 'block',
            borderBottom: '1px solid var(--border)',
          }}
        />
      )}

      <div style={{ padding: 12, flex: 1 }}>
        <h3 style={{ fontSize: 14, margin: '0 0 5px' }}>{item.title}</h3>
        <p style={{ fontSize: 12.5, margin: '0 0 8px' }}>{item.description}</p>
        <table style={{ fontSize: 11.5, width: '100%', borderCollapse: 'collapse' }}>
          <tbody>
            <tr>
              <td style={{ color: 'var(--muted)', width: 76, padding: '2px 0' }}>Category</td>
              <td>{item.category || '—'}</td>
            </tr>
            <tr>
              <td style={{ color: 'var(--muted)', padding: '2px 0' }}>Location</td>
              <td>{item.location || '—'}</td>
            </tr>
            <tr>
              <td style={{ color: 'var(--muted)', padding: '2px 0' }}>Reported</td>
              <td>{formatDate(item.reported_date)}</td>
            </tr>
            <tr>
              <td style={{ color: 'var(--muted)', padding: '2px 0' }}>By</td>
              <td>{item.reporter?.email || '—'}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div
        className="d-flex gap-1 flex-wrap"
        style={{ padding: '8px 12px', borderTop: '1px solid var(--border)' }}
      >
        <button
          type="button"
          className="btn btn-outline-crimson btn-sm-flat"
          onClick={() => onMatches(item)}
        >
          Find matches
        </button>
        {canModify && item.status === 'Open' && (
          <button
            type="button"
            className="btn btn-ghost btn-sm-flat"
            onClick={() => onStatus(item, 'Returned')}
          >
            Mark returned
          </button>
        )}
        {canModify && (
          <button
            type="button"
            className="btn btn-ghost btn-sm-flat"
            onClick={() => onDelete(item)}
          >
            Delete
          </button>
        )}
      </div>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   Match suggestion list, with the heuristic's score shown honestly.
   ═══════════════════════════════════════════════════════════════════════════ */
function MatchList({ matches, windowDays }) {
  if (!matches || matches.length === 0) {
    return (
      <Empty>
        No counterpart listings in the same category within {windowDays || 14} days.
      </Empty>
    )
  }
  return (
    <>
      <p className="small-muted">
        Ranked by a simple heuristic (shared words, date proximity, location).
        These are suggestions to check, not confirmed matches.
      </p>
      <div className="table-wrap">
        <table className="table-flat">
          <thead>
            <tr>
              <th style={{ width: 74 }}>Score</th>
              <th>Item</th>
              <th style={{ width: 110 }}>Type</th>
              <th style={{ width: 110 }}>Reported</th>
              <th style={{ width: 180 }}>Reporter</th>
            </tr>
          </thead>
          <tbody>
            {matches.map((match) => (
              <tr key={match.item_id}>
                <td>
                  <b className="text-crimson">{match.match_score}</b>
                </td>
                <td>
                  <b>{match.title}</b>
                  <br />
                  <span className="small-muted">{match.description}</span>
                  {match.location && (
                    <>
                      <br />
                      <span className="small-muted">at {match.location}</span>
                    </>
                  )}
                </td>
                <td>
                  <span className="pill pill-outline">{match.type}</span>
                </td>
                <td>
                  {formatDate(match.reported_date)}
                  <br />
                  <span className="small-muted">{match.days_apart}d apart</span>
                </td>
                <td className="small-muted">{match.reporter_email || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   MAIN
   ═══════════════════════════════════════════════════════════════════════════ */
export default function LostFoundPanel() {
  const confirm = useConfirm()
  const { user, isAdmin, isFaculty } = useAuth()

  const [items, setItems] = useState([])
  const [categories, setCategories] = useState([])
  const [filters, setFilters] = useState({ type: '', status: '', category: '', mine: false })
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')

  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState(BLANK)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState(null)   // POST response with suggestions
  const [matchView, setMatchView] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      if (filters.type) params.type = filters.type
      if (filters.status) params.status = filters.status
      if (filters.category) params.category = filters.category
      if (filters.mine) params.mine = true
      if (search) params.search = search

      const [itemsRes, catsRes] = await Promise.all([
        lostFoundApi.list(params),
        lostFoundApi.categories(),
      ])
      setItems(itemsRes.data)
      setCategories(catsRes.data)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [filters, search])

  useEffect(() => {
    const timer = setTimeout(load, search ? 300 : 0)
    return () => clearTimeout(timer)
  }, [load, search])

  const submit = async (submitEvent) => {
    submitEvent.preventDefault()
    setSubmitting(true)
    setError('')
    setOk('')
    try {
      const { data } = await lostFoundApi.create(form)
      setResult(data)            // includes suggested_matches
      setFormOpen(false)
      setForm(BLANK)
      load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  const openMatches = async (item) => {
    setMatchView({ item, matches: null })
    try {
      const { data } = await lostFoundApi.matches(item.item_id)
      setMatchView({ item, matches: data })
    } catch (err) {
      setMatchView(null)
      setError(errorMessage(err))
    }
  }

  const setStatus = async (item, status) => {
    try {
      await lostFoundApi.setStatus(item.item_id, status)
      setOk(`"${item.title}" marked ${status.toLowerCase()}.`)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const remove = async (item) => {
    if (!await confirm({ title: 'Delete listing', message: `Delete the listing "${item.title}"?`, confirmLabel: 'Delete' })) return
    try {
      const { data } = await lostFoundApi.remove(item.item_id)
      setOk(data.detail)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const canModify = (item) =>
    item.reported_by === user?.user_id || isAdmin || isFaculty

  const lostCount = items.filter((item) => item.type === 'Lost').length
  const foundCount = items.filter((item) => item.type === 'Found').length
  const returnedCount = items.filter((item) => item.status === 'Returned').length

  return (
    <>
      <PageHead
        title="Lost &amp; Found"
        subtitle="Report a missing item or something you have handed in"
        actions={
          <>
            <input
              className="form-control"
              style={{ width: 180 }}
              placeholder="Search…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select
              className="form-select"
              style={{ width: 120 }}
              value={filters.type}
              onChange={(e) => setFilters({ ...filters, type: e.target.value })}
            >
              <option value="">All types</option>
              <option value="Lost">Lost</option>
              <option value="Found">Found</option>
            </select>
            <select
              className="form-select"
              style={{ width: 130 }}
              value={filters.status}
              onChange={(e) => setFilters({ ...filters, status: e.target.value })}
            >
              <option value="">All statuses</option>
              {STATUSES.map((status) => (
                <option key={status} value={status}>{status}</option>
              ))}
            </select>
            <select
              className="form-select"
              style={{ width: 145 }}
              value={filters.category}
              onChange={(e) => setFilters({ ...filters, category: e.target.value })}
            >
              <option value="">All categories</option>
              {(categories.length ? categories : CATEGORIES).map((category) => (
                <option key={category} value={category}>{category}</option>
              ))}
            </select>
            <button
              type="button"
              className={filters.mine ? 'btn btn-crimson' : 'btn btn-ghost'}
              onClick={() => setFilters({ ...filters, mine: !filters.mine })}
            >
              Mine
            </button>
            <button type="button" className="btn btn-crimson" onClick={() => setFormOpen(true)}>
              Report item
            </button>
          </>
        }
      />

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      <div className="row g-3 mb-3">
        <div className="col-6 col-lg-3"><Stat label="Listings" value={items.length} /></div>
        <div className="col-6 col-lg-3"><Stat label="Lost" value={lostCount} /></div>
        <div className="col-6 col-lg-3"><Stat label="Found" value={foundCount} /></div>
        <div className="col-6 col-lg-3">
          <Stat label="Returned" value={returnedCount} note="Reunited with owner" />
        </div>
      </div>

      {loading ? (
        <Loader />
      ) : items.length === 0 ? (
        <Empty>No listings match your filters.</Empty>
      ) : (
        <div className="row g-3">
          {items.map((item) => (
            <div className="col-md-6 col-xl-4" key={item.item_id}>
              <ItemTile
                item={item}
                canModify={canModify(item)}
                onMatches={openMatches}
                onStatus={setStatus}
                onDelete={remove}
              />
            </div>
          ))}
        </div>
      )}

      {/* ── Posting form: plain multipart HTML form ───────────────────────── */}
      <Modal
        open={formOpen}
        title="Report a lost or found item"
        onClose={() => setFormOpen(false)}
        footer={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => setFormOpen(false)}>
              Cancel
            </button>
            <button
              type="submit"
              form="lost-found-form"
              className="btn btn-crimson"
              disabled={submitting}
            >
              {submitting ? 'Publishing…' : 'Publish listing'}
            </button>
          </>
        }
      >
        <form id="lost-found-form" onSubmit={submit} encType="multipart/form-data">
          <div className="row">
            <div className="col-sm-6">
              <Field label="Type">
                <select
                  className="form-select"
                  value={form.type}
                  onChange={(e) => setForm({ ...form, type: e.target.value })}
                >
                  <option value="Lost">I lost something</option>
                  <option value="Found">I found something</option>
                </select>
              </Field>
            </div>
            <div className="col-sm-6">
              <Field label="Category" hint="Used to find matching reports.">
                <select
                  className="form-select"
                  value={form.category}
                  onChange={(e) => setForm({ ...form, category: e.target.value })}
                >
                  {CATEGORIES.map((category) => (
                    <option key={category} value={category}>{category}</option>
                  ))}
                </select>
              </Field>
            </div>
          </div>

          <Field label="Item">
            <input
              className="form-control"
              required
              maxLength={150}
              value={form.title}
              placeholder="Black Casio scientific calculator"
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
          </Field>

          <Field label="Description" hint="Distinguishing details help the owner identify it.">
            <textarea
              className="form-control"
              rows={3}
              required
              minLength={5}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </Field>

          <div className="row">
            <div className="col-sm-6">
              <Field label="Location">
                <input
                  className="form-control"
                  value={form.location}
                  placeholder="Third-floor stairwell"
                  onChange={(e) => setForm({ ...form, location: e.target.value })}
                />
              </Field>
            </div>
            <div className="col-sm-6">
              <Field label="Date">
                <input
                  type="date"
                  className="form-control"
                  required
                  max={isoDate()}
                  value={form.reportedDate}
                  onChange={(e) => setForm({ ...form, reportedDate: e.target.value })}
                />
              </Field>
            </div>
          </div>

          {/* Deliberately a bare file input — no drag zone, no preview widget. */}
          <Field
            label="Photograph (optional)"
            hint="JPEG, PNG, GIF or WEBP, up to 5 MB. The file type is verified on the server."
          >
            <input
              type="file"
              name="image"
              className="form-control"
              accept="image/jpeg,image/png,image/gif,image/webp"
              onChange={(e) => setForm({ ...form, image: e.target.files?.[0] || null })}
            />
          </Field>

          {form.image && (
            <p className="small-muted mb-0">
              Selected: {form.image.name} ({Math.round(form.image.size / 1024)} KB)
            </p>
          )}
        </form>
      </Modal>

      {/* ── Post-submit result with inline match suggestions ──────────────── */}
      <Modal
        open={Boolean(result)}
        size="modal-lg"
        title="Listing published"
        onClose={() => setResult(null)}
        footer={
          <button type="button" className="btn btn-crimson" onClick={() => setResult(null)}>
            Done
          </button>
        }
      >
        {result && (
          <>
            <div className={result.match_count > 0 ? 'alert-flat mb-3' : 'alert-flat alert-flat-ok mb-3'}>
              {result.message}
            </div>
            <MatchList
              matches={result.suggested_matches}
              windowDays={result.match_window_days}
            />
          </>
        )}
      </Modal>

      {/* ── On-demand matches for an existing listing ─────────────────────── */}
      <Modal
        open={Boolean(matchView)}
        size="modal-lg"
        title={matchView ? `Possible matches for "${matchView.item.title}"` : 'Matches'}
        onClose={() => setMatchView(null)}
        footer={
          <button type="button" className="btn btn-crimson" onClick={() => setMatchView(null)}>
            Close
          </button>
        }
      >
        {matchView && (matchView.matches === null ? (
          <Loader label="Searching…" />
        ) : (
          <MatchList matches={matchView.matches} windowDays={14} />
        ))}
      </Modal>
    </>
  )
}

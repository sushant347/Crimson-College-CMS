/**
 * AuditLogPanel — the Admin's view of the audit trail.
 *
 * Deliberately utilitarian: a plain `<table>` of timestamp, actor, action,
 * entity and outcome. This screen exists to be *read carefully* during an
 * investigation, so nothing is styled to draw the eye anywhere in particular —
 * no highlighting, no icons, no colour beyond the crimson header and a flat
 * pill marking rejected actions.
 *
 * Pagination is server-side. The endpoint returns `total` alongside the page,
 * so the controls can say "51–100 of 4,823" rather than guessing from the row
 * count — with a capped page you otherwise cannot tell "50 entries" from "the
 * first 50 of thousands".
 *
 * UI rules: crimson `#C8102E` on white, `border-radius: 0`, 1px solid borders,
 * zero shadows, gradients, transitions or animations.
 */
import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { auditApi } from '../api/endpoints'
import { Alert, Card, Empty, Loader, Modal, PageHead, Stat } from '../components/Common'
import { formatDateTime, isoDate } from '../utils/format'

const PAGE_SIZES = [25, 50, 100, 200]

const BLANK_FILTERS = {
  action: '',
  entity: '',
  method: '',
  search: '',
  date_from: '',
  date_to: '',
  failures_only: false,
  user_id: '',
}

/** Outcome badge. Only two states are worth distinguishing at a glance. */
function OutcomeCell({ statusCode }) {
  if (statusCode === null || statusCode === undefined) {
    return <span className="small-muted">—</span>
  }
  const rejected = statusCode >= 400
  return (
    <span className={rejected ? 'pill pill-crimson' : 'pill pill-muted'}>
      {statusCode}
    </span>
  )
}

export default function AuditLogPanel() {
  const [page, setPage] = useState({ items: [], total: 0, offset: 0, limit: 50, has_more: false })
  const [stats, setStats] = useState(null)
  const [actions, setActions] = useState([])
  const [entities, setEntities] = useState([])
  const [filters, setFilters] = useState(BLANK_FILTERS)
  const [limit, setLimit] = useState(50)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [detail, setDetail] = useState(null)

  // Filter dropdowns are populated from real data, so they never offer an
  // action that has never occurred.
  useEffect(() => {
    Promise.all([auditApi.actions(), auditApi.entities(), auditApi.stats()])
      .then(([actionsRes, entitiesRes, statsRes]) => {
        setActions(actionsRes.data)
        setEntities(entitiesRes.data)
        setStats(statsRes.data)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [])

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = { limit, offset }
      if (filters.action) params.action = filters.action
      if (filters.entity) params.entity = filters.entity
      if (filters.method) params.method = filters.method
      if (filters.search) params.search = filters.search
      if (filters.date_from) params.date_from = filters.date_from
      if (filters.date_to) params.date_to = filters.date_to
      if (filters.failures_only) params.failures_only = true
      if (filters.user_id) params.user_id = Number(filters.user_id)

      const { data } = await auditApi.list(params)
      setPage(data)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [filters, limit, offset])

  useEffect(() => {
    const timer = setTimeout(load, filters.search ? 300 : 0)
    return () => clearTimeout(timer)
  }, [load, filters.search])

  // Any filter change invalidates the current offset — staying on page 5 of a
  // result set that now has two pages would show an empty table.
  const setFilter = (key, value) => {
    setOffset(0)
    setFilters((previous) => ({ ...previous, [key]: value }))
  }

  const resetFilters = () => {
    setOffset(0)
    setFilters(BLANK_FILTERS)
  }

  const from = page.total === 0 ? 0 : page.offset + 1
  const to = page.offset + page.returned
  const currentPage = Math.floor(page.offset / limit) + 1
  const totalPages = Math.max(Math.ceil(page.total / limit), 1)

  return (
    <>
      <PageHead
        title="Audit trail"
        subtitle="Every state-changing request, recorded automatically. Read-only by design."
        actions={
          <>
            <select
              className="form-select"
              style={{ width: 110 }}
              value={limit}
              onChange={(e) => { setOffset(0); setLimit(Number(e.target.value)) }}
            >
              {PAGE_SIZES.map((size) => (
                <option key={size} value={size}>{size} / page</option>
              ))}
            </select>
            <button type="button" className="btn btn-ghost" onClick={resetFilters}>
              Clear filters
            </button>
            <button type="button" className="btn btn-crimson" onClick={load}>
              Refresh
            </button>
          </>
        }
      />

      <Alert onClose={() => setError('')}>{error}</Alert>

      {stats && (
        <div className="row g-3 mb-3">
          <div className="col-6 col-lg-3">
            <Stat label="Total entries" value={stats.total_entries.toLocaleString()} />
          </div>
          <div className="col-6 col-lg-3">
            <Stat
              label="Today"
              value={stats.entries_today}
              note={`${stats.entries_last_7_days} in the last 7 days`}
            />
          </div>
          <div className="col-6 col-lg-3">
            <Stat label="Distinct actors" value={stats.distinct_actors} />
          </div>
          <div className="col-6 col-lg-3">
            <Stat
              label="Rejected actions"
              value={stats.failed_actions}
              note="4xx or 5xx outcomes"
            />
          </div>
        </div>
      )}

      {/* ── Filters ─────────────────────────────────────────────────────── */}
      <Card title="Filters" className="mb-3">
        <div className="row g-2">
          <div className="col-md-3">
            <label className="form-label" htmlFor="auditlogpanel-action-1">Action</label>
            <select id="auditlogpanel-action-1"
              className="form-select"
              value={filters.action}
              onChange={(e) => setFilter('action', e.target.value)}
            >
              <option value="">All actions</option>
              {actions.map((action) => (
                <option key={action} value={action}>{action}</option>
              ))}
            </select>
          </div>
          <div className="col-md-2">
            <label className="form-label" htmlFor="auditlogpanel-entity-2">Entity</label>
            <select id="auditlogpanel-entity-2"
              className="form-select"
              value={filters.entity}
              onChange={(e) => setFilter('entity', e.target.value)}
            >
              <option value="">All entities</option>
              {entities.map((entity) => (
                <option key={entity} value={entity}>{entity}</option>
              ))}
            </select>
          </div>
          <div className="col-md-2">
            <label className="form-label" htmlFor="auditlogpanel-method-3">Method</label>
            <select id="auditlogpanel-method-3"
              className="form-select"
              value={filters.method}
              onChange={(e) => setFilter('method', e.target.value)}
            >
              <option value="">All methods</option>
              {['POST', 'PUT', 'PATCH', 'DELETE'].map((method) => (
                <option key={method} value={method}>{method}</option>
              ))}
            </select>
          </div>
          <div className="col-md-2">
            <label className="form-label" htmlFor="auditlogpanel-from-4">From</label>
            <input id="auditlogpanel-from-4"
              type="date"
              className="form-control"
              max={isoDate()}
              value={filters.date_from}
              onChange={(e) => setFilter('date_from', e.target.value)}
            />
          </div>
          <div className="col-md-2">
            <label className="form-label" htmlFor="auditlogpanel-to-5">To</label>
            <input id="auditlogpanel-to-5"
              type="date"
              className="form-control"
              max={isoDate()}
              value={filters.date_to}
              onChange={(e) => setFilter('date_to', e.target.value)}
            />
          </div>
          <div className="col-md-1">
            <label className="form-label" htmlFor="auditlogpanel-user-id-6">User ID</label>
            <input id="auditlogpanel-user-id-6"
              type="number"
              min={1}
              className="form-control"
              value={filters.user_id}
              onChange={(e) => setFilter('user_id', e.target.value)}
            />
          </div>

          <div className="col-md-9">
            <label className="form-label" htmlFor="auditlogpanel-search-7">Search</label>
            <input id="auditlogpanel-search-7"
              className="form-control"
              placeholder="Action, entity, path or detail…"
              value={filters.search}
              onChange={(e) => setFilter('search', e.target.value)}
            />
          </div>
          <div className="col-md-3 d-flex align-items-end">
            <label
              className="d-flex align-items-center gap-2 mb-2"
              style={{ fontSize: 13, cursor: 'pointer' }}
            >
              <input
                type="checkbox"
                className="form-check-input mt-0"
                checked={filters.failures_only}
                onChange={(e) => setFilter('failures_only', e.target.checked)}
              />
              Rejected actions only
            </label>
          </div>
        </div>
      </Card>

      {/* ── The table ───────────────────────────────────────────────────── */}
      {loading ? (
        <Loader label="Reading the trail…" />
      ) : page.items.length === 0 ? (
        <Empty>No audit entries match these filters.</Empty>
      ) : (
        <Card
          title={`Showing ${from}–${to} of ${page.total.toLocaleString()}`}
          actions={
            <span className="small-muted">
              Page {currentPage} of {totalPages}
            </span>
          }
        >
          <div className="table-wrap">
            <table className="table-flat">
              <thead>
                <tr>
                  <th style={{ width: 74 }}>ID</th>
                  <th style={{ width: 150 }}>Timestamp</th>
                  <th style={{ width: 82 }}>User ID</th>
                  <th>Actor</th>
                  <th style={{ width: 170 }}>Action</th>
                  <th style={{ width: 130 }}>Entity</th>
                  <th style={{ width: 74 }}>Method</th>
                  <th style={{ width: 76 }}>Result</th>
                  <th style={{ width: 60 }} />
                </tr>
              </thead>
              <tbody>
                {page.items.map((entry) => (
                  <tr key={entry.log_id}>
                    <td>{entry.log_id}</td>
                    <td className="small-muted">{formatDateTime(entry.timestamp)}</td>
                    <td>
                      {entry.user_id ?? <span className="small-muted">—</span>}
                    </td>
                    <td className="small-muted">
                      {entry.user?.email || (
                        entry.user_id
                          ? <i>deleted account</i>
                          : <i>unauthenticated</i>
                      )}
                    </td>
                    <td><b>{entry.action}</b></td>
                    <td>
                      {entry.entity}
                      {entry.entity_id ? (
                        <span className="small-muted"> #{entry.entity_id}</span>
                      ) : null}
                    </td>
                    <td className="small-muted">{entry.method || '—'}</td>
                    <td><OutcomeCell statusCode={entry.status_code} /></td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm-flat"
                        onClick={() => setDetail(entry)}
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* ── Pagination ──────────────────────────────────────────────── */}
          <div className="d-flex justify-content-between align-items-center flex-wrap gap-2 mt-3">
            <span className="small-muted">
              {page.total.toLocaleString()} entr{page.total === 1 ? 'y' : 'ies'} matched
            </span>
            <span className="d-flex gap-1">
              <button
                type="button"
                className="btn btn-ghost btn-sm-flat"
                disabled={offset === 0}
                onClick={() => setOffset(0)}
              >
                First
              </button>
              <button
                type="button"
                className="btn btn-outline-crimson btn-sm-flat"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(offset - limit, 0))}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn btn-outline-crimson btn-sm-flat"
                disabled={!page.has_more}
                onClick={() => setOffset(offset + limit)}
              >
                Next
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm-flat"
                disabled={!page.has_more}
                onClick={() => setOffset((totalPages - 1) * limit)}
              >
                Last
              </button>
            </span>
          </div>
        </Card>
      )}

      {/* ── Single-entry detail ─────────────────────────────────────────── */}
      <Modal
        open={Boolean(detail)}
        title={detail ? `Audit entry #${detail.log_id}` : 'Audit entry'}
        onClose={() => setDetail(null)}
        footer={
          <button type="button" className="btn btn-crimson" onClick={() => setDetail(null)}>
            Close
          </button>
        }
      >
        {detail && (
          <table className="ticket-meta">
            <tbody>
              <tr><td>Timestamp</td><td>{formatDateTime(detail.timestamp)}</td></tr>
              <tr><td>User ID</td><td>{detail.user_id ?? '—'}</td></tr>
              <tr><td>Actor</td><td>{detail.user?.email || 'unauthenticated'}</td></tr>
              <tr><td>Role</td><td>{detail.user?.role || '—'}</td></tr>
              <tr><td>Action</td><td><b>{detail.action}</b></td></tr>
              <tr>
                <td>Entity</td>
                <td>{detail.entity}{detail.entity_id ? ` #${detail.entity_id}` : ''}</td>
              </tr>
              <tr><td>Method</td><td>{detail.method || '—'}</td></tr>
              <tr>
                <td>Path</td>
                <td style={{ fontFamily: 'Courier New, monospace', fontSize: 11 }}>
                  {detail.path || '—'}
                </td>
              </tr>
              <tr>
                <td>Result</td>
                <td><OutcomeCell statusCode={detail.status_code} /></td>
              </tr>
              <tr><td>IP address</td><td>{detail.ip_address || '—'}</td></tr>
              <tr><td>Detail</td><td>{detail.detail || <i className="small-muted">none</i>}</td></tr>
            </tbody>
          </table>
        )}
      </Modal>
    </>
  )
}

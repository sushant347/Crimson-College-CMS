/**
 * AdminDashboard — aggregated campus analytics.
 *
 * Three charts, each fed by a backend endpoint that has already done the
 * grouping in SQL. This component performs no aggregation of its own; it maps
 * the response arrays straight onto Chart.js datasets.
 *
 *   1. Line   — attendance present/absent percentage over the last 30 days
 *   2. Bar    — complaint counts grouped by status
 *   3. Pie    — event participation (checked in vs no-show)
 *
 * ── Flat chart contract ──────────────────────────────────────────────────────
 * Every rule below is applied through FLAT_BASE, which all three charts extend,
 * so the styling cannot drift apart between them:
 *
 *   animation: false                    no draw-in, no morph on update
 *   animations: {colors,x,y}: false     no per-property easing either
 *   transitions.active.animation: 0     no hover transition
 *   hover.animationDuration: 0          no hover easing
 *   elements.line.tension: 0            straight segments, never curved
 *   elements.*.borderRadius: 0          square bars and arcs
 *   tooltip.animation: false            tooltips appear instantly
 *   tooltip.cornerRadius: 0             square tooltips
 *   tooltip.displayColors: false        no colour swatch chrome
 *
 * Chart.js draws no drop shadows unless `shadowBlur` is set on a context, which
 * we never do — and `borderRadius: 0` plus flat solid `backgroundColor` keeps
 * every element hard-edged.
 *
 * Palette is restricted to crimson, its two darker shades, white, and flat
 * greys/black. No third hue is introduced anywhere.
 */
import {
  ArcElement,
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
} from 'chart.js'
import { useCallback, useEffect, useState } from 'react'
import { Bar, Line, Pie } from 'react-chartjs-2'
import { errorMessage } from '../api/client'
import { analyticsApi, reportApi } from '../api/endpoints'
import { Alert, Card, Empty, Loader, PageHead, Stat } from '../components/Common'
import { formatDate } from '../utils/format'
import { readBlobError, saveBlob } from '../utils/download'
import { BRAND, SEMANTIC, sliceColours } from '../utils/palette'

ChartJS.register(
  CategoryScale, LinearScale, BarElement, ArcElement,
  PointElement, LineElement, Tooltip, Legend,
)

/* ── Palette ────────────────────────────────────────────────────────────────
   Crimson still leads — it draws the attendance line, which is the headline
   figure. The other hues carry meaning: green for resolved, amber for waiting,
   blue for in progress. See utils/palette.js for how each was verified.      */
const CRIMSON = BRAND.crimson
const CRIMSON_DARKER = BRAND.crimsonDark
const INK = BRAND.ink
const GREY = BRAND.muted
const SLATE = BRAND.slate
const BORDER = BRAND.grid
const WHITE = BRAND.white

/**
 * Shared flat options. Every motion path Chart.js exposes is switched off here
 * rather than per-chart, so a new chart cannot accidentally animate.
 */
const FLAT_BASE = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  animations: { colors: false, x: false, y: false },
  transitions: {
    active: { animation: { duration: 0 } },
    resize: { animation: { duration: 0 } },
    show: { animations: { x: { from: 0 }, y: { from: 0 } } },
    hide: { animations: { x: { to: 0 }, y: { to: 0 } } },
  },
  hover: { animationDuration: 0 },
  elements: {
    line: { tension: 0, borderJoinStyle: 'miter', capBezierPoints: false },
    point: { radius: 3, hoverRadius: 4, borderWidth: 1, hitRadius: 6 },
    bar: { borderWidth: 0, borderRadius: 0 },
    arc: { borderWidth: 2, borderRadius: 0, borderColor: WHITE },
  },
  plugins: {
    legend: {
      display: false,
      labels: {
        boxWidth: 10,
        boxHeight: 10,
        color: INK,
        font: { size: 11 },
        usePointStyle: false,
      },
    },
    tooltip: {
      animation: false,          // no fade-in
      backgroundColor: CRIMSON,
      titleColor: WHITE,
      bodyColor: WHITE,
      borderColor: CRIMSON_DARKER,
      borderWidth: 1,
      cornerRadius: 0,           // square corners
      displayColors: false,      // no colour swatch
      padding: 8,
      titleFont: { size: 11, weight: 'bold' },
      bodyFont: { size: 11 },
    },
  },
}

const CARTESIAN_SCALES = {
  x: {
    grid: { display: false, drawBorder: true, color: BORDER },
    border: { color: BORDER },
    ticks: { color: GREY, font: { size: 10 }, maxRotation: 0, autoSkipPadding: 14 },
  },
  y: {
    beginAtZero: true,
    grid: { color: BORDER, drawBorder: false, tickLength: 0 },
    border: { display: false, dash: [] },
    ticks: { color: GREY, font: { size: 10 }, precision: 0 },
  },
}

/* ═══════════════════════════════════════════════════════════════════════════
   1. LINE — attendance timeseries
   ═══════════════════════════════════════════════════════════════════════════ */
function AttendanceTrendChart({ trends }) {
  if (!trends || trends.labels.length === 0) {
    return <Empty>No attendance has been recorded in this window.</Empty>
  }

  const data = {
    // Short date labels; the tooltip carries the full context.
    labels: trends.labels.map((iso) => formatDate(iso).slice(0, 6)),
    datasets: [
      {
        label: 'Present %',
        data: trends.overall.map((point) => point.present_percentage),
        borderColor: CRIMSON,
        backgroundColor: CRIMSON,
        pointBackgroundColor: CRIMSON,
        pointBorderColor: CRIMSON,
        borderWidth: 2,
        tension: 0,        // hard segments
        fill: false,
      },
      {
        label: 'Absent %',
        data: trends.overall.map((point) => point.absent_percentage),
        borderColor: SEMANTIC.warn,
        backgroundColor: SEMANTIC.warn,
        pointBackgroundColor: SEMANTIC.warn,
        pointBorderColor: SEMANTIC.warn,
        borderWidth: 1.5,
        // Dashed *as well as* coloured: the dash survives a black-and-white
        // printout, where the hue does not.
        borderDash: [4, 3],
        tension: 0,
        fill: false,
      },
    ],
  }

  const options = {
    ...FLAT_BASE,
    interaction: { mode: 'index', intersect: false },
    scales: {
      ...CARTESIAN_SCALES,
      y: { ...CARTESIAN_SCALES.y, max: 100, ticks: { ...CARTESIAN_SCALES.y.ticks, stepSize: 25 } },
    },
    plugins: {
      ...FLAT_BASE.plugins,
      legend: { ...FLAT_BASE.plugins.legend, display: true, position: 'bottom' },
      tooltip: {
        ...FLAT_BASE.plugins.tooltip,
        callbacks: {
          afterBody: (contexts) => {
            const point = trends.overall[contexts[0].dataIndex]
            return point ? `${point.present}/${point.total} present` : ''
          },
          label: (context) => `${context.dataset.label}: ${context.parsed.y}%`,
        },
      },
    },
  }

  return (
    <div className="chart-box">
      <Line data={data} options={options} />
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   2. BAR — complaints by status
   ═══════════════════════════════════════════════════════════════════════════ */
function ComplaintStatusChart({ resolution }) {
  if (!resolution || resolution.total === 0) {
    return <Empty>No complaints have been filed.</Empty>
  }

  const data = {
    labels: resolution.labels,
    datasets: [
      {
        label: 'Complaints',
        data: resolution.counts,
        // Semantic, not decorative: amber is waiting, blue is being worked on,
        // green is finished. The same three colours are used on the status
        // pills in the complaints table, so the chart and the list agree.
        backgroundColor: [SEMANTIC.warn, SEMANTIC.info, SEMANTIC.ok],
        borderWidth: 0,
        borderRadius: 0,       // square bars
        barPercentage: 0.55,
        categoryPercentage: 0.7,
      },
    ],
  }

  const options = {
    ...FLAT_BASE,
    scales: CARTESIAN_SCALES,
    plugins: {
      ...FLAT_BASE.plugins,
      tooltip: {
        ...FLAT_BASE.plugins.tooltip,
        callbacks: {
          label: (context) => {
            const entry = resolution.by_status[context.dataIndex]
            return entry
              ? `${entry.count} complaint(s) — ${entry.percentage}% of total`
              : `${context.parsed.y}`
          },
        },
      },
    },
  }

  return (
    <div className="chart-box">
      <Bar data={data} options={options} />
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   3. PIE — event participation
   ═══════════════════════════════════════════════════════════════════════════ */
function EventParticipationChart({ participation }) {
  if (!participation || participation.total_registrations === 0) {
    return <Empty>No event registrations yet.</Empty>
  }

  const data = {
    labels: ['Checked in', 'Registered, did not attend'],
    datasets: [
      {
        data: [participation.total_checked_in, participation.total_no_show],
        // Green for turned up, slate for did not. Neutral rather than red for
        // the no-shows: not attending is a fact, not a failure.
        backgroundColor: [SEMANTIC.ok, SLATE],
        borderColor: WHITE,
        borderWidth: 2,
        borderRadius: 0,      // square arc joins, no rounded segments
        hoverOffset: 0,       // no pop-out on hover
      },
    ],
  }

  const options = {
    ...FLAT_BASE,
    scales: {},               // a pie has no axes
    plugins: {
      ...FLAT_BASE.plugins,
      legend: { ...FLAT_BASE.plugins.legend, display: true, position: 'bottom' },
      tooltip: {
        ...FLAT_BASE.plugins.tooltip,
        callbacks: {
          label: (context) => {
            const total = participation.total_registrations || 1
            const value = context.parsed
            return `${context.label}: ${value} (${Math.round((value / total) * 1000) / 10}%)`
          },
        },
      },
    },
  }

  return (
    <div className="chart-box">
      <Pie data={data} options={options} />
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   MAIN
   ═══════════════════════════════════════════════════════════════════════════ */
export default function AdminDashboard() {
  const [summary, setSummary] = useState(null)
  const [trends, setTrends] = useState(null)
  const [resolution, setResolution] = useState(null)
  const [participation, setParticipation] = useState(null)
  const [windowDays, setWindowDays] = useState(30)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [downloading, setDownloading] = useState(false)
  const [ok, setOk] = useState('')
  const [partialErrors, setPartialErrors] = useState([])
  const [refreshing, setRefreshing] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const results = await Promise.allSettled([
        analyticsApi.systemSummary(),
        analyticsApi.attendanceTrends({ days: windowDays }),
        analyticsApi.complaintResolution(),
        analyticsApi.eventParticipation({ limit: 12 }),
      ])
      const [summaryRes, trendRes, complaintRes, eventRes] = results
      const failed = results.filter((result) => result.status === 'rejected')

      setSummary(summaryRes.status === 'fulfilled' ? summaryRes.value.data : null)
      setTrends(trendRes.status === 'fulfilled' ? trendRes.value.data : null)
      setResolution(complaintRes.status === 'fulfilled' ? complaintRes.value.data : null)
      setParticipation(eventRes.status === 'fulfilled' ? eventRes.value.data : null)
      setPartialErrors(failed.map((result) => errorMessage(result.reason)))
      setError(failed.length === results.length ? 'Analytics could not be loaded. Please try again.' : '')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [windowDays])

  const refresh = () => {
    setRefreshing(true)
    load()
  }

  useEffect(() => { load() }, [load])

  /**
   * Download the system-summary PDF.
   *
   * `responseType: 'blob'` means a server-side error also arrives as a Blob, so
   * `readBlobError` is used instead of the usual message extractor — otherwise a
   * 403 would surface to the user as "[object Blob]".
   */
  const downloadReport = async () => {
    setDownloading(true)
    setError('')
    setOk('')
    try {
      const response = await reportApi.systemSummary()
      const filename = saveBlob(response, 'campus-hub-system-summary.pdf')
      setOk(`Downloaded ${filename}`)
    } catch (err) {
      setError(await readBlobError(err, 'Could not generate the report.'))
    } finally {
      setDownloading(false)
    }
  }

  if (loading) return <Loader label="Aggregating campus data…" />

  return (
    <>
      <PageHead
        title="Administrative dashboard"
        subtitle="Aggregated figures across attendance, complaints and events"
        actions={
          <>
            <select
              className="form-select"
              style={{ width: 150 }}
              value={windowDays}
              onChange={(e) => setWindowDays(Number(e.target.value))}
            >
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={refreshing || loading}
              onClick={refresh}
            >
              {refreshing ? 'Refreshing…' : 'Refresh data'}
            </button>
            <button
              type="button"
              className="btn btn-crimson"
              disabled={downloading}
              onClick={downloadReport}
            >
              {downloading ? 'Generating…' : 'Download System Report (PDF)'}
            </button>
          </>
        }
      />

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert onClose={() => setPartialErrors([])}>
        {partialErrors.length > 0 && !error
          ? `Some analytics panels could not be loaded: ${partialErrors.join(' ')}`
          : ''}
      </Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      {summary && (
        <div className="row g-3 mb-3">
          <div className="col-6 col-lg-3">
            <Stat
              label="Total users"
              value={summary.total_users}
              note={`${summary.total_students} students · ${summary.total_teachers} teachers`}
            />
          </div>
          <div className="col-6 col-lg-3">
            <Stat
              label="Average attendance"
              value={`${summary.average_attendance}%`}
              note={`${summary.attendance_records} records`}
            />
          </div>
          <div className="col-6 col-lg-3">
            <Stat
              label="Unresolved complaints"
              value={summary.unresolved_complaints}
              note={`${summary.resolved_complaints} resolved`}
            />
          </div>
          <div className="col-6 col-lg-3">
            <Stat
              label="Event turnout"
              value={
                summary.total_registrations
                  ? `${Math.round((summary.total_checked_in / summary.total_registrations) * 100)}%`
                  : '—'
              }
              note={`${summary.total_checked_in} of ${summary.total_registrations} attended`}
            />
          </div>
        </div>
      )}

      {/* ── 1. Attendance timeseries ──────────────────────────────────────── */}
      <Card
        title={`Attendance trend — last ${windowDays} days`}
        className="mb-3"
        actions={
          trends && (
            <span className="small-muted">
              {trends.present_percentage}% present overall ({trends.total_records} records)
            </span>
          )
        }
      >
        <AttendanceTrendChart trends={trends} />
      </Card>

      <div className="row g-3 mb-3">
        {/* ── 2. Complaints by status ─────────────────────────────────────── */}
        <div className="col-lg-6">
          <Card
            title="Complaints by status"
            actions={
              resolution && (
                <span className="small-muted">{resolution.resolution_rate}% resolved</span>
              )
            }
          >
            <ComplaintStatusChart resolution={resolution} />
            {resolution && (
              <div className="small-muted mt-2">
                {resolution.avg_resolution_hours !== null &&
                 resolution.avg_resolution_hours !== undefined
                  ? `Mean turnaround: ${resolution.avg_resolution_hours} hours. `
                  : ''}
                {resolution.oldest_unresolved_days !== null &&
                 resolution.oldest_unresolved_days !== undefined
                  ? `Oldest open ticket: ${resolution.oldest_unresolved_days} days.`
                  : ''}
              </div>
            )}
          </Card>
        </div>

        {/* ── 3. Event participation ──────────────────────────────────────── */}
        <div className="col-lg-6">
          <Card
            title="Event participation"
            actions={
              participation && (
                <span className="small-muted">
                  {participation.overall_attendance_rate}% turnout
                </span>
              )
            }
          >
            <EventParticipationChart participation={participation} />
            {participation && (
              <div className="small-muted mt-2">
                {participation.total_registrations} registrations across{' '}
                {participation.total_events} events ·{' '}
                {participation.overall_fill_rate}% of capacity filled
              </div>
            )}
          </Card>
        </div>
      </div>

      {/* ── Supporting tables ─────────────────────────────────────────────── */}
      <div className="row g-3">
        <div className="col-lg-6">
          <Card title="Attendance by subject">
            {!trends || trends.by_subject.length === 0 ? (
              <Empty>No subject-level data in this window.</Empty>
            ) : (
              <div className="table-wrap">
                <table className="table-flat">
                  <thead>
                    <tr>
                      <th>Subject</th>
                      <th style={{ width: 78 }}>Records</th>
                      <th style={{ width: 78 }}>Present</th>
                      <th style={{ width: 88 }}>Rate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {trends.by_subject.map((series) => (
                      <tr key={series.subject_id}>
                        <td>
                          <b>{series.subject_code}</b>
                          <br />
                          <span className="small-muted">{series.subject_name}</span>
                        </td>
                        <td>{series.total}</td>
                        <td>{series.present}</td>
                        <td>
                          {/* Below the line is amber, above is green — the same
                              semantics as everywhere else in the system. */}
                          <b style={{
                            color: series.present_percentage < 75
                              ? SEMANTIC.warn : SEMANTIC.ok,
                          }}>
                            {series.present_percentage}%
                          </b>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>

        <div className="col-lg-6">
          <Card title="Event turnout detail">
            {!participation || participation.by_event.length === 0 ? (
              <Empty>No events recorded.</Empty>
            ) : (
              <div className="table-wrap">
                <table className="table-flat">
                  <thead>
                    <tr>
                      <th>Event</th>
                      <th style={{ width: 74 }}>Reg.</th>
                      <th style={{ width: 74 }}>Arrived</th>
                      <th style={{ width: 84 }}>Turnout</th>
                    </tr>
                  </thead>
                  <tbody>
                    {participation.by_event.map((row) => (
                      <tr key={row.event_id}>
                        <td>
                          <b>{row.title}</b>
                          <br />
                          <span className="small-muted">{formatDate(row.event_date)}</span>
                        </td>
                        <td>{row.registrations}</td>
                        <td>{row.checked_in}</td>
                        <td>
                          <b style={{
                            color: row.attendance_rate >= 50 ? SEMANTIC.ok : SEMANTIC.warn,
                          }}>
                            {row.attendance_rate}%
                          </b>
                        </td>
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

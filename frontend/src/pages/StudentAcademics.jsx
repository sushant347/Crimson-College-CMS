/**
 * StudentAcademics — the student's academic dashboard.
 *
 * Three sections:
 *
 *   1. Performance visualisation — Chart.js fed directly by the pre-aggregated
 *      series from GET /academics/attendance/student/{id} and
 *      GET /academics/results/student/{id}. Nothing is aggregated in the
 *      browser; the backend already grouped it in SQL.
 *
 *   3. Assignments feed — a flat list ordered by due date.
 *
 * Chart styling: every animation is off (`animation: false`, plus
 * `animations: { colors: false, x: false, y: false }` and
 * `hover.animationDuration: 0`), tooltips have `animation: false` and square
 * corners, lines use `tension: 0` for hard segments, and the palette is
 * crimson-on-white only. Nothing pulses, fades, grows or eases.
 */
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
} from 'chart.js'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Bar, Line } from 'react-chartjs-2'
import { errorMessage } from '../api/client'
import { assignmentApi, attendanceApi, reportApi, resultApi } from '../api/endpoints'
import { Alert, Card, Empty, Loader, PageHead, ProgressBar, Stat } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { daysUntil, formatDate } from '../utils/format'
import { BRAND, SEMANTIC, seriesColour } from '../utils/palette'
import { readBlobError, saveBlob } from '../utils/download'

ChartJS.register(
  CategoryScale, LinearScale, BarElement, PointElement, LineElement,
  Filler, Tooltip, Legend,
)

const CRIMSON = BRAND.crimson
const INK = BRAND.ink
const GRID = BRAND.grid
const MUTED = BRAND.muted

/**
 * Base Chart.js options with every motion path switched off.
 * Reused by both chart types so the flat look cannot drift between them.
 */
const FLAT_CHART_OPTIONS = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  animations: { colors: false, x: false, y: false },
  transitions: { active: { animation: { duration: 0 } } },
  hover: { animationDuration: 0, mode: 'index', intersect: false },
  elements: {
    line: { tension: 0, borderJoinStyle: 'miter', capBezierPoints: false },
    point: { radius: 3, hoverRadius: 4, borderWidth: 1 },
    bar: { borderWidth: 0, borderRadius: 0 },
  },
  plugins: {
    legend: {
      display: false,
      labels: { boxWidth: 10, font: { size: 11 }, color: INK, usePointStyle: false },
    },
    tooltip: {
      enabled: true,
      animation: false,
      backgroundColor: CRIMSON,
      titleColor: '#FFFFFF',
      bodyColor: '#FFFFFF',
      cornerRadius: 0,
      borderColor: CRIMSON,
      borderWidth: 1,
      displayColors: false,
      padding: 8,
      titleFont: { size: 11, weight: 'bold' },
      bodyFont: { size: 11 },
    },
  },
  scales: {
    x: {
      grid: { display: false, drawBorder: true, borderColor: GRID },
      ticks: { font: { size: 10 }, color: MUTED, maxRotation: 0, autoSkipPadding: 12 },
    },
    y: {
      beginAtZero: true,
      grid: { color: GRID, drawBorder: false, tickLength: 0 },
      border: { display: false, dash: [] },
      ticks: { font: { size: 10 }, color: MUTED, precision: 0 },
    },
  },
}

/** Percentage axis capped at 100 with a dashed reference line drawn by plugin. */
function percentOptions(threshold) {
  return {
    ...FLAT_CHART_OPTIONS,
    scales: {
      ...FLAT_CHART_OPTIONS.scales,
      y: { ...FLAT_CHART_OPTIONS.scales.y, max: 100, ticks: { ...FLAT_CHART_OPTIONS.scales.y.ticks, stepSize: 25 } },
    },
    plugins: {
      ...FLAT_CHART_OPTIONS.plugins,
      tooltip: {
        ...FLAT_CHART_OPTIONS.plugins.tooltip,
        callbacks: { label: (context) => `${context.parsed.y}%  (threshold ${threshold}%)` },
      },
    },
  }
}

/**
 * Draws the attendance-eligibility threshold as a hard dashed rule.
 * Implemented as a Chart.js plugin so it scales with the axis.
 */
function thresholdPlugin(threshold) {
  return {
    id: 'flatThreshold',
    afterDatasetsDraw(chart) {
      const { ctx, chartArea, scales } = chart
      if (!scales.y) return
      const y = scales.y.getPixelForValue(threshold)
      if (!Number.isFinite(y)) return
      ctx.save()
      ctx.beginPath()
      ctx.setLineDash([4, 3])
      ctx.lineWidth = 1
      ctx.strokeStyle = INK
      ctx.moveTo(chartArea.left, y)
      ctx.lineTo(chartArea.right, y)
      ctx.stroke()
      ctx.setLineDash([])
      ctx.fillStyle = INK
      ctx.font = '10px Arial'
      ctx.fillText(`${threshold}%`, chartArea.left + 4, y - 4)
      ctx.restore()
    },
  }
}

/* ═══════════════════════════════════════════════════════════════════════════
   MAIN COMPONENT
   ═══════════════════════════════════════════════════════════════════════════ */
export default function StudentAcademics() {
  const { profile } = useAuth()
  const studentId = profile?.student_id

  const [timeseries, setTimeseries] = useState(null)
  const [performance, setPerformance] = useState(null)
  const [assignments, setAssignments] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [pdfBusy, setPdfBusy] = useState(false)

  /** Fetch the result PDF as a blob and hand it to the browser to save. */
  const downloadPdf = async () => {
    setPdfBusy(true)
    setError('')
    try {
      const response = await reportApi.myResult()
      saveBlob(response, 'result.pdf')
    } catch (err) {
      setError(await readBlobError(err, 'Could not generate the result PDF.'))
    } finally {
      setPdfBusy(false)
    }
  }

  const load = useCallback(async () => {
    if (!studentId) {
      setError('No student profile is linked to this account.')
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      // Three independent reads, issued together rather than in sequence.
      const [attendanceRes, resultRes, assignmentRes] = await Promise.all([
        attendanceApi.timeseries(studentId),
        resultApi.performance(studentId),
        assignmentApi.list(),
      ])
      setTimeseries(attendanceRes.data)
      setPerformance(resultRes.data)
      setAssignments(assignmentRes.data)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [studentId])

  useEffect(() => { load() }, [load])

  if (loading) return <Loader label="Loading your academic record…" />

  return (
    <>
      <PageHead
        title="My academics"
        subtitle={
          timeseries
            ? `${timeseries.full_name} · ${timeseries.roll_no} · Semester ${timeseries.semester} · ${timeseries.department}`
            : 'Timetable, attendance, results and assignments'
        }
        actions={
          <button
            type="button"
            className="btn btn-outline-crimson"
            disabled={pdfBusy}
            onClick={downloadPdf}
          >
            {pdfBusy ? 'Generating…' : 'Download result PDF'}
          </button>
        }
      />

      <Alert onClose={() => setError('')}>{error}</Alert>

      <OverviewStats timeseries={timeseries} performance={performance} />
      <PerformanceCharts timeseries={timeseries} performance={performance} />
      <SubjectTable timeseries={timeseries} performance={performance} />
      <AssignmentsFeed assignments={assignments} />
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   Overview strip
   ═══════════════════════════════════════════════════════════════════════════ */
function OverviewStats({ timeseries, performance }) {
  if (!timeseries) return null
  return (
    <div className="row g-3 mb-3">
      <div className="col-6 col-lg-3">
        <Stat
          label="Overall attendance"
          value={`${timeseries.overall_percentage}%`}
          note={`${timeseries.total_present} of ${timeseries.total_classes} classes`}
        />
      </div>
      <div className="col-6 col-lg-3">
        <Stat
          label="Exam eligibility"
          value={timeseries.eligible ? 'Eligible' : 'At risk'}
          note={`Requires ${timeseries.threshold}% in every subject`}
        />
      </div>
      <div className="col-6 col-lg-3">
        <Stat
          label="Semester average"
          value={performance ? `${performance.overall_percentage}%` : '—'}
          note={performance ? `Grade ${performance.overall_grade}` : 'No results published'}
        />
      </div>
      <div className="col-6 col-lg-3">
        <Stat
          label="Subjects graded"
          value={performance?.subjects_graded ?? 0}
          note={performance?.best_subject ? `Best: ${performance.best_subject}` : ''}
        />
      </div>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   1. PERFORMANCE VISUALISATION
   ═══════════════════════════════════════════════════════════════════════════ */
function PerformanceCharts({ timeseries, performance }) {
  const [grain, setGrain] = useState('month')

  if (!timeseries) return null
  const threshold = timeseries.threshold

  // Attendance over time — the backend supplies both grains pre-aggregated.
  const series = grain === 'date' ? timeseries.by_date : timeseries.by_month
  const trendLabels = series.map((point) =>
    grain === 'date' ? formatDate(point.date).slice(0, 6) : point.period,
  )

  const trendData = {
    labels: trendLabels,
    datasets: [
      {
        label: 'Attendance %',
        data: series.map((point) => point.percentage),
        borderColor: CRIMSON,
        backgroundColor: CRIMSON,
        pointBackgroundColor: CRIMSON,
        pointBorderColor: CRIMSON,
        borderWidth: 2,
        tension: 0,
        fill: false,
        stepped: false,
      },
    ],
  }

  // Categorical: attendance percentage per subject.
  const subjectData = {
    labels: timeseries.by_subject.map((subject) => subject.subject_code),
    datasets: [
      {
        label: 'Attendance %',
        data: timeseries.by_subject.map((subject) => subject.percentage),
        // One hue per subject, from the shared categorical scale — so a
        // subject keeps its colour across every chart in the system. A subject
        // below the threshold is drawn in amber instead, because "you are at
        // risk here" outranks "this is CMP202".
        backgroundColor: timeseries.by_subject.map((subject, index) =>
          subject.below_threshold ? SEMANTIC.warn : seriesColour(index),
        ),
        borderWidth: 0,
        barPercentage: 0.62,
        categoryPercentage: 0.72,
      },
    ],
  }

  // Result trend across exam types.
  const examData = performance && performance.by_exam_type.length > 0
    ? {
        labels: performance.by_exam_type.map((point) => point.label),
        datasets: [
          {
            label: 'Average %',
            data: performance.by_exam_type.map((point) => point.value),
            borderColor: CRIMSON,
            backgroundColor: CRIMSON,
            pointBackgroundColor: CRIMSON,
            borderWidth: 2,
            tension: 0,
            fill: false,
          },
        ],
      }
    : null

  // Per-subject result percentage.
  const subjectMarksData = performance && performance.by_subject.length > 0
    ? {
        labels: performance.by_subject.map((subject) => subject.subject_code),
        datasets: [
          {
            label: 'Result %',
            data: performance.by_subject.map((subject) => subject.percentage),
            // Same scale, same order — a subject is the same colour here as on
            // the attendance chart above it.
            backgroundColor: performance.by_subject.map((_, index) => seriesColour(index)),
            borderWidth: 0,
            barPercentage: 0.62,
            categoryPercentage: 0.72,
          },
        ],
      }
    : null

  const percentOpts = percentOptions(threshold)

  return (
    <div className="row g-3 mb-3">
      <div className="col-lg-7">
        <Card
          title="Attendance over time"
          actions={
            <span className="flat-toggle">
              <button
                type="button"
                className={grain === 'month' ? 'on' : ''}
                onClick={() => setGrain('month')}
              >
                Monthly
              </button>
              <button
                type="button"
                className={grain === 'date' ? 'on' : ''}
                onClick={() => setGrain('date')}
              >
                Daily
              </button>
            </span>
          }
        >
          {series.length === 0 ? (
            <Empty>No attendance has been recorded yet.</Empty>
          ) : (
            <div className="chart-box">
              <Line data={trendData} options={percentOpts} plugins={[thresholdPlugin(threshold)]} />
            </div>
          )}
          <div className="small-muted mt-2">
            {timeseries.total_present} present · {timeseries.total_absent} absent
            {timeseries.date_from && timeseries.date_to
              ? ` · ${formatDate(timeseries.date_from)} to ${formatDate(timeseries.date_to)}`
              : ''}
          </div>
        </Card>
      </div>

      <div className="col-lg-5">
        <Card title="Attendance by subject">
          {timeseries.by_subject.length === 0 ? (
            <Empty>No attendance has been recorded yet.</Empty>
          ) : (
            <div className="chart-box">
              <Bar data={subjectData} options={percentOpts} plugins={[thresholdPlugin(threshold)]} />
            </div>
          )}
          <div className="small-muted mt-2">
            Each subject has its own colour. Any bar in{' '}
            <b style={{ color: SEMANTIC.warn }}>amber</b> is below the{' '}
            {threshold}% eligibility threshold.
          </div>
        </Card>
      </div>

      <div className="col-lg-5">
        <Card title="Result trend by exam">
          {examData ? (
            <div className="chart-box">
              <Line data={examData} options={percentOpts} />
            </div>
          ) : (
            <Empty>No results have been published yet.</Empty>
          )}
        </Card>
      </div>

      <div className="col-lg-7">
        <Card title="Result by subject">
          {subjectMarksData ? (
            <div className="chart-box">
              <Bar data={subjectMarksData} options={percentOpts} />
            </div>
          ) : (
            <Empty>No results have been published yet.</Empty>
          )}
        </Card>
      </div>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   Subject-level detail table
   ═══════════════════════════════════════════════════════════════════════════ */
function SubjectTable({ timeseries, performance }) {
  if (!timeseries || timeseries.by_subject.length === 0) return null

  const gradeFor = (code) =>
    performance?.by_subject.find((subject) => subject.subject_code === code)

  return (
    <Card title="Subject breakdown" className="mb-3">
      <div className="table-wrap">
        <table className="table-flat">
          <thead>
            <tr>
              <th>Subject</th>
              <th style={{ width: 78 }}>Held</th>
              <th style={{ width: 78 }}>Present</th>
              <th style={{ width: 190 }}>Attendance</th>
              <th style={{ width: 130 }}>Marks</th>
              <th style={{ width: 78 }}>Grade</th>
            </tr>
          </thead>
          <tbody>
            {timeseries.by_subject.map((subject) => {
              const graded = gradeFor(subject.subject_code)
              return (
                <tr key={subject.subject_id}>
                  <td>
                    <b>{subject.subject_code}</b>
                    <br />
                    <span className="small-muted">{subject.subject_name}</span>
                  </td>
                  <td>{subject.total_classes}</td>
                  <td>{subject.attended}</td>
                  <td>
                    <div className="d-flex align-items-center gap-2">
                      <ProgressBar percent={subject.percentage} />
                      <span style={{ minWidth: 48 }}>{subject.percentage}%</span>
                    </div>
                    {subject.below_threshold && (
                      <span className="pill pill-warn mt-1">
                        Below {timeseries.threshold}%
                      </span>
                    )}
                  </td>
                  <td>
                    {graded
                      ? `${graded.obtained} / ${graded.total}`
                      : <span className="small-muted">Not published</span>}
                  </td>
                  <td>
                    {graded ? <span className="pill pill-outline">{graded.grade}</span> : '—'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   3. ASSIGNMENTS FEED
   ═══════════════════════════════════════════════════════════════════════════ */
function AssignmentsFeed({ assignments }) {
  // The API already returns due_date ascending; sort defensively anyway.
  const ordered = useMemo(
    () => [...assignments].sort((a, b) => new Date(a.due_date) - new Date(b.due_date)),
    [assignments],
  )
  const today = new Date().setHours(0, 0, 0, 0)

  return (
    <Card title={`Assignments (${ordered.length})`}>
      {ordered.length === 0 ? (
        <Empty>No assignments have been posted for your subjects.</Empty>
      ) : (
        <div className="table-wrap">
          <table className="table-flat">
            <thead>
              <tr>
                <th style={{ width: 110 }}>Subject</th>
                <th>Assignment</th>
                <th style={{ width: 130 }}>Due date</th>
                <th style={{ width: 120 }}>Status</th>
                <th style={{ width: 120 }}>File</th>
              </tr>
            </thead>
            <tbody>
              {ordered.map((assignment) => {
                const overdue = new Date(assignment.due_date).setHours(0, 0, 0, 0) < today
                return (
                  <tr key={assignment.assignment_id}>
                    <td><b>{assignment.subject?.code || '—'}</b></td>
                    <td>
                      {assignment.title}
                      {assignment.description && (
                        <>
                          <br />
                          <span className="small-muted">{assignment.description}</span>
                        </>
                      )}
                    </td>
                    <td>{formatDate(assignment.due_date)}</td>
                    <td>
                      <span className={overdue ? 'pill pill-muted' : 'pill pill-crimson'}>
                        {daysUntil(assignment.due_date)}
                      </span>
                    </td>
                    <td>
                      {assignment.file_url ? (
                        <a
                          className="btn btn-outline-crimson btn-sm-flat"
                          href={assignment.file_url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          Open
                        </a>
                      ) : (
                        <span className="small-muted">—</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

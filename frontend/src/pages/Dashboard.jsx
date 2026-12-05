/** Role router — renders the dashboard matching the signed-in user's role. */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { analyticsApi, eventApi } from '../api/endpoints'
import { BarChart, DoughnutChart, LineChart } from '../components/Charts'
import { Alert, Card, Empty, Loader, PageHead, ProgressBar, Stat } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { formatDate } from '../utils/format'

/**
 * Staff dashboards.
 *
 * Students do not land here at all — App.jsx routes them to StudentDashboard,
 * which is built from a different set of components entirely. The two audiences
 * are asking different questions: staff want institutional health, a student
 * wants to know what to do today. Sharing one layout served neither well.
 */
export default function Dashboard() {
  const { role } = useAuth()
  if (role === 'Teacher') return <TeacherDashboard />
  if (role === 'Faculty') return <FacultyOverview />
  return <AdminOverview />
}

/* ────────────────────────────────────────────────────────────── TEACHER ── */
function TeacherDashboard() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    analyticsApi.teacher().then((r) => setData(r.data)).catch((e) => setError(errorMessage(e)))
  }, [])

  if (error) return <Alert>{error}</Alert>
  if (!data) return <Loader />

  return (
    <>
      <PageHead title="Teacher dashboard" subtitle="Your subjects, classes and students" />

      <div className="row g-3 mb-3">
        <div className="col-6 col-lg-3"><Stat label="My subjects" value={data.total_subjects} /></div>
        <div className="col-6 col-lg-3"><Stat label="Students" value={data.total_students}
              note="In the semesters you teach" /></div>
        <div className="col-6 col-lg-3"><Stat label="Assignments posted" value={data.assignments_posted} /></div>
        <div className="col-6 col-lg-3"><Stat label="Marked today" value={data.classes_marked_today}
              note="Subjects with attendance today" /></div>
      </div>

      <div className="row g-3">
        <div className="col-lg-8">
          <Card title="Class attendance rate by subject (%)">
            <BarChart points={data.attendance_by_subject} label="Attendance %" max={100} />
          </Card>
        </div>
        <div className="col-lg-4">
          <Card title="Quick actions">
            <div className="d-grid gap-2">
              <Link className="btn btn-crimson" to="/academics/entry">Mark attendance</Link>
              <Link className="btn btn-outline-crimson" to="/academics/entry">Enter marks</Link>
              <Link className="btn btn-outline-crimson" to="/assignments">Post an assignment</Link>
              <Link className="btn btn-ghost" to="/verify">Verify a QR code</Link>
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}

/* ──────────────────────────────────────────────────────── ADMIN/FACULTY ── */
function AdminOverview() {
  const [data, setData] = useState(null)
  const [events, setEvents] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([analyticsApi.admin(), eventApi.list({ upcoming_only: true })])
      .then(([d, e]) => { setData(d.data); setEvents(e.data.slice(0, 5)) })
      .catch((err) => setError(errorMessage(err)))
  }, [])

  if (error) return <Alert>{error}</Alert>
  if (!data) return <Loader />

  const resolutionRate = data.open_complaints + data.resolved_complaints > 0
    ? Math.round(data.resolved_complaints / (data.open_complaints + data.resolved_complaints) * 100)
    : 0

  return (
    <>
      <PageHead title="Administrative dashboard"
                subtitle="System-wide metrics across every campus service"
                actions={
                  <Link className="btn btn-crimson" to="/analytics">
                    Open analytics dashboard
                  </Link>
                } />

      <div className="row g-3 mb-3">
        <div className="col-6 col-lg-2"><Stat label="Users" value={data.total_users} /></div>
        <div className="col-6 col-lg-2"><Stat label="Students" value={data.total_students} /></div>
        <div className="col-6 col-lg-2"><Stat label="Teachers" value={data.total_teachers} /></div>
        <div className="col-6 col-lg-2"><Stat label="Subjects" value={data.total_subjects} /></div>
        <div className="col-6 col-lg-2"><Stat label="Open complaints" value={data.open_complaints} /></div>
        <div className="col-6 col-lg-2"><Stat label="Lost & found open" value={data.lost_found_open} /></div>
      </div>

      <div className="row g-3 mb-3">
        <div className="col-lg-4">
          <Card title="Complaints by status"><DoughnutChart points={data.complaints_by_status} /></Card>
        </div>
        <div className="col-lg-4">
          <Card title="Complaints by category"><DoughnutChart points={data.complaints_by_category} /></Card>
        </div>
        <div className="col-lg-4">
          <Card title="Complaint resolution">
            <div className="stat-value mb-2">{resolutionRate}%</div>
            <ProgressBar percent={resolutionRate} />
            <div className="small-muted mt-2">
              {data.resolved_complaints} resolved · {data.open_complaints} outstanding
            </div>
          </Card>
        </div>
      </div>

      <div className="row g-3 mb-3">
        <div className="col-lg-7">
          <Card title="Average attendance by subject (%)">
            <BarChart points={data.attendance_by_subject} label="Attendance %" max={100} />
          </Card>
        </div>
        <div className="col-lg-5">
          <Card title="Event participation">
            <BarChart points={data.event_participation} label="Registrations" />
          </Card>
        </div>
      </div>

      <div className="row g-3">
        <div className="col-lg-7">
          <Card title="Event registrations over time">
            <LineChart points={data.registrations_trend} label="Registrations" />
          </Card>
        </div>
        <div className="col-lg-5">
          <Card title="Upcoming events"
                actions={<Link className="small-muted" to="/events">Manage</Link>}>
            {events.length === 0 ? <Empty>No upcoming events.</Empty> : (
              <div className="table-wrap">
                <table className="table-flat">
                  <thead><tr><th>Event</th><th>Date</th><th>Seats</th></tr></thead>
                  <tbody>
                    {events.map((e) => (
                      <tr key={e.event_id}>
                        <td>{e.title}</td>
                        <td>{formatDate(e.event_date)}</td>
                        <td>{e.seats_taken}/{e.capacity}</td>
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

function FacultyOverview() {
  const [data, setData] = useState(null)
  const [events, setEvents] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([analyticsApi.faculty(), eventApi.list({ upcoming_only: true })])
      .then(([d, e]) => { setData(d.data); setEvents(e.data.slice(0, 5)) })
      .catch((err) => setError(errorMessage(err)))
  }, [])

  if (error) return <Alert>{error}</Alert>
  if (!data) return <Loader />

  const resolutionRate = data.open_complaints + data.resolved_complaints > 0
    ? Math.round(data.resolved_complaints / (data.open_complaints + data.resolved_complaints) * 100)
    : 0

  return (
    <>
      <PageHead title="Faculty dashboard" subtitle="Department-scoped metrics" />

      <div className="row g-3 mb-3">
        <div className="col-6 col-lg-2"><Stat label="Users" value={data.total_users} /></div>
        <div className="col-6 col-lg-2"><Stat label="Students" value={data.total_students} /></div>
        <div className="col-6 col-lg-2"><Stat label="Teachers" value={data.total_teachers} /></div>
        <div className="col-6 col-lg-2"><Stat label="Subjects" value={data.total_subjects} /></div>
        <div className="col-6 col-lg-2"><Stat label="Open complaints" value={data.open_complaints} /></div>
        <div className="col-6 col-lg-2"><Stat label="Lost & found open" value={data.lost_found_open} /></div>
      </div>

      <div className="row g-3 mb-3">
        <div className="col-lg-4">
          <Card title="Complaints by status"><DoughnutChart points={data.complaints_by_status} /></Card>
        </div>
        <div className="col-lg-4">
          <Card title="Complaints by category"><DoughnutChart points={data.complaints_by_category} /></Card>
        </div>
        <div className="col-lg-4">
          <Card title="Complaint resolution">
            <div className="stat-value mb-2">{resolutionRate}%</div>
            <ProgressBar percent={resolutionRate} />
            <div className="small-muted mt-2">
              {data.resolved_complaints} resolved · {data.open_complaints} outstanding
            </div>
          </Card>
        </div>
      </div>

      <div className="row g-3 mb-3">
        <div className="col-lg-7">
          <Card title="Average attendance by subject (%)">
            <BarChart points={data.attendance_by_subject} label="Attendance %" max={100} />
          </Card>
        </div>
        <div className="col-lg-5">
          <Card title="Event participation">
            <BarChart points={data.event_participation} label="Registrations" />
          </Card>
        </div>
      </div>

      <div className="row g-3">
        <div className="col-lg-7">
          <Card title="Event registrations over time">
            <LineChart points={data.registrations_trend} label="Registrations" />
          </Card>
        </div>
        <div className="col-lg-5">
          <Card title="Upcoming events"
                actions={<Link className="small-muted" to="/events">Manage</Link>}>
            {events.length === 0 ? <Empty>No upcoming events.</Empty> : (
              <div className="table-wrap">
                <table className="table-flat">
                  <thead><tr><th>Event</th><th>Date</th><th>Seats</th></tr></thead>
                  <tbody>
                    {events.map((e) => (
                      <tr key={e.event_id}>
                        <td>{e.title}</td>
                        <td>{formatDate(e.event_date)}</td>
                        <td>{e.seats_taken}/{e.capacity}</td>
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

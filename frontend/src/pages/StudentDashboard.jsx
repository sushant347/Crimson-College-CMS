/**
 * StudentDashboard — the student's home screen.
 *
 * Deliberately not built from the same parts as the staff dashboards.
 *
 * A staff dashboard answers *"how is the institution doing?"* — a grid of
 * equal-weight metrics, because no single figure outranks the others. A student
 * is asking something else entirely: *"am I in trouble, and what do I do
 * today?"* So this screen is ordered by **urgency**, not by category:
 *
 *   1. Exam eligibility — the one fact with real consequences attached
 *   2. Today — where they need to be, next class marked
 *   3. Attendance per subject — with the headroom spelled out in classes
 *   4. What is due — ordered by deadline, overdue first
 *   5. Everything else, compressed into links
 *
 * The headroom figures ("you can miss 3 more classes") come from the backend,
 * where the arithmetic is unit-tested. A dashboard should not be deciding
 * anyone's exam eligibility with floating-point maths in a browser.
 *
 * UI rules unchanged: crimson on white, `border-radius: 0`, flat borders, and
 * zero shadows, gradients, transitions or animations.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import {
  assignmentApi, attendanceApi, complaintApi, eventApi, noticeApi, scheduleApi,
} from '../api/endpoints'
import { Alert, Loader } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { DAYS, formatDate, formatDateTime } from '../utils/format'

/** Parse "10:15 - 11:15" into minutes past midnight, for ordering and "now". */
function slotStartMinutes(timeSlot) {
  const match = /^(\d{1,2}):(\d{2})/.exec((timeSlot || '').trim())
  if (!match) return Number.MAX_SAFE_INTEGER
  return Number(match[1]) * 60 + Number(match[2])
}

function slotEndMinutes(timeSlot) {
  const match = /-\s*(\d{1,2}):(\d{2})/.exec(timeSlot || '')
  if (!match) return slotStartMinutes(timeSlot) + 60
  return Number(match[1]) * 60 + Number(match[2])
}

function greetingFor(date) {
  const hour = date.getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

/** Whole days from today; negative means overdue. */
function daysFromToday(dateValue) {
  const target = new Date(dateValue)
  target.setHours(0, 0, 0, 0)
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return Math.round((target - today) / 86400000)
}

/* ═══════════════════════════════════════════════════════════════════════════
   1. ELIGIBILITY VERDICT
   ═══════════════════════════════════════════════════════════════════════════ */
function EligibilityVerdict({ timeseries }) {
  if (!timeseries || timeseries.total_classes === 0) {
    return (
      <div className="verdict-panel is-empty">
        <div className="verdict-main">
          <div className="verdict-headline">No attendance recorded yet</div>
          <div className="verdict-detail">
            Once your teachers start marking registers, your exam eligibility
            will be tracked here.
          </div>
        </div>
      </div>
    )
  }

  const atRisk = timeseries.by_subject.filter((s) => s.below_threshold)
  const safe = atRisk.length === 0

  return (
    <div className={`verdict-panel ${safe ? 'is-safe' : 'is-risk'}`}>
      <div className="verdict-main">
        <div className="verdict-headline">
          {safe ? 'Eligible to sit examinations' : `At risk in ${atRisk.length} subject${atRisk.length === 1 ? '' : 's'}`}
        </div>
        <div className="verdict-detail">
          {safe ? (
            <>
              Every subject is at or above the {timeseries.threshold}% attendance
              requirement. Keep it that way.
            </>
          ) : (
            <>
              {atRisk.map((s) => s.subject_code).join(', ')}{' '}
              {atRisk.length === 1 ? 'is' : 'are'} below the{' '}
              {timeseries.threshold}% requirement. Students below the line may not
              be permitted to sit the semester examination.
            </>
          )}
        </div>
      </div>

      <div className="verdict-figure">
        <div className="vf-number">{timeseries.overall_percentage}%</div>
        <div className="vf-label">
          Overall<br />
          {timeseries.total_present} of {timeseries.total_classes}
        </div>
      </div>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   2. TODAY
   ═══════════════════════════════════════════════════════════════════════════ */
function TodaySchedule({ slots }) {
  const now = new Date()
  const todayName = DAYS[now.getDay()]
  const nowMinutes = now.getHours() * 60 + now.getMinutes()

  const todaysClasses = useMemo(
    () => slots
      .filter((slot) => slot.day_of_week === todayName)
      .sort((a, b) => slotStartMinutes(a.time_slot) - slotStartMinutes(b.time_slot)),
    [slots, todayName],
  )

  if (todaysClasses.length === 0) {
    return (
      <div className="stu-empty">
        No classes scheduled for {todayName}. Enjoy the day.
      </div>
    )
  }

  // The first class that has not finished is "next"; anything earlier is done.
  const nextIndex = todaysClasses.findIndex(
    (slot) => slotEndMinutes(slot.time_slot) > nowMinutes,
  )

  return (
    <ul className="stu-timeline">
      {todaysClasses.map((slot, index) => {
        const started = slotStartMinutes(slot.time_slot) <= nowMinutes
        const ended = slotEndMinutes(slot.time_slot) <= nowMinutes
        const isNow = started && !ended
        const isNext = index === nextIndex && !started

        return (
          <li
            key={slot.schedule_id}
            className={[
              isNow || isNext ? 'tl-now' : '',
              ended ? 'tl-done' : '',
            ].filter(Boolean).join(' ')}
          >
            <span className="tl-time">{slot.time_slot.split('-')[0].trim()}</span>
            <div className="tl-body">
              <span className="tl-code">{slot.subject?.code}</span>
              {isNow && <span className="tl-badge">NOW</span>}
              {isNext && <span className="tl-badge">NEXT</span>}
              <div className="tl-name">{slot.subject?.name}</div>
              <div className="tl-meta">
                {slot.time_slot} · {slot.room}
                {slot.subject?.teacher
                  ? ` · ${slot.subject.teacher.full_name || slot.subject.teacher.email.split('@')[0]}`
                  : ''}
              </div>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   3. ATTENDANCE, WITH THE HEADROOM SPELLED OUT
   ═══════════════════════════════════════════════════════════════════════════ */
function SubjectAttendance({ timeseries }) {
  if (!timeseries || timeseries.by_subject.length === 0) {
    return <div className="stu-empty">No attendance has been recorded yet.</div>
  }

  // Worst first: the subject needing attention should not be scrolled to.
  const ordered = [...timeseries.by_subject].sort((a, b) => a.percentage - b.percentage)

  return (
    <>
      {ordered.map((subject) => {
        const risk = subject.below_threshold
        return (
          <div key={subject.subject_id} className={`stu-subject ${risk ? 'at-risk' : ''}`}>
            <div className="stu-subject-head">
              <span>
                <span className="ss-code">{subject.subject_code}</span>{' '}
                <span className="ss-name">{subject.subject_name}</span>
              </span>
              <span className={`ss-pct ${risk ? 'risk' : 'ok'}`}>{subject.percentage}%</span>
            </div>

            <div className="ss-meter">
              <div
                className={`ss-fill ${risk ? 'risk' : ''}`}
                style={{ width: `${Math.min(subject.percentage, 100)}%` }}
              />
              {/* The threshold drawn on the meter, so the line is visible
                  rather than something the student has to remember. */}
              <div className="ss-line" style={{ left: `${timeseries.threshold}%` }}
                   title={`${timeseries.threshold}% requirement`} />
            </div>

            <div className={`ss-note ${risk ? 'risk' : ''}`}>{subject.note}</div>
            <div className="tl-meta">
              {subject.attended} attended of {subject.total_classes} held
            </div>
          </div>
        )
      })}
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   4. DEADLINES
   ═══════════════════════════════════════════════════════════════════════════ */
function Deadlines({ assignments }) {
  const upcoming = useMemo(() => {
    return [...assignments]
      .map((a) => ({ ...a, days: daysFromToday(a.due_date) }))
      // Anything more than a fortnight out is not yet actionable.
      .filter((a) => a.days <= 14)
      .sort((a, b) => a.days - b.days)
      .slice(0, 6)
  }, [assignments])

  if (upcoming.length === 0) {
    return <div className="stu-empty">Nothing due in the next two weeks.</div>
  }

  return (
    <>
      {upcoming.map((item) => {
        const overdue = item.days < 0
        const soon = item.days >= 0 && item.days <= 3
        return (
          <div
            key={item.assignment_id}
            className={`stu-deadline ${overdue ? 'due-overdue' : soon ? 'due-soon' : ''}`}
          >
            <div className="dl-when">
              <div className="dl-number">{Math.abs(item.days)}</div>
              <div className="dl-unit">
                {overdue
                  ? (item.days === -1 ? 'day late' : 'days late')
                  : item.days === 0 ? 'today' : item.days === 1 ? 'day' : 'days'}
              </div>
            </div>
            <div className="dl-body">
              <div className="dl-title">{item.title}</div>
              <div className="dl-meta">
                {item.subject?.code} · due {formatDate(item.due_date)}
                {overdue ? ' · overdue' : ''}
              </div>
            </div>
            {item.file_url && (
              <a
                className="btn btn-outline-crimson btn-sm-flat"
                href={item.file_url}
                target="_blank"
                rel="noreferrer"
              >
                Open
              </a>
            )}
          </div>
        )
      })}
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   MAIN
   ═══════════════════════════════════════════════════════════════════════════ */
export default function StudentDashboard() {
  // `authLoading` matters: the profile arrives asynchronously, so on the first
  // render it is always null. Without this check the screen briefly shows "no
  // student profile is linked to this account" on every single page load —
  // alarming, and untrue.
  const { profile, loading: authLoading } = useAuth()
  const studentId = profile?.student_id

  const [timeseries, setTimeseries] = useState(null)
  const [slots, setSlots] = useState([])
  const [assignments, setAssignments] = useState([])
  const [notices, setNotices] = useState([])
  const [complaints, setComplaints] = useState([])
  const [registrations, setRegistrations] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    // Still resolving the session — wait rather than reporting a missing
    // profile that has simply not arrived yet.
    if (authLoading) return

    if (!studentId) {
      setError('No student profile is linked to this account.')
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      // Issued together rather than in sequence — six round trips one after
      // another would be visible as a stagger on a slow connection.
      const [ts, schedule, assignmentList, noticeList, complaintList, regs] =
        await Promise.all([
          attendanceApi.timeseries(studentId),
          scheduleApi.list(),
          assignmentApi.list(),
          noticeApi.list({ limit: 4 }),
          complaintApi.list(),
          eventApi.myRegistrations(),
        ])
      setTimeseries(ts.data)
      setSlots(schedule.data)
      setAssignments(assignmentList.data)
      setNotices(noticeList.data)
      setComplaints(complaintList.data)
      setRegistrations(regs.data)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [studentId, authLoading])

  useEffect(() => { load() }, [load])

  if (authLoading || loading) return <Loader label="Loading your dashboard…" />

  const now = new Date()
  const openComplaints = complaints.filter((c) => c.status !== 'Resolved').length
  const upcomingEvents = registrations.filter(
    (r) => r.event && new Date(r.event.event_date) >= now,
  ).length
  const firstName = (profile?.full_name || '').split(' ')[0] || 'there'

  return (
    <>
      <header className="stu-greeting">
        <h1>{greetingFor(now)}, {firstName}</h1>
        <div className="stu-sub">
          <span className="stu-roll">{profile?.roll_no}</span>
          Semester {profile?.semester} · {profile?.department} ·{' '}
          {now.toLocaleDateString('en-GB', {
            weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
          })}
        </div>
      </header>

      <Alert onClose={() => setError('')}>{error}</Alert>

      {/* 1 — the one fact with consequences attached */}
      <EligibilityVerdict timeseries={timeseries} />

      <div className="row g-4">
        <div className="col-lg-6">
          {/* 2 — where to be */}
          <div className="stu-section">
            <span>Today</span>
            <span className="stu-section-note">
              {now.toLocaleDateString('en-GB', { weekday: 'long' })}
            </span>
          </div>
          <TodaySchedule slots={slots} />

          {/* 4 — what is due */}
          <div className="stu-section">
            <span>Due soon</span>
            <Link className="stu-section-note" to="/assignments">All assignments</Link>
          </div>
          <Deadlines assignments={assignments} />
        </div>

        <div className="col-lg-6">
          {/* 3 — how much room is left */}
          <div className="stu-section">
            <span>Attendance by subject</span>
            <Link className="stu-section-note" to="/academics">Charts and results</Link>
          </div>
          <SubjectAttendance timeseries={timeseries} />
        </div>
      </div>

      {/* 5 — everything else, compressed */}
      <div className="stu-section">
        <span>Elsewhere</span>
      </div>
      <div className="stu-tiles">
        <Link className="stu-tile" to="/complaints">
          <div className="st-value">{openComplaints}</div>
          <div className="st-label">
            Open complaint{openComplaints === 1 ? '' : 's'}
          </div>
        </Link>
        <Link className="stu-tile" to="/events">
          <div className="st-value">{upcomingEvents}</div>
          <div className="st-label">Event{upcomingEvents === 1 ? '' : 's'} you are registered for</div>
        </Link>
        <Link className="stu-tile" to="/academics">
          <div className="st-value">{timeseries?.by_subject.length ?? 0}</div>
          <div className="st-label">Subjects this semester</div>
        </Link>
        <Link className="stu-tile" to="/lost-found">
          <div className="st-value">&rarr;</div>
          <div className="st-label">Lost something? Check Lost &amp; Found</div>
        </Link>
      </div>

      {notices.length > 0 && (
        <>
          <div className="stu-section">
            <span>Notices for you</span>
            <Link className="stu-section-note" to="/notices">All notices</Link>
          </div>
          {notices.map((notice) => (
            <div
              key={notice.notice_id}
              style={{
                border: '1px solid var(--border)',
                borderLeft: notice.is_pinned
                  ? '3px solid var(--crimson)'
                  : '1px solid var(--border)',
                background: 'var(--white)',
                padding: '10px 13px',
                marginBottom: 7,
              }}
            >
              <div style={{ fontSize: 13, fontWeight: 600 }}>
                {notice.is_pinned && (
                  <span className="text-crimson" style={{ fontSize: 10.5, marginRight: 5 }}>
                    PINNED
                  </span>
                )}
                {notice.title}
              </div>
              <div className="tl-meta">{formatDateTime(notice.created_at)}</div>
            </div>
          ))}
        </>
      )}
    </>
  )
}

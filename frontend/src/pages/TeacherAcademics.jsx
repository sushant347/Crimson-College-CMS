/**
 * TeacherAcademics — attendance register and marks entry for teaching staff.
 *
 * Two sub-views behind a flat tab strip:
 *
 *   1. Attendance register — pick a subject and date, the class roster loads,
 *      each student gets a flat two-segment Present/Absent toggle, and the whole
 *      class is submitted in one request to POST /academics/attendance.
 *      Re-opening a date already marked pre-loads the existing marks, so the
 *      same screen is used to correct a mistake.
 *
 *   2. Marks entry — a flat table of number inputs, one row per student, posted
 *      to POST /academics/results. Marks are created unpublished; only a
 *      Faculty account sees the publish controls, mirroring the backend's
 *      Faculty-gated `is_published` flag.
 *
 * UI rules observed throughout: crimson on white, `border-radius: 0`, 1px solid
 * borders, and no shadow, gradient, transition or animation anywhere. The
 * global reset in theme.css nulls out Bootstrap's defaults; nothing here
 * reintroduces them.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { errorMessage } from '../api/client'
import { attendanceApi, resultApi, subjectApi, userApi } from '../api/endpoints'
import { Alert, Card, Empty, Loader, PageHead, Stat } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { EXAM_TYPES, formatDate, isoDate } from '../utils/format'

/** Default full marks per exam type, matching Pokhara University weightings. */
const DEFAULT_MAX = { 'Internal 1': 20, 'Internal 2': 20, Practical: 25, Semester: 80 }

/* ═══════════════════════════════════════════════════════════════════════════
   Flat two-segment toggle. Purely presentational and controlled.
   ═══════════════════════════════════════════════════════════════════════════ */
function AttendanceToggle({ value, onChange, disabled = false }) {
  return (
    <div className="flat-toggle" role="group" aria-label="Attendance status">
      <button
        type="button"
        disabled={disabled}
        className={value === 'Present' ? 'on' : ''}
        aria-pressed={value === 'Present'}
        onClick={() => onChange('Present')}
      >
        Present
      </button>
      <button
        type="button"
        disabled={disabled}
        className={value === 'Absent' ? 'on absent' : ''}
        aria-pressed={value === 'Absent'}
        onClick={() => onChange('Absent')}
      >
        Absent
      </button>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   Shared subject + date selector.
   ═══════════════════════════════════════════════════════════════════════════ */
function SubjectPicker({ subjects, subjectId, onSubjectChange, children }) {
  return (
    <div className="row g-2 align-items-end">
      <div className="col-md-5">
        <label className="form-label" htmlFor="teacheracademics-subject-18">Subject</label>
        <select id="teacheracademics-subject-18"
          className="form-select"
          value={subjectId}
          onChange={(event) => onSubjectChange(event.target.value)}
        >
          <option value="">Select a subject…</option>
          {subjects.map((subject) => (
            <option key={subject.subject_id} value={subject.subject_id}>
              {subject.code} — {subject.name} (Sem {subject.semester}
              {subject.department ? `, ${subject.department}` : ''})
            </option>
          ))}
        </select>
      </div>
      {children}
    </div>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   MAIN COMPONENT
   ═══════════════════════════════════════════════════════════════════════════ */
export default function TeacherAcademics() {
  const { isFaculty, isAdmin } = useAuth()
  const canPublish = isFaculty || isAdmin

  const [tab, setTab] = useState('attendance')
  const [subjects, setSubjects] = useState([])
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')

  // The subject list is role-scoped by the backend: a Teacher receives only
  // the subjects assigned to them, so no client-side filtering is needed.
  useEffect(() => {
    subjectApi
      .list()
      .then((response) => setSubjects(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  const notify = { setError, setOk }

  return (
    <>
      <PageHead
        title="Academic entry"
        subtitle="Mark attendance and record examination marks for your subjects"
      />

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      <div className="flat-tabs">
        <button
          type="button"
          className={tab === 'attendance' ? 'active' : ''}
          onClick={() => { setTab('attendance'); setError(''); setOk('') }}
        >
          Attendance register
        </button>
        <button
          type="button"
          className={tab === 'marks' ? 'active' : ''}
          onClick={() => { setTab('marks'); setError(''); setOk('') }}
        >
          Marks entry
        </button>
      </div>

      {subjects.length === 0 ? (
        <Empty>
          No subjects are assigned to your account. Ask a Faculty member to
          assign you to a subject before marking attendance.
        </Empty>
      ) : tab === 'attendance' ? (
        <AttendanceRegister subjects={subjects} {...notify} />
      ) : (
        <MarksEntry subjects={subjects} canPublish={canPublish} {...notify} />
      )}
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   1. ATTENDANCE REGISTER
   ═══════════════════════════════════════════════════════════════════════════ */
function AttendanceRegister({ subjects, setError, setOk }) {
  const [subjectId, setSubjectId] = useState('')
  const [date, setDate] = useState(isoDate())
  const [roster, setRoster] = useState([])
  const [marks, setMarks] = useState({})
  const [alreadyMarked, setAlreadyMarked] = useState(false)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)

  const selected = useMemo(
    () => subjects.find((subject) => String(subject.subject_id) === String(subjectId)),
    [subjects, subjectId],
  )

  /**
   * Load the roster for the selected subject's semester, then overlay any
   * attendance already recorded for this subject on this date so the register
   * opens in its current state rather than blank.
   */
  const loadRoster = useCallback(async () => {
    if (!subjectId || !selected) {
      setRoster([])
      setMarks({})
      return
    }
    setLoading(true)
    setError('')
    try {
      const [studentsResponse, existingResponse] = await Promise.all([
        userApi.students({
          semester: selected.semester,
          ...(selected.department ? { department: selected.department } : {}),
        }),
        attendanceApi.list({ subject_id: subjectId, date_from: date, date_to: date }),
      ])

      const students = studentsResponse.data
      const existing = existingResponse.data

      const seeded = {}
      students.forEach((student) => { seeded[student.student_id] = 'Present' })
      existing.forEach((record) => { seeded[record.student_id] = record.status })

      setRoster(students)
      setMarks(seeded)
      setAlreadyMarked(existing.length > 0)
    } catch (err) {
      setError(errorMessage(err))
      setRoster([])
    } finally {
      setLoading(false)
    }
  }, [subjectId, selected, date, setError])

  useEffect(() => { loadRoster() }, [loadRoster])

  const setAll = (status) => {
    const next = {}
    roster.forEach((student) => { next[student.student_id] = status })
    setMarks(next)
  }

  const submit = async () => {
    setSaving(true)
    setError('')
    setOk('')
    try {
      const { data } = await attendanceApi.mark({
        subject_id: Number(subjectId),
        date,
        records: roster.map((student) => ({
          student_id: student.student_id,
          status: marks[student.student_id] || 'Present',
        })),
      })
      setOk(data.detail)
      setAlreadyMarked(true)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const presentCount = roster.filter(
    (student) => (marks[student.student_id] || 'Present') === 'Present',
  ).length
  const absentCount = roster.length - presentCount
  const isFuture = date > isoDate()

  return (
    <>
      <Card title="Class selection" className="mb-3">
        <SubjectPicker
          subjects={subjects}
          subjectId={subjectId}
          onSubjectChange={setSubjectId}
        >
          <div className="col-md-3">
            <label className="form-label" htmlFor="teacheracademics-date-19">Date</label>
            <input id="teacheracademics-date-19"
              type="date"
              className="form-control"
              max={isoDate()}
              value={date}
              onChange={(event) => setDate(event.target.value)}
            />
          </div>
          <div className="col-md-4 d-flex gap-2">
            <button
              type="button"
              className="btn btn-ghost w-100"
              disabled={!roster.length}
              onClick={() => setAll('Present')}
            >
              All present
            </button>
            <button
              type="button"
              className="btn btn-ghost w-100"
              disabled={!roster.length}
              onClick={() => setAll('Absent')}
            >
              All absent
            </button>
          </div>
        </SubjectPicker>

        {isFuture && (
          <div className="alert-flat mt-3">
            Attendance cannot be recorded for a future date.
          </div>
        )}
        {alreadyMarked && !isFuture && (
          <div className="alert-flat mt-3">
            Attendance for {formatDate(date)} already exists and is loaded below.
            Saving again will overwrite it.
          </div>
        )}
      </Card>

      {!subjectId ? (
        <Empty>Choose a subject to load its class roster.</Empty>
      ) : loading ? (
        <Loader label="Loading roster…" />
      ) : roster.length === 0 ? (
        <Empty>
          No students found in semester {selected?.semester}
          {selected?.department ? ` (${selected.department})` : ''}.
        </Empty>
      ) : (
        <>
          <div className="row g-3 mb-3">
            <div className="col-4"><Stat label="On roll" value={roster.length} /></div>
            <div className="col-4">
              <Stat
                label="Present"
                value={presentCount}
                note={`${Math.round((presentCount / roster.length) * 100)}% of the class`}
              />
            </div>
            <div className="col-4"><Stat label="Absent" value={absentCount} /></div>
          </div>

          <Card
            title={`${selected?.code} · ${formatDate(date)}`}
            actions={
              <button
                type="button"
                className="btn btn-crimson btn-sm-flat"
                disabled={saving || isFuture}
                onClick={submit}
              >
                {saving ? 'Saving…' : 'Save register'}
              </button>
            }
          >
            <div className="table-wrap">
              <table className="table-flat">
                <thead>
                  <tr>
                    <th style={{ width: 56 }}>#</th>
                    <th style={{ width: 130 }}>Roll no</th>
                    <th>Name</th>
                    <th style={{ width: 96 }}>Dept</th>
                    <th style={{ width: 180 }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {roster.map((student, index) => (
                    <tr key={student.student_id}>
                      <td>{index + 1}</td>
                      <td><b>{student.roll_no}</b></td>
                      <td>{student.full_name}</td>
                      <td>{student.department}</td>
                      <td>
                        <AttendanceToggle
                          disabled={isFuture}
                          value={marks[student.student_id] || 'Present'}
                          onChange={(status) =>
                            setMarks((previous) => ({
                              ...previous,
                              [student.student_id]: status,
                            }))
                          }
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <button
              type="button"
              className="btn btn-crimson mt-3"
              disabled={saving || isFuture}
              onClick={submit}
            >
              {saving ? 'Saving…' : `Save register (${presentCount}/${roster.length} present)`}
            </button>
          </Card>
        </>
      )}
    </>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   2. MARKS ENTRY
   ═══════════════════════════════════════════════════════════════════════════ */
function MarksEntry({ subjects, canPublish, setError, setOk }) {
  const [subjectId, setSubjectId] = useState('')
  const [examType, setExamType] = useState(EXAM_TYPES[0])
  const [maxMarks, setMaxMarks] = useState(DEFAULT_MAX[EXAM_TYPES[0]])
  const [roster, setRoster] = useState([])
  const [existing, setExisting] = useState([])
  const [entry, setEntry] = useState({})
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)

  const selected = useMemo(
    () => subjects.find((subject) => String(subject.subject_id) === String(subjectId)),
    [subjects, subjectId],
  )

  // Full marks follow the exam type unless the user overrides them.
  useEffect(() => { setMaxMarks(DEFAULT_MAX[examType] ?? 100) }, [examType])

  const load = useCallback(async () => {
    if (!subjectId || !selected) {
      setRoster([])
      setExisting([])
      setEntry({})
      return
    }
    setLoading(true)
    setError('')
    try {
      const [studentsResponse, resultsResponse] = await Promise.all([
        userApi.students({
          semester: selected.semester,
          ...(selected.department ? { department: selected.department } : {}),
        }),
        resultApi.list({ subject_id: subjectId, exam_type: examType }),
      ])

      const seeded = {}
      resultsResponse.data.forEach((result) => {
        seeded[result.student_id] = String(result.marks)
      })

      setRoster(studentsResponse.data)
      setExisting(resultsResponse.data)
      setEntry(seeded)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [subjectId, selected, examType, setError])

  useEffect(() => { load() }, [load])

  const resultFor = (studentId) =>
    existing.find((result) => result.student_id === studentId)

  const invalid = (value) => {
    if (value === '' || value === undefined) return false
    const number = Number(value)
    return Number.isNaN(number) || number < 0 || number > Number(maxMarks)
  }

  const filled = Object.entries(entry).filter(([, value]) => value !== '' && value !== undefined)
  const hasInvalid = filled.some(([, value]) => invalid(value))

  const save = async () => {
    if (hasInvalid) {
      setError(`Every mark must be between 0 and ${maxMarks}.`)
      return
    }
    setSaving(true)
    setError('')
    setOk('')
    try {
      // Sequential rather than parallel: the backend upserts on a unique
      // constraint, and serialising keeps the audit trail in a sane order.
      let count = 0
      for (const [studentId, value] of filled) {
        // eslint-disable-next-line no-await-in-loop
        await resultApi.create({
          student_id: Number(studentId),
          subject_id: Number(subjectId),
          exam_type: examType,
          marks: Number(value),
          max_marks: Number(maxMarks),
        })
        count += 1
      }
      setOk(
        `${count} mark(s) saved for ${selected?.code} (${examType}). ` +
        'They stay hidden from students until a Faculty member publishes them.',
      )
      load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const publishAll = async (isPublished) => {
    setError('')
    setOk('')
    try {
      const { data } = await resultApi.publishBatch({
        subjectId: Number(subjectId),
        examType,
        isPublished,
      })
      setOk(data.detail)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const publishedCount = existing.filter((result) => result.is_published).length
  const draftCount = existing.length - publishedCount

  return (
    <>
      <Card title="Examination selection" className="mb-3">
        <SubjectPicker
          subjects={subjects}
          subjectId={subjectId}
          onSubjectChange={setSubjectId}
        >
          <div className="col-md-4">
            <label className="form-label" htmlFor="teacheracademics-exam-type-20">Exam type</label>
            <select id="teacheracademics-exam-type-20"
              className="form-select"
              value={examType}
              onChange={(event) => setExamType(event.target.value)}
            >
              {EXAM_TYPES.map((type) => (
                <option key={type} value={type}>{type}</option>
              ))}
            </select>
          </div>
          <div className="col-md-3">
            <label className="form-label" htmlFor="teacheracademics-full-marks-21">Full marks</label>
            <input id="teacheracademics-full-marks-21"
              type="number"
              min={1}
              className="form-control"
              value={maxMarks}
              onChange={(event) => setMaxMarks(event.target.value)}
            />
          </div>
        </SubjectPicker>
      </Card>

      {!subjectId ? (
        <Empty>Choose a subject and exam type to enter marks.</Empty>
      ) : loading ? (
        <Loader label="Loading marks…" />
      ) : roster.length === 0 ? (
        <Empty>No students found for this subject.</Empty>
      ) : (
        <>
          <div className="row g-3 mb-3">
            <div className="col-4"><Stat label="Entered" value={existing.length} /></div>
            <div className="col-4">
              <Stat label="Awaiting approval" value={draftCount} note="Hidden from students" />
            </div>
            <div className="col-4">
              <Stat label="Published" value={publishedCount} note="Visible to students" />
            </div>
          </div>

          <Card
            title={`${selected?.code} · ${examType} · out of ${maxMarks}`}
            actions={
              <span className="d-flex gap-1">
                {canPublish && draftCount > 0 && (
                  <button
                    type="button"
                    className="btn btn-outline-crimson btn-sm-flat"
                    onClick={() => publishAll(true)}
                  >
                    Publish all
                  </button>
                )}
                {canPublish && publishedCount > 0 && (
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm-flat"
                    onClick={() => publishAll(false)}
                  >
                    Retract all
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-crimson btn-sm-flat"
                  disabled={saving || hasInvalid || filled.length === 0}
                  onClick={save}
                >
                  {saving ? 'Saving…' : 'Save marks'}
                </button>
              </span>
            }
          >
            {!canPublish && (
              <div className="alert-flat mb-3">
                Marks you enter are stored as drafts. A Faculty member must
                publish them before students can see them.
              </div>
            )}

            <div className="table-wrap">
              <table className="table-flat">
                <thead>
                  <tr>
                    <th style={{ width: 56 }}>#</th>
                    <th style={{ width: 130 }}>Roll no</th>
                    <th>Name</th>
                    <th style={{ width: 120 }}>Marks</th>
                    <th style={{ width: 78 }}>%</th>
                    <th style={{ width: 130 }}>State</th>
                  </tr>
                </thead>
                <tbody>
                  {roster.map((student, index) => {
                    const value = entry[student.student_id] ?? ''
                    const record = resultFor(student.student_id)
                    const percentage =
                      value !== '' && !invalid(value)
                        ? Math.round((Number(value) / Number(maxMarks)) * 1000) / 10
                        : null
                    return (
                      <tr key={student.student_id}>
                        <td>{index + 1}</td>
                        <td><b>{student.roll_no}</b></td>
                        <td>{student.full_name}</td>
                        <td>
                          <input
                            type="number"
                            step="0.5"
                            min={0}
                            max={maxMarks}
                            className={`grid-input ${invalid(value) ? 'invalid' : ''}`}
                            value={value}
                            placeholder="—"
                            onChange={(event) =>
                              setEntry((previous) => ({
                                ...previous,
                                [student.student_id]: event.target.value,
                              }))
                            }
                          />
                        </td>
                        <td>{percentage === null ? '—' : `${percentage}%`}</td>
                        <td>
                          {!record ? (
                            <span className="pill pill-muted">Not entered</span>
                          ) : record.is_published ? (
                            <span className="pill pill-ok">Published</span>
                          ) : (
                            <span className="pill pill-warn">Draft</span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            {hasInvalid && (
              <div className="alert-flat mt-3">
                One or more marks fall outside the range 0–{maxMarks}.
              </div>
            )}
          </Card>
        </>
      )}
    </>
  )
}

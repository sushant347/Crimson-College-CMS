/** Weekly timetable — grid view for everyone, editing for Faculty/Admin. */
import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { scheduleApi, subjectApi, userApi } from '../api/endpoints'
import { Alert, Card, Empty, Field, Loader, Modal, PageHead, useConfirm } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { DAYS, TIME_SLOTS } from '../utils/format'

const WEEK = DAYS.slice(0, 6) // Sunday–Friday; Saturday is the campus holiday

export default function Schedule() {
  const confirm = useConfirm()
  const { isAdmin, isFaculty, isStudent, isTeacher, profile } = useAuth()
  const canEdit = isAdmin || isFaculty

  const [slots, setSlots] = useState([])
  const [subjects, setSubjects] = useState([])
  const [teachers, setTeachers] = useState([])
  const [department, setDepartment] = useState('')
  const [teacherId, setTeacherId] = useState('')
  const [semester, setSemester] = useState(isStudent ? String(profile?.semester || '') : '')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState({ semester: '', subject_id: '', day_of_week: 'Sunday', time_slot: TIME_SLOTS[0], room: '' })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      if (semester) params.semester = Number(semester)
      if (isTeacher) params.mine = true
      if (department) params.department = department
      if (teacherId) params.teacher_id = Number(teacherId)
      // load slots, subjects and authoritative teacher list
      const [s, sub, t] = await Promise.all([
        scheduleApi.list(params), subjectApi.list(), userApi.teachers(),
      ])
      setSlots(s.data)
      setSubjects(sub.data)
      // attach teachers list to component state for the select
      // (some older code derived teachers from subjects which omitted unassigned teachers)
      setTeachers && setTeachers(t.data)
      setError('')
    } catch (err) { setError(errorMessage(err)) } finally { setLoading(false) }
  }, [semester, isTeacher, department, teacherId])

  useEffect(() => { load() }, [load])

  const save = async (event) => {
    event.preventDefault()
    try {
      await scheduleApi.create({ ...form, subject_id: Number(form.subject_id) })
      setModal(false)
      setForm({ subject_id: '', day_of_week: 'Sunday', time_slot: TIME_SLOTS[0], room: '' })
      load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const remove = async (id) => {
    if (!await confirm({ title: 'Remove timetable slot', message: 'Remove this timetable slot?', confirmLabel: 'Remove' })) return
    try { await scheduleApi.remove(id); load() } catch (err) { setError(errorMessage(err)) }
  }

  const cellFor = (day, slot) =>
    slots.find((s) => s.day_of_week === day && s.time_slot === slot)

  return (
    <>
      <PageHead title="Class schedule" subtitle="Weekly timetable, Sunday to Friday"
                actions={
                  <>
                    <select className="form-select" style={{ width: 140, marginRight: 8 }}
                            value={semester} onChange={(e) => setSemester(e.target.value)}>
                      <option value="">All semesters</option>
                      {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                        <option key={n} value={n}>Semester {n}</option>
                      ))}
                    </select>
                    {(isAdmin || isFaculty) && (
                      <select className="form-select" style={{ width: 200, marginRight: 8 }}
                              value={department} onChange={(e) => setDepartment(e.target.value)}>
                        <option value="">All departments</option>
                        {Array.from(new Set(subjects.map(s => s.department).filter(Boolean))).map((d) => (
                          <option key={d} value={d}>{d}</option>
                        ))}
                      </select>
                    )}
                    {(isAdmin || isFaculty) && (
                      <select className="form-select" style={{ width: 200, marginRight: 8 }}
                              value={teacherId} onChange={(e) => setTeacherId(e.target.value)}>
                        <option value="">Select a teacher…</option>
                        {teachers
                          .filter(t => !department || t.department === department)
                          .map((t) => (
                            <option key={t.user_id} value={t.user_id}>
                              {t.full_name || t.email.split('@')[0]}
                            </option>
                          ))}
                      </select>
                    )}
                    {canEdit && (
                      <button className="btn btn-crimson" onClick={() => setModal(true)}>
                        Add slot
                      </button>
                    )}
                  </>
                } />

      <Alert onClose={() => setError('')}>{error}</Alert>

      {loading ? <Loader /> : slots.length === 0 ? (
        <Empty>No timetable entries for this selection.</Empty>
      ) : (
        <Card title="Weekly timetable">
          <div className="table-wrap">
            <table className="table-flat" style={{ minWidth: 860 }}>
              <thead>
                <tr>
                  <th style={{ width: 160 }}>Day</th>
                  {TIME_SLOTS.map((slot) => <th key={slot}>{slot}</th>)}
                </tr>
              </thead>
              <tbody>
                {WEEK.map((day) => (
                  <tr key={day}>
                    <td><b>{day}</b></td>
                    {TIME_SLOTS.map((slot) => {
                      const entry = cellFor(day, slot)
                      return (
                        <td key={slot} style={{ padding: 0 }}>
                          <div className={`timetable-cell ${entry ? 'filled' : ''}`}
                               style={{ border: 0, minHeight: 52 }}>
                            {entry ? (
                              <>
                                <div className="code">{entry.subject?.code}</div>
                                <div>{entry.subject?.name}</div>
                                <div className="meta">
                                  {entry.room}
                                  {entry.subject?.teacher
                                    ? ` · ${entry.subject.teacher.full_name || entry.subject.teacher.email.split('@')[0]}`
                                    : ''}
                                </div>
                                {canEdit && (
                                  <button className="btn btn-ghost btn-sm-flat mt-1"
                                          onClick={() => remove(entry.schedule_id)}>remove</button>
                                )}
                              </>
                            ) : <span className="small-muted">—</span>}
                          </div>
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal open={modal} title="Add timetable slot" onClose={() => setModal(false)}
             footer={
               <>
                 <button className="btn btn-ghost" onClick={() => setModal(false)}>Cancel</button>
                 <button className="btn btn-crimson" form="schedule-form" type="submit">Save slot</button>
               </>
             }>
        <form id="schedule-form" onSubmit={save}>
          <Field label="Semester">
            <select className="form-select" value={form.semester}
                    onChange={(e) => setForm({ ...form, semester: e.target.value, subject_id: '' })}>
              <option value="">Select semester…</option>
              {[1,2,3,4,5,6,7,8].map((n) => (
                <option key={n} value={String(n)}>Semester {n}</option>
              ))}
            </select>
          </Field>

          <Field label="Subject">
            <select className="form-select" required value={form.subject_id}
                    onChange={(e) => setForm({ ...form, subject_id: e.target.value })}>
              <option value="">Select a subject…</option>
              {subjects
                .filter((s) => !form.semester || String(s.semester) === form.semester)
                .map((s) => (
                <option key={s.subject_id} value={s.subject_id}>
                  {s.code} — {s.name} (Sem {s.semester})
                </option>
              ))}
            </select>
          </Field>
          <div className="row">
            <div className="col-6">
              <Field label="Day">
                <select className="form-select" value={form.day_of_week}
                        onChange={(e) => setForm({ ...form, day_of_week: e.target.value })}>
                  {WEEK.map((d) => <option key={d} value={d}>{d}</option>)}
                </select>
              </Field>
            </div>
            <div className="col-6">
              <Field label="Time slot">
                <select className="form-select" value={form.time_slot}
                        onChange={(e) => setForm({ ...form, time_slot: e.target.value })}>
                  {TIME_SLOTS.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </Field>
            </div>
          </div>
          <div className="muted">Room will be assigned automatically per faculty and semester.</div>
        </form>
      </Modal>
    </>
  )
}

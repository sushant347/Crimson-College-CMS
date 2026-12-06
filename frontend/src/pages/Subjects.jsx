/** Subject catalogue and teacher assignment (Faculty / Admin). */
import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { subjectApi, userApi } from '../api/endpoints'
import { Alert, Card, Empty, Field, Loader, Modal, PageHead, useConfirm } from '../components/Common'
import { DEPARTMENTS } from '../utils/format'

const BLANK = { name: '', code: '', semester: 1, department: 'BCA', credit_hours: 3, teacher_id: '' }

export default function Subjects() {
  const confirm = useConfirm()
  const [rows, setRows] = useState([])
  const [teachers, setTeachers] = useState([])
  const [semester, setSemester] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(BLANK)
  const [editing, setEditing] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [s, t] = await Promise.all([
        subjectApi.list(semester ? { semester: Number(semester) } : {}),
        userApi.teachers(),
      ])
      setRows(s.data); setTeachers(t.data); setError('')
    } catch (err) { setError(errorMessage(err)) } finally { setLoading(false) }
  }, [semester])

  useEffect(() => { load() }, [load])

  const openCreate = () => { setEditing(null); setForm(BLANK); setModal(true) }
  const openEdit = (subject) => {
    setEditing(subject)
    setForm({
      name: subject.name, code: subject.code, semester: subject.semester,
      department: subject.department || 'BCA', credit_hours: subject.credit_hours || 3,
      teacher_id: subject.teacher_id || '',
    })
    setModal(true)
  }

  const submit = async (event) => {
    event.preventDefault()
    const payload = {
      ...form,
      semester: Number(form.semester),
      credit_hours: Number(form.credit_hours),
      teacher_id: form.teacher_id ? Number(form.teacher_id) : null,
    }
    try {
      if (editing) await subjectApi.update(editing.subject_id, payload)
      else await subjectApi.create(payload)
      setModal(false); load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const remove = async (id) => {
    if (!await confirm({
      title: 'Delete subject',
      message: 'Delete this subject? Attendance, results and assignments linked to it will also be removed.',
      confirmLabel: 'Delete',
    })) return
    try { await subjectApi.remove(id); load() } catch (err) { setError(errorMessage(err)) }
  }

  return (
    <>
      <PageHead title="Subjects" subtitle="Course catalogue and teacher assignment"
                actions={
                  <>
                    <select className="form-select" style={{ width: 160 }} value={semester}
                            onChange={(e) => setSemester(e.target.value)}>
                      <option value="">All semesters</option>
                      {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                        <option key={n} value={n}>Semester {n}</option>
                      ))}
                    </select>
                    <button className="btn btn-crimson" onClick={openCreate}>Add subject</button>
                  </>
                } />

      <Alert onClose={() => setError('')}>{error}</Alert>

      {loading ? <Loader /> : rows.length === 0 ? (
        <Empty>No subjects defined.</Empty>
      ) : (
        <Card title={`${rows.length} subject(s)`}>
          <div className="table-wrap">
            <table className="table-flat">
              <thead>
                <tr><th>Code</th><th>Name</th><th>Semester</th><th>Department</th>
                    <th>Credits</th><th>Teacher</th><th style={{ width: 150 }} /></tr>
              </thead>
              <tbody>
                {rows.map((s) => (
                  <tr key={s.subject_id}>
                    <td><b>{s.code}</b></td>
                    <td>{s.name}</td>
                    <td>{s.semester}</td>
                    <td>{s.department || '—'}</td>
                    <td>{s.credit_hours || '—'}</td>
                    <td>{s.teacher
                      ? <>{s.teacher.full_name || s.teacher.email}
                          {s.teacher.full_name &&
                            <><br /><span className="small-muted">{s.teacher.email}</span></>}</>
                      : <span className="pill pill-warn">Unassigned</span>}</td>
                    <td>
                      <div className="d-flex gap-1">
                        <button className="btn btn-outline-crimson btn-sm-flat"
                                onClick={() => openEdit(s)}>Edit</button>
                        <button className="btn btn-ghost btn-sm-flat"
                                onClick={() => remove(s.subject_id)}>Delete</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal open={modal} title={editing ? `Edit ${editing.code}` : 'Add a subject'}
             onClose={() => setModal(false)}
             footer={
               <>
                 <button className="btn btn-ghost" onClick={() => setModal(false)}>Cancel</button>
                 <button className="btn btn-crimson" form="subject-form" type="submit">
                   {editing ? 'Save changes' : 'Create'}
                 </button>
               </>
             }>
        <form id="subject-form" onSubmit={submit}>
          <Field label="Subject name">
            <input className="form-control" required value={form.name}
                   onChange={(e) => setForm({ ...form, name: e.target.value })}
                   placeholder="Database Management Systems" />
          </Field>
          <div className="row">
            <div className="col-sm-6">
              <Field label="Course code">
                <input className="form-control" required value={form.code}
                       onChange={(e) => setForm({ ...form, code: e.target.value })}
                       placeholder="CMP202" />
              </Field>
            </div>
            <div className="col-sm-3">
              <Field label="Semester">
                <select className="form-select" value={form.semester}
                        onChange={(e) => setForm({ ...form, semester: e.target.value })}>
                  {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </Field>
            </div>
            <div className="col-sm-3">
              <Field label="Credits">
                <input type="number" className="form-control" min={1} max={10} value={form.credit_hours}
                       onChange={(e) => setForm({ ...form, credit_hours: e.target.value })} />
              </Field>
            </div>
          </div>
          <div className="row">
            <div className="col-sm-6">
              <Field label="Department">
                <select className="form-select" value={form.department}
                        onChange={(e) => setForm({ ...form, department: e.target.value })}>
                  {DEPARTMENTS.map((d) => <option key={d} value={d}>{d}</option>)}
                </select>
              </Field>
            </div>
            <div className="col-sm-6">
              <Field label="Assigned teacher">
                <select className="form-select" value={form.teacher_id}
                        onChange={(e) => setForm({ ...form, teacher_id: e.target.value })}>
                  <option value="">Unassigned</option>
                  {teachers.map((t) => (
                    <option key={t.user_id} value={t.user_id}>
                      {t.full_name || t.email} — {t.role}
                      {t.department ? ` · ${t.department}` : ''}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          </div>
        </form>
      </Modal>
    </>
  )
}

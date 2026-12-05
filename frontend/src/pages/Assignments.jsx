/** Assignments — list for everyone, create/edit/delete for staff. */
import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { assignmentApi, subjectApi, uploadApi } from '../api/endpoints'
import { Alert, Card, Empty, Field, Loader, Modal, PageHead, useConfirm } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { daysUntil, formatDate, isoDate } from '../utils/format'

const BLANK = { subject_id: '', title: '', description: '', due_date: isoDate(), file_url: '' }

export default function Assignments() {
  const confirm = useConfirm()
  const { isStaff } = useAuth()
  const [rows, setRows] = useState([])
  const [subjects, setSubjects] = useState([])
  const [subjectId, setSubjectId] = useState('')
  const [upcomingOnly, setUpcomingOnly] = useState(false)
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(BLANK)
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      if (subjectId) params.subject_id = subjectId
      if (upcomingOnly) params.upcoming_only = true
      const [a, s] = await Promise.all([assignmentApi.list(params), subjectApi.list()])
      setRows(a.data); setSubjects(s.data); setError('')
    } catch (err) { setError(errorMessage(err)) } finally { setLoading(false) }
  }, [subjectId, upcomingOnly])

  useEffect(() => { load() }, [load])

  const submit = async (event) => {
    event.preventDefault()
    try {
      await assignmentApi.create({
        ...form, subject_id: Number(form.subject_id), file_url: form.file_url || null,
        description: form.description || null,
      })
      setModal(false); setForm(BLANK); load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const downloadAttachment = async (url, title) => {
    try {
      const { data } = await uploadApi.downloadDocument(url)
      const objectUrl = URL.createObjectURL(data)
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = title || 'assignment-attachment'
      link.click()
      URL.revokeObjectURL(objectUrl)
    } catch (err) { setError(errorMessage(err)) }
  }

  const upload = async (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const { data } = await uploadApi.document(file)
      setForm((f) => ({ ...f, file_url: data.url }))
    } catch (err) { setError(errorMessage(err)) } finally { setUploading(false) }
  }

  const remove = async (id) => {
    if (!await confirm({ title: 'Delete assignment', message: 'Delete this assignment?', confirmLabel: 'Delete' })) return
    try { await assignmentApi.remove(id); load() } catch (err) { setError(errorMessage(err)) }
  }

  return (
    <>
      <PageHead title="Assignments" subtitle="Tasks issued for your subjects"
                actions={
                  <>
                    <select className="form-select" style={{ width: 200 }}
                            value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
                      <option value="">All subjects</option>
                      {subjects.map((s) => (
                        <option key={s.subject_id} value={s.subject_id}>{s.code} — {s.name}</option>
                      ))}
                    </select>
                    <button className={upcomingOnly ? 'btn btn-crimson' : 'btn btn-ghost'}
                            onClick={() => setUpcomingOnly((v) => !v)}>Upcoming only</button>
                    {isStaff && (
                      <button className="btn btn-crimson" onClick={() => setModal(true)}>
                        Post assignment
                      </button>
                    )}
                  </>
                } />

      <Alert onClose={() => setError('')}>{error}</Alert>

      {loading ? <Loader /> : rows.length === 0 ? (
        <Empty>No assignments to show.</Empty>
      ) : (
        <div className="row g-3">
          {rows.map((a) => {
            const overdue = new Date(a.due_date) < new Date()
            return (
              <div className="col-md-6 col-xl-4" key={a.assignment_id}>
                <Card title={a.subject?.code || 'Assignment'}
                      actions={<span className={overdue ? 'pill pill-muted' : 'pill pill-crimson'}>
                        {daysUntil(a.due_date)}
                      </span>}>
                  <h6 className="mb-1">{a.title}</h6>
                  <p className="small-muted mb-2">{a.subject?.name}</p>
                  {a.subject?.teacher && (
                    <div className="small-muted mb-2">
                      Posted by {a.subject.teacher.full_name || a.subject.teacher.email.split('@')[0]}
                    </div>
                  )}
                  {a.description && <p style={{ fontSize: 13 }}>{a.description}</p>}
                  <div className="small-muted">Due {formatDate(a.due_date)}</div>
                  <div className="d-flex gap-2 mt-2">
                    {a.file_url && (
                      <button className="btn btn-outline-crimson btn-sm-flat"
                              onClick={() => downloadAttachment(a.file_url, a.title)}>
                        Open attachment
                      </button>
                    )}
                    {isStaff && (
                      <button className="btn btn-ghost btn-sm-flat"
                              onClick={() => remove(a.assignment_id)}>Delete</button>
                    )}
                  </div>
                </Card>
              </div>
            )
          })}
        </div>
      )}

      <Modal open={modal} title="Post an assignment" onClose={() => setModal(false)}
             footer={
               <>
                 <button className="btn btn-ghost" onClick={() => setModal(false)}>Cancel</button>
                 <button className="btn btn-crimson" form="assignment-form" type="submit">Post</button>
               </>
             }>
        <form id="assignment-form" onSubmit={submit}>
          <Field label="Subject">
            <select className="form-select" required value={form.subject_id}
                    onChange={(e) => setForm({ ...form, subject_id: e.target.value })}>
              <option value="">Select a subject…</option>
              {subjects.map((s) => (
                <option key={s.subject_id} value={s.subject_id}>{s.code} — {s.name}</option>
              ))}
            </select>
          </Field>
          <Field label="Title">
            <input className="form-control" required value={form.title}
                   onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </Field>
          <Field label="Description">
            <textarea className="form-control" rows={3} value={form.description}
                      onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
          <Field label="Due date">
            <input type="date" className="form-control" required value={form.due_date}
                   onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
          </Field>
          <Field label="Attachment (optional)"
                 hint={uploading ? 'Uploading…' : form.file_url ? `Attached: ${form.file_url}` : 'PDF, DOCX, PPTX, ZIP — max 5 MB'}>
            <input type="file" className="form-control" onChange={upload} />
          </Field>
        </form>
      </Modal>
    </>
  )
}

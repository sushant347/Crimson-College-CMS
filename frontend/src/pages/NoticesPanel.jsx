/**
 * NoticesPanel — the digital notice board.
 *
 * Deliberately utilitarian: a single-column list of announcements, ordered
 * pinned-first then newest-first, each one a flat bordered block with its
 * audience stated plainly. No cards, no columns, no imagery — a notice board is
 * for reading, and anything decorative competes with the text.
 *
 * The backend already filters by the reader's role and department, so this
 * component never has to decide what the user may see. Faculty and Admin get an
 * extra "show every notice" toggle, which the server honours only for those two
 * roles.
 *
 * UI rules: crimson `#C8102E` on white, `border-radius: 0`, 1px solid borders,
 * zero shadows, gradients, transitions or animations.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { errorMessage } from '../api/client'
import { noticeApi } from '../api/endpoints'
import { Alert, Empty, Field, Loader, Modal, PageHead, Stat, useConfirm } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { DEPARTMENTS, ROLES, formatDateTime } from '../utils/format'

const BLANK = { title: '', body: '', target_role: '', target_dept: '', is_pinned: false }

/** Plain-language description of who a notice reaches. */
function audienceOf(notice) {
  const role = notice.target_role || 'Everyone'
  const dept = notice.target_dept
  if (!notice.target_role && !dept) return 'All users'
  if (!dept) return role === 'Everyone' ? 'All users' : `${role}s`
  if (role === 'Everyone') return `${dept} (all roles)`
  return `${role}s in ${dept}`
}

/* ═══════════════════════════════════════════════════════════════════════════
   One notice — a flat bordered block, crimson rule on the left when pinned.
   ═══════════════════════════════════════════════════════════════════════════ */
function NoticeRow({ notice, canManage, onDelete, onEdit }) {
  return (
    <article
      style={{
        border: '1px solid var(--border)',
        borderLeft: notice.is_pinned ? '3px solid var(--crimson)' : '1px solid var(--border)',
        borderRadius: 0,
        background: 'var(--white)',
        padding: '12px 14px',
        marginBottom: 10,
      }}
    >
      <header className="d-flex justify-content-between align-items-start gap-2 flex-wrap">
        <h2 style={{ fontSize: 15, margin: 0 }}>
          {notice.is_pinned && (
            <span className="text-crimson" style={{ fontSize: 12, marginRight: 5 }}>
              PINNED
            </span>
          )}
          {notice.title}
        </h2>
        <span className="pill pill-outline">{audienceOf(notice)}</span>
      </header>

      <p style={{ fontSize: 13, whiteSpace: 'pre-wrap', margin: '8px 0 0' }}>{notice.body}</p>

      <footer
        className="d-flex justify-content-between align-items-center flex-wrap gap-2"
        style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--border)' }}
      >
        <span className="small-muted">
          {formatDateTime(notice.created_at)}
          {notice.author?.email ? ` · posted by ${notice.author.email}` : ''}
        </span>
        {canManage && (
          <span className="d-flex gap-1">
            <button
              type="button"
              className="btn btn-ghost btn-sm-flat"
              onClick={() => onEdit(notice)}
            >
              Edit
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm-flat"
              onClick={() => onDelete(notice)}
            >
              Delete
            </button>
          </span>
        )}
      </footer>
    </article>
  )
}

/* ═══════════════════════════════════════════════════════════════════════════
   MAIN
   ═══════════════════════════════════════════════════════════════════════════ */
export default function NoticesPanel() {
  const confirm = useConfirm()
  const { user, isAdmin, isFaculty } = useAuth()
  const canPublish = isAdmin || isFaculty

  const [notices, setNotices] = useState([])
  const [search, setSearch] = useState('')
  const [showAll, setShowAll] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')

  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(BLANK)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      if (search) params.search = search
      if (showAll && canPublish) params.all_notices = true
      const { data } = await noticeApi.list(params)
      setNotices(data)
      setError('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [search, showAll, canPublish])

  useEffect(() => {
    const timer = setTimeout(load, search ? 300 : 0) // debounce the text search
    return () => clearTimeout(timer)
  }, [load, search])

  const openCreate = () => {
    setEditing(null)
    // A Faculty member publishes into their own department by default, which is
    // what the backend will apply anyway if the field is left blank.
    setForm({ ...BLANK, target_dept: isFaculty && user?.department ? user.department : '' })
    setModalOpen(true)
  }

  const openEdit = (notice) => {
    setEditing(notice)
    setForm({
      title: notice.title,
      body: notice.body,
      target_role: notice.target_role || '',
      target_dept: notice.target_dept || '',
      is_pinned: notice.is_pinned,
    })
    setModalOpen(true)
  }

  const submit = async (submitEvent) => {
    submitEvent.preventDefault()
    setError('')
    const payload = {
      title: form.title,
      body: form.body,
      target_role: form.target_role || null,
      target_dept: form.target_dept || null,
      is_pinned: form.is_pinned,
    }
    try {
      if (editing) {
        await noticeApi.update(editing.notice_id, payload)
        setOk('Notice updated.')
      } else {
        await noticeApi.create(payload)
        setOk('Notice published.')
      }
      setModalOpen(false)
      setForm(BLANK)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const remove = async (notice) => {
    if (!await confirm({ title: 'Delete notice', message: `Delete the notice "${notice.title}"?`, confirmLabel: 'Delete' })) return
    try {
      const { data } = await noticeApi.remove(notice.notice_id)
      setOk(data.detail)
      load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const pinnedCount = useMemo(
    () => notices.filter((notice) => notice.is_pinned).length,
    [notices],
  )
  const targetedCount = useMemo(
    () => notices.filter((notice) => notice.target_role || notice.target_dept).length,
    [notices],
  )

  return (
    <>
      <PageHead
        title="Notice board"
        subtitle={
          canPublish
            ? 'Announcements you can read and publish'
            : 'Announcements addressed to your role and department'
        }
        actions={
          <>
            <input
              className="form-control"
              style={{ width: 200 }}
              placeholder="Search notices…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            {canPublish && (
              <>
                <button
                  type="button"
                  className={showAll ? 'btn btn-crimson' : 'btn btn-ghost'}
                  onClick={() => setShowAll((value) => !value)}
                >
                  {showAll ? 'Showing all' : 'Show all notices'}
                </button>
                <button type="button" className="btn btn-crimson" onClick={openCreate}>
                  Publish notice
                </button>
              </>
            )}
          </>
        }
      />

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      <div className="row g-3 mb-3">
        <div className="col-4"><Stat label="Notices" value={notices.length} /></div>
        <div className="col-4"><Stat label="Pinned" value={pinnedCount} /></div>
        <div className="col-4">
          <Stat label="Targeted" value={targetedCount} note="Role or department specific" />
        </div>
      </div>

      {loading ? (
        <Loader />
      ) : notices.length === 0 ? (
        <Empty>
          {search
            ? 'No notices match your search.'
            : 'There are no notices addressed to you right now.'}
        </Empty>
      ) : (
        <section>
          {notices.map((notice) => (
            <NoticeRow
              key={notice.notice_id}
              notice={notice}
              canManage={canPublish && (isAdmin || notice.posted_by === user?.user_id)}
              onDelete={remove}
              onEdit={openEdit}
            />
          ))}
        </section>
      )}

      <Modal
        open={modalOpen}
        title={editing ? 'Edit notice' : 'Publish a notice'}
        onClose={() => setModalOpen(false)}
        footer={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => setModalOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="notice-form" className="btn btn-crimson">
              {editing ? 'Save changes' : 'Publish'}
            </button>
          </>
        }
      >
        <form id="notice-form" onSubmit={submit}>
          <Field label="Title">
            <input
              className="form-control"
              required
              maxLength={200}
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
          </Field>

          <Field label="Body">
            <textarea
              className="form-control"
              rows={6}
              required
              value={form.body}
              onChange={(e) => setForm({ ...form, body: e.target.value })}
            />
          </Field>

          <div className="row">
            <div className="col-sm-6">
              <Field label="Target role" hint="Blank reaches every role.">
                <select
                  className="form-select"
                  value={form.target_role}
                  onChange={(e) => setForm({ ...form, target_role: e.target.value })}
                >
                  <option value="">All roles</option>
                  {ROLES.map((role) => (
                    <option key={role} value={role}>{role}</option>
                  ))}
                </select>
              </Field>
            </div>
            <div className="col-sm-6">
              <Field
                label="Target department"
                hint={
                  isFaculty
                    ? 'Faculty may only publish for their own department.'
                    : 'Blank reaches every department.'
                }
              >
                <select
                  className="form-select"
                  value={form.target_dept}
                  disabled={isFaculty && Boolean(user?.department)}
                  onChange={(e) => setForm({ ...form, target_dept: e.target.value })}
                >
                  <option value="">All departments</option>
                  {DEPARTMENTS.map((dept) => (
                    <option key={dept} value={dept}>{dept}</option>
                  ))}
                </select>
              </Field>
            </div>
          </div>

          <label className="d-flex align-items-center gap-2" style={{ fontSize: 13, cursor: 'pointer' }}>
            <input
              type="checkbox"
              className="form-check-input mt-0"
              checked={form.is_pinned}
              onChange={(e) => setForm({ ...form, is_pinned: e.target.checked })}
            />
            Pin to the top of the board
          </label>

          <p className="small-muted mt-3 mb-0">
            This notice will reach: <b>{audienceOf({
              target_role: form.target_role,
              target_dept: form.target_dept,
            })}</b>
          </p>
        </form>
      </Modal>
    </>
  )
}

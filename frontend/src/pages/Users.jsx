/** User management (Faculty / Admin) — create, activate, promote, delete. */
import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { userApi } from '../api/endpoints'
import { Alert, Card, Empty, Field, Loader, Modal, PageHead, Stat, useConfirm } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { DEPARTMENTS, ROLES, formatDate, semesterOptions, semestersFor } from '../utils/format'

const BLANK = {
  email: '', password: '', role: 'Student',
  full_name: '', roll_no: '', semester: 1, department: 'BCA', phone: '',
  staff_department: '',
}

const PAGE_SIZE = 100

export default function Users() {
  const confirm = useConfirm()
  const { isAdmin, user: me } = useAuth()

  const [rows, setRows] = useState([])
  const [roleCounts, setRoleCounts] = useState({})
  const [roleFilter, setRoleFilter] = useState('')
  const [deptFilter, setDeptFilter] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(0)
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(BLANK)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      // Department narrows which accounts are in view at all; Role further
      // narrows within that — the two combine (AND), so "BCA" + "Teacher"
      // shows BCA's teachers, "BCA" + "Student" shows BCA's students, and so on.
      const params = { limit: PAGE_SIZE, skip: page * PAGE_SIZE }
      if (roleFilter) params.role = roleFilter
      if (deptFilter) params.department = deptFilter
      if (search) params.search = search

      // The summary cards must reflect true totals for the department in
      // view, independent of the role filter and of the list's page size —
      // otherwise picking "Student" in the role filter would make the
      // Teacher/Faculty/Admin cards read 0, since those rows were simply
      // never fetched for the table.
      const countParams = {}
      if (deptFilter) countParams.department = deptFilter

      const [listRes, countsRes] = await Promise.all([
        userApi.list(params),
        userApi.roleCounts(countParams),
      ])
      setRows(listRes.data)
      const reportedTotal = Number(listRes.headers?.['x-total-count'])
      setTotal(Number.isFinite(reportedTotal) ? reportedTotal : listRes.data.length)
      setRoleCounts(countsRes.data)
      setError('')
    } catch (err) { setError(errorMessage(err)) } finally { setLoading(false) }
  }, [roleFilter, deptFilter, search, page])

  useEffect(() => {
    const timer = setTimeout(load, search ? 350 : 0)
    return () => clearTimeout(timer)
  }, [load, search])

  const submit = async (event) => {
    event.preventDefault()
    try {
      // full_name goes on every account, not just students: it is the only
      // name a teacher or head of department has.
      const payload = {
        email: form.email, password: form.password,
        role: form.role, full_name: form.full_name,
      }
      // Teacher/Faculty accounts carry a department so complaint visibility and
      // subject scoping can be resolved server-side.
      if (['Teacher', 'Faculty'].includes(form.role) && form.staff_department) {
        payload.department = form.staff_department
      }
      if (form.role === 'Student') Object.assign(payload, {
        full_name: form.full_name, roll_no: form.roll_no,
        semester: Number(form.semester), department: form.department, phone: form.phone || null,
      })
      await userApi.create(payload)
      setOk('Account created.'); setModal(false); setForm(BLANK); load()
    } catch (err) { setError(errorMessage(err)) }
  }

  const toggleActive = async (row) => {
    try { await userApi.update(row.user_id, { is_active: !row.is_active }); load() }
    catch (err) { setError(errorMessage(err)) }
  }

  const changeRole = async (row, role) => {
    try { await userApi.update(row.user_id, { role }); load() }
    catch (err) { setError(errorMessage(err)) }
  }

  const changeDepartment = async (row, department) => {
    try { await userApi.update(row.user_id, { department: department || null }); load() }
    catch (err) { setError(errorMessage(err)) }
  }

  const remove = async (row) => {
    if (!await confirm({
      title: 'Delete account', message: `Delete ${row.email}? All of their records will be removed.`, confirmLabel: 'Delete',
    })) return
    try { await userApi.remove(row.user_id); setOk('Account deleted.'); load() }
    catch (err) { setError(errorMessage(err)) }
  }

  return (
    <>
      <PageHead title="User management" subtitle="Accounts, roles and activation"
                actions={
                  <>
                    <input className="form-control" style={{ width: 200 }} placeholder="Search name or email…"
                           value={search} onChange={(e) => { setSearch(e.target.value); setPage(0) }} />
                    {/* Faculty is always confined to their own department server-side,
                        so this filter would have nothing to do for them — only Admin,
                        who can see every department, gets to narrow by one. */}
                    {isAdmin && (
                      <select className="form-select" style={{ width: 150 }} value={deptFilter}
                              onChange={(e) => { setDeptFilter(e.target.value); setPage(0) }}>
                        <option value="">All departments</option>
                        {DEPARTMENTS.map((d) => <option key={d} value={d}>{d}</option>)}
                      </select>
                    )}
                    <select className="form-select" style={{ width: 150 }} value={roleFilter}
                            onChange={(e) => { setRoleFilter(e.target.value); setPage(0) }}>
                      <option value="">All roles</option>
                      {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                    {isAdmin && (
                      <button className="btn btn-crimson" onClick={() => setModal(true)}>
                        Create account
                      </button>
                    )}
                  </>
                } />

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      <div className="row g-3 mb-3">
        {ROLES.map((r) => (
          <div className="col-6 col-lg-3" key={r}><Stat label={r} value={roleCounts[r] ?? 0} /></div>
        ))}
      </div>

      {loading ? <Loader /> : rows.length === 0 ? (
        <Empty>No accounts match this filter.</Empty>
      ) : (
        <Card
          title={`${Math.min(page * PAGE_SIZE + 1, total)}–${page * PAGE_SIZE + rows.length} of ${total} accounts`}
          actions={
            <div className="d-flex align-items-center gap-2">
              <button
                type="button"
                className="btn btn-ghost btn-sm-flat"
                disabled={page === 0}
                onClick={() => setPage((current) => current - 1)}
              >
                Previous
              </button>
              <span className="small-muted">Page {page + 1} of {Math.max(1, Math.ceil(total / PAGE_SIZE))}</span>
              <button
                type="button"
                className="btn btn-outline-crimson btn-sm-flat"
                disabled={page * PAGE_SIZE + rows.length >= total}
                onClick={() => setPage((current) => current + 1)}
              >
                Next
              </button>
            </div>
          }
        >
          <div className="table-wrap">
            <table className="table-flat">
              <thead>
                <tr><th>Email</th><th>Name / Roll</th><th>Role</th>
                    <th style={{ width: 130 }}>Department</th><th>Status</th>
                    <th>Joined</th><th style={{ width: 190 }} /></tr>
              </thead>
              <tbody>
                {rows.map((u) => (
                  <tr key={u.user_id}>
                    <td><b>{u.email}</b></td>
                    <td>
                      {u.student_profile
                        ? <>{u.student_profile.full_name}<br />
                            <span className="small-muted">
                              {u.student_profile.roll_no} · Sem {u.student_profile.semester} ·{' '}
                              {u.student_profile.department}
                            </span></>
                        : (
                          <>{u.full_name || u.email.split('@')[0]}<br />
                            <span className="small-muted">{u.department || 'College-wide'}</span></>
                        )}
                    </td>
                    <td>
                      {isAdmin && u.user_id !== me?.user_id ? (
                        <select className="form-select form-select-sm" defaultValue={u.role}
                                onChange={(e) => changeRole(u, e.target.value)}>
                          {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                        </select>
                      ) : <span className="pill pill-outline">{u.role}</span>}
                    </td>
                    <td>
                      {['Teacher', 'Faculty'].includes(u.role) ? (
                        isAdmin ? (
                          <select className="form-select form-select-sm"
                                  defaultValue={u.department || ''}
                                  onChange={(e) => changeDepartment(u, e.target.value)}>
                            <option value="">Not scoped</option>
                            {DEPARTMENTS.map((d) => <option key={d} value={d}>{d}</option>)}
                          </select>
                        ) : (
                          <span className="small-muted">{u.department || 'Not scoped'}</span>
                        )
                      ) : (
                        <span className="small-muted">
                          {u.student_profile?.department || '—'}
                        </span>
                      )}
                    </td>
                    <td>
                      <span className={u.is_active ? 'pill pill-ok' : 'pill pill-muted'}>
                        {u.is_active ? 'Active' : 'Disabled'}
                      </span>
                    </td>
                    <td className="small-muted">{formatDate(u.created_at)}</td>
                    <td>
                      {isAdmin && u.user_id !== me?.user_id && (
                        <div className="d-flex gap-1">
                          <button className="btn btn-outline-crimson btn-sm-flat"
                                  onClick={() => toggleActive(u)}>
                            {u.is_active ? 'Disable' : 'Enable'}
                          </button>
                          <button className="btn btn-ghost btn-sm-flat"
                                  onClick={() => remove(u)}>Delete</button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal open={modal} title="Create an account" onClose={() => setModal(false)}
             footer={
               <>
                 <button className="btn btn-ghost" onClick={() => setModal(false)}>Cancel</button>
                 <button className="btn btn-crimson" form="user-form" type="submit">Create</button>
               </>
             }>
        <form id="user-form" onSubmit={submit}>
          <div className="row">
            <div className="col-sm-8">
              <Field label="Email">
                <input type="email" className="form-control" required value={form.email}
                       onChange={(e) => setForm({ ...form, email: e.target.value })} />
              </Field>
            </div>
            <div className="col-sm-4">
              <Field label="Role">
                <select className="form-select" value={form.role}
                        onChange={(e) => setForm({ ...form, role: e.target.value })}>
                  {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
              </Field>
            </div>
          </div>
          <Field label="Full name"
                 hint="Shown wherever this account appears — timetables, subject lists, the marks screen.">
            <input className="form-control" required value={form.full_name}
                   onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </Field>
          <Field label="Temporary password" hint="At least 8 characters with a letter and a digit.">
            <input type="password" className="form-control" required minLength={8}
                   value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </Field>

          {['Teacher', 'Faculty'].includes(form.role) && (
            <Field label="Department"
                   hint="Scopes which complaints and subjects this account can see. Leave blank for no scope.">
              <select className="form-select" value={form.staff_department}
                      onChange={(e) => setForm({ ...form, staff_department: e.target.value })}>
                <option value="">Not scoped</option>
                {DEPARTMENTS.map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
            </Field>
          )}

          {form.role === 'Student' && (
            <>
              <hr />
              <div className="row">
                <div className="col-sm-12">
                  <Field label="Roll number"
                         hint="Programme, intake batch and serial — e.g. BCA-2083F-001.">
                    <input className="form-control" required value={form.roll_no}
                           onChange={(e) => setForm({ ...form, roll_no: e.target.value })} />
                  </Field>
                </div>
                <div className="col-sm-4">
                  <Field label="Semester">
                    <select className="form-select" value={form.semester}
                            onChange={(e) => setForm({ ...form, semester: e.target.value })}>
                      {semesterOptions(form.department).map((n) => <option key={n} value={n}>{n}</option>)}
                    </select>
                  </Field>
                </div>
                <div className="col-sm-4">
                  <Field label="Department">
                    <select className="form-select" value={form.department}
                            onChange={(e) => setForm({
                              ...form, department: e.target.value,
                              // Shorter programme, so pull the semester back in range.
                              semester: Math.min(Number(form.semester),
                                                 semestersFor(e.target.value)),
                            })}>
                      {DEPARTMENTS.map((d) => <option key={d} value={d}>{d}</option>)}
                    </select>
                  </Field>
                </div>
                <div className="col-sm-4">
                  <Field label="Phone">
                    <input className="form-control" value={form.phone}
                           onChange={(e) => setForm({ ...form, phone: e.target.value })} />
                  </Field>
                </div>
              </div>
            </>
          )}
        </form>
      </Modal>
    </>
  )
}

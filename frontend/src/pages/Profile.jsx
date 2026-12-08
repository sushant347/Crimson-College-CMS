/** My profile — account details, student profile editing, password change. */
import { useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { authApi, userApi } from '../api/endpoints'
import { Link, useNavigate } from 'react-router-dom'
import { Alert, Card, Field, PageHead, useConfirm } from '../components/Common'
import { useAuth } from '../context/AuthContext'
import { DEPARTMENTS, formatDate, semesterOptions, semestersFor } from '../utils/format'

export default function Profile() {
  const confirm = useConfirm()
  const { user, role, profile, refresh, logout } = useAuth()
  const navigate = useNavigate()
  const [revoking, setRevoking] = useState(false)

  const [form, setForm] = useState({ full_name: '', semester: 1, department: 'BCA', phone: '' })
  const [passwords, setPasswords] = useState({ current_password: '', new_password: '', confirm: '' })
  const [error, setError] = useState('')
  const [ok, setOk] = useState('')

  useEffect(() => {
    if (profile) setForm({
      full_name: profile.full_name || '', semester: profile.semester || 1,
      department: profile.department || 'BCA', phone: profile.phone || '',
    })
  }, [profile])

  const saveProfile = async (event) => {
    event.preventDefault()
    setError(''); setOk('')
    try {
      await userApi.updateMyProfile({ ...form, semester: Number(form.semester), phone: form.phone || null })
      await refresh()
      setOk('Profile updated.')
    } catch (err) { setError(errorMessage(err)) }
  }

  /**
   * Invalidate every token for this account.
   *
   * The caller's own session dies too — that is the point, and it is why the
   * confirmation is explicit rather than a quiet toggle.
   */
  const signOutEverywhere = async () => {
    if (!await confirm({
      title: 'Sign out everywhere',
      message: 'Sign out of every device, including this one?\n\nYou will need to sign in again. Use this if you think someone else has access to your account.',
      confirmLabel: 'Sign out everywhere',
    })) return

    setRevoking(true)
    setError('')
    try {
      await authApi.logoutEverywhere()
      logout()
      navigate('/login', { replace: true })
    } catch (err) {
      setError(errorMessage(err))
      setRevoking(false)
    }
  }

  const savePassword = async (event) => {
    event.preventDefault()
    setError(''); setOk('')
    if (passwords.new_password !== passwords.confirm) {
      setError('The two new passwords do not match.'); return
    }
    try {
      const { data } = await authApi.changePassword(passwords.current_password, passwords.new_password)
      setOk(data.detail)
      setPasswords({ current_password: '', new_password: '', confirm: '' })
    } catch (err) { setError(errorMessage(err)) }
  }

  return (
    <>
      <PageHead title="My profile" subtitle="Account details and security" />
      <Link to="/talent" className="btn btn-outline-crimson mb-3">Campus talent showcase</Link>

      <Alert onClose={() => setError('')}>{error}</Alert>
      <Alert kind="ok" onClose={() => setOk('')}>{ok}</Alert>

      <div className="row g-3">
        <div className="col-lg-4">
          <Card title="Account">
            <table className="table-flat">
              <tbody>
                <tr><td><b>Email</b></td><td>{user?.email}</td></tr>
                <tr><td><b>Role</b></td><td><span className="pill pill-crimson">{role}</span></td></tr>
                <tr><td><b>Status</b></td>
                    <td><span className={user?.is_active ? 'pill pill-ok' : 'pill pill-muted'}>
                      {user?.is_active ? 'Active' : 'Disabled'}</span></td></tr>
                <tr><td><b>Joined</b></td><td>{formatDate(user?.created_at)}</td></tr>
                {profile && <tr><td><b>Roll no</b></td><td>{profile.roll_no}</td></tr>}
              </tbody>
            </table>
          </Card>
        </div>

        {profile && (
          <div className="col-lg-4">
            <Card title="Student profile">
              <form onSubmit={saveProfile}>
                <Field label="Full name">
                  <input className="form-control" required value={form.full_name}
                         onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
                </Field>
                <div className="row">
                  <div className="col-6">
                    <Field label="Semester">
                      <select className="form-select" value={form.semester}
                              onChange={(e) => setForm({ ...form, semester: e.target.value })}>
                        {semesterOptions(form.department).map((n) => <option key={n} value={n}>{n}</option>)}
                      </select>
                    </Field>
                  </div>
                  <div className="col-6">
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
                </div>
                <Field label="Phone">
                  <input className="form-control" value={form.phone}
                         onChange={(e) => setForm({ ...form, phone: e.target.value })} />
                </Field>
                <button className="btn btn-crimson w-100" type="submit">Save profile</button>
              </form>
            </Card>
          </div>
        )}

        <div className={profile ? 'col-lg-4' : 'col-lg-8'}>
          <Card title="Change password">
            <form onSubmit={savePassword}>
              <Field label="Current password">
                <input type="password" className="form-control" required
                       value={passwords.current_password}
                       onChange={(e) => setPasswords({ ...passwords, current_password: e.target.value })} />
              </Field>
              <Field label="New password" hint="At least 8 characters.">
                <input type="password" className="form-control" required minLength={8}
                       value={passwords.new_password}
                       onChange={(e) => setPasswords({ ...passwords, new_password: e.target.value })} />
              </Field>
              <Field label="Confirm new password">
                <input type="password" className="form-control" required
                       value={passwords.confirm}
                       onChange={(e) => setPasswords({ ...passwords, confirm: e.target.value })} />
              </Field>
              <button className="btn btn-crimson w-100" type="submit">Update password</button>
              <p className="small-muted mt-2 mb-0">
                Changing your password signs you out of every other device.
              </p>
            </form>
          </Card>

          <Card title="Session security" className="mt-3">
            <p style={{ fontSize: 13 }}>
              If you think someone else has access to your account, sign out of
              every device. Your password stays the same — only the active
              sessions are ended.
            </p>
            <button
              type="button"
              className="btn btn-outline-crimson w-100"
              disabled={revoking}
              onClick={signOutEverywhere}
            >
              {revoking ? 'Signing out…' : 'Sign out of every device'}
            </button>
          </Card>
        </div>
      </div>
    </>
  )
}

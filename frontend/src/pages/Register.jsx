import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { authApi } from '../api/endpoints'
import { Alert } from '../components/Common'
import { DEPARTMENTS, semesterOptions, semestersFor } from '../utils/format'

export default function Register() {
  const navigate = useNavigate()
  const [form, setForm] = useState({
    email: '', password: '', confirm: '',
    full_name: '', roll_no: '', semester: 1, department: 'BCA', phone: '',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value })

  // Programmes are not all the same length, so moving to a shorter one has to
  // pull an out-of-range semester back with it rather than submit a value the
  // API will reject.
  const setDepartment = (event) => {
    const department = event.target.value
    setForm((f) => ({
      ...f, department,
      semester: Math.min(Number(f.semester), semestersFor(department)),
    }))
  }

  const submit = async (event) => {
    event.preventDefault()
    setError('')
    if (form.password !== form.confirm) { setError('The two passwords do not match.'); return }
    setBusy(true)
    try {
      await authApi.register({
        email: form.email.trim(), password: form.password, role: 'Student',
        full_name: form.full_name.trim(), roll_no: form.roll_no.trim(),
        semester: Number(form.semester), department: form.department,
        phone: form.phone || null,
      })
      navigate('/login', { replace: true })
    } catch (err) {
      setError(errorMessage(err, 'Registration failed.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-shell">
      <section className="auth-brand">
        <h1>Create your student account</h1>
        <p className="lead-sub">
          Registering links your login to an academic profile, so attendance,
          results and assignments appear the moment your teachers record them.
        </p>
        <ul>
          <li>Track subject-wise attendance against the 75% rule</li>
          <li>See internal and semester results as they are published</li>
          <li>File complaints and receive a QR tracking receipt</li>
        </ul>
      </section>

      <section className="auth-panel">
        <div className="auth-box" style={{ maxWidth: 460 }}>
          <h2>Student registration</h2>
          <p className="auth-hint">Staff accounts are created by the administrator.</p>

          <Alert onClose={() => setError('')}>{error}</Alert>

          <form onSubmit={submit}>
            <div className="row g-2">
              <div className="col-12">
                <label className="form-label" htmlFor="register-full-name-10">Full name</label>
                <input id="register-full-name-10" className="form-control" required value={form.full_name}
                       onChange={set('full_name')} placeholder="Asmita Subedi" />
              </div>
              <div className="col-sm-6">
                <label className="form-label" htmlFor="register-roll-number-11">Roll number</label>
                <input id="register-roll-number-11" className="form-control" required value={form.roll_no}
                       onChange={set('roll_no')} placeholder="24080703" />
              </div>
              <div className="col-sm-6">
                <label className="form-label" htmlFor="register-email-address-12">Email address</label>
                <input id="register-email-address-12" type="email" className="form-control" required value={form.email}
                       onChange={set('email')} placeholder="you@crimson.edu.np" />
              </div>
              <div className="col-sm-4">
                <label className="form-label" htmlFor="register-semester-13">Semester</label>
                <select id="register-semester-13" className="form-select" value={form.semester} onChange={set('semester')}>
                  {semesterOptions(form.department).map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </div>
              <div className="col-sm-4">
                <label className="form-label" htmlFor="register-department-14">Department</label>
                <select id="register-department-14" className="form-select" value={form.department} onChange={setDepartment}>
                  {DEPARTMENTS.map((d) => <option key={d} value={d}>{d}</option>)}
                </select>
              </div>
              <div className="col-sm-4">
                <label className="form-label" htmlFor="register-phone-15">Phone</label>
                <input id="register-phone-15" className="form-control" value={form.phone} onChange={set('phone')}
                       placeholder="98XXXXXXXX" />
              </div>
              <div className="col-sm-6">
                <label className="form-label" htmlFor="register-password-16">Password</label>
                <input id="register-password-16" type="password" className="form-control" required minLength={8}
                       value={form.password} onChange={set('password')} />
              </div>
              <div className="col-sm-6">
                <label className="form-label" htmlFor="register-confirm-password-17">Confirm password</label>
                <input id="register-confirm-password-17" type="password" className="form-control" required
                       value={form.confirm} onChange={set('confirm')} />
              </div>
            </div>

            <p className="small-muted mt-2 mb-3">
              Minimum 8 characters, containing at least one letter and one digit.
            </p>

            <button type="submit" className="btn btn-crimson w-100" disabled={busy}>
              {busy ? 'Creating account…' : 'Create account'}
            </button>
          </form>

          <p className="small-muted mt-3 mb-0">
            Already registered? <Link to="/login">Sign in</Link>
          </p>
        </div>
      </section>
    </div>
  )
}

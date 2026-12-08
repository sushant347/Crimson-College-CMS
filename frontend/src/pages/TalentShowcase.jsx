import { useEffect, useState } from 'react'
import api, { errorMessage } from '../api/client'
import { useAuth } from '../context/AuthContext'

const button = 'btn btn-outline-crimson btn-sm'
const fields = [
  ['title', 'Project title', 2, 100],
  ['skill', 'Primary skill', 2, 60],
  ['summary', 'Campus description', 12, 800],
  ['evidence', 'Evidence for the reviewer', 12, 2000],
]

function SubmissionForm({ onSubmitted }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    const body = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      await api.post('/talent', body)
      onSubmitted()
    } catch (e) { setError(errorMessage(e)); setBusy(false) }
  }
  return <form className="card p-3" onSubmit={submit}>
    <h2 className="h5">Submit a project</h2>
    <p>Your name, department, project description and skill become visible to signed-in campus members after approval. Your evidence is shared with reviewers.</p>
    {fields.map(([name, label, min, max]) => {
      const Input = max > 100 ? 'textarea' : 'input'
      return <label key={name} className="form-label mb-3">{label}
        <Input className="form-control" name={name} required minLength={min} maxLength={max} />
      </label>
    })}
    {error && <p role="alert">{error}</p>}
    <div><button className="btn btn-crimson" disabled={busy}>Submit for review</button></div>
  </form>
}

function ProjectCard({ entry, view, role, act, busy }) {
  const [note, setNote] = useState('')
  const [confirm, setConfirm] = useState(false)
  return <article className="card p-3 h-100">
    <div className="d-flex align-items-center gap-2 mb-2">
      <span className="pill pill-muted">{entry.skill}</span>
      {entry.featured && <span className="pill pill-crimson">Featured</span>}
      {view !== 'directory' && <span>{entry.status}</span>}
    </div>
    <h2 className="h5">{entry.title}</h2>
    <small className="text-muted">{entry.author} · {entry.department}</small>
    <p className="mt-2">{entry.summary}</p>
    {entry.evidence && <details className="mb-2"><summary>Review evidence</summary><p>{entry.evidence}</p></details>}
    {entry.feedback && <p><strong>Reviewer feedback</strong><br />{entry.feedback}</p>}
    <fieldset className="border-0 p-0 mt-auto" disabled={busy}>
      {view === 'review' && <>
        <label className="form-label w-100">Feedback for the student
          <textarea className="form-control" value={note} maxLength={500} onChange={e => setNote(e.target.value)} />
        </label>
        <div className="d-flex gap-2">{['approved', 'declined'].map(status =>
          <button className={button} key={status} disabled={note.trim().length < 3}
            onClick={() => act(entry.id + '/review', { status, feedback: note })}>{status === 'approved' ? 'Approve project' : 'Decline project'}</button>)}</div>
      </>}
      {view === 'directory' && role === 'Admin' && <div className="d-flex gap-2">
        <button className={button} onClick={() => act(entry.id + '/curate/' + (entry.featured ? 'unfeature' : 'feature'))}>{entry.featured ? 'Unfeature' : 'Feature project'}</button>
        <button className={button} onClick={() => setConfirm(true)}>Unpublish</button>
      </div>}
      {view === 'mine' && ['approved', 'pending'].includes(entry.status) &&
        <button className={button} onClick={() => setConfirm(true)}>Withdraw project</button>}
      {confirm && <div className="mt-2"><p>Remove this project from the showcase and review queue?</p>
        <button className={button} onClick={() => act(entry.id + (view === 'mine' ? '/withdraw' : '/curate/unpublish'))}>Confirm removal</button>
        <button className={button} onClick={() => setConfirm(false)}>Keep project</button>
      </div>}
    </fieldset>
  </article>
}

function ProjectList({ view, role }) {
  const [query, setQuery] = useState('')
  const [search, setSearch] = useState('')
  const [featured, setFeatured] = useState(false)
  const [page, setPage] = useState({ items: [], next: null })
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError(''); setPage({ items: [], next: null })
    api.get('/talent', { params: { view, q: search, featured }, signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setPage(data) })
      .catch(e => { if (!controller.signal.aborted) setError(errorMessage(e)) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [view, search, featured, refresh])
  async function act(path, body) {
    setBusy(true); setError('')
    try { await api.post('/talent/' + path, body); setRefresh(v => v + 1) }
    catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  async function more() {
    setBusy(true); setError('')
    try {
      const { data } = await api.get('/talent', { params: { view, q: search, featured, before: page.next } })
      setPage({ items: [...page.items, ...data.items], next: data.next })
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  return <>
    <form className="d-flex gap-2 flex-wrap align-items-end mb-3" onSubmit={e => { e.preventDefault(); setSearch(query.trim()) }}>
      <label>Project or skill<input className="form-control" maxLength={100} value={query} disabled={busy} onChange={e => setQuery(e.target.value)} /></label>
      <button className={button} disabled={busy}>Search</button>
      {view === 'directory' && <label><input type="checkbox" checked={featured} disabled={busy} onChange={e => setFeatured(e.target.checked)} /> Featured only</label>}
    </form>
    {error && <p role="alert">{error} <button className={button} onClick={() => setRefresh(v => v + 1)}>Refresh</button></p>}
    {loading ? <p role="status">Loading projects…</p> : <>
      {!error && !page.items.length && <p>{view === 'review' ? 'No projects awaiting review match this selection.' : 'No projects match this selection.'}</p>}
      <div className="row g-3">{page.items.map(entry => <div className="col-md-6" key={entry.id}>
        <ProjectCard entry={entry} role={role} view={view} act={act} busy={busy} />
      </div>)}</div>
      {page.next && <button className={button + ' mt-3'} disabled={busy} onClick={more}>Load more projects</button>}
    </>}
  </>
}

export default function TalentShowcase() {
  const { role } = useAuth()
  const [view, setView] = useState('directory')
  const tabs = { directory: 'Campus projects' }
  if (role === 'Student') Object.assign(tabs, { mine: 'My submissions', submit: 'Submit project' })
  if (['Faculty', 'Admin'].includes(role)) tabs.review = 'Review queue'
  return <section>
    <h1>Talent showcase</h1>
    <p className="text-muted">Explore projects and skills demonstrated by Crimson students.</p>
    <div className="d-flex flex-wrap gap-2 mb-3">{Object.entries(tabs).map(([key, label]) =>
      <button key={key} aria-pressed={view === key} className={view === key ? 'btn btn-crimson btn-sm' : button} onClick={() => setView(key)}>{label}</button>)}</div>
    {view === 'submit' ? <SubmissionForm onSubmitted={() => setView('mine')} /> : <ProjectList key={view} view={view} role={role} />}
  </section>
}

import { useEffect, useState } from 'react'
import AppearanceEditor from '../components/AppearanceEditor'
import api, { errorMessage } from '../api/client'

const audiences = { campus: 'Everyone', student: 'Students', staff: 'All staff', faculty: 'Faculty and admins', admin: 'Admins' }
const actions = { admin_notice: 'Post an admin notice', review_task: 'Open a review task', webhook: 'Send to campus webhook' }
const newLink = () => ({ label: 'New link', route: '/dashboard', icon: '', required_permission: 'campus', feature_flag: null })
const btn = 'btn btn-sm btn-outline-secondary'

function Field({ title, children }) {
  return <label className="d-grid gap-1 small">{title}{children}</label>
}

function Options({ title, value, values, onChange }) {
  return <Field title={title}><select className="form-select form-select-sm" value={value} onChange={e => onChange(e.target.value)}>
    {Object.entries(values).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
  </select></Field>
}

function NavigationEditor({ nodes, routes, flags, change, depth = 1 }) {
  const replace = (i, patch) => change(nodes.map((n, j) => i === j ? { ...n, ...patch } : n))
  const move = (i, by) => {
    const copy = [...nodes]
    ;[copy[i], copy[i + by]] = [copy[i + by], copy[i]]
    change(copy)
  }
  return <div className="d-grid gap-2">
    {nodes.map((node, i) => <details key={i} className="border rounded p-2 bg-white">
      <summary>{node.label || 'Untitled'} <small className="text-muted">{node.route || ' · Group'}</small></summary>
      <div className="d-flex flex-wrap align-items-end gap-2 my-2">
        <Field title="Label"><input className="form-control form-control-sm" value={node.label} onChange={e => replace(i, { label: e.target.value })} /></Field>
        <Options title="Audience" value={node.required_permission || 'campus'} values={audiences} onChange={v => replace(i, { required_permission: v })} />
        <Options title="Feature flag" value={node.feature_flag || ''} values={{ '': 'Always visible', ...Object.fromEntries(Object.keys(flags).map(f => [f, f])) }}
          onChange={v => replace(i, { feature_flag: v || null })} />
        {node.route && <>
          <Options title="Destination" value={node.route} values={Object.fromEntries(routes.map(r => [r, r]))} onChange={v => replace(i, { route: v })} />
          <Field title="Icon"><input className="form-control form-control-sm" maxLength={12} value={node.icon || ''} onChange={e => replace(i, { icon: e.target.value })} /></Field>
        </>}
      </div>
      <div className="d-flex gap-2 mb-2">
        <button className={btn} disabled={!i} onClick={() => move(i, -1)}>Move up</button>
        <button className={btn} disabled={i === nodes.length - 1} onClick={() => move(i, 1)}>Move down</button>
        <button className={btn} onClick={() => change(nodes.filter((_, j) => i !== j))}>Remove</button>
      </div>
      {!node.route && <div className="ps-3 border-start"><NavigationEditor nodes={node.children} routes={routes} flags={flags}
        change={children => replace(i, { children })} depth={depth + 1} /></div>}
    </details>)}
    <div className="d-flex gap-2">
      <button className={btn} onClick={() => change([...nodes, newLink()])}>Add link</button>
      {depth < 5 && <button className={btn} onClick={() => change([...nodes, { label: 'New group', children: [newLink()] }])}>Add group</button>}
    </div>
  </div>
}

function Preview({ nodes }) {
  return <ul>{nodes.map((n, i) => <li key={i}>{n.label} {n.route && <small className="text-muted">{n.route}</small>}
    {n.children && <Preview nodes={n.children} />}</li>)}</ul>
}

export default function CampusStudio() {
  const [workspace, setWorkspace] = useState(null)
  const [doc, setDoc] = useState(null)
  const [tab, setTab] = useState('Navigation')
  const [role, setRole] = useState('Student')
  const [preview, setPreview] = useState(null)
  const [jobs, setJobs] = useState([])
  const [flag, setFlag] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const dirty = workspace && JSON.stringify(doc) !== JSON.stringify(workspace.document)
  async function reload() {
    const { data } = await api.get('/cms/workspace')
    setWorkspace(data)
    setDoc(data.document)
    setPreview(null)
  }
  async function run(work) {
    setBusy(true); setError(''); setFeedback('')
    try { await work() } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }
  useEffect(() => { run(reload) }, [])
  const refreshJobs = async () => setJobs((await api.get('/cms/jobs')).data)
  const update = patch => { setDoc({ ...doc, ...patch }); setPreview(null); setFeedback('') }
  const ruleChange = (i, patch) => update({ rules: doc.rules.map((rule, j) => i === j ? { ...rule, ...patch } : rule) })
  const release = (operation, message) => run(async () => {
    await operation()
    await reload()
    window.dispatchEvent(new Event('campus-published'))
    setFeedback(message)
  })
  const expected = { expected_version: workspace?.version }
  return <section>
    <header className="mb-3"><h1>Campus CMS</h1>
      {workspace && <p className="text-muted">Live version {workspace.live} · Workspace {workspace.version}{dirty && ' · Unsaved changes'}</p>}
    </header>
    {error && <div role="alert" className="alert alert-danger">{error} <button className={btn} onClick={() => run(reload)}>Reload workspace</button></div>}
    {feedback && <p role="status" className="alert alert-success">{feedback}</p>}
    {workspace && <fieldset disabled={busy} className="border-0 p-0">
      <div className="d-flex flex-wrap gap-2 mb-3">
        {['Navigation', 'Appearance', 'Feature flags', 'Automations', 'Releases', 'Activity'].map(name =>
          <button key={name} aria-pressed={tab === name} className={tab === name ? 'btn btn-crimson' : btn} onClick={() => {
            setTab(name)
            if (name === 'Activity') run(refreshJobs)
          }}>{name}</button>)}
      </div>
      <div className="card p-3 mb-3">
        <h2 className="h5">{tab}</h2>
        {tab === 'Appearance' && <AppearanceEditor value={doc.appearance} onChange={appearance => update({ appearance })} />}
        {tab === 'Navigation' && <>
          <NavigationEditor nodes={doc.navigation} routes={workspace.routes} flags={doc.flags} change={navigation => update({ navigation })} />
          <div className="d-flex align-items-end gap-2 mt-3">
            <Options title="Preview audience" value={role} values={{ Student: 'Student', Teacher: 'Teacher', Faculty: 'Faculty', Admin: 'Admin' }} onChange={v => { setRole(v); setPreview(null) }} />
            <button className={btn} onClick={() => run(async () => setPreview((await api.post('/cms/preview/' + role, doc)).data))}>Preview menu</button>
          </div>
          {preview && <div className="mt-2">{preview.length ? <Preview nodes={preview} /> : 'No visible links for this audience.'}</div>}
        </>}
        {tab === 'Feature flags' && <>
          {Object.keys(doc.flags).map(f => <label key={f} className="mb-2"><input type="checkbox" checked={doc.flags[f]} onChange={e => update({ flags: { ...doc.flags, [f]: e.target.checked } })} /> {f}</label>)}
          <div className="d-flex align-items-end gap-2">
            <Field title="New flag name"><input className="form-control" value={flag} placeholder="campus_events" onChange={e => setFlag(e.target.value)} /></Field>
            <button className={btn} disabled={!/^[a-z][a-z0-9_]{0,39}$/.test(flag) || Object.hasOwn(doc.flags, flag)}
              onClick={() => { update({ flags: { ...doc.flags, [flag]: false } }); setFlag('') }}>Add flag</button>
          </div>
        </>}
        {tab === 'Automations' && <>
          {doc.rules.map((r, i) => <div key={i} className="border-bottom pb-3 mb-3 d-flex flex-wrap gap-2 align-items-end">
            <Field title="Rule name"><input className="form-control" value={r.name} onChange={e => ruleChange(i, { name: e.target.value })} /></Field>
            <Options title="Trigger" value={r.event} values={{ 'complaint.created': 'Complaint filed', 'event.created': 'Event created', 'talent.approved': 'Talent project approved' }}
              onChange={v => ruleChange(i, { event: v, equals: null })} />
            {r.event === 'complaint.created' ? <Options title="Category" value={r.equals || ''} values={{ '': 'Any category', ...Object.fromEntries(workspace.categories.map(c => [c, c])) }}
              onChange={v => ruleChange(i, { equals: v || null })} /> :
              <Field title={r.event === 'talent.approved' ? 'Skill (blank for any)' : 'Venue (blank for any)'}><input className="form-control" value={r.equals || ''} onChange={e => ruleChange(i, { equals: e.target.value || null })} /></Field>}
            <Options title="Action" value={r.action} values={workspace.webhook_available ? actions : { admin_notice: actions.admin_notice, review_task: actions.review_task, ...(r.action === 'webhook' ? { webhook: actions.webhook } : {}) }}
              onChange={v => ruleChange(i, { action: v })} />
            <Field title="Message"><input className="form-control" maxLength={200} value={r.message} onChange={e => ruleChange(i, { message: e.target.value })} /></Field>
            <button className={btn} onClick={() => update({ rules: doc.rules.filter((_, j) => i !== j) })}>Remove rule</button>
          </div>)}
          <button className={btn} disabled={doc.rules.length >= 16} onClick={() => update({ rules: [...doc.rules,
            { name: '', event: 'complaint.created', equals: null, action: 'review_task', message: '' }] })}>Add automation</button>
        </>}
        {tab === 'Releases' && workspace.version !== workspace.live && <section className="mb-3">
          <h3 className="h6">Changes from the live release</h3>
          {['appearance', 'navigation', 'flags', 'rules'].map(key => {
            const live = workspace.live_document?.[key]
            if (JSON.stringify(live) === JSON.stringify(doc[key])) return null
            return <details key={key}><summary>{key}</summary><div className="row">
              {Object.entries({ Live: live, Proposed: doc[key] }).map(([name, value]) => <div className="col-md-6" key={name}>
                <b>{name}</b><pre className="border p-2">{JSON.stringify(value, null, 2)}</pre></div>)}
            </div></details>
          })}
        </section>}
        {tab === 'Releases' && <div>{[...workspace.history, { id: 0 }].map(row => <div key={row.id} className="d-flex justify-content-between align-items-center border-bottom py-2">
          <span>{row.id ? 'Version ' + row.id : 'Campus defaults'} {row.created_at && <small> · {row.created_at.replace('T', ' ').slice(0, 16)}</small>}</span>
          <button className={btn} disabled={dirty || workspace.live === row.id} onClick={() => release(() => api.post('/cms/rollback/' + row.id, expected), workspace.peer_approval ? 'Restore saved for independent approval.' : 'Version restored.')}>{workspace.peer_approval ? 'Propose restore' : 'Restore'}</button>
        </div>)}</div>}
        {tab === 'Activity' && <>
          <div><button className={btn} onClick={() => run(refreshJobs)}>Refresh activity</button></div>
          {!jobs.length && <p className="my-3">No automation activity yet.</p>}
          {jobs.map(j => <article key={j.id} className="border-bottom py-2"><b>{j.rule_name}</b> · {j.status}
            <div>{j.message}</div><small>{j.event} #{j.entity_id} · Release {j.revision_id}</small>
            {j.status === 'open' && <button className={btn + ' ms-2'} onClick={() => run(async () => { await api.post('/cms/jobs/' + j.id + '/complete'); await refreshJobs() })}>Complete review</button>}
          </article>)}
          {jobs.length > 0 && jobs.length % 50 === 0 && <button className={btn} onClick={() => run(async () => {
            const { data } = await api.get('/cms/jobs', { params: { before: jobs[jobs.length - 1].id } })
            setJobs([...jobs, ...data]); if (!data.length) setFeedback('End of activity.')
          })}>Load older activity</button>}
        </>}
      </div>
      {workspace.peer_approval && <p className="small">{workspace.own_draft ? 'Another administrator must publish your draft.' : 'Independent approval is enabled for publication and rollback.'}</p>}
      <div className="d-flex gap-2">
        <button className={btn} disabled={!dirty} onClick={() => release(() => api.put('/cms/draft', { ...expected, document: doc }), 'Draft saved.')}>Save draft</button>
        <button className="btn btn-crimson" disabled={dirty || workspace.version === workspace.live || (workspace.peer_approval && workspace.own_draft)}
          onClick={() => release(() => api.post('/cms/publish', expected), 'Campus configuration published.')}>Publish draft</button>
      </div>
    </fieldset>}
  </section>
}

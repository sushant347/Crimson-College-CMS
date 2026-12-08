import { themeVariables, defaultAppearance } from '../context/AppearanceContext'

export default function AppearanceEditor({ value = defaultAppearance, onChange }) {
  const set = (name, input) => onChange({ ...value, [name]: input })
  return <div className="row g-3">
    <div className="col-lg-7 d-grid gap-3">
      {[['site_name', 'Site name', 80], ['institution', 'College name', 80], ['mark', 'Brand initials', 4],
        ['login_message', 'Sign-in message', 240], ['announcement', 'Campus banner (optional)', 200]].map(([name, label, limit]) =>
        <label key={name}>{label}<input className="form-control" maxLength={limit} value={value[name]} onChange={e => set(name, e.target.value)} /></label>)}
      <div className="d-flex gap-3 flex-wrap">
        <label>Brand color<input type="color" className="form-control form-control-color" value={value.accent} onChange={e => set('accent', e.target.value)} /></label>
        <label>Navigation position<select className="form-select" value={value.navigation_layout} onChange={e => set('navigation_layout', e.target.value)}>
          <option value="left">Left sidebar</option><option value="right">Right sidebar</option><option value="top">Top navigation</option>
        </select></label>
        <label>Spacing<select className="form-select" value={value.density} onChange={e => set('density', e.target.value)}>
          <option value="comfortable">Comfortable</option><option value="compact">Compact</option>
        </select></label>
      </div>
    </div>
    <div className="col-lg-5"><div className="border rounded overflow-hidden" style={themeVariables(value.accent)}>
      <div className="p-3 text-white" style={{ background: 'var(--crimson)' }}><strong>{value.mark} · {value.site_name}</strong><div>{value.institution}</div></div>
      <div className="p-3"><h3 className="h6">Sign-in preview</h3><p>{value.login_message}</p>
        {value.announcement && <div className="campus-banner">{value.announcement}</div>}
      </div>
    </div></div>
  </div>
}

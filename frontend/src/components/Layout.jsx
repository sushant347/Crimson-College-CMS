/** Application chrome: crimson sidebar, white topbar, page outlet. */
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import ErrorBoundary from './ErrorBoundary'
import { useAuth } from '../context/AuthContext'
import { initials } from '../utils/format'

import api from '../api/client'

function MenuTree({ nodes, close }) {
  return nodes.map((node, index) => node.route ? (
    <NavLink key={index} to={node.route} data-accent={MODULE_FOR_PATH[node.route] || 'home'}
      className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`} onClick={close}>
      <span className="nav-dot" aria-hidden="true" />
      <span className="ico" aria-hidden="true">{node.icon}</span>{node.label}
    </NavLink>
  ) : (
    <div key={index}><div className="sidebar-section">{node.label}</div>
      <MenuTree nodes={node.children} close={close} />
    </div>
  ))
}

/** Which module a path belongs to, so the page can take its accent. */
const MODULE_FOR_PATH = {
  '/cms': 'admin',
  '/notices': 'notices',
  '/schedule': 'academics',
  '/academics': 'academics',
  '/academics/entry': 'academics',
  '/assignments': 'academics',
  '/subjects': 'academics',
  '/complaints': 'complaints',
  '/verify': 'complaints',
  '/events': 'events',
  '/lost-found': 'lostfound',
  '/analytics': 'admin',
  '/users': 'admin',
  '/audit-logs': 'admin',
}

const TITLES = {
  '/talent': 'Talent showcase', '/cms': 'Campus CMS', '/dashboard': 'Dashboard', '/notices': 'Notice Board', '/schedule': 'Class Schedule',
  '/academics': 'My Academics', '/academics/entry': 'Attendance & Marks',
  '/assignments': 'Assignments',
  '/subjects': 'Subjects', '/complaints': 'Complaints', '/events': 'Events',
  '/lost-found': 'Lost & Found', '/verify': 'Receipt Lookup', '/users': 'User Management',
  '/audit-logs': 'Audit Trail', '/analytics': 'Analytics', '/profile': 'My Profile',
}

export default function Layout() {
  const { user, role, logout, profile } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)

  const [menu, setMenu] = useState([])
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let active = true
    const load = () => api.get('/cms/navigation').then(({ data }) => {
      if (active) { setMenu(data); setFailed(false) }
    }).catch(() => { if (active) setFailed(true) })
    setMenu([])
    load()
    window.addEventListener('campus-published', load)
    window.addEventListener('focus', load)
    return () => {
      active = false
      window.removeEventListener('campus-published', load)
      window.removeEventListener('focus', load)
    }
  }, [role, user?.user_id])

  const handleLogout = () => { logout(); navigate('/login') }

  // On mobile the sidebar is an overlay. Closing it whenever the route changes
  // means a user who taps a link is not left staring at the menu they just
  // used, having to dismiss it manually.
  useEffect(() => { setOpen(false) }, [location.pathname])
  const displayName = profile?.full_name || user?.email?.split('@')[0] || 'User'

  return (
    <div className="app-shell">
      {/* Keyboard users tab here first and can jump past the navigation
          instead of tabbing through every link on every page. */}
      <a href="#main-content" className="skip-link">Skip to main content</a>

      <aside className={`sidebar ${open ? 'open' : ''}`}
             aria-label="Main navigation">
        <div className="sidebar-brand d-flex align-items-center">
          <span className="brand-mark">CS</span>
          <span>
            <div className="brand-name">Campus Service Hub</div>
            <div className="brand-sub">Crimson College of Technology</div>
          </span>
        </div>

        <nav id="main-navigation" aria-label="Campus pages">
          {failed && <NavLink className="sidebar-link" to="/dashboard">Dashboard</NavLink>}
          <MenuTree nodes={menu} close={() => setOpen(false)} />
          {role === 'Admin' && <NavLink className="sidebar-link" to="/cms">Campus CMS</NavLink>}
        </nav>

        <div className="sidebar-footer">
          Signed in as<br /><b style={{ color: '#FFFFFF' }}>{role}</b>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="d-flex align-items-center gap-2">
            <button className="btn btn-ghost btn-sm-flat d-lg-none"
                    aria-label={open ? 'Close navigation menu' : 'Open navigation menu'}
                    aria-expanded={open}
                    aria-controls="main-navigation"
                    onClick={() => setOpen((v) => !v)}>☰</button>
            <span className="topbar-title">{TITLES[location.pathname] || 'Campus Service Hub'}</span>
          </div>
          <div className="topbar-user">
            <span className="avatar" aria-hidden="true">{initials(displayName)}</span>
            <span className="d-none d-sm-inline">
              <b>{displayName}</b>
              <span className="small-muted"> · {user?.email}</span>
            </span>
            <button className="btn btn-outline-crimson btn-sm-flat" onClick={handleLogout}>
              Log out
            </button>
          </div>
        </header>

        {/* An inner boundary: a failing page keeps the navigation usable, so
            the user can simply click somewhere else. */}
        {/* data-module drives --accent, which colours the page heading, card
            headers and stat borders. The sidebar and topbar stay crimson, so
            the brand still leads. */}
        <main className="page" id="main-content" tabIndex="-1"
              data-module={MODULE_FOR_PATH[location.pathname] || 'home'}>
          <ErrorBoundary scope="page">
            <Outlet />
          </ErrorBoundary>
        </main>
      </div>
    </div>
  )
}

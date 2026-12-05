/** Application chrome: crimson sidebar, white topbar, page outlet. */
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import ErrorBoundary from './ErrorBoundary'
import { useAuth } from '../context/AuthContext'
import { initials } from '../utils/format'

/** Nav entries with the roles allowed to see each one. */
/**
 * Navigation.
 *
 * Each entry carries an `accent`, which colours a small bar beside its label.
 * With sixteen screens across four roles, hue is a faster way to find your
 * place than reading every label — and it costs nothing, because the colour is
 * the same one the destination page uses for its own heading.
 */
const NAV = [
  { section: 'Overview', items: [
    { to: '/dashboard', label: 'My Day', icon: '▣', accent: 'home', roles: ['Student'] },
    { to: '/dashboard', label: 'Dashboard', icon: '▣', accent: 'home', roles: ['Teacher', 'Faculty', 'Admin'] },
    { to: '/notices', label: 'Notice Board', icon: '▤', accent: 'notices', roles: ['Student', 'Teacher', 'Faculty', 'Admin'] },
  ]},
  { section: 'Academics', items: [
    { to: '/schedule', label: 'Class Schedule', icon: '▦', accent: 'academics', roles: ['Student', 'Teacher', 'Faculty', 'Admin'] },
    { to: '/academics', label: 'My Academics', icon: '◈', accent: 'academics', roles: ['Student'] },
    { to: '/academics/entry', label: 'Attendance & Marks', icon: '☑', accent: 'academics', roles: ['Teacher', 'Faculty', 'Admin'] },
    { to: '/assignments', label: 'Assignments', icon: '✎', accent: 'academics', roles: ['Student', 'Teacher', 'Faculty', 'Admin'] },
    { to: '/subjects', label: 'Subjects', icon: '▥', accent: 'academics', roles: ['Faculty', 'Admin'] },
  ]},
  { section: 'Campus Services', items: [
    { to: '/complaints', label: 'Complaints', icon: '⚑', accent: 'complaints', roles: ['Student', 'Teacher', 'Faculty', 'Admin'] },
    { to: '/events', label: 'Events', icon: '★', accent: 'events', roles: ['Student', 'Teacher', 'Faculty', 'Admin'] },
    { to: '/lost-found', label: 'Lost & Found', icon: '◎', accent: 'lostfound', roles: ['Student', 'Teacher', 'Faculty', 'Admin'] },
    { to: '/verify', label: 'Receipt Lookup', icon: '▩', accent: 'complaints', roles: ['Teacher', 'Faculty', 'Admin'] },
  ]},
  { section: 'Administration', items: [
    { to: '/analytics', label: 'Analytics', icon: '◲', accent: 'admin', roles: ['Faculty', 'Admin'] },
    { to: '/users', label: 'User Management', icon: '◧', accent: 'admin', roles: ['Faculty', 'Admin'] },
    { to: '/audit-logs', label: 'Audit Trail', icon: '☰', accent: 'admin', roles: ['Admin'] },
  ]},
  { section: 'Account', items: [
    { to: '/profile', label: 'My Profile', icon: '◔', accent: 'home', roles: ['Student', 'Teacher', 'Faculty', 'Admin'] },
  ]},
]

/** Which module a path belongs to, so the page can take its accent. */
const MODULE_FOR_PATH = {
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
  '/dashboard': 'Dashboard', '/notices': 'Notice Board', '/schedule': 'Class Schedule',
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

        {NAV.map((group) => {
          const items = group.items.filter((item) => item.roles.includes(role))
          if (!items.length) return null
          return (
            <div key={group.section}>
              <div className="sidebar-section">{group.section}</div>
              {items.map((item) => (
                <NavLink key={item.to} to={item.to}
                         data-accent={item.accent}
                         className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
                         onClick={() => setOpen(false)}>
                  <span className="nav-dot" aria-hidden="true" />
                  <span className="ico" aria-hidden="true">{item.icon}</span>{item.label}
                </NavLink>
              ))}
            </div>
          )
        })}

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

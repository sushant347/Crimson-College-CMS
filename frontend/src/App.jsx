/**
 * Route table.
 *
 * Every page is loaded with `React.lazy`, so the browser downloads only the
 * route it is actually showing. Before this the entire application — every
 * panel, Chart.js and the QR library included — was in one 553 KB bundle that a
 * user had to download in full just to see the login screen.
 *
 * Each protected route declares the roles allowed to reach it, mirroring the
 * backend's guards so the navigation a user sees matches what the API will
 * actually permit. The server enforces the same rules independently; this is
 * for user experience, never the only line of defence.
 */
import { Suspense, lazy } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import ErrorBoundary from './components/ErrorBoundary'
import { useAuth } from './context/AuthContext'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'
import { Loader } from './components/Common'

// ── Lazily loaded pages ─────────────────────────────────────────────────────
// Login and Register are the first thing an unauthenticated visitor needs, so
// they are the smallest possible download; everything else arrives on demand.
const Login = lazy(() => import('./pages/Login'))
const Register = lazy(() => import('./pages/Register'))
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'))
const ResetPassword = lazy(() => import('./pages/ResetPassword'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const StudentDashboard = lazy(() => import('./pages/StudentDashboard'))
const NoticesPanel = lazy(() => import('./pages/NoticesPanel'))
const Schedule = lazy(() => import('./pages/Schedule'))
const Assignments = lazy(() => import('./pages/Assignments'))
const ComplaintsPanel = lazy(() => import('./pages/ComplaintsPanel'))
const EventsPanel = lazy(() => import('./pages/EventsPanel'))
const LostFoundPanel = lazy(() => import('./pages/LostFoundPanel'))
const Profile = lazy(() => import('./pages/Profile'))
const StudentAcademics = lazy(() => import('./pages/StudentAcademics'))
const TeacherAcademics = lazy(() => import('./pages/TeacherAcademics'))
const Subjects = lazy(() => import('./pages/Subjects'))
const Users = lazy(() => import('./pages/Users'))
const AdminDashboard = lazy(() => import('./pages/AdminDashboard'))
const TalentShowcase = lazy(() => import('./pages/TalentShowcase'))
const CampusStudio = lazy(() => import('./pages/CampusStudio'))
const AuditLogPanel = lazy(() => import('./pages/AuditLogPanel'))
const Verify = lazy(() => import('./pages/Verify'))
const NotFound = lazy(() => import('./pages/NotFound'))

const ALL = ['Student', 'Teacher', 'Faculty', 'Admin']
const STAFF = ['Teacher', 'Faculty', 'Admin']
const STUDENT = ['Student']
const ADMIN = ['Admin']
const ADMIN_FACULTY = ['Faculty', 'Admin']

/** Sends each role to the home screen built for it. */
function RoleHome() {
  const { role } = useAuth()
  return role === 'Student' ? <StudentDashboard /> : <Dashboard />
}

/** Wraps a lazily loaded page in its own boundary and loading state. */
function Page({ children }) {
  return (
    <ErrorBoundary scope="page">
      <Suspense fallback={<Loader label="Loading…" />}>{children}</Suspense>
    </ErrorBoundary>
  )
}

export default function App() {
  return (
    <Routes>
      {/* Public */}
      <Route path="/login" element={<Page><Login /></Page>} />
      <Route path="/register" element={<Page><Register /></Page>} />
      <Route path="/forgot-password" element={<Page><ForgotPassword /></Page>} />
      <Route path="/reset-password" element={<Page><ResetPassword /></Page>} />

      {/* Authenticated shell */}
      <Route element={<ProtectedRoute allow={ALL}><Layout /></ProtectedRoute>}>
        {/* Students get a different home screen entirely — ordered by urgency
            rather than by category, because they are asking "what do I do
            today?" not "how is the institution doing?". */}
        <Route path="/dashboard" element={<Page><RoleHome /></Page>} />
        <Route path="/notices" element={<Page><NoticesPanel /></Page>} />
        <Route path="/schedule" element={<Page><Schedule /></Page>} />
        <Route path="/assignments" element={<Page><Assignments /></Page>} />
        <Route path="/complaints" element={<Page><ComplaintsPanel /></Page>} />
        <Route path="/events" element={<Page><EventsPanel /></Page>} />
        <Route path="/lost-found" element={<Page><LostFoundPanel /></Page>} />
        <Route path="/profile" element={<Page><Profile /></Page>} />

        {/* Academic module — one route per audience, guarded to match the
            backend's role scoping. */}
        <Route path="/academics" element={
          <ProtectedRoute allow={STUDENT}><Page><StudentAcademics /></Page></ProtectedRoute>} />
        <Route path="/academics/entry" element={
          <ProtectedRoute allow={STAFF}><Page><TeacherAcademics /></Page></ProtectedRoute>} />

        <Route path="/subjects" element={
          <ProtectedRoute allow={ADMIN_FACULTY}><Page><Subjects /></Page></ProtectedRoute>} />
        <Route path="/users" element={
          <ProtectedRoute allow={ADMIN_FACULTY}><Page><Users /></Page></ProtectedRoute>} />
        <Route path="/analytics" element={
          <ProtectedRoute allow={ADMIN_FACULTY}><Page><AdminDashboard /></Page></ProtectedRoute>} />

        {/* The audit trail is Admin-only: it reveals who did what, so a Teacher
            could infer which student filed which complaint. */}
        <Route path="/talent" element={<Page><TalentShowcase /></Page>} />
        <Route path="/cms" element={<ProtectedRoute allow={ADMIN}><Page><CampusStudio /></Page></ProtectedRoute>} />
        <Route path="/audit-logs" element={
          <ProtectedRoute allow={ADMIN}><Page><AuditLogPanel /></Page></ProtectedRoute>} />
        <Route path="/verify" element={
          <ProtectedRoute allow={STAFF}><Page><Verify /></Page></ProtectedRoute>} />
      </Route>

      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Page><NotFound /></Page>} />
    </Routes>
  )
}

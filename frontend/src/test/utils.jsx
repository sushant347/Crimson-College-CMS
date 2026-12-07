/**
 * Shared test helpers.
 *
 * The aim is that each test reads as a statement about behaviour — "a reused
 * ticket shows REJECTED" — rather than as a pile of provider setup. Everything
 * repetitive lives here.
 */
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'

import { AuthProvider } from '../context/AuthContext'
import { ConfirmProvider } from '../components/Common'

// ── Fixture accounts ────────────────────────────────────────────────────────
// Shaped exactly like the API's UserWithProfile, so a component that reads a
// field the real API does not send will fail here rather than in production.
export const STUDENT = {
  user_id: 6,
  email: 'student1@crimson.edu.np',
  role: 'Student',
  is_active: true,
  department: null,
  created_at: '2026-01-10T09:00:00',
  student_profile: {
    student_id: 1,
    user_id: 6,
    roll_no: '24080001',
    full_name: 'Asmita Subedi',
    semester: 3,
    department: 'BCA',
    phone: '9800000000',
    batch_year: 2024,
    created_at: '2026-01-10T09:00:00',
  },
}

export const TEACHER = {
  user_id: 4,
  email: 'teacher1@crimson.edu.np',
  role: 'Teacher',
  is_active: true,
  department: 'BCA',
  created_at: '2026-01-10T09:00:00',
  student_profile: null,
}

export const ADMIN = {
  user_id: 1,
  email: 'admin@crimson.edu.np',
  role: 'Admin',
  is_active: true,
  department: null,
  created_at: '2026-01-10T09:00:00',
  student_profile: null,
}

/**
 * Render a component inside the providers it expects.
 *
 * `user` seeds the auth context with the readable CSRF session hint and stubs
 * the `/auth/me` call the provider makes on mount.
 */
export function renderWithProviders(ui, { user = null, route = '/', path = null } = {}) {
  if (user) {
    document.cookie = 'csh_csrf=test-csrf-token; path=/'
  }

  const markup = path ? (
    <Routes>
      <Route path={path} element={ui} />
    </Routes>
  ) : ui

  return {
    user: userEvent.setup(),
    ...render(
      <MemoryRouter initialEntries={[route]}>
        <AuthProvider><ConfirmProvider>{markup}</ConfirmProvider></AuthProvider>
      </MemoryRouter>,
    ),
  }
}

/** Render without the auth provider, for components that do not need it. */
export function renderRoute(ui, { route = '/' } = {}) {
  return {
    user: userEvent.setup(),
    ...render(<MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>),
  }
}

// ── axios stubbing ──────────────────────────────────────────────────────────
/**
 * Build a mock for the shared axios instance.
 *
 * Routes are matched by substring against the URL, which keeps a test's intent
 * visible: `{ '/auth/me': STUDENT }` reads better than a hand-written
 * implementation branching on arguments.
 */
export function mockApi(routes = {}) {
  const find = (url) => {
    const key = Object.keys(routes).find((pattern) => url.includes(pattern))
    return key === undefined ? undefined : routes[key]
  }

  const respond = (url) => {
    const match = find(url)
    if (match === undefined) {
      // An unmocked call is a test bug, not a silent empty response.
      return Promise.reject(
        Object.assign(new Error(`No mock for ${url}`), {
          response: { status: 404, data: { detail: `No mock for ${url}` } },
        }),
      )
    }
    if (match instanceof Error) return Promise.reject(match)
    return Promise.resolve({ data: match, headers: {} })
  }

  return {
    get: vi.fn((url) => respond(url)),
    post: vi.fn((url) => respond(url)),
    put: vi.fn((url) => respond(url)),
    delete: vi.fn((url) => respond(url)),
  }
}

/** An axios-shaped rejection, for testing error paths. */
export function apiError(status, detail) {
  return Object.assign(new Error(detail), {
    response: { status, data: { detail } },
  })
}

// ── Domain fixtures ─────────────────────────────────────────────────────────
/** An attendance timeseries payload, matching the real endpoint's shape. */
export function attendanceTimeseries({ atRisk = false } = {}) {
  const percentage = atRisk ? 62.5 : 88.0
  return {
    student_id: 1,
    roll_no: '24080001',
    full_name: 'Asmita Subedi',
    semester: 3,
    department: 'BCA',
    threshold: 75,
    date_from: '2026-07-01',
    date_to: '2026-07-30',
    total_classes: 40,
    total_present: atRisk ? 25 : 35,
    total_absent: atRisk ? 15 : 5,
    overall_percentage: percentage,
    eligible: !atRisk,
    by_date: [],
    by_month: [],
    status_split: [
      { label: 'Present', value: atRisk ? 25 : 35 },
      { label: 'Absent', value: atRisk ? 15 : 5 },
    ],
    by_subject: [
      {
        subject_id: 1,
        subject_code: 'CMP202',
        subject_name: 'Database Management Systems',
        total_classes: 20,
        attended: atRisk ? 12 : 18,
        absent: atRisk ? 8 : 2,
        percentage,
        below_threshold: atRisk,
        can_miss: atRisk ? 0 : 4,
        must_attend: atRisk ? 5 : 0,
        note: atRisk
          ? 'Attend the next 5 classes without missing any to return above the line.'
          : 'You can miss 4 more classes and stay eligible.',
        points: [],
      },
    ],
  }
}

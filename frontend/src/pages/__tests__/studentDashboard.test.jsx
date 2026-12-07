/**
 * The student dashboard and the role guard.
 *
 * The dashboard's job is to answer "am I in trouble, and what do I do today?",
 * so these tests check the *verdict* and the *actionable sentence* — the two
 * things a percentage alone cannot give.
 */
import { screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  ADMIN, STUDENT, TEACHER, attendanceTimeseries, renderWithProviders,
} from '../../test/utils'

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual('../../api/client')
  return {
    ...actual,
    default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  }
})

const { default: api } = await import('../../api/client')
const { default: StudentDashboard } = await import('../StudentDashboard')
const { default: ProtectedRoute } = await import('../../components/ProtectedRoute')

/** Wire up every call the dashboard makes on mount. */
function mockDashboard({ atRisk = false, assignments = [], schedule = [] } = {}) {
  api.get.mockImplementation((url) => {
    if (url.includes('/auth/me')) return Promise.resolve({ data: STUDENT })
    if (url.includes('/attendance/student/')) {
      return Promise.resolve({ data: attendanceTimeseries({ atRisk }) })
    }
    if (url.includes('/academics/schedule')) return Promise.resolve({ data: schedule })
    if (url.includes('/academics/assignments')) return Promise.resolve({ data: assignments })
    if (url.includes('/notices')) return Promise.resolve({ data: [] })
    if (url.includes('/complaints')) return Promise.resolve({ data: [] })
    if (url.includes('/events/me/registrations')) return Promise.resolve({ data: [] })
    return Promise.resolve({ data: [] })
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
})

// ═══════════════════════════════════════════════════════════════════════════
describe('Exam eligibility verdict', () => {
  it('states plainly that a student is eligible', async () => {
    mockDashboard({ atRisk: false })
    renderWithProviders(<StudentDashboard />, { user: STUDENT })

    expect(await screen.findByText(/eligible to sit examinations/i)).toBeInTheDocument()
  })

  it('names the subjects putting a student at risk', async () => {
    mockDashboard({ atRisk: true })
    const { container } = renderWithProviders(<StudentDashboard />, { user: STUDENT })

    expect(await screen.findByText(/at risk in 1 subject/i)).toBeInTheDocument()
    // Naming the subject is the difference between a warning and an action.
    // Scoped to the verdict: the code also appears in the subject row below.
    const panel = document.querySelector('.verdict-panel')
    expect(within(panel).getByText(/CMP202/)).toBeInTheDocument()
  })

  it('marks the panel with the state, not just the words', async () => {
    mockDashboard({ atRisk: true })
    const { container } = renderWithProviders(<StudentDashboard />, { user: STUDENT })

    await screen.findByText(/at risk in/i)
    expect(document.querySelector('.verdict-panel')).toHaveClass('is-risk')
  })

  it('shows the overall percentage alongside the verdict', async () => {
    mockDashboard({ atRisk: false })
    const { container } = renderWithProviders(<StudentDashboard />, { user: STUDENT })

    await screen.findByText(/eligible to sit/i)
    const figure = document.querySelector('.verdict-figure')
    expect(within(figure).getByText('88%')).toBeInTheDocument()
  })
})

// ═══════════════════════════════════════════════════════════════════════════
describe('Attendance headroom', () => {
  it('tells a safe student how many classes they can still miss', async () => {
    // The whole point of the feature: a number of classes, not a percentage.
    mockDashboard({ atRisk: false })
    renderWithProviders(<StudentDashboard />, { user: STUDENT })

    expect(await screen.findByText(/you can miss 4 more classes and stay eligible/i))
      .toBeInTheDocument()
  })

  it('tells a failing student exactly how to recover', async () => {
    mockDashboard({ atRisk: true })
    renderWithProviders(<StudentDashboard />, { user: STUDENT })

    expect(await screen.findByText(/attend the next 5 classes without missing any/i))
      .toBeInTheDocument()
  })

  it('shows the classes attended out of those held', async () => {
    mockDashboard({ atRisk: false })
    renderWithProviders(<StudentDashboard />, { user: STUDENT })

    expect(await screen.findByText(/18 attended of 20 held/i)).toBeInTheDocument()
  })

  it('flags an at-risk subject on the row itself', async () => {
    mockDashboard({ atRisk: true })
    const { container } = renderWithProviders(<StudentDashboard />, { user: STUDENT })

    await screen.findByText(/at risk in/i)
    expect(document.querySelector('.stu-subject')).toHaveClass('at-risk')
  })
})

// ═══════════════════════════════════════════════════════════════════════════
describe('Today and deadlines', () => {
  it('says so when there are no classes today', async () => {
    mockDashboard({ schedule: [] })
    renderWithProviders(<StudentDashboard />, { user: STUDENT })

    // Wait on the greeting rather than a phrase that also appears elsewhere.
    await screen.findByText(/good (morning|afternoon|evening)/i)
    // The `{todayName}` interpolation splits this across text nodes, so match
    // on the element's full textContent rather than a single node.
    expect(
      screen.getByText((_, element) =>
        element?.className === 'stu-empty'
        && /no classes scheduled/i.test(element.textContent)),
    ).toBeInTheDocument()
  })

  it('counts down to an upcoming deadline', async () => {
    const inThreeDays = new Date()
    inThreeDays.setDate(inThreeDays.getDate() + 3)

    mockDashboard({
      assignments: [{
        assignment_id: 1,
        title: 'Lab Report 1',
        due_date: inThreeDays.toISOString().slice(0, 10),
        subject: { code: 'CMP202' },
        file_url: null,
      }],
    })
    renderWithProviders(<StudentDashboard />, { user: STUDENT })

    expect(await screen.findByText('Lab Report 1')).toBeInTheDocument()
    expect(screen.getByText('3')).toBeInTheDocument()
  })

  it('marks an overdue assignment as late', async () => {
    const twoDaysAgo = new Date()
    twoDaysAgo.setDate(twoDaysAgo.getDate() - 2)

    mockDashboard({
      assignments: [{
        assignment_id: 2,
        title: 'Case Study',
        due_date: twoDaysAgo.toISOString().slice(0, 10),
        subject: { code: 'CMP202' },
        file_url: null,
      }],
    })
    const { container } = renderWithProviders(<StudentDashboard />, { user: STUDENT })

    await screen.findByText('Case Study')
    expect(document.querySelector('.stu-deadline')).toHaveClass('due-overdue')
    expect(screen.getByText(/days late/i)).toBeInTheDocument()
  })

  it('greets the student by their first name', async () => {
    mockDashboard()
    renderWithProviders(<StudentDashboard />, { user: STUDENT })

    expect(await screen.findByText(/good (morning|afternoon|evening), asmita/i))
      .toBeInTheDocument()
  })
})

// ═══════════════════════════════════════════════════════════════════════════
describe('Visual separation from the staff dashboard', () => {
  it('uses the student layout, not the staff metric grid', async () => {
    // The design decision, asserted: no shared Stat/Card grid on this screen.
    mockDashboard()
    renderWithProviders(<StudentDashboard />, { user: STUDENT })

    await screen.findByText(/good (morning|afternoon|evening)/i)
    expect(document.querySelector('.verdict-panel')).toBeInTheDocument()
    expect(document.querySelector('.stu-greeting')).toBeInTheDocument()
    // The design decision, asserted: the staff metric grid does not appear here.
    expect(document.querySelector('.stat')).toBeNull()
  })
})

// ═══════════════════════════════════════════════════════════════════════════
describe('ProtectedRoute', () => {
  const Secret = () => <div>Admin only content</div>

  it('lets an allowed role through', async () => {
    api.get.mockResolvedValue({ data: ADMIN })
    renderWithProviders(
      <ProtectedRoute allow={['Admin']}><Secret /></ProtectedRoute>,
      { user: ADMIN },
    )
    expect(await screen.findByText('Admin only content')).toBeInTheDocument()
  })

  it('blocks a role that is not allowed, and says why', async () => {
    api.get.mockResolvedValue({ data: TEACHER })
    renderWithProviders(
      <ProtectedRoute allow={['Admin']}><Secret /></ProtectedRoute>,
      { user: TEACHER },
    )

    expect(await screen.findByText(/access denied/i)).toBeInTheDocument()
    expect(screen.queryByText('Admin only content')).not.toBeInTheDocument()
    // The message names the role held and the role required — a blank page
    // would leave the user with no idea what happened.
    expect(screen.getByText(/teacher/i)).toBeInTheDocument()
    expect(screen.getByText(/required: admin/i)).toBeInTheDocument()
  })

  it('does not leak content while the session is still resolving', async () => {
    // A guard that renders children first and redirects afterwards shows
    // protected content for a frame. This asserts it does not.
    let resolve
    api.get.mockReturnValue(new Promise((r) => { resolve = r }))

    renderWithProviders(
      <ProtectedRoute allow={['Admin']}><Secret /></ProtectedRoute>,
      { user: ADMIN },
    )

    expect(screen.queryByText('Admin only content')).not.toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(/checking your session/i)

    resolve({ data: ADMIN })
    expect(await screen.findByText('Admin only content')).toBeInTheDocument()
  })
})

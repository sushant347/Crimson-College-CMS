import { screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { TEACHER, renderWithProviders } from '../../test/utils'

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual('../../api/client')
  return {
    ...actual,
    default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  }
})

const { default: api } = await import('../../api/client')
const { default: EventsPanel } = await import('../EventsPanel')

const EVENT = {
  event_id: 1,
  title: 'Annual Tech Fest 2026',
  description: null,
  event_date: '2026-07-31T10:00:00',
  venue: 'Main Auditorium',
  capacity: 200,
  is_open: true,
  seats_taken: 1,
  seats_left: 199,
  fill_percentage: 0.5,
  checked_in_count: 0,
  is_full: false,
  is_past: false,
}

const ATTENDEE = {
  reg_id: 12,
  event_id: 1,
  student_id: 2,
  seat_no: 1,
  qr_token: 'EVT-abc123-def456',
  checked_in: false,
  checked_in_at: null,
  registered_at: '2026-07-20T10:00:00',
  student: { full_name: 'Asmita Subedi', roll_no: '24080001', department: 'BCA' },
}

beforeEach(() => {
  vi.clearAllMocks()
  api.get.mockImplementation((url) => {
    if (url === '/events') return Promise.resolve({ data: [EVENT] })
    if (url === '/events/1/registrations') return Promise.resolve({ data: [ATTENDEE] })
    if (url === '/events/1/stats') return Promise.resolve({
      data: {
        ...EVENT, not_arrived_count: 1, attendance_rate: 0,
        registrations_by_department: [], registrations_by_semester: [],
      },
    })
    if (url === '/events/1/checkin-log') return Promise.resolve({ data: [] })
    return Promise.resolve({ data: [] })
  })
})

describe('Event attendee list', () => {
  it('lets door staff mark a registered, not-arrived attendee as arrived', async () => {
    const { user } = renderWithProviders(<EventsPanel />, { user: TEACHER })

    await user.click(await screen.findByRole('button', { name: 'Attendees' }))
    const action = await screen.findByRole('button', { name: /mark arrived/i })
    api.post.mockResolvedValueOnce({ data: { valid: true, reason: 'approved' } })

    await user.click(action)
    const confirmation = await screen.findByRole('dialog', { name: 'Mark attendee as arrived' })
    await user.click(within(confirmation).getByRole('button', { name: 'Mark arrived' }))

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/events/verify-checkin', {
        qr_token: ATTENDEE.qr_token,
      })
    })
    expect(await screen.findByText(/Asmita Subedi marked as arrived/i)).toBeInTheDocument()
  })
})

/**
 * The door scanner.
 *
 * This is the highest-stakes screen in the system: it decides who gets into an
 * event, and the whole QR guarantee rests on a reused ticket being visibly
 * rejected. The tests below check what the person on the door actually sees.
 *
 * Note that a rejection arrives as **HTTP 200** with a `reason` code, not a 4xx.
 * A bad scan is a normal outcome at a door, and the UI must stay ready for the
 * next person rather than entering an error branch.
 */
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

const APPROVED = {
  valid: true,
  reason: 'approved',
  message: 'APPROVED — Asmita Subedi admitted.',
  reg_id: 12,
  student_name: 'Asmita Subedi',
  roll_no: '24080001',
  department: 'BCA',
  event_id: 1,
  event_title: 'Annual Tech Fest 2026',
  event_venue: 'Main Auditorium',
  checked_in_at: '2026-07-31T10:15:00',
  checked_in_count: 1,
  seats_taken: 3,
  capacity: 200,
}

const ALREADY_USED = {
  valid: false,
  reason: 'already_used',
  message: 'REJECTED — this ticket was already used on 31 Jul 2026 at 10:15. '
         + 'One ticket admits one person.',
  reg_id: 12,
  student_name: 'Asmita Subedi',
  roll_no: '24080001',
  event_title: 'Annual Tech Fest 2026',
  checked_in_at: '2026-07-31T10:15:00',
  checked_in_count: 1,
  seats_taken: 3,
  capacity: 200,
}

const UNKNOWN = {
  valid: false,
  reason: 'unknown_token',
  message: 'REJECTED — ticket not recognised. This token does not match any registration.',
}

/** Mount the panel as a Teacher and switch to the scanner tab. */
async function openScanner() {
  api.get.mockImplementation((url) => {
    if (url.includes('/auth/me')) return Promise.resolve({ data: TEACHER })
    if (url.includes('/events')) return Promise.resolve({ data: [] })
    if (url.includes('/users/teachers')) return Promise.resolve({ data: [] })
    return Promise.resolve({ data: [] })
  })

  const rendered = renderWithProviders(<EventsPanel />, { user: TEACHER })
  const tab = await screen.findByRole('button', { name: /qr scanner/i })
  await rendered.user.click(tab)
  return rendered
}

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
})

describe('Door scanner', () => {
  it('offers a token field a hardware scanner can type into', async () => {
    await openScanner()
    expect(await screen.findByLabelText(/scan or type the ticket token/i))
      .toBeInTheDocument()
  })

  it('admits a valid ticket with a green APPROVED verdict', async () => {
    const { user } = await openScanner()
    api.post.mockResolvedValueOnce({ data: APPROVED })

    await user.type(await screen.findByLabelText(/scan or type/i), 'EVT-abc123-def456')
    await user.click(screen.getByRole('button', { name: /verify & admit/i }))

    const verdict = await screen.findByText('APPROVED')
    // The colour is carried by the class, which is what the flat design uses.
    const panel = verdict.closest('.verdict')
    expect(panel).toHaveClass('verdict-approved')
    // Scoped to the verdict panel: the name also appears in the session log
    // below, so an unscoped query is ambiguous.
    expect(within(panel).getByText('Asmita Subedi')).toBeInTheDocument()
  })

  it('REJECTS a ticket that has already been used', async () => {
    // The single most important assertion in the frontend suite: this is the
    // entire QR guarantee, visible to the person on the door.
    const { user } = await openScanner()
    api.post.mockResolvedValueOnce({ data: ALREADY_USED })

    await user.type(await screen.findByLabelText(/scan or type/i), 'EVT-abc123-def456')
    await user.click(screen.getByRole('button', { name: /verify & admit/i }))

    const verdict = await screen.findByText('REJECTED')
    const panel = verdict.closest('.verdict')
    expect(panel).toHaveClass('verdict-rejected')
    // Scoped: 'already used' also appears as the reason in the session log.
    expect(within(panel).getByText(/already used/i)).toBeInTheDocument()
    expect(within(panel).getByText(/one ticket admits one person/i)).toBeInTheDocument()
  })

  it('shows the door count so staff can reconcile', async () => {
    const { user } = await openScanner()
    api.post.mockResolvedValueOnce({ data: APPROVED })

    await user.type(await screen.findByLabelText(/scan or type/i), 'EVT-token')
    await user.click(screen.getByRole('button', { name: /verify & admit/i }))

    expect(await screen.findByText(/door count: 1 of 3 registered/i)).toBeInTheDocument()
  })

  it('treats an unrecognised token as a normal rejection, not an error', async () => {
    const { user } = await openScanner()
    api.post.mockResolvedValueOnce({ data: UNKNOWN })

    await user.type(await screen.findByLabelText(/scan or type/i), 'EVT-forged-000')
    await user.click(screen.getByRole('button', { name: /verify & admit/i }))

    expect(await screen.findByText('REJECTED')).toBeInTheDocument()
    // The field is still usable — the scanner has not fallen into an error state.
    expect(screen.getByLabelText(/scan or type/i)).toBeEnabled()
  })

  it('clears the field so the next person can be scanned immediately', async () => {
    const { user } = await openScanner()
    api.post.mockResolvedValueOnce({ data: APPROVED })

    const field = await screen.findByLabelText(/scan or type/i)
    await user.type(field, 'EVT-token-one')
    await user.click(screen.getByRole('button', { name: /verify & admit/i }))

    await waitFor(() => expect(field).toHaveValue(''))
  })

  it('records each scan in the session log with its verdict', async () => {
    const { user } = await openScanner()
    api.post
      .mockResolvedValueOnce({ data: APPROVED })
      .mockResolvedValueOnce({ data: ALREADY_USED })

    const field = await screen.findByLabelText(/scan or type/i)
    await user.type(field, 'EVT-first')
    await user.click(screen.getByRole('button', { name: /verify & admit/i }))
    await user.type(field, 'EVT-first')
    await user.click(screen.getByRole('button', { name: /verify & admit/i }))

    await waitFor(() => {
      expect(screen.getByText(/1 approved · 1 rejected/i)).toBeInTheDocument()
    })
  })

  it('can look a ticket up without spending it', async () => {
    const { user } = await openScanner()
    api.post.mockResolvedValueOnce({
      data: { ...APPROVED, message: 'Valid, not yet used.' },
    })

    await user.type(await screen.findByLabelText(/scan or type/i), 'EVT-token')
    await user.click(screen.getByRole('button', { name: /look up only/i }))

    await waitFor(() => {
      // The preview endpoint, not the admitting one.
      expect(api.post).toHaveBeenCalledWith(
        '/events/verify-checkin/preview', { qr_token: 'EVT-token' },
      )
    })
  })

  it('will not submit an empty token', async () => {
    await openScanner()
    expect(await screen.findByRole('button', { name: /verify & admit/i })).toBeDisabled()
    expect(api.post).not.toHaveBeenCalled()
  })
})

import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import AdminDashboard from '../AdminDashboard'
import { analyticsApi } from '../../api/endpoints'

vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ role: 'Faculty' }) }))
vi.mock('../../api/endpoints', () => ({
  analyticsApi: { systemSummary: vi.fn(), attendanceTrends: vi.fn(), complaintResolution: vi.fn(), eventParticipation: vi.fn() },
  reportApi: {},
}))

it('renders available analytics while attendance is pending and retries only a failed panel', async () => {
  let finishAttendance
  analyticsApi.systemSummary.mockResolvedValue({ data: { total_users: 13, total_subjects: 4 } })
  analyticsApi.attendanceTrends.mockImplementation(() => new Promise(resolve => { finishAttendance = resolve }))
  analyticsApi.complaintResolution.mockRejectedValueOnce(new Error('Unavailable')).mockResolvedValue({ data: { total: 0 } })
  analyticsApi.eventParticipation.mockResolvedValue({ data: { total_registrations: 0, by_event: [] } })
  render(<AdminDashboard />)
  expect(await screen.findByText('Total users')).toBeInTheDocument()
  expect(screen.getByText('Loading attendance…')).toBeInTheDocument()
  expect(screen.getByText('No event registrations yet.')).toBeInTheDocument()
  expect(screen.queryByText('Download System Report (PDF)')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Retry complaints' }))
  expect(await screen.findByText('No complaints have been filed.')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Attendance date range'), { target: { value: '90' } })
  await waitFor(() => expect(analyticsApi.attendanceTrends).toHaveBeenCalledTimes(2))
  expect(analyticsApi.attendanceTrends.mock.calls[0][1].signal.aborted).toBe(true)
  expect(analyticsApi.systemSummary).toHaveBeenCalledTimes(1)
  finishAttendance({ data: { labels: [], by_subject: [] } })
  expect(await screen.findByText('No attendance has been recorded in this window.')).toBeInTheDocument()
})

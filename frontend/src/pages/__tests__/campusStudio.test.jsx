import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import CampusStudio from '../CampusStudio'
import api from '../../api/client'

vi.mock('../../api/client', () => ({
  default: { get: vi.fn(), put: vi.fn(), post: vi.fn() },
  errorMessage: () => 'The workspace has changed.',
}))

it('enables publication only after a draft is saved and keeps edits on a conflict', async () => {
  let workspace = {
    version: 0, live: 0, document: { navigation: [{ label: 'Home', route: '/dashboard' }], flags: {}, rules: [] },
    history: [], routes: ['/dashboard'], categories: [], webhook_available: false,
  }
  api.get.mockImplementation(async () => ({ data: workspace }))
  api.put.mockImplementationOnce(async (_, body) => { workspace = { ...workspace, document: body.document, version: 1 } })
  render(<CampusStudio />)
  const publish = await screen.findByRole('button', { name: 'Publish draft' })
  expect(publish).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Feature flags' }))
  fireEvent.change(screen.getByLabelText('New flag name'), { target: { value: 'library' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add flag' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))
  await waitFor(() => expect(publish).toBeEnabled())
  expect(api.put.mock.calls[0][1].expected_version).toBe(0)
  fireEvent.click(screen.getByRole('checkbox', { name: 'library' }))
  api.put.mockRejectedValueOnce(new Error('conflict'))
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('workspace has changed')
  expect(screen.getByRole('checkbox', { name: 'library' })).toBeChecked()
  expect(publish).toBeDisabled()
})

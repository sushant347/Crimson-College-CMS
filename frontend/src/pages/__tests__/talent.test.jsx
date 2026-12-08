import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import TalentShowcase from '../TalentShowcase'
import api from '../../api/client'

vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ role: 'Student' }) }))
vi.mock('../../api/client', () => ({ default: { get: vi.fn(), post: vi.fn() }, errorMessage: () => 'Request failed' }))

it('shows a student their pending project after submission', async () => {
  const entry = { id: 1, title: 'Campus atlas', skill: 'Mapping', summary: 'Mapped the campus buildings.',
    evidence: 'Surveyed each building in person.', status: 'pending', author: 'Student', department: 'BCA' }
  api.get.mockImplementation(async (_, { params }) => ({ data: { items: params.view === 'mine' ? [entry] : [], next: null } }))
  api.post.mockResolvedValue({ data: { id: 1 } })
  render(<TalentShowcase />)
  expect(await screen.findByText('No projects match this selection.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Review queue' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Submit project' }))
  for (const [label, value] of [['Project title', entry.title], ['Primary skill', entry.skill],
    ['Campus description', entry.summary], ['Evidence for the reviewer', entry.evidence]]) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } })
  }
  fireEvent.click(screen.getByRole('button', { name: 'Submit for review' }))
  expect(await screen.findByRole('heading', { name: entry.title })).toBeInTheDocument()
  expect(screen.getByText('pending')).toBeInTheDocument()
  expect(api.post).toHaveBeenCalledWith('/talent', { title: entry.title, skill: entry.skill, summary: entry.summary, evidence: entry.evidence })
})

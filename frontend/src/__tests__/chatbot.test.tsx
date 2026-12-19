import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'
import { answer } from '../components/ChatWidget'
import SchoolBot from '../components/SchoolBot'

vi.mock('../api', () => ({ api: { get: vi.fn(async () => [{ route_number: '1', name: 'Route 1 Pedana', stops: [{ name: 'Kruthivennu', pickup_time: '07:40', drop_time: '16:35' }] }]) } }))

test('school bot answers common questions and looks up bus stops', async () => {
  render(<MemoryRouter><SchoolBot /></MemoryRouter>)
  const u = userEvent.setup()
  await u.click(screen.getByLabelText(/chat with/i))
  const box = screen.getByLabelText('Your question')
  await u.type(box, 'what are the school timings?{enter}')
  expect(await screen.findByText(/8:00 AM morning assembly/)).toBeInTheDocument()
  await u.type(box, 'bus time for kruthivennu{enter}')
  expect(await screen.findByText(/Kruthivennu is on Route 1 Pedana/)).toBeInTheDocument()
  expect(screen.getByText(/Evening drop: 4:35 PM/)).toBeInTheDocument()
})

test('knowledge base picks the right topic', () => {
  const kb = [{ k: ['fees', 'fee structure'], a: 'F' }, { k: ['admission', 'apply'], a: 'A' }]
  expect(answer('how do I apply for admission', kb).best?.a).toBe('A')
  expect(answer('what is the fee structure', kb).best?.a).toBe('F')
  expect(answer('xyz', kb).best).toBeUndefined()
})

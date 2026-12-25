import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import { fmtDate, inr, setTokens } from '../api'
import { AuthProvider, canDo } from '../auth'
import { RecordForm } from '../components/ResourcePage'
import { Badge, ConfirmProvider, ErrorBoundary, Stat, ToastProvider } from '../components/ui'
import { navFor } from '../nav'
import { Login, RegisterParent } from '../pages/Public'

function wrap(ui: React.ReactNode, path = '/') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider><ToastProvider><ConfirmProvider>{ui}</ConfirmProvider></ToastProvider></AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function mockFetch(handler: (url: string, init?: RequestInit) => [number, any]) {
  const fn = vi.fn(async (url: any, init?: any) => {
    const [status, body] = handler(String(url), init)
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

afterEach(() => { vi.unstubAllGlobals(); localStorage.clear(); setTokens(null) })

describe('permission matching (mirrors the server)', () => {
  it('handles exact, module wildcard, action wildcard and super admin', () => {
    expect(canDo(['students:read'], 'students:read')).toBe(true)
    expect(canDo(['fees:*'], 'fees:approve')).toBe(true)
    expect(canDo(['*:read'], 'transport:read')).toBe(true)
    expect(canDo(['*:read'], 'transport:write')).toBe(false)
    expect(canDo(['*'], 'anything:write')).toBe(true)
    expect(canDo([], 'students:read')).toBe(false)
  })
})

describe('role-based navigation', () => {
  it('gives every role its own menu and hides unrelated modules', () => {
    const driver = navFor(['driver']).map(i => i.to)
    expect(driver).toContain('/driver')
    expect(driver.some(p => p.startsWith('/accounts') || p.startsWith('/students'))).toBe(false)
    const parent = navFor(['parent']).map(i => i.to)
    expect(parent).toContain('/parent/bus')
    expect(parent).not.toContain('/director/live')
    const admin = navFor(['super_admin']).map(i => i.to)
    for (const p of ['/admin/users', '/transport/vehicles', '/accounts/collect', '/exams', '/students', '/hr/staff', '/library', '/inventory', '/admissions/applications'])
      expect(admin).toContain(p)
    expect(navFor(['chairman']).map(i => i.to)).toContain('/director/live')
    const director = navFor(['director']).map(i => i.to)
    expect(director).toContain('/director/live')
    expect(director).not.toContain('/accounts/collect')
    const teacher = navFor(['teacher']).map(i => i.to)
    expect(teacher).toContain('/teacher/marks')
    expect(teacher).not.toContain('/admin/users')
  })
  it('merges menus for multi-role users without duplicates', () => {
    const both = navFor(['teacher', 'parent']).map(i => i.to)
    expect(new Set(both).size).toBe(both.length)
    expect(both).toContain('/teacher/attendance')
    expect(both).toContain('/parent/fees')
  })
})

describe('formatting', () => {
  it('uses DD-MM-YYYY and Indian rupee grouping', () => {
    expect(fmtDate('2026-06-12')).toBe('12-06-2026')
    expect(inr(1234567)).toBe('₹12,34,567')
  })
})

describe('Login', () => {
  it('signs in and stores the session', async () => {
    const f = mockFetch(url => url.includes('/api/auth/login') ? [200, {
      access_token: 'a', refresh_token: 'r', user: { id: 1, username: 'lakshmi.t', full_name: 'T', roles: ['teacher'], permissions: [], home: '/teacher', mfa_enabled: false, status: 'active', preferred_language: 'en' },
    }] : [404, {}])
    wrap(<Routes><Route path="/login" element={<Login />} /><Route path="/teacher" element={<div>Teacher home</div>} /></Routes>, '/login')
    await userEvent.type(screen.getByLabelText(/username, mobile or email/i), 'lakshmi.t')
    await userEvent.type(screen.getByLabelText(/^password/i), 'Margadarsi@2026')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    await waitFor(() => expect(screen.getByText('Teacher home')).toBeInTheDocument())
    expect(JSON.parse(sessionStorage.getItem('mo.tokens')!).access_token).toBe('a')  // this tab only
    expect(localStorage.getItem('mo.tokens')).toBeNull()  // not shared with other tabs unless "keep me signed in"
    expect(f).toHaveBeenCalledWith('/api/auth/login', expect.objectContaining({ method: 'POST' }))
  })

  it('shows the server error and asks for MFA code when required', async () => {
    let calls = 0
    mockFetch(() => (++calls === 1 ? [401, { detail: 'Invalid username or password' }] : [401, { detail: { mfa_required: true, message: 'code' } }]))
    wrap(<Routes><Route path="/login" element={<Login />} /></Routes>, '/login')
    await userEvent.type(screen.getByLabelText(/username, mobile or email/i), 'x')
    await userEvent.type(screen.getByLabelText(/^password/i), 'y')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid username or password')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByLabelText(/authenticator code/i)).toBeInTheDocument()
  })
})

describe('Parent registration', () => {
  it('checks password confirmation before calling the server', async () => {
    const f = mockFetch(() => [200, { ok: true, message: 'done' }])
    wrap(<Routes><Route path="/" element={<RegisterParent />} /></Routes>)
    await userEvent.type(screen.getByLabelText(/your full name/i), 'Venkata')
    await userEvent.type(screen.getByLabelText(/mobile number/i), '9000000201')
    await userEvent.type(screen.getByLabelText(/admission number/i), 'A1')
    await userEvent.type(screen.getByLabelText(/guardian code/i), 'G-1')
    await userEvent.type(screen.getByLabelText(/^password/i), 'Abcdefg1')
    await userEvent.type(screen.getByLabelText(/confirm password/i), 'Different1')
    await userEvent.click(screen.getByRole('button', { name: /verify & register/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Passwords do not match')
    expect(f).not.toHaveBeenCalled()
  })
})

describe('RecordForm validation', () => {
  it('blocks required, bad phone and bad JSON, then submits clean data', async () => {
    const onSubmit = vi.fn(async () => {})
    wrap(<RecordForm initial={{}} onSubmit={onSubmit} fields={[
      { name: 'name', label: 'Name', required: true }, { name: 'phone', label: 'Phone', type: 'tel' }, { name: 'items', label: 'Items', type: 'json' }, { name: 'n', label: 'Count', type: 'number' }]} />)
    await userEvent.click(screen.getByRole('button', { name: /save/i }))
    expect(screen.getByText('Required')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Name'), 'Ravi')
    await userEvent.type(screen.getByLabelText('Phone'), '12345')
    await userEvent.type(screen.getByLabelText('Items'), '{{bad')
    await userEvent.click(screen.getByRole('button', { name: /save/i }))
    expect(screen.getByText('10-digit mobile number')).toBeInTheDocument()
    expect(screen.getByText('Invalid JSON')).toBeInTheDocument()
    expect(onSubmit).not.toHaveBeenCalled()
    await userEvent.clear(screen.getByLabelText('Phone')); await userEvent.type(screen.getByLabelText('Phone'), '9876543210')
    await userEvent.clear(screen.getByLabelText('Items')); await userEvent.type(screen.getByLabelText('Items'), '[[1]')
    await userEvent.type(screen.getByLabelText('Count'), '3')
    await userEvent.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ name: 'Ravi', phone: '9876543210', items: [1], n: 3 }))
  })
})

describe('UI pieces', () => {
  it('renders stats and badges', () => {
    render(<><Stat label="Students" value={44} /><Badge value="half_day" /></>)
    expect(screen.getByText('44')).toBeInTheDocument()
    expect(screen.getByText('half day')).toBeInTheDocument()
  })
  it('error boundary contains a crashing page', () => {
    const Boom = () => { throw new Error('kaboom') }
    vi.spyOn(console, 'error').mockImplementation(() => {})
    render(<ErrorBoundary><Boom /></ErrorBoundary>)
    expect(screen.getByRole('alert')).toHaveTextContent('kaboom')
  })
})

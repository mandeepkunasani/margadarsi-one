import { MyPhotos } from './Extras'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, download, fmtDate, fmtDateTime, qs, today } from '../api'
import { useAuth } from '../auth'
import ResourcePage, { RecordForm } from '../components/ResourcePage'
import { Badge, Card, Empty, Field, Modal, PageHeader, Pagination, SimpleTable, Spinner, Stat, Tabs, useConfirm, useToast } from '../components/ui'
import { refs, RESOURCES } from '../resources'
import { useStructure } from './Academic'
import { LibraryScan } from './Office'

const ROLE_LABELS: Record<string, string> = {
  super_admin: 'Super Admin', chairman: 'Chairman', director: 'Director', principal: 'Headmaster', accountant: 'Accountant', accountant_assistant: 'Accountant assistant',
  admissions: 'Admissions', teacher: 'Teacher', student: 'Student', parent: 'Parent', transport_manager: 'Transport Manager', driver: 'Driver', attendant: 'Bus attendant',
  librarian: 'Librarian', hr: 'HR', receptionist: 'Receptionist', nurse: 'School nurse', iit_admin: 'IIT Foundation Admin', admissions_pro: 'Admissions PRO', watchman: 'Watchman / Security', support_staff: 'Support staff' }
const ROLE_CHOICES = Object.entries(ROLE_LABELS) as [string, string][]
const ROLE_OPTS = ['super_admin', 'chairman', 'director', 'principal', 'accountant', 'accountant_assistant', 'admissions', 'teacher', 'student', 'parent', 'transport_manager', 'driver', 'attendant', 'librarian', 'hr', 'receptionist', 'nurse', 'iit_admin', 'admissions_pro', 'watchman', 'support_staff']

export function Users() {
  const [f, setF] = useState<any>({ page: 1 })
  const q = useQuery({ queryKey: ['users', f], queryFn: () => api.get('/api/admin/users' + qs(f)) })
  const [edit, setEdit] = useState<any>(null)
  const [pw, setPw] = useState<any>(null)
  const toast = useToast()
  const confirm = useConfirm()
  const act = async (url: string, msg: string, body?: any) => { try { await api.post(url, body); toast('success', msg); q.refetch() } catch (e: any) { toast('error', e.message) } }
  return (
    <div>
      <PageHeader title="Users & profiles" subtitle="Create accounts for the Chairman, Directors, Headmaster, staff and others. Admin-created accounts are active immediately. Only a Super Administrator can grant privileged roles." actions={<button className="btn-primary" onClick={() => setEdit({})}>+ Create account</button>} />
      <div className="card">
        <div className="flex flex-wrap gap-2 border-b p-3">
          <input className="input max-w-xs" placeholder="Search name, username, phone…" onChange={e => setF({ ...f, q: e.target.value, page: 1 })} />
          <select className="input w-44" onChange={e => setF({ ...f, role: e.target.value || undefined, page: 1 })}><option value="">All roles</option>{ROLE_CHOICES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <select className="input w-40" onChange={e => setF({ ...f, status: e.target.value || undefined, page: 1 })}><option value="">All statuses</option>{['active', 'pending', 'deactivated', 'rejected'].map(r => <option key={r}>{r}</option>)}</select>
        </div>
        {q.isLoading ? <Spinner /> : <>
          <SimpleTable rows={q.data.items} columns={[{ key: 'full_name', label: 'Name' }, { key: 'username', label: 'Username' }, { key: 'phone', label: 'Phone' }, { key: 'email', label: 'Email' }, { key: 'roles', label: 'Roles', render: r => r.roles.map((x: string) => ROLE_LABELS[x] || x).join(', ') || '—' },
            { key: 'status', label: 'Status', render: r => <Badge value={r.status} /> }, { key: 'mfa_enabled', label: 'MFA', render: r => r.mfa_enabled ? '✓' : '—' }, { key: 'last_login_at', label: 'Last login', render: r => r.last_login_at ? fmtDateTime(r.last_login_at) : 'never' },
            { key: 'x', label: '', render: r => <div className="flex gap-1">
              <button className="btn-ghost btn-sm" onClick={() => setEdit(r)}>Edit</button>
              <button className="btn-ghost btn-sm" onClick={() => setPw(r)}>Reset password</button>
              <button className="btn-ghost btn-sm" onClick={() => act(`/api/admin/users/${r.id}/revoke-sessions`, 'Signed out everywhere')}>Sign out</button>
              {r.status === 'active' ? <button className="btn-ghost btn-sm text-red-600" onClick={async () => { const reason = await confirm({ title: 'Deactivate account', message: `${r.full_name} will be signed out and unable to log in.`, reason: true, danger: true, confirmText: 'Deactivate' }); if (reason) act(`/api/admin/users/${r.id}/deactivate${qs({ reason })}`, 'Deactivated') }}>Deactivate</button>
                : r.status === 'deactivated' && <button className="btn-ghost btn-sm" onClick={() => act(`/api/admin/users/${r.id}/activate`, 'Reactivated')}>Reactivate</button>}
            </div> }]} />
          <Pagination page={f.page} pageSize={25} total={q.data.total} onPage={p => setF({ ...f, page: p })} />
        </>}
      </div>
      <Modal open={!!edit} wide title={edit?.id ? `Edit ${edit.full_name}` : 'Create account'} onClose={() => setEdit(null)}>
        {edit && <RecordForm isEdit={!!edit.id} initial={{ ...edit, roles: edit.roles || [] }} fields={[
          { name: 'full_name', label: 'Full name', required: true }, { name: 'username', label: 'Username', required: true, createOnly: true }, { name: 'email', label: 'Email', type: 'email' }, { name: 'phone', label: 'Mobile', type: 'tel' },
          { name: 'password', label: 'Initial password', type: 'password', required: true, createOnly: true, hint: '8+ characters with a letter and digit' },
          { name: 'roles', label: 'Roles (tick one or more)', type: 'checks', options: ROLE_CHOICES, required: true },
          { name: 'staff_id', label: 'Link to staff record', type: 'ref', ref: refs.staff, createOnly: true }]}
          onSubmit={async d => { edit.id ? await api.patch(`/api/admin/users/${edit.id}`, d) : await api.post('/api/admin/users', d); toast('success', 'Saved'); setEdit(null); q.refetch() }} />}
      </Modal>
      <Modal open={!!pw} title={`Reset password — ${pw?.full_name}`} onClose={() => setPw(null)}>
        <RecordForm fields={[{ name: 'new_password', label: 'New password', type: 'password', required: true, hint: '8+ characters with a letter and digit' }]} initial={{}} onSubmit={async d => { await api.post(`/api/admin/users/${pw.id}/reset-password`, d); toast('success', 'Password reset; user signed out everywhere'); setPw(null) }} />
      </Modal>
    </div>
  )
}

export function Pending() {
  const q = useQuery({ queryKey: ['pending'], queryFn: () => api.get('/api/admin/pending') })
  const [appr, setAppr] = useState<any>(null)
  const toast = useToast()
  return (
    <div>
      <PageHeader title="Pending approvals" subtitle="Self-registered teachers, staff, drivers and attendants stay inactive until approved here." />
      <div className="card"><SimpleTable rows={q.data || []} empty="Nothing waiting" columns={[{ key: 'full_name', label: 'Name' }, { key: 'phone', label: 'Phone' }, { key: 'email', label: 'Email' }, { key: 'requested_role', label: 'Requested role', render: r => <Badge value={r.requested_role} /> },
        { key: 'created_at', label: 'Requested', render: r => fmtDate(r.created_at) },
        { key: 'x', label: '', render: r => <div className="flex gap-1"><button className="btn-primary btn-sm" onClick={() => setAppr(r)}>Approve…</button>
          <button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/api/admin/users/${r.id}/reject`); q.refetch() }}>Reject</button></div> }]} /></div>
      <Modal open={!!appr} title={`Approve ${appr?.full_name}`} onClose={() => setAppr(null)}>
        {appr && <RecordForm submitText="Approve" initial={{ roles: [appr.requested_role === 'staff' ? 'receptionist' : appr.requested_role] }}
          fields={[{ name: 'roles', label: 'Roles', type: 'checks', options: ROLE_CHOICES, required: true }, { name: 'staff_id', label: 'Link to staff record (recommended)', type: 'ref', ref: refs.staff }]}
          onSubmit={async d => { await api.post(`/api/admin/users/${appr.id}/approve`, d); toast('success', 'Approved'); setAppr(null); q.refetch() }} />}
      </Modal>
    </div>
  )
}

export function Audit() {
  const [tab, setTab] = useState('audit')
  const [f, setF] = useState<any>({ page: 1 })
  const a = useQuery({ queryKey: ['audit', f], queryFn: () => api.get('/api/admin/audit-logs' + qs(f)), enabled: tab === 'audit' })
  const l = useQuery({ queryKey: ['logins', f.page], queryFn: () => api.get('/api/admin/login-history' + qs({ page: f.page })), enabled: tab === 'logins' })
  const d = useQuery({ queryKey: ['delivery'], queryFn: () => api.get('/api/comms/delivery-log'), enabled: tab === 'delivery' })
  return (
    <div>
      <PageHeader title="Audit & security" />
      <Tabs value={tab} onChange={k => { setTab(k); setF({ page: 1 }) }} tabs={[{ key: 'audit', label: 'Audit trail' }, { key: 'logins', label: 'Login history' }, { key: 'delivery', label: 'Notification delivery' }]} />
      {tab === 'audit' && <div className="card">
        <div className="flex gap-2 border-b p-3"><input className="input w-48" placeholder="Record type (e.g. students)" onChange={e => setF({ ...f, entity: e.target.value || undefined, page: 1 })} />
          <select className="input w-48" onChange={e => setF({ ...f, action: e.target.value || undefined, page: 1 })}><option value="">All actions</option>{['create', 'update', 'archive', 'view_sensitive', 'correct', 'approve', 'publish', 'deactivate', 'export', 'reset_password'].map(x => <option key={x}>{x}</option>)}</select></div>
        {a.isLoading ? <Spinner /> : <><SimpleTable rows={a.data.items} columns={[{ key: 'created_at', label: 'When', render: r => fmtDateTime(r.created_at) }, { key: 'user_name', label: 'User' }, { key: 'action', label: 'Action', render: r => <Badge value={r.action} /> },
          { key: 'entity', label: 'Record' }, { key: 'entity_id', label: 'ID' }, { key: 'reason', label: 'Reason' }, { key: 'ip', label: 'IP' }]} /><Pagination page={f.page} pageSize={50} total={a.data.total} onPage={p => setF({ ...f, page: p })} /></>}
      </div>}
      {tab === 'logins' && <div className="card">{l.isLoading ? <Spinner /> : <><SimpleTable rows={l.data.items} columns={[{ key: 'created_at', label: 'When', render: r => fmtDateTime(r.created_at) }, { key: 'username', label: 'Username' },
        { key: 'success', label: 'Result', render: r => <Badge value={r.success ? 'success' : 'failed'} /> }, { key: 'reason', label: 'Reason' }, { key: 'ip', label: 'IP' }, { key: 'user_agent', label: 'Device', render: r => <span className="text-xs">{r.user_agent.slice(0, 50)}</span> }]} />
        <Pagination page={f.page} pageSize={50} total={l.data.total} onPage={p => setF({ ...f, page: p })} /></>}</div>}
      {tab === 'delivery' && <div className="card">{d.isLoading ? <Spinner /> : <SimpleTable rows={d.data} columns={[{ key: 'created_at', label: 'When', render: r => fmtDateTime(r.created_at) }, { key: 'user_name', label: 'To' }, { key: 'title', label: 'Title' },
        { key: 'delivery', label: 'Channels', render: r => <span className="text-xs">{Object.entries(r.delivery || {}).map(([k, v]) => `${k}: ${v}`).join(' · ')}</span> }]} />}</div>}
    </div>
  )
}

export function Integrations() {
  const q = useQuery({ queryKey: ['integrations'], queryFn: () => api.get('/api/admin/integrations') })
  const h = useQuery({ queryKey: ['health'], queryFn: () => api.get('/api/health') })
  if (q.isLoading) return <Spinner />
  const row = (k: string, v: string) => <div key={k} className="flex items-center justify-between border-b py-2 text-sm"><span className="capitalize">{k.replace('_', ' ')}</span><Badge value={v.startsWith('configured') || v === 'active' ? 'active' : v.startsWith('not_configured') ? 'not_configured' : v} /></div>
  return (
    <div className="max-w-3xl space-y-4">
      <PageHeader title="Integrations" subtitle="Nothing is marked as sent or paid unless the real provider confirms it. Configure providers in the server .env file." />
      <Card title="System">{row('database', q.data.database)}{row('realtime cache', q.data.realtime_cache)}{row('API health', h.data?.status || '…')}{row('storage', q.data.storage)}{row('malware scanning', q.data.malware_scanning)}</Card>
      <Card title="Notifications">{Object.entries(q.data.notifications).map(([k, v]) => row(k, String(v)))}<p className="mt-2 text-xs text-slate-500">WhatsApp messages to parents need a WhatsApp Business account on Meta's WhatsApp Cloud API, with an approved business phone number. Add its access token as WHATSAPP_TOKEN and the phone number ID as WHATSAPP_PHONE_ID in the server settings, then Message parents sends on WhatsApp too.</p></Card>
      <Card title="Payments">{row('Razorpay gateway', q.data.payment_gateway)}<p className="mt-2 text-xs text-slate-500">Needs RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET and RAZORPAY_WEBHOOK_SECRET, and the webhook URL https://YOUR-DOMAIN/api/fees/online/webhook set in the Razorpay dashboard.</p></Card>
    </div>
  )
}

export function SchoolProfile() {
  const q = useQuery({ queryKey: ['school-profile'], queryFn: () => api.get('/api/admin/school-profile') })
  const toast = useToast()
  if (q.isLoading) return <Spinner />
  return (
    <div className="max-w-4xl">
      <PageHeader title="School profile" subtitle="Shown on the public website, receipts, report cards and ID cards." />
      <Card><RecordForm initial={{ ...q.data, facilities: q.data.facilities || [] }} fields={[
        { name: 'name', label: 'School name', required: true }, { name: 'board', label: 'Board' }, { name: 'address', label: 'Address', type: 'textarea' }, { name: 'village', label: 'Village' }, { name: 'mandal', label: 'Mandal' },
        { name: 'district', label: 'District' }, { name: 'state', label: 'State' }, { name: 'pincode', label: 'PIN code' }, { name: 'phone', label: 'Phone' }, { name: 'email', label: 'Email', type: 'email' }, { name: 'website', label: 'Website' },
        { name: 'udise_code', label: 'UDISE code' }, { name: 'logo_url', label: 'Logo URL' }, { name: 'latitude', label: 'School gate latitude', type: 'number' }, { name: 'longitude', label: 'School gate longitude', type: 'number' },
        { name: 'about', label: 'About the school', type: 'textarea' }, { name: 'principal_message', label: 'Headmaster’s message', type: 'textarea' }, { name: 'director_message', label: 'Director’s message', type: 'textarea' },
        { name: 'facilities', label: 'Facilities (JSON list)', type: 'json' }]} onSubmit={async d => { await api.put('/api/admin/school-profile', d); toast('success', 'Saved'); q.refetch() }} /></Card>
    </div>
  )
}

export function AcademicsSetup() {
  const [tab, setTab] = useState('years')
  const tabs = [['years', 'Academic years'], ['grades', 'Grades'], ['sections', 'Sections'], ['subjects', 'Subjects'], ['assignments', 'Teacher assignments'], ['periods', 'Periods'], ['timetable', 'Timetable entries'], ['events', 'Calendar']]
  return <div><Tabs value={tab} onChange={setTab} tabs={tabs.map(([key, label]) => ({ key, label }))} /><ResourcePage key={tab} def={RESOURCES[tab]} /></div>
}

export function StaffPage() {
  const [invite, setInvite] = useState<any>(null)
  const [docs, setDocs] = useState<any>(null)
  const { can } = useAuth()
  const toast = useToast()
  const def = {
    ...RESOURCES.staff,
    rowActions: (r: any) => <>
      {!r.has_account && can('staff:write') && <button className="btn-ghost btn-sm" onClick={async () => { try { setInvite(await api.post('/api/admin/invitations', { kind: 'staff', target_id: r.id })) } catch (e: any) { toast('error', e.message) } }}>Login code</button>}
      <button className="btn-ghost btn-sm" onClick={async () => setDocs({ staff: r, rows: await api.get(`/api/hr/staff/${r.id}/documents`) })}>Documents</button>
    </>,
    headerActions: () => can('staff:write') ? <Link className="btn-ghost" to="/hr/import">Import</Link> : null,
  }
  return <>
    <ResourcePage def={def} />
    <Modal open={!!invite} title="Staff activation code" onClose={() => setInvite(null)}>{invite && <div className="space-y-2 text-sm"><div className="text-3xl font-bold tracking-widest">{invite.code}</div><p>{invite.instructions}</p></div>}</Modal>
    <Modal open={!!docs} title={`Documents — ${docs?.staff.full_name}`} onClose={() => setDocs(null)}>
      {docs && <>
        {can('staff:write') && <form className="mb-3 flex flex-wrap gap-2" onSubmit={async e => { e.preventDefault(); const fd = new FormData(e.currentTarget); try { await api.post(`/api/hr/staff/${docs.staff.id}/documents/upload`, fd); setDocs({ ...docs, rows: await api.get(`/api/hr/staff/${docs.staff.id}/documents`) }) } catch (er: any) { toast('error', er.message) } }}>
          <select name="doc_type" className="input w-44"><option value="appointment_letter">Appointment letter</option><option value="qualification">Qualification</option><option value="id_proof">ID proof</option><option value="driving_licence">Driving licence</option><option value="other">Other</option></select>
          <input type="file" name="file" required className="text-sm" /><button className="btn-primary btn-sm">Upload</button></form>}
        <SimpleTable rows={docs.rows} empty="No documents" columns={[{ key: 'doc_type', label: 'Type' }, { key: 'original_name', label: 'File', render: r => <a className="text-brand-600" href={r.url} target="_blank" rel="noreferrer">{r.original_name}</a> }, { key: 'created_at', label: 'Uploaded', render: r => fmtDate(r.created_at) }]} />
      </>}
    </Modal>
  </>
}

export function Reports() {
  const s = useStructure()
  const { can } = useAuth()
  const ex = useQuery({ queryKey: ['assessments-all'], queryFn: () => api.get('/api/exams/assessments?page_size=100'), enabled: can('exams:read') })
  const [r, setR] = useState<any>({ start: today().slice(0, 8) + '01', end: today(), year: new Date().getFullYear() })
  const set = (k: string) => (e: any) => setR({ ...r, [k]: e.target.value })
  const items: [string, string, () => string, boolean][] = [
    ['Student strength', 'Boys/girls/total per class vs capacity', () => '/api/reports/strength', can('reports:read') || can('students:read')],
    ['Attendance', 'Per-student attendance for the date range (and class)', () => '/api/reports/attendance' + qs({ start: r.start, end: r.end, section_id: r.section_id }), can('reports:read') || can('attendance:read')],
    ['Exam results', 'Marks of every subject, totals, grades, ranks', () => '/api/reports/exam-results' + qs({ assessment_id: r.assessment_id, section_id: r.section_id }), !!r.assessment_id],
    ['Fee collections', 'Day-wise collections by payment method', () => '/api/fees/collections' + qs({ start: r.start, end: r.end }), can('fees:read') || can('finance:read')],
    ['Pending dues', 'Outstanding fees per student', () => '/api/fees/dues' + qs({ section_id: r.section_id }), can('fees:read')],
    ['Cashbook', 'All receipts and payments with running balance', () => '/api/fees/cashbook' + qs({ start: r.start, end: r.end }), can('finance:read')],
    ['Payroll summary', 'Gross and net payroll per month of the year', () => '/api/reports/payroll' + qs({ year: r.year }), can('payroll:read') || can('reports:read')],
    ['Teacher workload', 'Periods per week, classes and subjects', () => '/api/reports/teacher-workload', can('reports:read')],
    ['Transport fleet', 'Trips, GPS km, GPS availability, fuel & maintenance', () => '/api/transport/reports/fleet' + qs({ start: r.start, end: r.end }), can('transport:read')],
  ]
  return (
    <div>
      <PageHeader title="Reports" subtitle="Every report is calculated from live database records. Download as Excel, PDF or CSV." />
      <Card className="mb-4"><div className="grid gap-3 sm:grid-cols-5">
        <Field label="From"><input type="date" className="input" value={r.start} onChange={set('start')} /></Field>
        <Field label="To"><input type="date" className="input" value={r.end} onChange={set('end')} /></Field>
        <Field label="Class"><select className="input" value={r.section_id || ''} onChange={set('section_id')}><option value="">All</option>{s.data?.sections.map((x: any) => <option key={x.id} value={x.id}>{x.label}</option>)}</select></Field>
        <Field label="Exam"><select className="input" value={r.assessment_id || ''} onChange={set('assessment_id')}><option value="">—</option>{ex.data?.items?.map((x: any) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
        <Field label="Payroll year"><input type="number" className="input" value={r.year} onChange={set('year')} /></Field>
      </div></Card>
      <div className="grid gap-3 md:grid-cols-2">
        {items.filter(i => i[3]).map(([title, desc, url]) => (
          <div key={title} className="card flex items-center justify-between gap-3 p-4">
            <div><div className="font-semibold">{title}</div><div className="text-xs text-slate-500">{desc}</div></div>
            <div className="flex gap-1">{['xlsx', 'pdf', 'csv'].map(fmt => <button key={fmt} className="btn-ghost btn-sm uppercase" onClick={() => { const u = url(); download(u + (u.includes('?') ? '&' : '?') + 'fmt=' + fmt) }}>{fmt}</button>)}</div>
          </div>))}
      </div>
    </div>
  )
}

export function LibraryDesk() {
  const sum = useQuery({ queryKey: ['lib-sum'], queryFn: () => api.get('/api/library/summary') })
  const [f, setF] = useState<any>({ status: 'issued' })
  const loans = useQuery({ queryKey: ['loans', f], queryFn: () => api.get('/api/library/loans' + qs(f)) })
  const [issue, setIssue] = useState<any>(null)
  const [lost, setLost] = useState<any>(null)
  const toast = useToast()
  const act = async (url: string, msg: string) => { try { const r = await api.post(url); toast('success', msg + (Number(r.fine) ? ` · fine ₹${r.fine}` : '')); loans.refetch(); sum.refetch() } catch (e: any) { toast('error', e.message) } }
  return (
    <div>
      <PageHeader title="Library circulation" actions={<button className="btn-primary" onClick={() => setIssue({ days: 14 })}>Issue book</button>} />
      <LibraryScan onIssue={sid => setIssue({ days: 14, student_id: sid })} />
      <BookSearch onIssue={acc => setIssue({ days: 14, accession_no: acc })} />
      {sum.data && <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5"><Stat label="Titles" value={sum.data.titles} /><Stat label="Copies" value={sum.data.copies} /><Stat label="Issued" value={sum.data.issued} tone="brand" />
        <Stat label="Overdue" value={sum.data.overdue} tone={sum.data.overdue ? 'red' : 'slate'} /><Stat label="Fines pending" value={`₹${sum.data.fines_pending}`} tone="amber" /></div>}
      <div className="card">
        <div className="flex gap-2 border-b p-3"><select className="input w-40" value={f.status || ''} onChange={e => setF({ ...f, status: e.target.value || undefined })}><option value="">All</option><option value="issued">Issued</option><option value="returned">Returned</option><option value="lost">Lost</option></select>
          <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={!!f.overdue} onChange={e => setF({ ...f, overdue: e.target.checked || undefined, status: e.target.checked ? 'issued' : f.status })} /> Late returns only</label></div>
        {loans.isLoading ? <Spinner /> : <SimpleTable rows={loans.data} empty="No loans" columns={[{ key: 'book_title', label: 'Book' }, { key: 'borrower', label: 'Borrower' }, { key: 'issue_date', label: 'Issued', render: r => fmtDate(r.issue_date) },
          { key: 'due_date', label: 'Due', render: r => <span className={r.overdue ? 'font-semibold text-red-600' : ''}>{fmtDate(r.due_date)}{r.overdue ? ` (${r.overdue_days}d late)` : ''}</span> }, { key: 'renewals', label: 'Renewed' },
          { key: 'status', label: 'Status', render: r => <Badge value={r.status} /> }, { key: 'fine', label: 'Fine', render: r => Number(r.fine) ? <span>₹{r.fine}{r.fine_paid ? ' ✓' : ''}{r.fine_reason && <span className="block text-[11px] text-slate-500">{r.fine_reason}</span>}</span> : '—' },
          { key: 'x', label: '', render: r => <div className="flex gap-1">{r.status === 'issued' && <>
            <button className="btn-primary btn-sm" onClick={() => act(`/api/library/loans/${r.id}/return`, 'Returned')}>Return</button>
            <button className="btn-ghost btn-sm" onClick={() => act(`/api/library/loans/${r.id}/renew`, 'Renewed')}>Renew</button>
            <button className="btn-ghost btn-sm" onClick={() => setLost({ loan: r, price: r.book_price || '' })}>Lost</button></>}
            {Number(r.fine) > 0 && !r.fine_paid && <button className="btn-ghost btn-sm" onClick={() => act(`/api/library/loans/${r.id}/fine-paid`, 'Fine paid')}>Fine paid</button>}</div> }]} />}
      </div>
      <Modal open={!!lost} title="Book lost" onClose={() => setLost(null)}>
        {lost && <div className="space-y-3">
          <p className="text-sm"><b>{lost.loan.book_title}</b>, with {lost.loan.borrower}{lost.loan.overdue ? `, ${lost.loan.overdue_days} days late` : ''}.</p>
          <Field label="Charge for the lost book (₹)" hint={lost.loan.book_price ? 'The price in the catalogue. Change it if needed.' : 'This book has no price in the catalogue yet. What you enter is saved as its price.'}>
            <input className="input w-40" inputMode="decimal" value={lost.price} onChange={e => setLost({ ...lost, price: e.target.value })} /></Field>
          <p className="text-xs text-slate-500">The fine shows in the {lost.loan.student_id ? "student's, parents' and class teacher's" : "staff member's"} portal{lost.loan.overdue ? ', with ₹1 a day for the late days added' : ''}.</p>
          <div className="flex justify-end gap-2"><button className="btn-ghost" onClick={() => setLost(null)}>Cancel</button>
            <button className="btn-primary" disabled={!(Number(lost.price) > 0)} onClick={async () => { await act(`/api/library/loans/${lost.loan.id}/return?lost=true&lost_fine=${Number(lost.price)}`, 'Marked lost'); setLost(null) }}>Mark lost and charge</button></div>
        </div>}
      </Modal>
      <Modal open={!!issue} title="Issue book" onClose={() => setIssue(null)}>
        <RecordForm fields={[{ name: 'book_id', label: 'Book', type: 'ref', ref: refs.book }, { name: 'accession_no', label: '…or accession number (MHS-00001)' }, { name: 'student_id', label: 'Student', type: 'ref', ref: refs.student }, { name: 'staff_id', label: '…or staff', type: 'ref', ref: refs.staff }, { name: 'days', label: 'Loan days', type: 'number' }]}
          initial={issue || { days: 14 }} submitText="Issue" onSubmit={async d => { await api.post('/api/library/issue', d); toast('success', 'Issued'); setIssue(null); loans.refetch(); sum.refetch() }} />
      </Modal>
    </div>
  )
}

export function BookSearch({ onIssue }: { onIssue?: (accession: string) => void }) {
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('')
  const [avail, setAvail] = useState(false)
  const [open, setOpen] = useState<number | null>(null)
  const r = useQuery({ queryKey: ['book-search', q, cat, avail], queryFn: () => api.get('/api/library/search' + qs({ q, category: cat || undefined, available_only: avail || undefined, limit: 40 })) })
  return (
    <div className="card mb-4 p-3">
      <div className="mb-2 font-semibold">Find a book</div>
      <div className="flex flex-wrap gap-2">
        <input className="input min-w-0 flex-1" placeholder="Title, author, category or accession number" value={q} onChange={e => setQ(e.target.value)} />
        <select className="input w-full sm:w-56" value={cat} onChange={e => setCat(e.target.value)}><option value="">All categories</option>{r.data?.categories?.map((c: string) => <option key={c} value={c}>{c}</option>)}</select>
        <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={avail} onChange={e => setAvail(e.target.checked)} /> Available now</label>
      </div>
      {r.isLoading ? <Spinner /> : <>
        <div className="mt-2 text-xs text-slate-500">{r.data?.total ?? 0} titles found{r.data?.total > 40 ? ', showing the first 40' : ''}</div>
        <ul className="mt-2 divide-y divide-slate-100 dark:divide-slate-700">
          {r.data?.items?.map((b: any) => <li key={b.id} className="py-2">
            <button className="flex w-full items-start justify-between gap-2 text-left" onClick={() => setOpen(open === b.id ? null : b.id)}>
              <span><span className="font-medium">{b.title}</span><span className="block text-xs text-slate-500">{b.author} · {b.category}{b.shelf ? ` · Shelf ${b.shelf}` : ''}</span></span>
              <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs ${b.available_copies > 0 ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-700'}`}>{b.available_copies > 0 ? `${b.available_copies} of ${b.total_copies} in` : 'All out'}</span>
            </button>
            {open === b.id && <div className="mt-2 space-y-1">{b.copies.length ? b.copies.map((c: any) => <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-50 px-2 py-1 text-sm dark:bg-slate-800">
              <span className="font-mono">{c.accession_no}</span>
              <span>{c.status === 'issued' ? (c.borrower ? <>With <b>{c.borrower}</b>{c.borrower_class ? ` (${c.borrower_class})` : ''}, due {fmtDate(c.due_date)}{c.overdue ? <span className="text-red-600"> late</span> : ''}</> : 'Issued') : c.status === 'lost' ? 'Lost' : 'On the shelf'}</span>
              {onIssue && c.status === 'available' && <button className="btn-primary btn-sm" onClick={() => onIssue(c.accession_no)}>Issue</button>}
            </div>) : <div className="text-sm text-slate-500">Copies get their accession numbers the first time one is issued.</div>}</div>}
          </li>)}
        </ul></>}
    </div>
  )
}

export function LibraryFinesPage() {
  const q = useQuery({ queryKey: ['lib-fines'], queryFn: () => api.get('/api/library/fines') })
  const rows = q.data || []
  const due = rows.filter((r: any) => !r.fine_paid).reduce((a: number, r: any) => a + Number(r.fine), 0)
  return (
    <div className="space-y-4">
      <PageHeader title="Library fines" subtitle="Fines for late or lost library books. Pay them at the library." />
      {due > 0 && <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-900/30 dark:text-amber-100">Still to pay: <b>₹{due}</b></div>}
      <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={rows} empty="No library fines" columns={[
        { key: 'borrower', label: 'Who', render: (r: any) => <span>{r.borrower}{r.class ? <span className="text-slate-500"> · {r.class}</span> : ''}</span> },
        { key: 'book_title', label: 'Book' }, { key: 'status', label: 'Status', render: (r: any) => <Badge value={r.status} /> },
        { key: 'fine', label: 'Fine', render: (r: any) => <span><b>₹{r.fine}</b>{r.fine_reason && <span className="block text-[11px] text-slate-500">{r.fine_reason}</span>}</span> },
        { key: 'fine_paid', label: 'Paid', render: (r: any) => r.fine_paid ? 'Paid' : <span className="font-semibold text-red-600">Not yet</span> },
        { key: 'return_date', label: 'Date', render: (r: any) => r.return_date ? fmtDate(r.return_date) : '' }]} />}</div>
    </div>
  )
}

export function BookSearchPage() {
  return <div className="max-w-3xl"><PageHeader title="Library books" subtitle="Search the school library and see whether a copy is on the shelf." /><BookSearch /></div>
}

export function InventoryPage() {
  const [tab, setTab] = useState('items')
  const low = useQuery({ queryKey: ['low'], queryFn: () => api.get('/api/inventory/low-stock') })
  const mv = useQuery({ queryKey: ['moves'], queryFn: () => api.get('/api/inventory/movements'), enabled: tab === 'moves' })
  const [open, setOpen] = useState(false)
  const toast = useToast()
  return (
    <div>
      {low.data?.length > 0 && <div className="mb-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">⚠️ Low stock: {low.data.map((i: any) => `${i.name} (${i.quantity} ${i.unit})`).join(', ')}</div>}
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'items', label: 'Items & assets' }, { key: 'moves', label: 'Stock movements' }, { key: 'suppliers', label: 'Suppliers' }, { key: 'maint', label: 'Asset maintenance' }]} />
      {tab === 'items' && <ResourcePage def={RESOURCES.inventory} />}
      {tab === 'suppliers' && <ResourcePage def={RESOURCES.suppliers} />}
      {tab === 'maint' && <ResourcePage def={RESOURCES.assetMaint} />}
      {tab === 'moves' && <div><PageHeader title="Stock movements" actions={<button className="btn-primary" onClick={() => setOpen(true)}>+ Stock in / out</button>} />
        <div className="card">{mv.isLoading ? <Spinner /> : <SimpleTable rows={mv.data} columns={[{ key: 'date', label: 'Date', render: r => fmtDate(r.date) }, { key: 'item_name', label: 'Item' }, { key: 'kind', label: 'Type', render: r => <Badge value={r.kind} /> }, { key: 'quantity', label: 'Qty' }, { key: 'reference', label: 'Ref' }, { key: 'notes', label: 'Notes' }]} />}</div>
        <Modal open={open} title="Stock movement" onClose={() => setOpen(false)}>
          <RecordForm fields={[{ name: 'item_id', label: 'Item', type: 'ref', ref: refs.item, required: true }, { name: 'kind', label: 'Type', type: 'select', required: true, options: [['in', 'Stock in (purchase)'], ['out', 'Stock out (issued)'], ['adjust', 'Adjustment (+/−)']] },
            { name: 'quantity', label: 'Quantity', type: 'number', required: true }, { name: 'supplier_id', label: 'Supplier', type: 'ref', ref: refs.supplier }, { name: 'unit_cost', label: 'Unit cost (₹)', type: 'number' },
            { name: 'reference', label: 'Bill / reference' }, { name: 'notes', label: 'Notes', type: 'textarea' }, { name: 'date', label: 'Date', type: 'date' }]} initial={{ kind: 'in', date: today() }}
            onSubmit={async d => { await api.post('/api/inventory/movements', d); toast('success', 'Recorded'); setOpen(false); mv.refetch(); low.refetch() }} />
        </Modal></div>}
    </div>
  )
}

export function NursePage() {
  const [q, setQ] = useState('')
  const r = useQuery({ queryKey: ['nurse-s', q], queryFn: () => api.get('/api/students/records' + qs({ q, page_size: 15 })), enabled: q.length >= 2 })
  const [m, setM] = useState<any>(null)
  const toast = useToast()
  return (
    <div className="max-w-3xl">
      <PageHeader title="Student health" subtitle="Medical notes are restricted; every view is recorded in the audit log." />
      <input className="input" placeholder="Search student…" value={q} onChange={e => setQ(e.target.value)} />
      <div className="card mt-3">{r.data?.items?.length ? <SimpleTable rows={r.data.items} columns={[{ key: 'full_name', label: 'Student' }, { key: 'section_label', label: 'Class' }, { key: 'blood_group', label: 'Blood' },
        { key: 'x', label: '', render: s => <button className="btn-ghost btn-sm" onClick={async () => setM({ ...(await api.get(`/api/students/${s.id}/medical`)), name: s.full_name })}>Medical notes</button> }]} /> : <Empty title="Search for a student" />}</div>
      <Modal open={!!m} title={`Medical — ${m?.name}`} onClose={() => setM(null)}>
        {m && <><div className="mb-2 text-sm">Blood group: <b>{m.blood_group || '—'}</b></div><textarea className="input" rows={5} value={m.medical_notes} onChange={e => setM({ ...m, medical_notes: e.target.value })} />
          <button className="btn-primary mt-2" onClick={async () => { await api.put(`/api/students/${m.student_id}/medical`, { medical_notes: m.medical_notes }); toast('success', 'Saved'); setM(null) }}>Save</button></>}
      </Modal>
    </div>
  )
}

export function Profile() {
  const { user, reload } = useAuth()
  const toast = useToast()
  const [mfa, setMfa] = useState<any>(null)
  const [code, setCode] = useState('')
  const [prefs, setPrefs] = useState<any>(null)
  const me = useQuery({ queryKey: ['me-full'], queryFn: () => api.get('/api/auth/me') })
  if (!user) return null
  const cats = ['attendance', 'transport', 'fees', 'exam', 'homework', 'notice']
  return (
    <div className="max-w-3xl space-y-4">
      <PageHeader title="My profile" />
      <MyPhotos />
      <Card title="Account"><dl className="grid grid-cols-2 gap-2 text-sm"><dt className="text-slate-500">Name</dt><dd>{user.full_name}</dd><dt className="text-slate-500">Username</dt><dd>{user.username}</dd>
        <dt className="text-slate-500">Mobile</dt><dd>{user.phone || '—'}</dd><dt className="text-slate-500">Email</dt><dd>{user.email || '—'}</dd><dt className="text-slate-500">Roles</dt><dd>{user.roles.join(', ')}</dd></dl></Card>
      <Card title="Edit my details"><RecordForm isEdit submitText="Save details" fields={[{ name: 'full_name', label: 'Full name', required: true }, { name: 'email', label: 'Email', type: 'email' }, { name: 'phone', label: 'Mobile', type: 'tel' }]}
        initial={{ full_name: user.full_name, email: user.email || '', phone: user.phone || '' }}
        onSubmit={async d => { await api.patch('/api/auth/me', { ...d, email: d.email || null, phone: d.phone || null }); toast('success', 'Details saved'); reload() }} /></Card>
      <Card title="Change password"><RecordForm fields={[{ name: 'current_password', label: 'Current password', type: 'password', required: true }, { name: 'new_password', label: 'New password', type: 'password', required: true, hint: '8+ characters with a letter and digit' }]}
        initial={{}} onSubmit={async d => { await api.post('/api/auth/change-password', d); toast('success', 'Password changed — please sign in again'); setTimeout(() => location.assign('/login'), 1200) }} /></Card>
      <Card title="Two-step verification (recommended for staff)">
        {user.mfa_enabled ? <div className="flex items-center gap-3 text-sm">✓ Enabled <input className="input w-32" placeholder="Code" value={code} onChange={e => setCode(e.target.value)} />
          <button className="btn-ghost btn-sm" onClick={async () => { try { await api.post('/api/auth/mfa/disable', { code }); toast('success', 'Disabled'); reload() } catch (e: any) { toast('error', e.message) } }}>Disable</button></div>
          : !mfa ? <button className="btn-primary" onClick={async () => setMfa(await api.post('/api/auth/mfa/setup'))}>Set up authenticator app</button>
            : <div className="space-y-2 text-sm"><p>Add this key to Google Authenticator / Microsoft Authenticator (“enter a setup key”), then type the 6-digit code.</p>
              <code className="block break-all rounded bg-slate-100 p-2">{mfa.secret}</code>
              <div className="flex gap-2"><input className="input w-32" value={code} onChange={e => setCode(e.target.value)} placeholder="123456" />
                <button className="btn-primary" onClick={async () => { try { await api.post('/api/auth/mfa/enable', { code }); toast('success', 'Two-step verification on'); setMfa(null); reload() } catch (e: any) { toast('error', e.message) } }}>Verify & enable</button></div></div>}
      </Card>
      <Card title="Notification preferences" actions={<button className="btn-ghost btn-sm" onClick={async () => { await api.post('/api/auth/logout-all'); location.assign('/login') }}>Sign out of all devices</button>}>
        {me.data && (() => {
          const p = prefs ?? (me.data.notification_prefs || {})
          return <>
            <p className="mb-2 text-xs text-slate-500">In-app notifications are always kept. Untick a channel to stop receiving that type there.</p>
            <table className="text-sm"><thead><tr><th className="th">Type</th>{['email', 'sms', 'whatsapp'].map(c => <th key={c} className="th">{c}</th>)}</tr></thead>
              <tbody>{cats.map(c => <tr key={c}><td className="td capitalize">{c}</td>{['email', 'sms', 'whatsapp'].map(ch => <td key={ch} className="td text-center">
                <input type="checkbox" checked={p?.[c]?.[ch] !== false} onChange={e => setPrefs({ ...p, [c]: { ...(p?.[c] || {}), [ch]: e.target.checked } })} /></td>)}</tr>)}</tbody></table>
            <button className="btn-primary mt-3" onClick={async () => { await api.patch('/api/auth/me', { notification_prefs: p }); toast('success', 'Saved'); me.refetch() }}>Save preferences</button>
          </>
        })()}
      </Card>
    </div>
  )
}

export function ImportStaff() {
  const { can } = useAuth()
  const [file, setFile] = useState<File | null>(null)
  const [logins, setLogins] = useState(false)
  const [res, setRes] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  const run = async (dry: boolean) => {
    const fd = new FormData(); fd.append('file', file!); fd.append('dry_run', String(dry)); fd.append('create_logins', String(logins))
    setBusy(true)
    try { setRes(await api.post('/api/hr/staff/import', fd)) } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  return (
    <div className="max-w-3xl">
      <PageHeader title="Import staff" subtitle="Add all teachers, office staff, drivers and attendants from one CSV or Excel file. If any row has a problem, nothing is imported." />
      <Card>
        <ol className="mb-4 list-decimal space-y-1 pl-5 text-sm text-slate-600">
          <li><button className="text-brand-600 underline" onClick={() => download('/api/hr/staff/import/template')}>Download the template</button>. Dates as DD-MM-YYYY.</li>
          <li><b>staff_type</b>: teaching, non_teaching, driver or attendant. <b>employee_id</b> can be left empty (EMP0001… is given automatically).</li>
          <li><b>basic_salary</b> (optional) creates a salary structure; add allowances and deductions later under Salary structures.</li>
          <li>Run <b>Check file</b> first, fix any listed rows, then <b>Import</b>.</li>
        </ol>
        <input type="file" accept=".csv,.xlsx" onChange={e => { setFile(e.target.files?.[0] || null); setRes(null) }} />
        {can('users:write') && <label className="mt-4 flex items-start gap-2 rounded-lg bg-slate-50 p-3 text-sm">
          <input type="checkbox" className="mt-0.5 h-4 w-4" checked={logins} onChange={e => setLogins(e.target.checked)} />
          <span><b>Also create login accounts</b> for teachers, drivers and attendants who have a mobile number. They sign in with their <b>mobile number</b> and the password <b>Margadarsi@2026</b>, then change it under Profile.</span>
        </label>}
        <div className="mt-4 flex gap-2"><button className="btn-ghost" disabled={!file || busy} onClick={() => run(true)}>Check file</button><button className="btn-primary" disabled={!file || busy} onClick={() => run(false)}>{busy ? 'Working…' : 'Import'}</button></div>
        {res && <div className={`mt-4 rounded-lg p-3 text-sm ${res.errors.length ? 'bg-red-50 text-red-700' : 'bg-emerald-50 text-emerald-800'}`}>
          {res.errors.length ? <><b>{res.errors.length} problem(s), nothing imported:</b><ul className="mt-1 list-disc pl-5">{res.errors.map((e: any) => <li key={e.row}>Row {e.row}: {e.error}</li>)}</ul></>
            : res.dry_run ? `Looks good — ${res.would_create} staff would be created.` : `Imported ${res.created} staff${res.logins ? `, with ${res.logins} login accounts` : ''}.`}</div>}
      </Card>
    </div>
  )
}

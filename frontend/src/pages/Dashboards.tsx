import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, fmtDateTime, inr } from '../api'
import { Badge, Card, ErrorBox, PageHeader, SimpleTable, Spinner, Stat } from '../components/ui'
import { FleetLive } from './Transport'

const pct = (v: any) => (v == null ? '—' : `${v}%`)

function useDash(name: string) {
  return useQuery({ queryKey: ['dash', name], queryFn: () => api.get(`/api/dashboard/${name}`), refetchInterval: 60_000 })
}

function Alerts({ items }: { items: string[] }) {
  if (!items?.length) return <div className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">✓ No critical alerts</div>
  return <ul className="space-y-2">{items.map((a, i) => <li key={i} className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">⚠️ {a}</li>)}</ul>
}

function MoneyChart({ data }: { data: any[] }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" fontSize={11} /><YAxis fontSize={11} tickFormatter={v => `₹${v / 1000}k`} />
        <Tooltip formatter={(v: any) => inr(v)} /><Legend />
        <Bar dataKey="revenue" name="Fee collection" fill="#1c4370" radius={[4, 4, 0, 0]} />
        <Bar dataKey="expenses" name="Expenses" fill="#e8891a" radius={[4, 4, 0, 0]} />
        <Bar dataKey="payroll" name="Payroll paid" fill="#7eaad9" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function DirectorDashboard() {
  const q = useDash('director')
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} retry={q.refetch} />
  const d = q.data
  return (
    <div className="space-y-5">
      <PageHeader title="Director’s overview" subtitle="Live figures from the school database." actions={<a href="/" target="_blank" rel="noopener" className="btn-ghost btn-sm">🌐 View school website</a>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 2xl:grid-cols-6">
        <Stat label="Students" value={d.counts.students} icon="🎒" hint={`${d.new_admissions} admitted this year`} />
        <Stat label="Staff" value={d.counts.staff} icon="🧑‍🏫" hint={`${d.counts.teachers} teachers`} />
        <Stat label="Attendance today" value={pct(d.attendance.percentage)} icon="✔️" tone={d.attendance.percentage != null && d.attendance.percentage < 85 ? 'amber' : 'green'} hint={`${d.attendance.absent} absent · ${d.attendance.marked} marked`} />
        <Stat label="Collected this month" value={inr(d.finance.collected_month)} icon="💰" tone="green" hint={`Today ${inr(d.finance.collected_today)}`} />
        <Stat label="Outstanding fees" value={inr(d.finance.outstanding)} icon="⏳" tone="red" hint={`Overdue ${inr(d.finance.overdue)}`} />
        <Stat label="Buses on trip" value={`${d.transport.active_trips}/${d.transport.vehicles}`} icon="🚌" hint={`${d.transport.open_alerts} open alerts`} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Revenue, expenses & payroll (6 months)" className="lg:col-span-2"><MoneyChart data={d.monthly} /></Card>
        <Card title="Critical alerts"><Alerts items={d.alerts} /></Card>
      </div>
      <Card title="Live school buses" actions={<Link to="/director/live" className="btn-ghost btn-sm">Full map</Link>}><FleetLive compact /></Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Class-wise enrolment">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={d.enrolment}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="grade" fontSize={10} interval={0} angle={-30} textAnchor="end" height={50} /><YAxis allowDecimals={false} fontSize={11} /><Tooltip />
              <Bar dataKey="students" fill="#2f68a8" radius={[4, 4, 0, 0]} /></BarChart>
          </ResponsiveContainer>
        </Card>
        <Card title="Academic performance (latest published exam)">
          {d.academics ? <div className="grid grid-cols-3 gap-3"><Stat label="Exam" value={d.academics.exam} /><Stat label="Average" value={pct(d.academics.average_percent)} tone="brand" /><Stat label="Pass rate" value={pct(d.academics.pass_percent)} tone="green" /></div>
            : <p className="text-sm text-slate-500">No exam results published yet.</p>}
          <div className="mt-4 text-sm"><b>Finance this month:</b> expenses {inr(d.finance.expenses_month)} · payroll {inr(d.finance.payroll_month)}</div>
        </Card>
      </div>
      <Card title="Teacher indicators (last 30 days)">
        <SimpleTable rows={d.teachers} columns={[{ key: 'name', label: 'Teacher' }, { key: 'periods_per_week', label: 'Periods / week' }, { key: 'homework_30d', label: 'Homework set' }, { key: 'absent_days_30d', label: 'Days absent' }]} />
      </Card>
      <Card title="Recent announcements"><ul className="space-y-2">{d.announcements.map((n: any) => <li key={n.id} className="text-sm"><Badge value={n.kind} /> <b>{n.title}</b> — {n.body.slice(0, 140)}</li>)}</ul></Card>
    </div>
  )
}

export function AdminDashboard() {
  const q = useDash('admin')
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} retry={q.refetch} />
  const d = q.data
  return (
    <div className="space-y-5">
      <PageHeader title="Super Administrator" subtitle="Platform health, users and school-wide figures." actions={<a href="/" target="_blank" rel="noopener" className="btn-ghost btn-sm">🌐 View school website</a>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Students" value={d.counts.students} icon="🎒" />
        <Stat label="Staff / teachers" value={`${d.counts.staff} / ${d.counts.teachers}`} icon="🧑‍🏫" hint={`${d.counts.active_teacher_accounts} teachers with active login`} />
        <Stat label="Parents" value={d.counts.parents} icon="👪" hint={`${d.counts.parent_accounts} registered`} />
        <Stat label="Pending approvals" value={d.pending_approvals} icon="✅" tone={d.pending_approvals ? 'amber' : 'slate'} hint={<Link className="text-brand-600" to="/admin/pending">Review</Link>} />
        <Stat label="Attendance today" value={pct(d.attendance.percentage)} icon="✔️" />
        <Stat label="Collected this month" value={inr(d.finance.collected_month)} icon="💰" tone="green" />
        <Stat label="Outstanding" value={inr(d.finance.outstanding)} icon="⏳" tone="red" />
        <Stat label="Buses on trip" value={`${d.transport.active_trips}/${d.transport.vehicles}`} icon="🚌" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Admissions pipeline"><div className="flex flex-wrap gap-2">{Object.entries(d.admissions).map(([k, v]) => <span key={k} className="text-sm"><Badge value={k} /> {v as any}</span>)}
          {!Object.keys(d.admissions).length && <span className="text-sm text-slate-500">No applications yet</span>}</div></Card>
        <Card title="Accounts by status"><div className="flex flex-wrap gap-2">{Object.entries(d.users_by_status).map(([k, v]) => <span key={k} className="text-sm"><Badge value={k} /> {v as any}</span>)}</div></Card>
      </div>
      <Card title="Live bus tracking"><FleetLive compact /></Card>
      <Card title="Recent system activity" actions={<Link to="/admin/audit" className="btn-ghost btn-sm">Audit log</Link>}>
        <SimpleTable rows={d.recent_activity} columns={[{ key: 'created_at', label: 'When', render: r => fmtDateTime(r.created_at) }, { key: 'action', label: 'Action', render: r => <Badge value={r.action} /> },
          { key: 'entity', label: 'Record' }, { key: 'entity_id', label: 'ID' }, { key: 'user_id', label: 'User #' }]} />
      </Card>
    </div>
  )
}

export function PrincipalDashboard() {
  const q = useDash('principal')
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} retry={q.refetch} />
  const d = q.data
  return (
    <div className="space-y-5">
      <PageHeader title="Headmaster’s desk" actions={<a href="/" target="_blank" rel="noopener" className="btn-ghost btn-sm">🌐 View school website</a>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Attendance today" value={pct(d.attendance.percentage)} icon="✔️" hint={`${d.attendance.present} present / ${d.attendance.marked} marked`} />
        <Stat label="Leave requests" value={d.leave_pending} icon="🏖️" tone={d.leave_pending ? 'amber' : 'slate'} hint={<Link className="text-brand-600" to="/leave">Review</Link>} />
        <Stat label="Mark corrections" value={d.corrections_pending} icon="✏️" tone={d.corrections_pending ? 'amber' : 'slate'} hint={<Link className="text-brand-600" to="/exams">Review</Link>} />
        <Stat label="Homework (7 days)" value={d.homework_last_7d} icon="📒" hint={`${d.discipline_30d} discipline records (30 d)`} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Today’s attendance by class" className="lg:col-span-2">
          <SimpleTable rows={d.attendance.sections} columns={[{ key: 'label', label: 'Class' }, { key: 'strength', label: 'Strength' },
            { key: 'marked', label: 'Marked', render: r => r.marked ? r.marked : <span className="text-red-600">not marked</span> }, { key: 'present', label: 'Present' }, { key: 'absent', label: 'Absent' }, { key: 'leave', label: 'Leave' }]} />
        </Card>
        <div className="space-y-4">
          <Card title="Alerts"><Alerts items={d.alerts} /></Card>
          <Card title="Exams waiting for approval">{d.exams_pending_approval.length ? d.exams_pending_approval.map((a: any) => <div key={a.id} className="text-sm"><Link className="text-brand-600" to="/exams">{a.name}</Link> <Badge value={a.status} /></div>) : <p className="text-sm text-slate-500">None</p>}</Card>
          {d.academics && <Card title={`Latest results: ${d.academics.exam}`}><div className="text-sm">Average {pct(d.academics.average_percent)} · Pass rate {pct(d.academics.pass_percent)}</div></Card>}
        </div>
      </div>
    </div>
  )
}

export function AccountsDashboard() {
  const q = useDash('accounts')
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} retry={q.refetch} />
  const d = q.data
  return (
    <div className="space-y-5">
      <PageHeader title="Accounts" actions={<Link className="btn-primary" to="/accounts/collect">💵 Collect fee</Link>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Collected today" value={inr(d.finance.collected_today)} icon="💵" tone="green" />
        <Stat label="This month" value={inr(d.finance.collected_month)} icon="📈" tone="green" />
        <Stat label="Outstanding" value={inr(d.finance.outstanding)} icon="⏳" tone="red" hint={`Overdue ${inr(d.finance.overdue)}`} />
        <Stat label="Unreconciled" value={d.unreconciled} icon="🏦" tone={d.unreconciled ? 'amber' : 'slate'} hint={`${d.finance.pending_online} online pending`} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Six-month trend" className="lg:col-span-2"><MoneyChart data={d.monthly} /></Card>
        <Card title="This month by method">{Object.keys(d.by_method_month).length ? Object.entries(d.by_method_month).map(([k, v]) => <div key={k} className="flex justify-between border-b py-1.5 text-sm"><span className="capitalize">{k.replace('_', ' ')}</span><b>{inr(v as number)}</b></div>) : <p className="text-sm text-slate-500">No collections yet</p>}
          <div className="mt-4 flex flex-wrap gap-2">{Object.entries(d.invoice_status).map(([k, v]) => <span key={k} className="text-sm"><Badge value={k} /> {v as any}</span>)}</div></Card>
      </div>
      <Card title="Recent payments"><SimpleTable rows={d.recent_payments} columns={[{ key: 'paid_on', label: 'Date' }, { key: 'student_name', label: 'Student' }, { key: 'amount', label: 'Amount', render: r => inr(r.amount) }, { key: 'method', label: 'Method' }, { key: 'reference', label: 'Ref' }]} /></Card>
    </div>
  )
}

export function AdmissionsDashboard() {
  const q = useDash('admissions')
  if (q.isLoading) return <Spinner />
  const d = q.data
  return (
    <div className="space-y-5">
      <PageHeader title="Admissions" actions={<Link className="btn-primary" to="/admissions/applications">Applications</Link>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {['submitted', 'under_review', 'approved', 'admitted'].map(k => <Stat key={k} label={k.replace('_', ' ')} value={d.by_status[k] || 0} icon="📝" />)}
      </div>
      <Card title="Recent applications"><SimpleTable rows={d.recent} columns={[{ key: 'application_no', label: 'No' }, { key: 'student_name', label: 'Student' }, { key: 'guardian_phone', label: 'Phone' }, { key: 'status', label: 'Status', render: r => <Badge value={r.status} /> }]} /></Card>
      <Card title="Enrolment by grade"><SimpleTable rows={d.enrolment} columns={[{ key: 'grade', label: 'Grade' }, { key: 'students', label: 'Students' }]} /></Card>
    </div>
  )
}

export function FinanceTrend() {
  const y = new Date().getFullYear()
  const q = useQuery({ queryKey: ['ie', y], queryFn: () => api.get(`/api/fees/income-expenditure?year=${y}`) })
  if (q.isLoading) return <Spinner />
  return (
    <div className="space-y-4">
      <PageHeader title={`Income & expenditure ${y}`} />
      <Card><ResponsiveContainer width="100%" height={300}>
        <LineChart data={q.data}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="month" fontSize={11} /><YAxis fontSize={11} tickFormatter={v => `₹${v / 1000}k`} /><Tooltip formatter={(v: any) => inr(v)} /><Legend />
          <Line dataKey="income" stroke="#1c4370" strokeWidth={2} /><Line dataKey="expenditure" stroke="#e8891a" strokeWidth={2} /><Line dataKey="surplus" stroke="#10b981" strokeWidth={2} /></LineChart>
      </ResponsiveContainer></Card>
      <Card><SimpleTable rows={q.data} columns={['month', 'fee_income', 'other_income', 'expenses', 'refunds', 'payroll', 'surplus'].map(k => ({ key: k, label: k.replace('_', ' '), render: (r: any) => k === 'month' ? r.month : inr(r[k]) }))} /></Card>
    </div>
  )
}

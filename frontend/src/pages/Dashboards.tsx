import { useQuery } from '@tanstack/react-query'
import { AchievementsWall } from './Extras'
import { useState } from 'react'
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
      <PageHeader title="Director’s overview" subtitle="Live figures from the school database." actions={<><Link to="/comms/parents" className="btn-ghost btn-sm">📲 Message parents</Link><Link to="/comms/staff" className="btn-ghost btn-sm">👥 Message staff</Link><Link to="/meeting" className="btn-ghost btn-sm">🎥 Staff meeting</Link><a href="/" target="_blank" rel="noopener" className="btn-ghost btn-sm">🌐 View school website</a></>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 2xl:grid-cols-6">
        <Stat label="Students" value={d.counts.students} icon="🎒" hint={`${d.new_admissions} admitted this year`} />
        <Stat label="Staff" value={d.counts.staff} icon="🧑‍🏫" hint={`${d.counts.teachers} teachers`} />
        <Stat label="Attendance today" value={pct(d.attendance.percentage)} icon="✔️" tone={d.attendance.percentage != null && d.attendance.percentage < 85 ? 'amber' : 'green'} hint={`${d.attendance.absent} absent · ${d.attendance.marked} marked`} />
        <Stat label="Collected this month" value={inr(d.finance.collected_month)} icon="💰" tone="green" hint={`Today ${inr(d.finance.collected_today)}`} />
        <Stat label="Collected this year" value={inr(d.finance.collected_year)} icon="🏦" tone="green" hint={<Link className="text-brand-600" to="/director/finance">Spent {inr(d.finance.spent_year)} · details</Link>} />
        <Stat label="Surplus this year" value={inr(d.finance.surplus_year)} icon="📊" tone={d.finance.surplus_year < 0 ? 'red' : 'brand'} hint={`Salaries ${inr(d.finance.salaries_year)}`} />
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
      <AchievementsWall />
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
      <PageHeader title="Super Administrator" subtitle="Platform health, users and school-wide figures." actions={<><Link to="/comms/parents" className="btn-ghost btn-sm">📲 Message parents</Link><Link to="/comms/staff" className="btn-ghost btn-sm">👥 Message staff</Link><Link to="/meeting" className="btn-ghost btn-sm">🎥 Staff meeting</Link><a href="/" target="_blank" rel="noopener" className="btn-ghost btn-sm">🌐 View school website</a></>} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Students" value={d.counts.students} icon="🎒" />
        <Stat label="Staff / teachers" value={`${d.counts.staff} / ${d.counts.teachers}`} icon="🧑‍🏫" hint={`${d.counts.active_teacher_accounts} teachers with active login`} />
        <Stat label="Parents" value={d.counts.parents} icon="👪" hint={`${d.counts.parent_accounts} registered`} />
        <Stat label="Pending approvals" value={d.pending_approvals} icon="✅" tone={d.pending_approvals ? 'amber' : 'slate'} hint={<Link className="text-brand-600" to="/admin/pending">Review</Link>} />
        <Stat label="Attendance today" value={pct(d.attendance.percentage)} icon="✔️" />
        <Stat label="Collected this month" value={inr(d.finance.collected_month)} icon="💰" tone="green" hint={`Today ${inr(d.finance.collected_today)}`} />
        <Stat label="Collected this year" value={inr(d.finance.collected_year)} icon="🏦" tone="green" hint={<Link className="text-brand-600" to="/director/finance">Spent {inr(d.finance.spent_year)} · details</Link>} />
        <Stat label="Surplus this year" value={inr(d.finance.surplus_year)} icon="📊" tone={d.finance.surplus_year < 0 ? 'red' : 'brand'} hint={`Salaries ${inr(d.finance.salaries_year)}`} />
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
      <AchievementsWall />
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
      <PageHeader title="Headmaster’s desk" actions={<><Link to="/comms/parents" className="btn-ghost btn-sm">📲 Message parents</Link><Link to="/comms/staff" className="btn-ghost btn-sm">👥 Message staff</Link><Link to="/meeting" className="btn-ghost btn-sm">🎥 Staff meeting</Link><a href="/" target="_blank" rel="noopener" className="btn-ghost btn-sm">🌐 View school website</a></>} />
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
      <AchievementsWall />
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


const EDIT_LINKS: [RegExp, string, string][] = [
  [/^Salaries/, '/accounts/payroll', 'Payroll'],
  [/^PRO admission incentives/, '/admissions/pro', 'PRO admissions'],
  [/^Fee refunds/, '/accounts/refunds', 'Refunds'],
  [/^Other income/, '/accounts/income', 'Other income'],
  [/fees/i, '/accounts/invoices', 'Invoices'],
]

function editLink(head: string, kind: 'income' | 'expense') {
  for (const [re, to, label] of EDIT_LINKS) if (re.test(head)) return { to, label }
  return kind === 'expense' ? { to: '/accounts/expenses', label: 'Expenses' } : { to: '/accounts/payments', label: 'Payments' }
}

function schoolYearStart(d = new Date()) { return d.getMonth() >= 5 ? d.getFullYear() : d.getFullYear() - 1 }

export function FinanceSummary() {
  // Years come from the Academic years page, each with its own start and end dates; it opens on the current year.
  const years = useQuery({ queryKey: ['academics-current'], queryFn: () => api.get<any>('/api/academics/current') })
  const list: any[] = years.data?.years || []
  const [yid, setYid] = useState<string>('')
  const fallback = schoolYearStart()
  const sel = list.find(x => String(x.id) === yid) || list.find(x => x.is_current) || list[0]
  const start = sel ? sel.start_date : `${fallback}-06-01`, end = sel ? sel.end_date : `${fallback + 1}-05-31`
  const [month, setMonth] = useState('')
  const q = useQuery({ queryKey: ['finance-summary', start, end], queryFn: () => api.get(`/api/fees/finance-summary?start=${start}&end=${end}`), enabled: !years.isLoading })
  if (years.isLoading || q.isLoading) return <Spinner />
  if (q.isError) return <ErrorBox error={q.error} />
  const d: any = q.data
  const amt = (l: any) => month ? l.months[month] || 0 : l.total
  const inc = d.income.filter((l: any) => amt(l)), exp = d.expenses.filter((l: any) => amt(l))
  const ti = inc.reduce((a: number, l: any) => a + amt(l), 0), te = exp.reduce((a: number, l: any) => a + amt(l), 0)
  const mLabel = (m: string) => new Date(m + '-01').toLocaleDateString('en-IN', { month: 'short', year: 'numeric' })
  const Lines = ({ rows, kind }: { rows: any[]; kind: 'income' | 'expense' }) => (
    <table className="w-full text-sm"><tbody>
      {rows.map((l: any) => { const e = editLink(l.head, kind); return (
        <tr key={l.head} className="border-b border-slate-100"><td className="py-2">{l.head}</td><td className="py-2 text-right font-medium tabular-nums">{inr(amt(l))}</td>
          <td className="py-2 pl-3 text-right"><Link className="text-xs text-brand-700 underline" to={e.to}>Edit in {e.label}</Link></td></tr>) })}
      {rows.length === 0 && <tr><td className="py-3 text-slate-500">Nothing recorded.</td></tr>}
    </tbody></table>)
  return (
    <div className="space-y-4">
      <PageHeader title="Finance summary" actions={<div className="flex gap-2">
        {list.length ? <select className="input" value={sel ? String(sel.id) : ''} onChange={e => { setYid(e.target.value); setMonth('') }}>{list.map(x => <option key={x.id} value={x.id}>{x.name}{x.is_current ? ' (current)' : ''}</option>)}</select>
          : <span className="input">{fallback}-{String(fallback + 1).slice(2)}</span>}
        <select className="input" value={month} onChange={e => setMonth(e.target.value)}><option value="">Whole year</option>{d.months.map((m: string) => <option key={m} value={m}>{mLabel(m)}</option>)}</select>
      </div>} />
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <Stat label="Total collected" value={inr(ti)} icon="📥" /><Stat label="Total spent" value={inr(te)} icon="📤" /><Stat label={ti - te >= 0 ? 'Surplus' : 'Shortfall'} value={inr(ti - te)} icon="💰" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={`Money collected${month ? `, ${mLabel(month)}` : ''}`}><Lines rows={inc} kind="income" /><div className="mt-2 flex justify-between border-t pt-2 font-semibold"><span>Total collected</span><span className="tabular-nums">{inr(ti)}</span></div></Card>
        <Card title={`Money spent${month ? `, ${mLabel(month)}` : ''}`}><Lines rows={exp} kind="expense" /><div className="mt-2 flex justify-between border-t pt-2 font-semibold"><span>Total spent</span><span className="tabular-nums">{inr(te)}</span></div></Card>
      </div>
      {d.admission_fee?.admissions > 0 && <Card title="Admission fee via PROs" actions={<Link className="text-xs text-brand-700 underline" to="/admissions/pro">By PRO</Link>}>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <Stat label="New admissions" value={String(d.admission_fee.admissions)} icon="🎒" />
          <Stat label="Admission fee collected" value={inr(d.admission_fee.collected)} icon="📥" />
          <Stat label="To the school (management)" value={inr(d.admission_fee.to_school)} icon="🏫" tone="green" />
          <Stat label="PROs' share (₹1,000 each)" value={inr(d.admission_fee.pro_share)} icon="🎁" />
          <Stat label="Paid to PROs (inside Salaries)" value={inr(d.admission_fee.paid_to_pros)} icon="📤" hint={d.admission_fee.still_to_pay_pros > 0 ? `${inr(d.admission_fee.still_to_pay_pros)} still to pay` : 'All paid'} />
        </div></Card>}
      {d.discounts && <Card title="Discounts & concessions given" actions={<Link className="text-xs text-brand-700 underline" to="/accounts/concessions">See every discount</Link>}>
        <p className="mb-3 text-sm text-slate-500">Fees the school did not charge (staff children, scholarships, concessions, approved discount requests). Not counted in collected or spent.</p>
        <div className="mb-3 grid grid-cols-2 gap-3"><Stat label="Total discount given" value={inr(d.discounts.total)} icon="🎓" /><Stat label="Students with a discount" value={String(d.discounts.students)} icon="🎒" /></div>
        <div className="grid gap-4 md:grid-cols-2">
          <table className="w-full text-sm"><thead><tr className="border-b text-left text-slate-500"><th className="py-1.5">Type</th><th className="py-1.5 text-right">Students</th><th className="py-1.5 text-right">Amount</th></tr></thead>
            <tbody>{d.discounts.by_kind.map((r: any) => <tr key={r.kind} className="border-b border-slate-100"><td className="py-1.5">{r.kind}</td><td className="py-1.5 text-right">{r.students}</td><td className="py-1.5 text-right tabular-nums">{inr(r.amount)}</td></tr>)}
              {!d.discounts.by_kind.length && <tr><td className="py-2 text-slate-500" colSpan={3}>No discounts given.</td></tr>}</tbody></table>
          <table className="w-full text-sm"><thead><tr className="border-b text-left text-slate-500"><th className="py-1.5">On fee</th><th className="py-1.5 text-right">Amount</th></tr></thead>
            <tbody>{d.discounts.by_head.map((r: any) => <tr key={r.head} className="border-b border-slate-100"><td className="py-1.5">{r.head}</td><td className="py-1.5 text-right tabular-nums">{inr(r.amount)}</td></tr>)}</tbody></table>
        </div>
      </Card>}
      <Card title="Month by month">
        <div className="overflow-x-auto"><table className="w-full text-sm">
          <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Head</th>{d.months.map((m: string) => <th key={m} className="py-2 text-right">{mLabel(m)}</th>)}<th className="py-2 text-right">Year</th></tr></thead>
          <tbody>
            <tr><td colSpan={d.months.length + 2} className="pt-3 font-semibold text-brand-800">Collected</td></tr>
            {d.income.map((l: any) => <tr key={'i' + l.head} className="border-b border-slate-100"><td className="py-1.5 pr-3">{l.head}</td>{d.months.map((m: string) => <td key={m} className="py-1.5 text-right tabular-nums">{l.months[m] ? inr(l.months[m]) : '–'}</td>)}<td className="py-1.5 text-right font-medium tabular-nums">{inr(l.total)}</td></tr>)}
            <tr><td colSpan={d.months.length + 2} className="pt-3 font-semibold text-brand-800">Spent</td></tr>
            {d.expenses.map((l: any) => <tr key={'e' + l.head} className="border-b border-slate-100"><td className="py-1.5 pr-3">{l.head}</td>{d.months.map((m: string) => <td key={m} className="py-1.5 text-right tabular-nums">{l.months[m] ? inr(l.months[m]) : '–'}</td>)}<td className="py-1.5 text-right font-medium tabular-nums">{inr(l.total)}</td></tr>)}
            <tr className="border-t-2 font-semibold"><td className="py-2">Total collected</td>{d.by_month.map((r: any) => <td key={r.month} className="py-2 text-right tabular-nums">{inr(r.collected)}</td>)}<td className="py-2 text-right tabular-nums">{inr(d.total_collected)}</td></tr>
            <tr className="font-semibold"><td className="py-2">Total spent</td>{d.by_month.map((r: any) => <td key={r.month} className="py-2 text-right tabular-nums">{inr(r.spent)}</td>)}<td className="py-2 text-right tabular-nums">{inr(d.total_spent)}</td></tr>
            <tr className="font-semibold text-emerald-700"><td className="py-2">Surplus</td>{d.by_month.map((r: any) => <td key={r.month} className="py-2 text-right tabular-nums">{inr(r.surplus)}</td>)}<td className="py-2 text-right tabular-nums">{inr(d.surplus)}</td></tr>
          </tbody></table></div>
        <p className="mt-3 text-xs text-slate-500">Totals come straight from fee payments, other income, expenses, paid salaries and refunds, so any edit made through the links above shows here on the next refresh.</p>
      </Card>
      <ClassFeeBreakdown yearId={sel?.id} />
    </div>
  )
}

function ClassFeeBreakdown({ yearId }: { yearId?: number }) {
  const q = useQuery({ queryKey: ['class-breakdown', yearId], queryFn: () => api.get(`/api/fees/class-breakdown${yearId ? `?year_id=${yearId}` : ''}`) })
  if (q.isLoading) return <Spinner />
  if (q.isError) return <ErrorBox error={q.error} />
  const d: any = q.data
  return (
    <>
      <Card title="Fees per student, class by class (transport not included)">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2 pr-3">Class</th><th className="py-2 text-right">Students</th>
              {d.heads.map((h: string) => <th key={h} className="py-2 text-right">{h}</th>)}
              <th className="py-2 text-right">Total per student</th><th className="py-2 text-right">Collected from class</th></tr></thead>
            <tbody>
              {d.classes.map((c: any) => <tr key={c.grade} className="border-b border-slate-100"><td className="py-1.5 pr-3 font-medium">{c.grade}</td><td className="py-1.5 text-right tabular-nums">{c.students}</td>
                {d.heads.map((h: string) => <td key={h} className="py-1.5 text-right tabular-nums">{c.per_student[h] ? inr(c.per_student[h]) : '–'}</td>)}
                <td className="py-1.5 text-right font-semibold tabular-nums">{inr(c.per_student_total)}</td><td className="py-1.5 text-right tabular-nums">{inr(c.collected)}</td></tr>)}
              <tr className="border-t-2 font-semibold"><td className="py-2">All classes</td><td className="py-2 text-right tabular-nums">{d.totals.students}</td><td colSpan={d.heads.length + 1} /><td className="py-2 text-right tabular-nums">{inr(d.totals.collected)}</td></tr>
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-slate-500">Each amount is what one student in that class is charged under that head. Where a student has a concession, the class figure is the average.</p>
      </Card>
      <Card title="Transport fees, route by route">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2 pr-3">Route</th><th className="py-2 text-right">Students</th><th className="py-2 text-right">Fee per student</th><th className="py-2 text-right">Collected</th></tr></thead>
            <tbody>
              {d.routes.map((r: any) => <tr key={r.route} className="border-b border-slate-100"><td className="py-1.5 pr-3">{r.route}</td><td className="py-1.5 text-right tabular-nums">{r.students}</td>
                <td className="py-1.5 text-right tabular-nums">{r.min === r.max ? inr(r.min) : `${inr(r.min)} to ${inr(r.max)}`}</td><td className="py-1.5 text-right tabular-nums">{inr(r.collected)}</td></tr>)}
              <tr className="border-t-2 font-semibold"><td className="py-2">All routes</td><td className="py-2 text-right tabular-nums">{d.transport_totals.students}</td><td /><td className="py-2 text-right tabular-nums">{inr(d.transport_totals.collected)}</td></tr>
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-slate-500">The transport fee depends on how far the student's stop is from school.</p>
      </Card>
    </>
  )
}

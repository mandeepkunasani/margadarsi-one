import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { api, inr } from '../api'
import { Card, ErrorBox, Field, PageHeader, SimpleTable, Spinner, Stat, useToast } from '../components/ui'

const nextMonth = () => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth() + 1, 1).toLocaleDateString('en-CA') }

/** Salaries by role, with a hike / increment in percent that applies from the next payroll. */
export function SalaryHikePage() {
  const toast = useToast()
  const q = useQuery({ queryKey: ['salary-by-role'], queryFn: () => api.get<any>('/api/hr/salary-by-role') })
  const [role, setRole] = useState('')
  const [search, setSearch] = useState('')
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [pct, setPct] = useState('')
  const [from, setFrom] = useState(nextMonth())
  const staff: any[] = q.data?.staff || []
  const roles = useMemo(() => {
    const m = new Map<string, { n: number; total: number }>()
    for (const s of staff) { const r = m.get(s.role) || { n: 0, total: 0 }; r.n++; r.total += s.basic; m.set(s.role, r) }
    return [...m.entries()].sort((a, b) => b[1].total - a[1].total)
  }, [staff])
  const rows = staff.filter(s => (!role || s.role === role) && (!search || `${s.name} ${s.employee_id} ${s.designation}`.toLowerCase().includes(search.toLowerCase())))
  const allOn = rows.length > 0 && rows.every(r => picked.has(r.staff_id))
  const p = Number(pct) || 0
  const extra = rows.filter(r => picked.has(r.staff_id)).reduce((a, r) => a + Math.round(r.basic * p / 100), 0)
  const apply = async () => {
    try {
      const r = await api.post<any>('/api/hr/salary-hike', { staff_ids: [...picked], percent: p, effective_from: from })
      toast('success', `${r.updated} salaries raised by ${p}% from ${r.effective_from}. The next payroll uses the new amounts.`)
      setPicked(new Set()); setPct(''); q.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const can = q.data.can_hike
  return <div className="space-y-4">
    <PageHeader title="Salaries by role & hikes" subtitle={can ? 'Pick a role or people, enter the hike in percent and the month it starts. The new basic is used from that payroll on; earlier months keep the old pay.' : 'Only HR, the headmaster, the administrator, the chairman and directors can give a hike.'} />
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">{roles.map(([r, v]) => (
      <button key={r} onClick={() => setRole(role === r ? '' : r)} className={`card p-3 text-left ${role === r ? 'ring-2 ring-brand-500' : ''}`}>
        <div className="text-xs text-slate-500">{r}</div><div className="font-semibold">{v.n} staff</div><div className="text-sm text-slate-600">{inr(v.total)} a month</div></button>))}</div>
    <div className="card grid gap-2 p-3 md:grid-cols-3">
      <select className="input" value={role} onChange={e => setRole(e.target.value)}><option value="">All roles</option>{roles.map(([r]) => <option key={r} value={r}>{r}</option>)}</select>
      <input className="input" placeholder="Search name, employee ID or designation…" value={search} onChange={e => setSearch(e.target.value)} />
      <div className="text-sm text-slate-500 md:self-center">{rows.length} staff · {inr(rows.reduce((a, r) => a + r.basic, 0))} basic a month</div>
    </div>
    {can && <Card title="Give a hike">
      <div className="grid gap-3 md:grid-cols-4">
        <Field label="Hike / increment (%)"><input className="input" type="number" min={0.5} max={100} step={0.5} value={pct} onChange={e => setPct(e.target.value)} placeholder="e.g. 8" /></Field>
        <Field label="From the payroll of"><input className="input" type="date" value={from} onChange={e => setFrom(e.target.value)} /></Field>
        <Stat label={`${picked.size} picked · extra a month`} value={inr(extra)} icon="📈" />
        <div className="flex items-end"><button className="btn-primary w-full" disabled={!picked.size || !p} onClick={apply}>Apply hike</button></div>
      </div></Card>}
    <Card title={role || 'All staff'}>
      <SimpleTable rows={rows} columns={[
        ...(can ? [{ key: 'pick', label: <input type="checkbox" aria-label="Pick all" checked={allOn} onChange={() => setPicked(allOn ? new Set() : new Set(rows.map(r => r.staff_id)))} /> as any,
          render: (r: any) => <input type="checkbox" checked={picked.has(r.staff_id)} onChange={() => setPicked(s => { const n = new Set(s); n.has(r.staff_id) ? n.delete(r.staff_id) : n.add(r.staff_id); return n })} /> }] : []),
        { key: 'name', label: 'Staff', render: (r: any) => <span><b>{r.name}</b><div className="text-xs text-slate-500">{r.employee_id}</div></span> },
        { key: 'role', label: 'Role' }, { key: 'designation', label: 'Designation' },
        { key: 'basic', label: 'Basic now', render: (r: any) => inr(r.basic) },
        { key: 'new', label: p ? `After ${p}%` : 'After hike', render: (r: any) => r.next_basic ? <span className="text-emerald-700">{inr(r.next_basic)} from {r.next_from}</span> : p && picked.has(r.staff_id) ? <span className="text-emerald-700">{inr(Math.round(r.basic * (1 + p / 100)))}</span> : '–' }]} />
    </Card>
  </div>
}

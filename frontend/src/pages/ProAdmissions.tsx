import { useQuery } from '@tanstack/react-query'
import { api, inr, qs } from '../api'
import { useAuth } from '../auth'
import { YearPicker, useYear } from '../components/YearPicker'
import { Card, Empty, ErrorBox, PageHeader, SimpleTable, Spinner, Stat } from '../components/ui'

/** Admissions brought by each PRO: count, the Rs. 2,000 admission fee collected, the PRO's Rs. 1,000 share and the management's. */
export function ProAdmissionsPage() {
  const { hasRole } = useAuth()
  const y = useYear()
  const year = y.year
  const q = useQuery({ queryKey: ['pro-summary', year], queryFn: () => api.get<any[]>('/api/admissions/pro-summary' + qs({ year_id: year || undefined })) })
  const rows = q.data || []
  const mine = rows.length === 1 && hasRole('admissions')
  const total = (k: string) => rows.reduce((a: number, r: any) => a + Number(r[k] || 0), 0)
  return <div>
    <PageHeader title={mine ? 'My admissions' : 'PRO admissions'} actions={<YearPicker y={y} />}
      subtitle="Every new admission pays a ₹2,000 admission fee: ₹1,000 goes to the PRO who brought the admission (paid with that month's salary) and ₹1,000 to the management." />
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : !rows.length ? <div className="card"><Empty title="No PROs yet" /></div> : <>
      <div className="mb-4 grid gap-3 md:grid-cols-4">
        <Stat label="Admissions" value={String(total('admissions'))} icon="🎒" />
        <Stat label="Admission fee collected" value={inr(total('fee_collected'))} icon="💵" tone="green" />
        <Stat label={mine ? 'My incentive (₹1,000 each)' : 'PRO incentives'} value={inr(total('pro_share'))} icon="🎁" />
        <Stat label="Management share" value={inr(total('management_share'))} icon="🏫" />
      </div>
      <Card title={mine ? 'My numbers' : 'By PRO'}>
        <SimpleTable rows={rows} columns={[{ key: 'name', label: 'PRO' }, { key: 'employee_id', label: 'Emp. ID' }, { key: 'phone', label: 'Phone' },
          { key: 'admissions', label: 'Admissions', render: r => <b>{r.admissions}</b> }, { key: 'fee_collected', label: 'Fee collected', render: r => inr(r.fee_collected) },
          { key: 'pro_share', label: 'PRO incentive', render: r => <span className="text-emerald-700">{inr(r.pro_share)}</span> },
          { key: 'management_share', label: 'Management', render: r => inr(r.management_share) },
          { key: 'by_class', label: 'By class', render: r => <span className="text-xs text-slate-600">{(r.by_class || []).map((c: any) => `${c.class}: ${c.count}`).join(' · ')}</span> }]} />
      </Card></>}
  </div>
}

/** Each accounts assistant's desk: their classes, what was billed, collected and is still due. The accounts head sees every desk. */
export function FeeDesksPage() {
  const y = useYear()
  const q = useQuery({ queryKey: ['fee-desks', y.year], queryFn: () => api.get<any>('/api/fees/desks' + qs({ year_id: y.year || undefined })) })
  const d = q.data
  const one = d?.desks?.length === 1
  return <div>
    <PageHeader title={one ? 'My fee desk' : 'Collections by desk'} actions={<YearPicker y={y} />}
      subtitle="Each accounts assistant looks after their own classes. Every payment for those classes counts under that desk, even when the office entered it." />
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : !d?.desks?.length ? <div className="card"><Empty title="No accounts assistants yet" /></div> :
      <div className="space-y-5">
        {d.desks.map((k: any) => <Card key={k.staff_id} title={`${k.name} · ${k.classes.map((c: any) => c.class).join(', ')}`}>
          <div className="mb-3 grid gap-3 md:grid-cols-4">
            <Stat label="Students with bills" value={String(k.students)} icon="🎒" />
            <Stat label="Billed" value={inr(k.billed)} icon="🧾" />
            <Stat label="Collected" value={inr(k.collected)} icon="💵" tone="green" />
            <Stat label="Still due" value={inr(k.due)} icon="⏳" tone={k.due > 0 ? 'red' : 'green'} />
          </div>
          <SimpleTable rows={k.classes} columns={[{ key: 'class', label: 'Class' }, { key: 'students', label: 'Students' }, { key: 'billed', label: 'Billed', render: r => inr(r.billed) },
            { key: 'collected', label: 'Collected', render: r => <span className="text-emerald-700">{inr(r.collected)}</span> },
            { key: 'due', label: 'Due', render: r => <b className={r.due > 0 ? 'text-red-600' : ''}>{inr(r.due)}</b> },
            { key: 'pct', label: '% collected', render: r => r.billed ? `${Math.round(100 * r.collected / r.billed)}%` : '–' }]} />
        </Card>)}
        {d.others?.length > 0 && <Card title="Not under a desk"><SimpleTable rows={d.others} columns={[{ key: 'name', label: 'Received by' }, { key: 'amount', label: 'Amount', render: r => inr(r.amount) }]} /></Card>}
      </div>}
  </div>
}

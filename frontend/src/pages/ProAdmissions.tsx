import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useDeskStructure } from '../components/useDesk'
import { api, download, inr, qs } from '../api'
import { useAuth } from '../auth'
import { YearPicker, useYear } from '../components/YearPicker'
import { Card, Empty, ErrorBox, Field, Modal, PageHeader, SimpleTable, Spinner, Stat, useToast } from '../components/ui'

/** Admissions brought by each PRO: count, the Rs. 2,000 admission fee collected, the PRO's Rs. 1,000 share and the management's. */
export function ProAdmissionsPage() {
  const { hasRole } = useAuth()
  const y = useYear()
  const year = y.year
  const q = useQuery({ queryKey: ['pro-summary', year], queryFn: () => api.get<any[]>('/api/admissions/pro-summary' + qs({ year_id: year || undefined })) })
  const rows = q.data || []
  const mine = hasRole('admissions_pro')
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

/** Accounts desk: who still owes, what is overdue, the parents' numbers and the class teacher; remind them in one go. */
export function DeskDuesPage() {
  const toast = useToast()
  const st = useDeskStructure()
  const [grade, setGrade] = useState('')
  const [section, setSection] = useState('')
  const [overdue, setOverdue] = useState(false)
  const [picked, setPicked] = useState<Set<number>>(new Set())
  const [note, setNote] = useState('')
  const q = useQuery({ queryKey: ['desk-dues', grade, section, overdue], queryFn: () => api.get<any>('/api/fees/desk-dues' + qs({ grade_id: grade || undefined, section_id: section || undefined, overdue_only: overdue || undefined })) })
  const rows: any[] = q.data?.students || []
  const secs = (st.data?.sections || []).filter((x: any) => !grade || String(x.grade_id) === grade)
  const allOn = rows.length > 0 && rows.every(r => picked.has(r.student_id))
  const toggle = (id: number) => setPicked(p => { const n = new Set(p); n.has(id) ? n.delete(id) : n.add(id); return n })
  const remind = async (to: string) => {
    try {
      const r = await api.post<any>('/api/fees/desk-remind', { student_ids: [...picked], to, message: note })
      toast('success', `Reminded ${r.parents_reminded} families${r.class_teachers_told ? ` and told ${r.class_teachers_told} class teachers` : ''}.`)
      setPicked(new Set())
    } catch (e: any) { toast('error', e.message) }
  }
  return <div>
    <PageHeader title="Dues & reminders" subtitle="Only the classes on your desk are shown. Pick students and remind their parents, their class teacher, or both." />
    <div className="mb-4 grid gap-3 md:grid-cols-4">
      <Stat label="Billed" value={inr(q.data?.billed || 0)} icon="🧾" />
      <Stat label="Collected" value={inr(q.data?.collected || 0)} icon="💵" tone="green" />
      <Stat label="To be collected" value={inr(q.data?.to_collect || 0)} icon="⏳" tone="red" />
      <Stat label="Overdue" value={inr(q.data?.overdue || 0)} icon="⚠️" tone="red" />
    </div>
    <div className="card mb-3 grid gap-2 p-3 md:grid-cols-4">
      <select className="input" value={grade} onChange={e => { setGrade(e.target.value); setSection('') }}><option value="">All my classes</option>{(st.data?.grades || []).map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}</select>
      <select className="input" value={section} onChange={e => setSection(e.target.value)}><option value="">All sections</option>{secs.map((x: any) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={overdue} onChange={e => setOverdue(e.target.checked)} /> Overdue only</label>
      <input className="input" placeholder="Extra line for the message (optional)" value={note} onChange={e => setNote(e.target.value)} />
    </div>
    <Card title={`${rows.length} students with dues${picked.size ? ` · ${picked.size} picked` : ''}`} actions={<div className="flex flex-wrap gap-2">
      <button className="btn-primary btn-sm" disabled={!picked.size} onClick={() => remind('parents')}>Remind parents</button>
      <button className="btn-ghost btn-sm" disabled={!picked.size} onClick={() => remind('class_teacher')}>Tell class teacher</button>
      <button className="btn-accent btn-sm" disabled={!picked.size} onClick={() => remind('both')}>Both</button></div>}>
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <SimpleTable rows={rows} empty="No dues — everything is collected" columns={[
        { key: 'pick', label: <input type="checkbox" aria-label="Pick all" checked={allOn} onChange={() => setPicked(allOn ? new Set() : new Set(rows.map(r => r.student_id)))} /> as any,
          render: r => <input type="checkbox" checked={picked.has(r.student_id)} onChange={() => toggle(r.student_id)} /> },
        { key: 'name', label: 'Student', render: r => <span><b>{r.name}</b><div className="text-xs text-slate-500">{r.admission_number} · {r.section}</div></span> },
        { key: 'due', label: 'Due', render: r => inr(r.due) },
        { key: 'overdue', label: 'Overdue', render: r => r.overdue ? <b className="text-red-600">{inr(r.overdue)}</b> : '–' },
        { key: 'bills', label: 'Bills', render: r => <span className="text-xs">{r.bills.join('; ')}</span> },
        { key: 'parents', label: 'Parents', render: r => <span className="text-xs">{r.parents.map((g: any) => <div key={g.phone + g.name}>{g.name} ({g.relation}) · <a className="text-brand-600" href={`tel:${g.phone}`}>{g.phone}</a></div>)}</span> },
        { key: 'class_teacher', label: 'Class teacher', render: r => <span className="text-xs">{r.class_teacher || '–'}{r.class_teacher_phone ? <div><a className="text-brand-600" href={`tel:${r.class_teacher_phone}`}>{r.class_teacher_phone}</a></div> : null}</span> }]} />}
    </Card>
  </div>
}

/** Admissions PRO: only the students they admitted, their parents and the class teacher of the class they are in now. */
export function MyAdmittedStudentsPage() {
  const y = useYear()
  const [q, setQ] = useState('')
  const r = useQuery({ queryKey: ['my-admitted', y.year], queryFn: () => api.get<any[]>('/api/admissions/my-students' + qs({ year_id: y.year || undefined })) })
  const rows = (r.data || []).filter((s: any) => !q || `${s.name} ${s.admission_number} ${s.class} ${s.village}`.toLowerCase().includes(q.toLowerCase()))
  const toast = useToast()
  const [col, setCol] = useState<any>(null)
  const [m, setM] = useState({ method: 'cash', reference: '' })
  const collect = async () => {
    try { const out = await api.post<any>(`/api/admissions/admission-fee/${col.id}/collect`, m); toast('success', `Admission fee collected. Receipt ${out.receipt_no}.`); setCol(null); setM({ method: 'cash', reference: '' }); r.refetch() }
    catch (e: any) { toast('error', e.message) }
  }
  return <div>
    <PageHeader title="My students" actions={<YearPicker y={y} />} subtitle="Students you admitted, their parents and their class teacher. When a student is promoted, the new class and class teacher show here." />
    <div className="card mb-3 p-3"><input className="input" placeholder="Search name, admission no, class or village…" value={q} onChange={e => setQ(e.target.value)} /></div>
    <Card title={`${rows.length} students`}>
      {r.isLoading ? <Spinner /> : r.error ? <ErrorBox error={r.error} /> : <SimpleTable rows={rows} empty="No admissions yet" columns={[
        { key: 'name', label: 'Student', render: s => <span><b>{s.name}</b><div className="text-xs text-slate-500">{s.admission_number} · joined {s.admission_date}</div></span> },
        { key: 'class', label: 'Class now' }, { key: 'village', label: 'Village' },
        { key: 'fee', label: 'Admission fee', render: s => !s.admission_fee ? <span className="text-xs text-slate-400">Not applicable</span>
          : s.admission_fee.balance <= 0 ? <span className="text-xs"><b className="text-emerald-700">Paid {inr(s.admission_fee.amount)}</b>{s.admission_fee.receipt_id && <div><button className="text-brand-600" onClick={() => download(`/api/fees/receipts/${s.admission_fee.receipt_id}/pdf`, undefined, true)}>{s.admission_fee.receipt_no} ⬇</button></div>}</span>
          : <button className="btn-primary btn-sm" onClick={() => setCol(s)}>Collect {inr(s.admission_fee.balance)}</button> },
        { key: 'parents', label: 'Parents', render: s => <span className="text-xs">{s.parents.map((g: any) => <div key={g.phone + g.name}>{g.name} ({g.relation}) · <a className="text-brand-600" href={`tel:${g.phone}`}>{g.phone}</a></div>)}</span> },
        { key: 'class_teacher', label: 'Class teacher', render: s => <span className="text-xs">{s.class_teacher || '–'}{s.class_teacher_phone ? <div><a className="text-brand-600" href={`tel:${s.class_teacher_phone}`}>{s.class_teacher_phone}</a></div> : null}</span> }]} />}
    </Card>
    <Modal open={!!col} title={col ? `Admission fee — ${col.name}` : ''} onClose={() => setCol(null)}>
      {col && <div className="space-y-3">
        <p className="text-sm text-slate-600">Collect <b>{inr(col.admission_fee.balance)}</b>: ₹1,000 is your incentive (paid with your salary) and ₹1,000 goes to the management. The receipt goes to the parent's portal.</p>
        <Field label="Paid by"><select className="input" value={m.method} onChange={e => setM({ ...m, method: e.target.value })}><option value="cash">Cash</option><option value="upi">UPI</option><option value="bank_transfer">Bank transfer</option></select></Field>
        {m.method !== 'cash' && <Field label="UPI / bank reference"><input className="input" value={m.reference} onChange={e => setM({ ...m, reference: e.target.value })} /></Field>}
        <div className="flex justify-end"><button className="btn-primary" onClick={collect}>Collect & issue receipt</button></div>
      </div>}
    </Modal>
  </div>
}

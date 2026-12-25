import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, download, fmtDate, inr, qs, today } from '../api'
import { useAuth } from '../auth'
import { RecordForm } from '../components/ResourcePage'
import { Badge, Card, Empty, ErrorBox, Field, Modal, PageHeader, SimpleTable, Spinner, Stat, useConfirm, useToast } from '../components/ui'
import { refs } from '../resources'
import { useStructure } from './Academic'
import { useDeskStructure } from '../components/useDesk'
import { StudentPicker } from '../components/StudentPicker'

export function GenerateInvoices() {
  const s = useStructure()
  const toast = useToast()
  const [res, setRes] = useState<any>(null)
  return (
    <div className="max-w-3xl">
      <PageHeader title="Generate invoices" subtitle="Builds invoices from fee structures, applies each student’s concessions/scholarships, adds transport fee only for bus users, and skips students who already have an invoice with the same title." />
      <Card>
        <RecordForm submitText="Generate" initial={{ academic_year_id: s.data?.year?.id, percent_of_annual: 50 }} fields={[
          { name: 'academic_year_id', label: 'Academic year', type: 'ref', ref: refs.year, required: true },
          { name: 'title', label: 'Invoice title', required: true, hint: 'e.g. “Term 1 (Jun–Sep)”' },
          { name: 'due_date', label: 'Due date', type: 'date', required: true },
          { name: 'percent_of_annual', label: '% of annual fee in this invoice', type: 'number', required: true, hint: '50 = half-yearly installment, 100 = full year' },
          { name: 'grade_id', label: 'Only this grade', type: 'ref', ref: refs.grade }, { name: 'section_id', label: 'Only this section', type: 'ref', ref: refs.section },
          { name: 'category_ids', label: 'Only these fee categories (empty = all)', type: 'refs', ref: refs.category }]}
          onSubmit={async d => { const r = await api.post('/api/fees/invoices/generate', d); setRes(r); toast('success', `${r.created} invoices created`) }} />
        {res && <div className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">Created {res.created} invoices · skipped {res.skipped} (already invoiced or no fee structure).</div>}
      </Card>
    </div>
  )
}

export function CollectPayment() {
  const [q, setQ] = useState('')
  const [student, setStudent] = useState<any>(null)
  // Pick a class and section to list its students (current academic year), then search inside it; or just search everyone.
  const st = useDeskStructure()
  const [grade, setGrade] = useState('')
  const [section, setSection] = useState('')
  const sections = (st.data?.sections || []).filter((x: any) => !grade || String(x.grade_id) === grade)
  const search = useQuery({ queryKey: ['stu-search', q, section], enabled: q.length >= 2 || !!section,
    queryFn: () => api.get('/api/students/records' + qs({ q: q || undefined, section_id: section || undefined, status: 'active', sort: section ? 'roll_number' : undefined, page_size: section ? 100 : 10 })) })
  const acc = useQuery({ queryKey: ['fee-acc', student?.id], queryFn: () => api.get(`/api/fees/student/${student.id}`), enabled: !!student, refetchOnWindowFocus: true })
  const [sel, setSel] = useState<number[]>([])
  const [d, setD] = useState<any>({ method: 'cash', paid_on: today() })
  const [manual, setManual] = useState(false)
  const [disc, setDisc] = useState(false)
  const [staffChild, setStaffChild] = useState(false)
  const isStaffChild = (acc.data?.concessions || []).some((c: any) => c.kind === 'staff_child')
  const { can } = useAuth()
  const [last, setLast] = useState<any>(null)
  const toast = useToast()
  const open = (acc.data?.invoices || []).filter((i: any) => ['unpaid', 'partial'].includes(i.status))
  const selectedTotal = open.filter((i: any) => sel.includes(i.id)).reduce((a: number, i: any) => a + i.balance, 0)
  useEffect(() => { setSel([]); setD({ method: 'cash', paid_on: today() }) }, [student?.id])
  useEffect(() => { if (selectedTotal) setD((x: any) => ({ ...x, amount: Math.round(selectedTotal * 100) / 100 })) }, [selectedTotal])
  const pay = async () => {
    try {
      const r = await api.post('/api/fees/payments/record', { student_id: student.id, ...d, invoice_ids: sel.length ? sel : null })
      setLast(r); toast('success', `Receipt ${r.receipt_no}`); acc.refetch(); setSel([])
    } catch (e: any) { toast('error', e.message) }
  }
  return (
    <div>
      <PageHeader title="Collect fee" subtitle="Cash, UPI, bank transfer, card or cheque at the counter. Receipts are generated automatically." />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="1. Find student">
          <div className="mb-2 grid grid-cols-2 gap-2">
            <select className="input" aria-label="Class" value={grade} onChange={e => { setGrade(e.target.value); setSection('') }}>
              <option value="">All classes</option>{(st.data?.grades || []).map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}</select>
            <select className="input" aria-label="Section" value={section} onChange={e => setSection(e.target.value)}>
              <option value="">{grade ? 'Pick a section' : 'All sections'}</option>{sections.map((x: any) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>
          </div>
          <input className="input" placeholder={section ? 'Search in this section…' : 'Name, admission number, village…'} value={q} onChange={e => setQ(e.target.value)} autoFocus />
          {section && <div className="mt-2 text-xs text-slate-500">{search.data?.total ?? '…'} students{q ? ' match' : ' in this section'}</div>}
          <ul className="mt-2 max-h-[28rem] divide-y overflow-y-auto">{search.data?.items?.map((s: any) => <li key={s.id}><button className={`w-full py-2 text-left text-sm ${student?.id === s.id ? 'font-semibold text-brand-700' : ''}`} onClick={() => setStudent(s)}>{s.roll_number && section ? <span className="mr-1 text-slate-400">{s.roll_number}.</span> : null}{s.full_name} <span className="text-slate-500">· {s.admission_number} · {s.section_label}</span>{s.staff_child && <span className="ml-1 rounded-full bg-violet-100 px-2 py-0.5 text-xs text-violet-800">Staff child</span>}</button></li>)}</ul>
        </Card>
        <Card title={student ? `2. Dues — ${student.full_name}` : '2. Dues'} className="lg:col-span-2" actions={student && <div className="flex gap-1">{can('discounts:write') && <><button className="btn-ghost btn-sm" onClick={() => setDisc(true)}>Give discount</button>
            {isStaffChild ? <button className="btn-ghost btn-sm" onClick={async () => { if (!confirm('Remove the staff-child mark? Their unpaid fees become payable again.')) return; const r = await api.del(`/api/fees/staff-child/${student.id}`); toast('success', `Removed. Dues now ${inr(r.outstanding)}.`); acc.refetch(); search.refetch() }}>Remove staff child</button>
              : <button className="btn-ghost btn-sm" onClick={() => setStaffChild(true)}>Staff child</button>}</>}<button className="btn-ghost btn-sm" onClick={() => setManual(true)}>+ One-off invoice</button></div>}>
          {!student ? <Empty title="Select a student" /> : acc.isLoading ? <Spinner /> : <>
            <div className="mb-3 text-sm">Outstanding: <b className="text-lg text-red-600">{inr(acc.data.outstanding)}</b></div>
            {(acc.data.concessions || []).length > 0 && <div className="mb-3 flex flex-wrap gap-2 text-xs">{acc.data.concessions.map((c: any) => (
              <span key={c.id} className="rounded-full bg-emerald-100 px-2 py-1 text-emerald-800" title={c.reason}>
                {c.kind === 'staff_child' ? 'Staff child · free ' : ''}{c.percent ? `${c.percent}% off` : `${inr(c.fixed_amount)} off`} {c.category_name}{c.concession_amount ? ` (− ${inr(c.concession_amount)})` : ''} · {c.year_name}{c.approved_by_name ? ` · by ${c.approved_by_name}` : ''}</span>))}</div>}
            <SimpleTable rows={acc.data.invoices} empty="No invoices" columns={[
              { key: 's', label: '', render: r => ['unpaid', 'partial'].includes(r.status) && <input type="checkbox" checked={sel.includes(r.id)} onChange={e => setSel(x => e.target.checked ? [...x, r.id] : x.filter(i => i !== r.id))} /> },
              { key: 'invoice_no', label: 'Invoice' }, { key: 'title', label: 'Title', render: r => <div>{r.title}<div className="text-xs text-slate-500">{(r.items || []).map((i: any) => `${i.name} ${inr(i.amount)}${Number(i.discount) ? ` − ${inr(i.discount)}` : ''}`).join(' · ')}</div></div> },
              { key: 'due_date', label: 'Due', render: r => fmtDate(r.due_date) }, { key: 'gross_amount', label: 'Fee', render: r => inr(r.gross_amount) },
              { key: 'discount_amount', label: 'Discount', render: r => Number(r.discount_amount) ? <span className="text-emerald-700">− {inr(r.discount_amount)}</span> : '–' },
              { key: 'net_amount', label: 'Payable', render: r => inr(r.net_amount) },
              { key: 'paid_amount', label: 'Paid', render: r => inr(r.paid_amount) }, { key: 'balance', label: 'Balance', render: r => <b>{inr(r.balance)}</b> }, { key: 'status', label: '', render: r => <Badge value={r.status} /> }]} />
            {open.length > 0 && <div className="mt-4 grid gap-3 rounded-lg bg-slate-50 p-4 sm:grid-cols-4">
              <Field label="Amount (₹)"><input type="number" className="input" value={d.amount ?? ''} onChange={e => setD({ ...d, amount: Number(e.target.value) })} /></Field>
              <Field label="Method"><select className="input" value={d.method} onChange={e => setD({ ...d, method: e.target.value })}><option value="cash">Cash</option><option value="upi">UPI</option><option value="bank_transfer">Bank transfer</option><option value="card">Card</option><option value="cheque">Cheque</option></select></Field>
              <Field label={d.method === 'cash' ? 'Reference (optional)' : 'UTR / cheque / slip no'}><input className="input" value={d.reference || ''} onChange={e => setD({ ...d, reference: e.target.value })} /></Field>
              <Field label="Date"><input type="date" className="input" max={today()} value={d.paid_on} onChange={e => setD({ ...d, paid_on: e.target.value })} /></Field>
              <div className="sm:col-span-4 flex items-center justify-between"><span className="text-xs text-slate-500">{sel.length ? 'Applied to selected invoices' : 'Applied to the oldest dues first'}</span>
                <button className="btn-accent" disabled={!d.amount || d.amount <= 0} onClick={pay}>Record {inr(d.amount)} payment</button></div>
            </div>}
            {last && <div className="mt-4 flex items-center justify-between rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">Receipt <b>{last.receipt_no}</b> issued. Balance now {inr(last.outstanding)}.
              <button className="btn-primary btn-sm" onClick={() => download(`/api/fees/receipts/${last.receipt_id}/pdf`, undefined, true)}>Print receipt</button></div>}
            {acc.data.payments.length > 0 && <div className="mt-5"><div className="label">Payment history</div><SimpleTable rows={acc.data.payments} columns={[{ key: 'paid_on', label: 'Date', render: r => fmtDate(r.paid_on) }, { key: 'paid_for', label: 'For' }, { key: 'amount', label: 'Amount', render: r => inr(r.amount) }, { key: 'method', label: 'Method' }, { key: 'collected_by_name', label: 'Collected by' }, { key: 'status', label: 'Status', render: r => <Badge value={r.status} /> },
              { key: 'receipt_no', label: 'Receipt', render: r => r.receipt_id ? <button className="text-brand-600" onClick={() => download(`/api/fees/receipts/${r.receipt_id}/pdf`, undefined, true)}>{r.receipt_no}</button> : '—' }]} /></div>}
          </>}
        </Card>
      </div>
      <Modal open={staffChild} title={student ? `${student.full_name}: staff member's child` : 'Staff child'} onClose={() => setStaffChild(false)}>
        <p className="mb-3 text-sm text-slate-600">One child per staff member studies free. Still paid: uniform, books (and IIT books), lab, exam and board exam fees, the application fee and the bus fee.</p>
        <RecordForm submitText="Mark as staff child" initial={{ academic_year_id: st.data?.year?.id }} fields={[
          { name: 'staff_id', label: 'Parent on the staff', type: 'ref', ref: refs.staff, required: true },
          { name: 'academic_year_id', label: 'Academic year', type: 'ref', ref: refs.year, required: true }]}
          onSubmit={async d => {
            const r = await api.post('/api/fees/staff-child', { ...d, student_id: student.id })
            setStaffChild(false); acc.refetch(); search.refetch()
            toast('success', `Marked as staff child. Free: ${r.free.join(', ')}. Dues now ${inr(r.outstanding)}.`)
          }} />
      </Modal>
      <Modal open={disc} title={student ? `Discount for ${student.full_name}` : 'Discount'} onClose={() => setDisc(false)}>
        <p className="mb-3 text-sm text-slate-600">Choose the fee (term fee, IIT, bus, books… or all fees) and give a percent or a fixed amount. The unpaid bills change at once; paid ones are never touched. For a staff member's child use “Staff child”.</p>
        <RecordForm submitText="Give discount" initial={{ academic_year_id: st.data?.year?.id, kind: 'scholarship', percent: 0, fixed_amount: 0 }} fields={[
          { name: 'academic_year_id', label: 'Academic year', type: 'ref', ref: refs.year, required: true },
          { name: 'category_id', label: 'On fee (empty = all fees)', type: 'ref', ref: refs.category },
          { name: 'kind', label: 'Type', type: 'select', options: [['scholarship', 'Scholarship'], ['concession', 'Concession'], ['merit', 'Merit'], ['sibling', 'Sibling']] },
          { name: 'percent', label: 'Percent off', type: 'number' }, { name: 'fixed_amount', label: 'Or fixed amount off (₹)', type: 'number' },
          { name: 'reason', label: 'Reason', required: true }]}
          onSubmit={async d => {
            const before = Number(acc.data?.outstanding || 0)
            await api.post('/api/fees/concessions', { ...d, student_id: student.id })
            const after = Number((await acc.refetch()).data?.outstanding || 0)
            setDisc(false)
            if (before - after > 0.5) toast('success', `Discount given. Dues down by ${inr(before - after)}, now ${inr(after)}.`)
            else toast('error', 'Discount saved, but this student has no unpaid bill with that fee for that year, so nothing changed.')
          }} />
      </Modal>
      <Modal open={manual} title="One-off invoice" onClose={() => setManual(false)}>
        <RecordForm fields={[{ name: 'academic_year_id', label: 'Year', type: 'ref', ref: refs.year, required: true }, { name: 'title', label: 'Title', required: true }, { name: 'due_date', label: 'Due', type: 'date', required: true },
          { name: 'items', label: 'Items', type: 'json', required: true, default: [{ name: 'Uniform', amount: 1200, discount: 0 }] }]} initial={{ items: [{ name: 'Uniform', amount: 1200, discount: 0 }] }}
          onSubmit={async d => { await api.post('/api/fees/invoices/manual', { ...d, student_id: student.id }); setManual(false); acc.refetch() }} />
      </Modal>
    </div>
  )
}

export function Dues() {
  const s = useDeskStructure()
  const [f, setF] = useState<any>({ overdue_only: false })
  const q = useQuery({ queryKey: ['dues', f], queryFn: () => api.get('/api/fees/dues' + qs(f)) })
  const toast = useToast()
  const confirm = useConfirm()
  return (
    <div>
      <PageHeader title="Pending dues" subtitle={q.data ? `Total outstanding ${inr(q.data.total)}` : ''} actions={<>
        <select className="input w-40" value={f.section_id || ''} onChange={e => setF({ ...f, section_id: e.target.value || undefined })}><option value="">All classes</option>{s.data?.sections.map((x: any) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>
        <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={f.overdue_only} onChange={e => setF({ ...f, overdue_only: e.target.checked })} /> Overdue only</label>
        <button className="btn-ghost" onClick={() => download('/api/fees/dues' + qs({ ...f, fmt: 'xlsx' }))}>Excel</button>
        <button className="btn-ghost" onClick={() => download('/api/fees/dues' + qs({ ...f, fmt: 'pdf' }))}>PDF</button>
        <button className="btn-ghost" onClick={async () => { if (await confirm({ title: 'Remind before the due date', message: 'Parents whose fees fall due in the next 7 days get a reminder in the app. Nothing is sent by SMS or WhatsApp.' })) { const r = await api.post('/api/fees/reminders?due_within_days=7'); toast('success', `${r.families_notified} families reminded in the app`) } }}>Remind: due in 7 days</button>
        <button className="btn-primary" onClick={async () => { if (await confirm({ title: 'Remind overdue families', message: 'Parents with overdue fees get a reminder in the app. Nothing is sent by SMS or WhatsApp.' })) { const r = await api.post('/api/fees/reminders'); toast('success', `${r.families_notified} families reminded in the app`) } }}>Remind overdue</button>
        <LateFeeButton onDone={() => q.refetch()} />
      </>} />
      <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data?.rows || []} empty="No dues 🎉" columns={[{ key: 'admission_number', label: 'Adm. No' }, { key: 'name', label: 'Student' }, { key: 'section', label: 'Class' }, { key: 'invoices', label: 'Invoices' },
        { key: 'oldest_due', label: 'Oldest due', render: r => <span className={r.oldest_due < today() ? 'text-red-600' : ''}>{fmtDate(r.oldest_due)}</span> }, { key: 'outstanding', label: 'Outstanding', render: r => <b>{inr(r.outstanding)}</b> }]} />}</div>
    </div>
  )
}

function LateFeeButton({ onDone }: { onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const toast = useToast()
  return <>
    <button className="btn-ghost" onClick={() => setOpen(true)}>Apply late fee</button>
    <Modal open={open} title="Late fee rule" onClose={() => setOpen(false)}>
      <RecordForm submitText="Apply to overdue invoices" fields={[{ name: 'per_day', label: '₹ per day overdue', type: 'number', required: true }, { name: 'max_amount', label: 'Maximum late fee (₹, 0 = no cap)', type: 'number', required: true },
        { name: 'grace_days', label: 'Grace days after due date', type: 'number', required: true }]} initial={{ per_day: 5, max_amount: 200, grace_days: 7 }}
        onSubmit={async d => { const r = await api.post('/api/fees/late-fees/apply', d); toast('success', `${r.updated} invoices updated`); setOpen(false); onDone() }} />
    </Modal>
  </>
}

export function Refunds() {
  const q = useQuery({ queryKey: ['refunds'], queryFn: () => api.get('/api/fees/refunds') })
  const { can } = useAuth()
  const [open, setOpen] = useState(false)
  const [sid, setSid] = useState<number | null>(null)
  const [pick, setPick] = useState<any>(null)
  const [f, setF] = useState<any>({ amount: '', method: 'bank_transfer', reason: '' })
  const pays = useQuery({ queryKey: ['refundable', sid], enabled: !!sid, queryFn: () => api.get<any[]>(`/api/fees/refunds/refundable/${sid}`) })
  const toast = useToast()
  const reset = () => { setOpen(false); setSid(null); setPick(null); setF({ amount: '', method: 'bank_transfer', reason: '' }) }
  const send = async () => {
    try { await api.post('/api/fees/refunds', { payment_id: pick.payment_id, amount: Number(f.amount), method: f.method, reason: f.reason }); toast('success', 'Refund request saved. The accounts head marks it paid once the money is returned.'); reset(); q.refetch() }
    catch (e: any) { toast('error', e.message) }
  }
  const decide = async (r: any, status: string) => {
    try { await api.post(`/api/fees/refunds/${r.id}/decide`, { status }); toast('success', status === 'paid' ? 'Refund marked paid. The bill shows the refunded amount as due again.' : 'Refund rejected'); q.refetch() }
    catch (e: any) { toast('error', e.message) }
  }
  return (
    <div>
      <PageHeader title="Refunds" subtitle="Pick the student, then the payment to refund. Marking a refund paid takes the amount off that payment's bills." actions={<button className="btn-primary" onClick={() => setOpen(true)}>+ Refund request</button>} />
      <div className="card">{q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <SimpleTable rows={q.data || []} empty="No refunds" columns={[{ key: 'created_at', label: 'Requested', render: r => fmtDate(r.created_at) },
        { key: 'student_name', label: 'Student', render: r => <span>{r.student_name}<div className="text-xs text-slate-500">{r.admission_number} · {r.section}</div></span> },
        { key: 'receipt_no', label: 'Receipt', render: r => <span>{r.receipt_no}<div className="text-xs text-slate-500">{r.paid_for} · {inr(r.payment_amount)}</div></span> },
        { key: 'amount', label: 'Refund', render: r => <b>{inr(r.amount)}</b> }, { key: 'method', label: 'By' }, { key: 'reason', label: 'Reason' },
        { key: 'status', label: 'Status', render: r => <span><Badge value={r.status} />{r.decided_by_name && <div className="text-xs text-slate-500">{r.decided_by_name}{r.processed_on ? ` · ${fmtDate(r.processed_on)}` : ''}</div>}</span> },
        { key: 'x', label: '', render: r => r.status === 'requested' && (can('fees:approve') ? <div className="flex gap-1"><button className="btn-primary btn-sm" onClick={() => decide(r, 'paid')}>Mark paid</button>
          <button className="btn-ghost btn-sm" onClick={() => decide(r, 'rejected')}>Reject</button></div> : <span className="text-xs text-slate-500">Waiting for the accounts head</span>) }]} />}</div>
      <Modal open={open} title="Refund request" onClose={reset}>
        <div className="space-y-3">
          <Field label="Student"><StudentPicker value={sid} onChange={id => { setSid(id); setPick(null) }} /></Field>
          {sid && (pays.isLoading ? <Spinner /> : pays.error ? <ErrorBox error={pays.error} /> : !(pays.data || []).length ? <p className="text-sm text-slate-500">No payments of this student can be refunded.</p> :
            <Field label="Payment to refund"><div className="max-h-56 space-y-1 overflow-auto">{pays.data!.map((x: any) => (
              <label key={x.payment_id} className={`flex cursor-pointer items-center justify-between rounded-lg border px-3 py-2 text-sm ${pick?.payment_id === x.payment_id ? 'border-brand-500 bg-brand-50' : 'border-slate-200'}`}>
                <span><input type="radio" className="mr-2" checked={pick?.payment_id === x.payment_id} onChange={() => { setPick(x); setF({ ...f, amount: String(x.refundable) }) }} />{x.receipt_no} · {fmtDate(x.paid_on)} · {x.paid_for || x.method}</span>
                <span className="text-right">{inr(x.amount)}{x.refundable < x.amount && <div className="text-xs text-slate-500">{inr(x.refundable)} left</div>}</span></label>))}</div></Field>)}
          {pick && <>
            <div className="grid grid-cols-2 gap-3">
              <Field label={`Refund amount (max ${inr(pick.refundable)})`}><input className="input" type="number" min={1} max={pick.refundable} value={f.amount} onChange={e => setF({ ...f, amount: e.target.value })} /></Field>
              <Field label="Refund by"><select className="input" value={f.method} onChange={e => setF({ ...f, method: e.target.value })}><option value="bank_transfer">Bank transfer</option><option value="cash">Cash</option><option value="upi">UPI</option></select></Field>
            </div>
            <Field label="Reason"><textarea className="input" rows={2} value={f.reason} onChange={e => setF({ ...f, reason: e.target.value })} placeholder="e.g. paid twice, student left" /></Field>
            <div className="flex justify-end"><button className="btn-primary" disabled={!Number(f.amount) || Number(f.amount) > pick.refundable || f.reason.trim().length < 3} onClick={send}>Save request</button></div>
          </>}
        </div>
      </Modal>
    </div>
  )
}

export function Cashbook() {
  const [r, setR] = useState({ start: today().slice(0, 8) + '01', end: today(), opening_balance: 0 })
  const q = useQuery({ queryKey: ['cashbook', r], queryFn: () => api.get('/api/fees/cashbook' + qs(r)) })
  const c = useQuery({ queryKey: ['collections', r.start, r.end], queryFn: () => api.get('/api/fees/collections' + qs({ start: r.start, end: r.end })) })
  return (
    <div>
      <PageHeader title="Cashbook & collections" actions={<>
        <input type="date" className="input w-40" value={r.start} onChange={e => setR({ ...r, start: e.target.value })} /><input type="date" className="input w-40" value={r.end} onChange={e => setR({ ...r, end: e.target.value })} />
        <input type="number" className="input w-36" placeholder="Opening balance" value={r.opening_balance} onChange={e => setR({ ...r, opening_balance: Number(e.target.value) })} />
        <button className="btn-ghost" onClick={() => download('/api/fees/cashbook' + qs({ ...r, fmt: 'xlsx' }))}>Excel</button><button className="btn-ghost" onClick={() => download('/api/fees/cashbook' + qs({ ...r, fmt: 'pdf' }))}>PDF</button>
        <button className="btn-ghost" onClick={() => download('/api/fees/collections' + qs({ start: r.start, end: r.end, fmt: 'xlsx' }))}>Daily collections</button></>} />
      {q.data && <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4"><Stat label="Opening" value={inr(q.data.opening_balance)} /><Stat label="Receipts" value={inr(q.data.total_receipts)} tone="green" />
        <Stat label="Payments" value={inr(q.data.total_payments)} tone="red" /><Stat label="Closing" value={inr(q.data.closing_balance)} /></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Cashbook" className="lg:col-span-2">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data?.entries || []} columns={[{ key: 'date', label: 'Date', render: e => fmtDate(e.date) }, { key: 'particulars', label: 'Particulars' },
          { key: 'receipt', label: 'Receipt', render: e => e.receipt ? inr(e.receipt) : '' }, { key: 'payment', label: 'Payment', render: e => e.payment ? inr(e.payment) : '' }, { key: 'balance', label: 'Balance', render: e => inr(e.balance) }]} />}</Card>
        <Card title="Fee collection by day">{c.data && <SimpleTable rows={c.data.rows} columns={[{ key: 'period', label: 'Day', render: x => fmtDate(x.period) }, { key: 'count', label: '#' }, { key: 'total', label: 'Total', render: x => inr(x.total) }]} />}</Card>
      </div>
    </div>
  )
}

export function Payroll() {
  const runs = useQuery({ queryKey: ['runs'], queryFn: () => api.get('/api/hr/payroll/runs') })
  const [sel, setSel] = useState<number | null>(null)
  const run = useQuery({ queryKey: ['run', sel], queryFn: () => api.get(`/api/hr/payroll/runs/${sel}`), enabled: !!sel })
  const now = new Date()
  const [gen, setGen] = useState({ year: now.getFullYear(), month: now.getMonth() + 1 })
  const toast = useToast()
  const confirm = useConfirm()
  const act = async (fn: () => Promise<any>, msg: string) => { try { await fn(); toast('success', msg); runs.refetch(); run.refetch() } catch (e: any) { toast('error', e.message) } }
  return (
    <div>
      <PageHeader title="Payroll" subtitle="Loss-of-pay comes from staff attendance; deductions come from each salary structure (nothing hard-coded)." actions={<>
        <input type="number" className="input w-24" value={gen.year} onChange={e => setGen({ ...gen, year: Number(e.target.value) })} />
        <select className="input w-32" value={gen.month} onChange={e => setGen({ ...gen, month: Number(e.target.value) })}>{Array.from({ length: 12 }, (_, i) => <option key={i} value={i + 1}>{new Date(2000, i).toLocaleString('en', { month: 'long' })}</option>)}</select>
        <button className="btn-primary" onClick={() => act(async () => { const r = await api.post('/api/hr/payroll/runs', gen); setSel(r.id); if (r.staff_without_salary_structure?.length) toast('info', `No salary structure: ${r.staff_without_salary_structure.join(', ')}`) }, 'Payroll computed')}>Generate / recompute draft</button></>} />
      <div className="grid gap-4 lg:grid-cols-4">
        <Card title="Runs">{runs.data?.length ? <ul className="space-y-1">{runs.data.map((r: any) => <li key={r.id}><button className={`flex w-full justify-between rounded px-2 py-1.5 text-sm ${sel === r.id ? 'bg-brand-50 font-semibold' : 'hover:bg-slate-50'}`} onClick={() => setSel(r.id)}>
          <span>{new Date(r.year, r.month - 1).toLocaleString('en', { month: 'short', year: 'numeric' })}</span><Badge value={r.status} /></button></li>)}</ul> : <Empty title="No payroll yet" />}</Card>
        <div className="lg:col-span-3">{!sel ? <div className="card"><Empty title="Select or generate a payroll run" /></div> : run.isLoading ? <Spinner /> : run.data && <Card
          title={`${new Date(run.data.year, run.data.month - 1).toLocaleString('en', { month: 'long', year: 'numeric' })} · ${run.data.working_days} working days · net ${inr(run.data.total_net)}`}
          actions={<>{run.data.status === 'draft' && <button className="btn-primary btn-sm" onClick={async () => { if (await confirm({ title: 'Approve payroll', message: 'Approved payroll cannot be recomputed.' })) act(() => api.post(`/api/hr/payroll/runs/${sel}/approve`), 'Approved') }}>Approve</button>}
            {run.data.status === 'approved' && <button className="btn-accent btn-sm" onClick={() => act(() => api.post(`/api/hr/payroll/runs/${sel}/mark-paid`, { paid_on: today() }), 'Marked paid')}>Mark all paid</button>}
            <button className="btn-ghost btn-sm" onClick={() => download(`/api/reports/payroll?year=${run.data.year}&fmt=xlsx`)}>Excel</button></>}>
          <SimpleTable rows={run.data.items} columns={[{ key: 'employee_id', label: 'Emp' }, { key: 'staff_name', label: 'Name' }, { key: 'days_payable', label: 'Days' }, { key: 'lop_days', label: 'LOP' },
            { key: 'gross', label: 'Gross', render: r => inr(r.gross) }, { key: 'total_deductions', label: 'Deductions', render: r => inr(r.total_deductions) }, { key: 'net', label: 'Net', render: r => <b>{inr(r.net)}</b> },
            { key: 'payment_status', label: 'Paid', render: r => <Badge value={r.payment_status} /> }, { key: 'x', label: '', render: r => <button className="btn-ghost btn-sm" onClick={() => download(`/api/hr/payroll/items/${r.id}/payslip.pdf`, undefined, true)}>Payslip</button> }]} />
        </Card>}</div>
      </div>
    </div>
  )
}

export function MyPayslips() {
  const q = useQuery({ queryKey: ['my-payslips'], queryFn: () => api.get('/api/hr/my-payslips') })
  return <div><PageHeader title="My payslips" /><div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} empty="No payslips yet" columns={[
    { key: 'm', label: 'Month', render: r => new Date(r.year, r.month - 1).toLocaleString('en', { month: 'long', year: 'numeric' }) }, { key: 'gross', label: 'Gross', render: r => inr(r.gross) },
    { key: 'net', label: 'Net', render: r => inr(r.net) }, { key: 'payment_status', label: 'Status', render: r => <Badge value={r.payment_status} /> },
    { key: 'x', label: '', render: r => <button className="btn-ghost btn-sm" onClick={() => download(`/api/hr/payroll/items/${r.id}/payslip.pdf`, undefined, true)}>Download</button> }]} />}</div></div>
}

// Parents pay the school's UPI ID from any UPI app and send the reference; the office confirms it here and the receipt is issued.
export function UpiPayments() {
  const toast = useToast()
  const [status, setStatus] = useState('pending')
  const cfg = useQuery({ queryKey: ['school-upi'], queryFn: () => api.get('/api/fees/upi') })
  const q = useQuery({ queryKey: ['upi-claims', status], queryFn: () => api.get('/api/fees/upi/claims' + qs({ status })) })
  const [form, setForm] = useState<any>(null)
  useEffect(() => { if (cfg.data && !form) setForm({ vpa: cfg.data.vpa, payee: cfg.data.payee }) }, [cfg.data])
  const save = async () => { try { await api.put('/api/fees/upi', form); toast('success', 'UPI ID saved'); cfg.refetch() } catch (e: any) { toast('error', e.message) } }
  const decide = async (r: any, approve: boolean) => {
    const note = approve ? '' : (window.prompt('Why is it being rejected? The parent sees this.') ?? null)
    if (note === null) return
    try { const out = await api.post(`/api/fees/upi/claims/${r.id}/decide`, { approve, note }); toast('success', approve ? `Receipt ${out.receipt_no} issued` : 'Rejected'); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  return <div>
    <PageHeader title="UPI payments" subtitle="Parents pay the school's UPI ID and send the reference. Check it in the school's bank account, then confirm to issue the receipt." />
    <Card title="School UPI ID">
      {form && <div className="grid gap-3 md:grid-cols-3">
        <Field label="UPI ID" hint="Leave empty to turn off Pay by UPI for parents"><input className="input" value={form.vpa} onChange={e => setForm({ ...form, vpa: e.target.value })} placeholder="school@bank" /></Field>
        <Field label="Name shown in the UPI app"><input className="input" value={form.payee} onChange={e => setForm({ ...form, payee: e.target.value })} /></Field>
        <div className="flex items-end"><button className="btn-primary" onClick={save}>Save</button></div>
      </div>}
      <p className="mt-2 text-sm text-slate-500">{cfg.data?.enabled ? `Parents see "Pay by UPI" on their fee invoices, paying to ${cfg.data.vpa}.` : 'Pay by UPI is off until a UPI ID is saved.'}</p>
    </Card>
    <Card className="mt-4" title="Payments sent by parents" actions={<select className="input w-36" value={status} onChange={e => setStatus(e.target.value)}><option value="pending">To check</option><option value="success">Confirmed</option><option value="failed">Rejected</option></select>}>
      {q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} empty="Nothing to check" columns={[{ key: 'sent_on', label: 'Sent', render: r => fmtDate(r.sent_on) },
        { key: 'student', label: 'Student' }, { key: 'admission_number', label: 'Adm. No' }, { key: 'class', label: 'Class' }, { key: 'amount', label: 'Amount', render: r => <b>{inr(r.amount)}</b> },
        { key: 'utr', label: 'UPI reference' }, { key: 'status', label: '', render: r => <Badge value={r.status} /> },
        { key: 'x', label: '', render: r => r.status === 'pending' && <span className="flex gap-2"><button className="btn-primary btn-sm" onClick={() => decide(r, true)}>Money received</button><button className="btn-ghost btn-sm" onClick={() => decide(r, false)}>Reject</button></span> }]} />}
    </Card>
  </div>
}


export function DiscountRequests() {
  const toast = useToast()
  const qc = useQueryClient()
  const [status, setStatus] = useState('requested')
  const q = useQuery({ queryKey: ['discount-requests', status], queryFn: () => api.get('/api/fees/discount-requests' + qs({ status })) })
  const cats = useQuery({ queryKey: ['fee-cats'], queryFn: () => api.get('/api/fees/categories' + qs({ page_size: 200 })) })
  const [open, setOpen] = useState<any>(null)
  const [form, setForm] = useState<any>({})
  const start = (r: any) => { setOpen(r); setForm({ category_id: r.category_id, mode: r.percent ? 'percent' : 'amount', value: r.percent ?? r.amount, note: '' }) }
  const decide = async (approve: boolean) => {
    try {
      const body: any = { approve, note: form.note || '' }
      if (approve) { body.category_id = Number(form.category_id); if (form.mode === 'percent') body.percent = Number(form.value); else body.amount = Number(form.value) }
      await api.post(`/api/fees/discount-requests/${open.id}/decide`, body)
      qc.invalidateQueries({ queryKey: ['fee-acc'] }); qc.invalidateQueries({ queryKey: ['fees'] })
      toast('success', approve ? 'Approved. The unpaid bills are reduced and the parent is told.' : 'Rejected. The parent is told.')
      setOpen(null); q.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  const ask = (r: any) => r.percent ? `${r.percent}%` : inr(r.amount)
  return <div>
    <PageHeader title="Discount requests" subtitle="Parents and students ask for a discount on the term fee or the IIT fee. Only the administrator, chairman and directors can approve. You can change the fee or the amount before approving." />
    <Card title="Requests" actions={<select className="input w-40" value={status} onChange={e => setStatus(e.target.value)}><option value="requested">Waiting</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="cancelled">Withdrawn</option><option value="">All</option></select>}>
      {q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} empty="No requests" columns={[{ key: 'created_at', label: 'Asked on', render: r => fmtDate(r.created_at) },
        { key: 'student', label: 'Student' }, { key: 'admission_number', label: 'Adm. No' }, { key: 'section', label: 'Class' }, { key: 'fee_name', label: 'Fee' },
        { key: 'fee_amount', label: 'Fee for the year', render: r => inr(r.fee_amount) },
        { key: 'ask', label: 'Asked', render: r => <b>{ask(r)}{r.percent ? <span className="font-normal text-slate-500"> (≈ {inr(r.asked_value)})</span> : ''}</b> },
        { key: 'reason', label: 'Reason' }, { key: 'requested_by_name', label: 'By' },
        { key: 'status', label: '', render: r => <span><Badge value={r.status} />{r.status === 'approved' && <span className="ml-1 text-xs text-emerald-700">{r.given_percent ? `${r.given_percent}%` : inr(r.given_amount)} given</span>}</span> },
        { key: 'x', label: '', render: r => r.status === 'requested' && <button className="btn-primary btn-sm" onClick={() => start(r)}>Decide</button> }]} />}
    </Card>
    <Modal open={!!open} title={open ? `Discount for ${open.student}` : ''} onClose={() => setOpen(null)}>
      {open && <div className="space-y-3">
        <p className="text-sm text-slate-600">Asked: <b>{ask(open)}</b> off the {open.fee_name} ({inr(open.fee_amount)} for the year). Reason: “{open.reason}”</p>
        <Field label="On fee"><select className="input" value={form.category_id || ''} onChange={e => setForm({ ...form, category_id: e.target.value })}>
          {(Array.isArray(cats.data) ? cats.data : cats.data?.items || []).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Give as"><select className="input" value={form.mode} onChange={e => setForm({ ...form, mode: e.target.value })}><option value="percent">Percent</option><option value="amount">Amount (₹)</option></select></Field>
          <Field label={form.mode === 'percent' ? 'Percent off' : 'Amount off (₹)'}><input className="input" type="number" min={0} value={form.value ?? ''} onChange={e => setForm({ ...form, value: e.target.value })} /></Field>
        </div>
        <Field label="Note to the parent (optional)"><input className="input" value={form.note} onChange={e => setForm({ ...form, note: e.target.value })} /></Field>
        <div className="flex justify-end gap-2"><button className="btn-ghost" onClick={() => decide(false)}>Reject</button><button className="btn-primary" disabled={!Number(form.value)} onClick={() => decide(true)}>Approve</button></div>
      </div>}
    </Modal>
  </div>
}

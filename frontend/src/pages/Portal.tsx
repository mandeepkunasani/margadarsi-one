import { useQuery, useQueryClient } from '@tanstack/react-query'
import { AchievementsWall } from './Extras'
import { createContext, ReactNode, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, download, fmtDate, fmtDateTime, inr, qs } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, Empty, ErrorBox, Field, Modal, PageHeader, SimpleTable, Spinner, Stat, useToast } from '../components/ui'
import { t } from '../i18n'
import { TimetableTable } from './Academic'
import { MyBus } from './Transport'

// ── child selection (parents); students always see themselves ──
const ChildCtx = createContext<{ childId?: number; setChildId: (n: number) => void; children: any[] }>({ setChildId: () => {}, children: [] })
export function ChildProvider({ children }: { children: ReactNode }) {
  const { hasRole } = useAuth()
  const q = useQuery({ queryKey: ['dash', 'parent'], queryFn: () => api.get('/api/dashboard/parent'), enabled: hasRole('parent') })
  const [childId, setChildId] = useState<number | undefined>(() => Number(sessionStorage.getItem('mo.child')) || undefined)
  useEffect(() => {
    const kids = q.data?.children || []
    if (kids.length && !kids.some((k: any) => k.id === childId)) setChildId(kids[0].id)
  }, [q.data, childId])
  useEffect(() => { if (childId) try { sessionStorage.setItem('mo.child', String(childId)) } catch { /* */ } }, [childId])
  const kids = q.data?.children || []
  // only ever use a child linked to this login (a choice saved by another login on this phone is ignored)
  const valid = kids.some((k: any) => k.id === childId) ? childId : kids[0]?.id
  return <ChildCtx.Provider value={{ childId: valid, setChildId, children: kids, loaded: q.isSuccess || q.isError } as any}>{children}</ChildCtx.Provider>
}
export const useChild = () => useContext(ChildCtx)

function ChildSelector() {
  const { childId, setChildId, children } = useChild()
  if (children.length < 2) return null
  return (
    <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label={t("Choose child")}>
      {children.map(c => <button key={c.id} role="tab" aria-selected={c.id === childId} onClick={() => setChildId(c.id)}
        className={`rounded-full px-4 py-1.5 text-sm font-medium ${c.id === childId ? 'bg-brand-700 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{c.name} · {c.section_label}</button>)}
    </div>
  )
}

/** Resolve whose records to show: the parent's selected child, or the student themself. */
function useSubject() {
  const { hasRole } = useAuth()
  const { childId } = useChild()
  const me = useQuery({ queryKey: ['dash', 'student'], queryFn: () => api.get('/api/dashboard/student'), enabled: hasRole('student') && !hasRole('parent') })
  const id = hasRole('parent') ? childId : me.data?.student?.id
  return { id, isParent: hasRole('parent') }
}

function Overview({ d }: { d: any }) {
  const s = d.student
  return (
    <div className="space-y-5">
      <div className="card flex flex-wrap items-center gap-4 p-5">
        {s.photo_url ? <img src={s.photo_url} alt="" className="h-16 w-16 rounded-full object-cover" /> : <div className="grid h-16 w-16 place-items-center rounded-full bg-brand-100 text-2xl font-bold text-brand-700">{s.first_name[0]}</div>}
        <div className="flex-1"><div className="text-xl font-semibold">{s.full_name}</div><div className="text-sm text-slate-500">{s.section_label} · Roll {s.roll_number ?? '—'} · Adm. {s.admission_number}</div></div>
        <Link className="btn-ghost btn-sm" to="profile">{t('Profile')}</Link>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label={t("Today")} value={d.attendance.today ? <Badge value={d.attendance.today} /> : 'Not marked'} icon="✔️" />
        <Stat label={t("Attendance (90 days)")} value={d.attendance.percentage != null ? d.attendance.percentage + '%' : '—'} icon="📈" tone={d.attendance.percentage != null && d.attendance.percentage < 75 ? 'red' : 'green'} />
        <Stat label={t("Homework due")} value={d.homework_due.filter((h: any) => !h.submitted).length} icon="📒" />
        {d.fees && <Stat label={t("Fees due")} value={inr(d.fees.outstanding)} icon="💰" tone={d.fees.outstanding > 0 ? 'red' : 'green'} />}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={t("Results")} actions={<Link className="btn-ghost btn-sm" to="results">All report cards</Link>}>
          {d.results.length ? <SimpleTable rows={d.results} columns={[{ key: 'exam', label: t('Exam') }, { key: 'percentage', label: '%' }, { key: 'grade', label: t('Grade') }, { key: 'result', label: t('Result'), render: r => <Badge value={r.result} /> }]} />
            : <p className="text-sm text-slate-500">No results published yet.</p>}
        </Card>
        <Card title={t("Homework due")}>{d.homework_due.length ? <ul className="divide-y">{d.homework_due.map((h: any) => <li key={h.id} className="flex justify-between py-2 text-sm"><span>{h.title}</span><span>{fmtDate(h.due_date)} {h.submitted ? '✓' : ''}</span></li>)}</ul> : <p className="text-sm text-slate-500">Nothing due.</p>}</Card>
      </div>
      {d.library.length > 0 && <Card title={t("Library books")}>{d.library.map((l: any, i: number) => <div key={i} className="text-sm">{l.title} — due {fmtDate(l.due_date)} {l.overdue && <Badge value="late" />}</div>)}</Card>}
      <AchievementsWall limit={4} />
    </div>
  )
}

export function ParentHome() {
  const { childId, children } = useChild()
  const q = useQuery({ queryKey: ['child', childId], queryFn: () => api.get(`/api/dashboard/child/${childId}`), enabled: !!childId })
  return (
    <div>
      <PageHeader title={t('My children')} />
      <ChildSelector />
      {!children.length ? <div className="card"><Empty title={t("No children linked yet")} hint={t("The school links your account to your child after verification. Contact the office if this looks wrong.")} /></div>
        : q.error ? <ErrorBox error={q.error} /> : !q.data ? <Spinner /> : <Overview d={q.data} />}
    </div>
  )
}
export function StudentHome() {
  const q = useQuery({ queryKey: ['dash', 'student'], queryFn: () => api.get('/api/dashboard/student') })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  return <div><PageHeader title={`Hello, ${q.data.student.first_name}!`} /><Overview d={q.data} /></div>
}

function Wrap({ title, children }: { title: string; children: (id: number, isParent: boolean) => ReactNode }) {
  const { id, isParent } = useSubject()
  const { children: kids, loaded } = useChild() as any
  const none = isParent && loaded && !kids.length
  return <div><PageHeader title={title} />{isParent && <ChildSelector />}{none ? <div className="card"><Empty title={t("No children linked yet")} hint={t("The school links your account to your child after verification. Contact the office if this looks wrong.")} /></div>
    : !id ? <Spinner /> : children(id, isParent)}</div>
}

export function ChildAttendance() {
  return <Wrap title={t('Attendance')}>{id => <AttendanceView id={id} />}</Wrap>
}
function AttendanceView({ id }: { id: number }) {
  const q = useQuery({ queryKey: ['att', id], queryFn: () => api.get(`/api/attendance/student/${id}`) })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const s = q.data.summary
  return <>
    <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5"><Stat label={t("Attendance")} value={s.percentage != null ? s.percentage + '%' : '—'} /><Stat label={t('Present')} value={s.present || 0} tone="green" />
      <Stat label={t('Absent')} value={s.absent || 0} tone="red" /><Stat label={t("Late")} value={s.late || 0} tone="amber" /><Stat label={t("Leave")} value={s.leave || 0} /></div>
    <div className="card"><SimpleTable rows={q.data.records} empty={t("No attendance recorded in the last 60 days")} columns={[{ key: 'date', label: t('Date'), render: r => fmtDate(r.date) }, { key: 'status', label: t('Status'), render: r => <Badge value={r.status} /> }, { key: 'remarks', label: t('Remarks') }]} /></div>
  </>
}

export function ChildResults() {
  return <Wrap title={t('Report cards')}>{id => <ResultsView id={id} />}</Wrap>
}
function ResultsView({ id }: { id: number }) {
  const q = useQuery({ queryKey: ['cards', 'student', id], queryFn: () => api.get(`/api/exams/report-cards?student_id=${id}`) })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  if (!q.data.length) return <div className="card"><Empty title={t("No published report cards yet")} hint={t("Report cards appear here once the headmaster publishes results.")} /></div>
  return <div className="space-y-4">{q.data.map((c: any) => (
    <Card key={c.id} title={`${c.exam} — ${c.percentage}% · Grade ${c.overall_grade}${c.rank ? ` · Rank ${c.rank}` : ''}`} actions={<button className="btn-ghost btn-sm" onClick={() => download(`/api/exams/report-cards/${c.id}/pdf`, undefined, true)}>Download PDF</button>}>
      <SimpleTable rows={c.subjects} columns={[{ key: 'subject', label: t('Subject') }, { key: 'obtained', label: t('Marks'), render: r => r.absent ? 'AB' : `${r.obtained}/${r.max}` }, { key: 'grade', label: t('Grade') }, { key: 'result', label: '', render: r => <Badge value={r.result} /> }]} />
      {(c.teacher_remarks || c.principal_remarks) && <div className="mt-3 text-sm">{c.teacher_remarks && <p><b>Class teacher:</b> {c.teacher_remarks}</p>}{c.principal_remarks && <p><b>Headmaster:</b> {c.principal_remarks}</p>}</div>}
    </Card>))}</div>
}

export function ChildFees() {
  return <Wrap title={t('Fees')}>{id => <FeesView id={id} />}</Wrap>
}
function FeesView({ id }: { id: number }) {
  const q = useQuery({ queryKey: ['fees', id], queryFn: () => api.get(`/api/fees/student/${id}`), refetchOnWindowFocus: true, refetchInterval: 30_000 })
  const online = useQuery({ queryKey: ['online-status'], queryFn: () => api.get('/api/fees/online/status') })
  const upi = useQuery({ queryKey: ['school-upi'], queryFn: () => api.get('/api/fees/upi') })
  const [upiInv, setUpiInv] = useState<any>(null)
  const [utr, setUtr] = useState('')
  const [payAmt, setPayAmt] = useState('')
  const amt = upiInv ? (Number(payAmt) || 0) : 0
  const toast = useToast()
  const upiLink = (inv: any) => `upi://pay?pa=${encodeURIComponent(upi.data.vpa)}&pn=${encodeURIComponent(upi.data.payee)}&am=${(amt || Number(inv.balance)).toFixed(2)}&cu=INR&tn=${encodeURIComponent(inv.invoice_no)}`
  const sendUtr = async () => {
    try {
      await api.post('/api/fees/upi/claim', { student_id: id, invoice_ids: [upiInv.id], utr, amount: amt })
      toast('success', 'Sent. The school office will check the payment and your receipt will appear here.')
      setUpiInv(null); setUtr(''); setPayAmt(''); q.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  const payOnline = async (inv: any) => {
    try {
      const order = await api.post('/api/fees/online/order', { student_id: id, invoice_ids: [inv.id] })
      const w = window as any
      if (!w.Razorpay) {
        await new Promise((res, rej) => { const s = document.createElement('script'); s.src = 'https://checkout.razorpay.com/v1/checkout.js'; s.onload = res; s.onerror = rej; document.body.appendChild(s) })
      }
      new w.Razorpay({ key: order.key_id, order_id: order.order_id, amount: order.amount, currency: 'INR', name: 'Margadarsi High School', description: inv.title,
        handler: () => { toast('info', 'Payment submitted. It is confirmed when the bank notifies the school (usually within a minute).'); setTimeout(() => q.refetch(), 8000) } }).open()
    } catch (e: any) { toast('error', e.message) }
  }
  if (q.isLoading) return <Spinner />
  if (q.error || !q.data) return <ErrorBox error={q.error || new Error('Could not load the fee account')} />
  return <>
    <div className="mb-4 grid gap-3 md:grid-cols-3"><Stat label={t("Outstanding")} value={inr(q.data.outstanding)} tone={q.data.outstanding > 0 ? 'red' : 'green'} icon="💰" />
      <Stat label={t("Online payment")} value={online.data?.enabled ? 'Available' : upi.data?.enabled ? 'Pay by UPI' : 'At school office'} icon="💳" hint={online.data?.enabled ? 'Confirmed only after the bank verifies it' : upi.data?.enabled ? `School UPI ID: ${upi.data.vpa}` : 'Cash / UPI / bank transfer at the office'} /></div>
    <Card title={t("Invoices")}><SimpleTable rows={q.data.invoices} columns={[{ key: 'invoice_no', label: t('Invoice') }, { key: 'title', label: t('Title') }, { key: 'due_date', label: t('Due'), render: r => fmtDate(r.due_date) },
      { key: 'gross_amount', label: t('Fee'), render: r => inr(r.gross_amount) },
      { key: 'discount_amount', label: t('Discount'), render: r => Number(r.discount_amount) ? <span className="text-emerald-700">− {inr(r.discount_amount)}</span> : '–' },
      { key: 'net_amount', label: t('Payable'), render: r => <b>{inr(r.net_amount)}</b> }, { key: 'balance', label: t('Balance'), render: r => inr(r.balance) }, { key: 'status', label: '', render: r => <Badge value={r.status} /> },
      { key: 'x', label: '', render: r => online.data?.enabled && ['unpaid', 'partial'].includes(r.status) && <button className="btn-accent btn-sm" onClick={() => payOnline(r)}>{t('Pay online')}</button> },
      { key: 'u', label: '', render: r => upi.data?.enabled && ['unpaid', 'partial'].includes(r.status) && <button className="btn-ghost btn-sm" onClick={async () => { const fresh = (await q.refetch()).data?.invoices?.find((i: any) => i.id === r.id) || r; setUpiInv(fresh); setPayAmt(String(Number(fresh.balance))) }}>{t('Pay by UPI')}</button> }]} /></Card>
    {upiInv && <Modal open title={`Pay by UPI — ${upiInv.title}`} onClose={() => setUpiInv(null)}>
      <Field label={t('Amount to pay now (₹)')} hint={amt > 0 && amt < Number(upiInv.balance) ? `The rest, ${inr(Number(upiInv.balance) - amt)}, stays due on this bill.` : `Full balance ${inr(upiInv.balance)}. You can lower it to pay part now.`}>
        <input className="input" type="number" min={1} max={Number(upiInv.balance)} value={payAmt} onChange={e => setPayAmt(e.target.value)} /></Field>
      {amt > Number(upiInv.balance) && <p className="text-sm text-red-600">That is more than the balance.</p>}
      <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm">
        <li>Pay <b>{inr(amt)}</b> to the school's UPI ID <b>{upi.data.vpa}</b> ({upi.data.payee}) from any UPI app.
          <a className="btn-accent btn-sm ml-2 inline-block" href={upiLink(upiInv)}>{t('Open UPI app')}</a></li>
        <li>Copy the 12-digit UPI reference (UTR) from the app after paying.</li>
        <li>Enter it below and press Send. The office checks it against the school's account and then issues your receipt.</li>
      </ol>
      <Field label={t("UPI reference (UTR)")}><input className="input" value={utr} onChange={e => setUtr(e.target.value)} placeholder="e.g. 4321 5678 9012" /></Field>
      <div className="mt-3 flex justify-end"><button className="btn-primary" disabled={utr.replace(/\W/g, '').length < 6 || amt <= 0 || amt > Number(upiInv.balance)} onClick={sendUtr}>{t('Send')}</button></div>
    </Modal>}
    <DiscountAsk id={id} invoices={q.data.invoices} />
    <Card className="mt-4" title={t("Receipts")}><SimpleTable rows={q.data.payments} empty={t("No payments yet")} columns={[{ key: 'paid_on', label: t('Date'), render: r => fmtDate(r.paid_on) }, { key: 'paid_for', label: t('For') }, { key: 'amount', label: t('Amount'), render: r => inr(r.amount) }, { key: 'method', label: t('Method'), render: r => r.method === 'upi' ? 'UPI' : r.method === 'cash' ? 'Cash' : r.method }, { key: 'collected_by_name', label: t('Collected by'), render: r => r.collected_by_name || '—' },
      { key: 'status', label: t('Status'), render: r => <Badge value={r.status} /> }, { key: 'receipt_no', label: t('Receipt'), render: r => r.receipt_id ? <button className="text-brand-600" onClick={() => download(`/api/fees/receipts/${r.receipt_id}/pdf`, undefined, true)}>{r.receipt_no} ⬇</button> : '—' }]} /></Card>
  </>
}

function DiscountAsk({ id, invoices }: { id: number; invoices: any[] }) {
  const toast = useToast()
  const qc = useQueryClient()
  const reqs = useQuery({ queryKey: ['discount-requests', 'mine', id], queryFn: () => api.get('/api/fees/discount-requests' + qs({ student_id: id })), refetchOnWindowFocus: true, refetchInterval: 30_000 })
  const approvedKey = (reqs.data || []).filter((r: any) => r.status === 'approved').map((r: any) => r.id).join(',')
  useEffect(() => { if (approvedKey) qc.invalidateQueries({ queryKey: ['fees', id] }) }, [approvedKey])
  const [open, setOpen] = useState(false)
  const [f, setF] = useState<any>({ fee: 'term', mode: 'percent', value: '', reason: '' })
  const hasIit = invoices.some(i => (i.items || []).some((it: any) => /iit/i.test(it.name || '') && !/book/i.test(it.name || '')))
  const send = async () => {
    try {
      await api.post('/api/fees/discount-requests', { student_id: id, fee: f.fee, reason: f.reason, ...(f.mode === 'percent' ? { percent: Number(f.value) } : { amount: Number(f.value) }) })
      toast('success', 'Request sent. The school administrator will decide and you will get a notification.')
      setOpen(false); setF({ fee: 'term', mode: 'percent', value: '', reason: '' }); reqs.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  const cancel = async (r: any) => { try { await api.post(`/api/fees/discount-requests/${r.id}/cancel`, {}); reqs.refetch() } catch (e: any) { toast('error', e.message) } }
  const mine = (reqs.data || []).filter((r: any) => r.student_id === id)
  return <Card className="mt-4" title={t('Fee discount')} actions={<button className="btn-accent btn-sm" onClick={() => setOpen(true)}>{t('Ask for a discount')}</button>}>
    <p className="mb-2 text-sm text-slate-500">You can ask for a discount on the term fee{hasIit ? ' or the IIT Foundation fee' : ''}, as a percent or an amount. Only the school administrator can approve it; your bills change once approved.</p>
    <SimpleTable rows={mine} empty={t('No requests yet')} columns={[{ key: 'created_at', label: t('Asked on'), render: r => fmtDate(r.created_at) }, { key: 'fee_name', label: t('Fee') },
      { key: 'ask', label: t('Asked'), render: r => r.percent ? `${r.percent}%` : inr(r.amount) },
      { key: 'status', label: t('Status'), render: r => <span><Badge value={r.status} />{r.status === 'approved' && <span className="ml-1 text-xs text-emerald-700">{r.given_percent ? `${r.given_percent}%` : inr(r.given_amount)} given</span>}</span> },
      { key: 'decision_note', label: t('School note') },
      { key: 'x', label: '', render: r => r.status === 'requested' && <button className="btn-ghost btn-sm" onClick={() => cancel(r)}>{t('Withdraw')}</button> }]} />
    <Modal open={open} title={t('Ask for a discount')} onClose={() => setOpen(false)}>
      <div className="space-y-3">
        <Field label={t('On fee')}><select className="input" value={f.fee} onChange={e => setF({ ...f, fee: e.target.value })}><option value="term">Term fee</option>{hasIit && <option value="iit">IIT Foundation fee</option>}</select></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('Ask as')}><select className="input" value={f.mode} onChange={e => setF({ ...f, mode: e.target.value })}><option value="percent">Percent</option><option value="amount">Amount (₹)</option></select></Field>
          <Field label={f.mode === 'percent' ? t('Percent off') : t('Amount off (₹)')}><input className="input" type="number" min={1} max={f.mode === 'percent' ? 100 : undefined} value={f.value} onChange={e => setF({ ...f, value: e.target.value })} /></Field>
        </div>
        <Field label={t('Reason')}><textarea className="input" rows={3} value={f.reason} onChange={e => setF({ ...f, reason: e.target.value })} placeholder="e.g. two children study here" /></Field>
        <div className="flex justify-end"><button className="btn-primary" disabled={!Number(f.value) || f.reason.trim().length < 5} onClick={send}>{t('Send request')}</button></div>
      </div>
    </Modal>
  </Card>
}

export function ChildHomework() {
  return <Wrap title={t('Homework')}>{(id, isParent) => <HomeworkView id={id} canSubmit={!isParent} />}</Wrap>
}
function HomeworkView({ id, canSubmit }: { id: number; canSubmit: boolean }) {
  const q = useQuery({ queryKey: ['hw', 'student', id], queryFn: () => api.get('/api/homework' + qs({ student_id: id })) })
  const [sub, setSub] = useState<any>(null)
  const toast = useToast()
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  if (!q.data.length) return <div className="card"><Empty title={t("No homework")} /></div>
  return <div className="space-y-3">{q.data.map((h: any) => {
    const mine = h.my_submission
    return (
      <div key={h.id} className="card p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div><div className="text-xs text-slate-500">{h.subject_name} · due {fmtDate(h.due_date)}</div><div className="font-semibold">{h.title}</div><p className="mt-1 whitespace-pre-line text-sm text-slate-600">{h.description}</p>
            <div className="mt-2 flex flex-wrap gap-2 text-sm">{h.attachments.map((a: any) => <a key={a.id} className="text-brand-600" href={a.url} target="_blank" rel="noreferrer">📎 {a.name}</a>)}
              {h.links.map((l: string) => <a key={l} className="text-brand-600" href={l} target="_blank" rel="noreferrer">🔗 link</a>)}</div></div>
          <div className="text-right">{mine ? <><Badge value={mine.status} />{mine.is_late && <Badge value="late" />}{mine.marks != null && <div className="mt-1 text-sm">Marks <b>{mine.marks}/{h.max_marks}</b></div>}</> : <Badge value="pending" />}
            {canSubmit && mine?.status !== 'reviewed' && <button className="btn-primary btn-sm mt-2" onClick={() => setSub(h)}>{mine ? 'Resubmit' : 'Submit'}</button>}</div>
        </div>
        {mine?.feedback && <div className="mt-2 rounded bg-brand-50 p-2 text-sm"><b>Teacher:</b> {mine.feedback}</div>}
      </div>
    )
  })}
    <Modal open={!!sub} title={`Submit — ${sub?.title}`} onClose={() => setSub(null)}>
      <form className="space-y-3" onSubmit={async e => {
        e.preventDefault(); const fd = new FormData(e.currentTarget)
        try { await api.post(`/api/homework/${sub.id}/submit`, fd); toast('success', 'Submitted'); setSub(null); q.refetch() } catch (er: any) { toast('error', er.message) }
      }}>
        <Field label={t("Answer / notes")}><textarea name="text" className="input" rows={4} /></Field>
        <Field label={t("Photo of your work, or a PDF")}><input type="file" name="file" accept="image/*,application/pdf" className="block w-full text-sm" /></Field>
        <p className="text-xs text-slate-500">On a phone, choose Take Photo to snap the page.</p>
        <button className="btn-primary w-full">Submit</button>
      </form>
    </Modal>
  </div>
}

export function ChildTimetable() {
  return <Wrap title={t('Timetable')}>{id => <ChildTT id={id} />}</Wrap>
}
function ChildTT({ id }: { id: number }) {
  const p = useQuery({ queryKey: ['profile', id], queryFn: () => api.get(`/api/students/${id}/profile`) })
  const q = useQuery({ queryKey: ['tt-sec', p.data?.section_id], queryFn: () => api.get(`/api/academics/timetable-grid?section_id=${p.data.section_id}`), enabled: !!p.data?.section_id })
  return q.isLoading || p.isLoading ? <Spinner /> : q.data ? <TimetableTable data={q.data} /> : <Empty title={t("No timetable")} />
}

export function ChildLibrary() {
  return <Wrap title={t('Library')}>{id => <LibView id={id} />}</Wrap>
}
function LibView({ id }: { id: number }) {
  const q = useQuery({ queryKey: ['loans', id], queryFn: () => api.get(`/api/library/loans?student_id=${id}`) })
  return q.isLoading ? <Spinner /> : <div className="card"><SimpleTable rows={q.data} empty={t("No books borrowed")} columns={[{ key: 'book_title', label: t('Book') }, { key: 'issue_date', label: t('Issued'), render: r => fmtDate(r.issue_date) },
    { key: 'due_date', label: t('Due'), render: r => fmtDate(r.due_date) }, { key: 'status', label: t('Status'), render: r => <>{<Badge value={r.status} />} {r.overdue && <Badge value="late" />}</> }, { key: 'fine', label: t('Fine'), render: r => Number(r.fine) ? <span>{inr(r.fine)}{r.fine_paid ? ' ✓' : ''}{r.fine_reason && <span className="block text-[11px] text-slate-500">{r.fine_reason}</span>}</span> : '—' }]} /></div>
}

export function ChildBus() {
  const { id, isParent } = useSubject()
  return <div><PageHeader title={t('Live bus')} subtitle={t("You can see only the bus assigned to your child, and only while it is on a trip.")} />{isParent && <ChildSelector />}{id ? <MyBus studentId={isParent ? id : undefined} /> : <Spinner />}</div>
}

// ── Communication ──
export function Messages() {
  const { hasRole } = useAuth()
  const { childId, children } = useChild()
  const list = useQuery({ queryKey: ['threads'], queryFn: () => api.get('/api/comms/threads'), refetchInterval: 30_000 })
  const [open, setOpen] = useState<number | null>(null)
  const thread = useQuery({ queryKey: ['thread', open], queryFn: () => api.get(`/api/comms/threads/${open}`), enabled: !!open })
  const [reply, setReply] = useState('')
  const [compose, setCompose] = useState(false)
  const [d, setD] = useState<any>({})
  const contacts = useQuery({ queryKey: ['contacts', d.student_id], queryFn: () => api.get('/api/comms/contacts' + qs({ student_id: d.student_id })), enabled: compose })
  const myStudents = useQuery({ queryKey: ['tstudents'], queryFn: async () => {
    const t = await api.get('/api/dashboard/teacher'); const secs = [...new Set(t.classes.map((c: any) => c.section_id))]
    return (await Promise.all(secs.map(s => api.get(`/api/dashboard/teacher/students?section_id=${s}`)))).flat()
  }, enabled: compose && hasRole('teacher') })
  const toast = useToast()
  useEffect(() => { if (compose && hasRole('parent') && childId && !d.student_id) setD((x: any) => ({ ...x, student_id: childId })) }, [compose, childId, hasRole, d.student_id])
  const studentOpts = hasRole('parent') ? children.map(c => [c.id, c.name]) : (myStudents.data || []).map((s: any) => [s.id, s.name])
  return (
    <div>
      <PageHeader title={t('Messages')} subtitle={t("Parent–teacher conversations about a child.")} actions={(hasRole('parent') || hasRole('teacher') || hasRole('principal')) && <button className="btn-primary" onClick={() => setCompose(true)}>+ New message</button>} />
      <div className="grid gap-4 md:grid-cols-3">
        <div className="card divide-y">{list.isLoading ? <Spinner /> : !list.data.length ? <Empty title={t("No conversations")} /> : list.data.map((m: any) => (
          <button key={m.id} className={`block w-full p-3 text-left ${open === m.id ? 'bg-brand-50' : 'hover:bg-slate-50'}`} onClick={() => setOpen(m.id)}>
            <div className="flex justify-between"><b className="text-sm">{m.subject}</b>{m.unread > 0 && <span className="rounded-full bg-saffron-500 px-2 text-xs text-white">{m.unread}</span>}</div>
            <div className="text-xs text-slate-500">{m.participants.join(', ')}{m.student_name && ` · re ${m.student_name}`}</div>
            <div className="truncate text-xs text-slate-400">{m.last}</div>
          </button>))}</div>
        <div className="card md:col-span-2">{!open ? <Empty title={t("Select a conversation")} /> : thread.isLoading ? <Spinner /> : <div className="flex h-[60vh] flex-col">
          <div className="border-b p-3 font-semibold">{thread.data.subject}</div>
          <div className="flex-1 space-y-2 overflow-y-auto p-3">{thread.data.replies.map((r: any) => (
            <div key={r.id} className={`max-w-[80%] rounded-xl p-3 text-sm ${r.mine ? 'ml-auto bg-brand-700 text-white' : 'bg-slate-100'}`}>
              <div className="whitespace-pre-line">{r.body}</div><div className={`mt-1 text-[10px] ${r.mine ? 'text-brand-200' : 'text-slate-400'}`}>{r.sender_name} · {fmtDateTime(r.created_at)}{r.mine && (r.seen_by_others ? ' · seen ✓✓' : ' · sent ✓')}</div></div>))}</div>
          <form className="flex gap-2 border-t p-3" onSubmit={async e => { e.preventDefault(); if (!reply.trim()) return; await api.post(`/api/comms/threads/${open}/reply`, { body: reply }); setReply(''); thread.refetch(); list.refetch() }}>
            <input className="input" value={reply} onChange={e => setReply(e.target.value)} placeholder="Write a reply…" /><button className="btn-primary">{t('Send')}</button></form>
        </div>}</div>
      </div>
      <Modal open={compose} title={t("New message")} onClose={() => setCompose(false)}>
        <div className="space-y-3">
          <Field label={t("About student")}><select className="input" value={d.student_id || ''} onChange={e => setD({ ...d, student_id: Number(e.target.value), to: undefined })}><option value="">—</option>{studentOpts.map(([v, l]: any) => <option key={v} value={v}>{l}</option>)}</select></Field>
          <Field label={t("To")}><select className="input" value={d.to || ''} onChange={e => setD({ ...d, to: Number(e.target.value) })}><option value="">—</option>{(contacts.data || []).map((c: any) => <option key={`${c.user_id}-${c.role}`} value={c.user_id}>{c.name} ({c.role})</option>)}</select></Field>
          <Field label={t("Subject")}><input className="input" value={d.subject || ''} onChange={e => setD({ ...d, subject: e.target.value })} /></Field>
          <Field label={t("Message")}><textarea className="input" rows={4} value={d.body || ''} onChange={e => setD({ ...d, body: e.target.value })} /></Field>
          <button className="btn-primary w-full" disabled={!d.to || !d.subject || !d.body} onClick={async () => {
            try { const m = await api.post('/api/comms/threads', { subject: d.subject, body: d.body, student_id: d.student_id || null, to_user_ids: [d.to] }); setCompose(false); setD({}); list.refetch(); setOpen(m.id) } catch (e: any) { toast('error', e.message) }
          }}>{t('Send')}</button>
        </div>
      </Modal>
    </div>
  )
}

export function MyNotices() {
  const q = useQuery({ queryKey: ['my-notices'], queryFn: () => api.get('/api/comms/my-notices') })
  return <div><PageHeader title={t('Notices')} />{q.isLoading ? <Spinner /> : !q.data.length ? <div className="card"><Empty title={t("No notices")} /></div> : <div className="space-y-3">{q.data.map((n: any) => (
    <div key={n.id} className={`card p-4 ${n.kind === 'emergency' ? 'border-red-300 bg-red-50' : ''}`} onMouseEnter={() => !n.read && api.post(`/api/comms/notices/${n.id}/read`).catch(() => {})}>
      <div className="flex items-center gap-2"><Badge value={n.kind} />{!n.read && <span className="text-xs font-semibold text-saffron-600">NEW</span>}<span className="ml-auto text-xs text-slate-400">{fmtDate(n.created_at)}</span></div>
      <h3 className="mt-1 font-semibold">{n.title}</h3><p className="mt-1 whitespace-pre-line text-sm text-slate-600">{n.body}</p>
      {n.attachment_url && <a className="mt-2 inline-block text-sm text-brand-600" href={n.attachment_url} target="_blank" rel="noreferrer">📎 Attachment</a>}
    </div>))}</div>}</div>
}

export function Notifications() {
  const q = useQuery({ queryKey: ['notifications'], queryFn: () => api.get('/api/comms/notifications') })
  return <div><PageHeader title={t('Notifications')} actions={<button className="btn-ghost" onClick={async () => { await api.post('/api/comms/notifications/read-all'); q.refetch() }}>Mark all read</button>} />
    <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data.items} columns={[{ key: 'created_at', label: t('When'), render: r => fmtDateTime(r.created_at) }, { key: 'category', label: t('Type'), render: r => <Badge value={r.category} /> },
      { key: 'title', label: t('Notification'), render: r => <div className={r.read_at ? '' : 'font-semibold'}>{r.title}<div className="text-xs font-normal text-slate-500">{r.body}</div></div> },
      { key: 'delivery', label: t('Delivery'), render: r => <div className="flex flex-wrap gap-1">{Object.entries(r.delivery || {}).map(([k, v]) => <span key={k} className="text-[11px]">{k}: <Badge value={String(v).startsWith('failed') ? 'failed' : String(v)} /></span>)}</div> }]} />}</div></div>
}

const KIND_STYLE: Record<string, { label: string; dot: string; chip: string }> = {
  holiday: { label: 'Holiday', dot: 'bg-red-500', chip: 'bg-red-100 text-red-800' },
  exam: { label: 'Exam', dot: 'bg-violet-500', chip: 'bg-violet-100 text-violet-800' },
  ptm: { label: 'Parent-teacher meeting', dot: 'bg-amber-500', chip: 'bg-amber-100 text-amber-800' },
  event: { label: 'School event', dot: 'bg-emerald-500', chip: 'bg-emerald-100 text-emerald-800' },
  working_day: { label: 'Working day', dot: 'bg-slate-400', chip: 'bg-slate-100 text-slate-700' },
}
const ymd = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

export function CalendarPage() {
  const { user } = useAuth()
  const toast = useToast()
  const now = new Date()
  const [month, setMonth] = useState(new Date(now.getFullYear(), now.getMonth(), 1))
  const [kind, setKind] = useState('')
  const [pick, setPick] = useState<string | null>(null)
  const [adding, setAdding] = useState<any>(null)
  const q = useQuery({ queryKey: ['calendar'], queryFn: () => api.get('/api/academics/calendar') })
  const canEdit = user?.roles.some((r: string) => ['super_admin', 'chairman', 'director', 'principal'].includes(r))
  const all: any[] = (q.data || []).filter((e: any) => !kind || e.kind === kind)
  const on = (day: string) => all.filter(e => e.start_date <= day && e.end_date >= day)
  const first = new Date(month)
  const lead = (first.getDay() + 6) % 7  // Monday first
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate()
  const cells: (string | null)[] = [...Array(lead).fill(null), ...Array.from({ length: days }, (_, i) => ymd(new Date(month.getFullYear(), month.getMonth(), i + 1)))]
  const mStart = ymd(first), mEnd = ymd(new Date(month.getFullYear(), month.getMonth(), days))
  const list = pick ? on(pick) : all.filter(e => e.end_date >= mStart && e.start_date <= mEnd)
  const today = ymd(now)
  return <div className="max-w-4xl">
    <PageHeader title={t('Calendar')} subtitle="Holidays, exams, parent-teacher meetings and school events"
      actions={canEdit ? <button className="btn-primary" onClick={() => setAdding({ kind: 'event', start_date: pick || today, end_date: pick || today, is_public: true })}>Add event</button> : undefined} />
    <div className="mb-3 flex flex-wrap gap-2">
      <button className={`rounded-full px-3 py-1 text-xs ${!kind ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-700'}`} onClick={() => setKind('')}>All</button>
      {Object.entries(KIND_STYLE).filter(([k]) => k !== 'working_day').map(([k, v]) => <button key={k} className={`flex items-center gap-1 rounded-full px-3 py-1 text-xs ${kind === k ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-700'}`} onClick={() => setKind(kind === k ? '' : k)}><span className={`h-2 w-2 rounded-full ${v.dot}`} />{v.label}</button>)}
    </div>
    <div className="card p-3">
      <div className="mb-2 flex items-center justify-between">
        <button className="btn-ghost btn-sm" onClick={() => { setPick(null); setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1)) }}>‹ Prev</button>
        <div className="font-semibold">{month.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })}</div>
        <button className="btn-ghost btn-sm" onClick={() => { setPick(null); setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1)) }}>Next ›</button>
      </div>
      {q.isLoading ? <Spinner /> : <div className="grid grid-cols-7 gap-1 text-center text-xs">
        {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(d => <div key={d} className="py-1 font-medium text-slate-500">{d}</div>)}
        {cells.map((d, i) => {
          if (!d) return <div key={i} />
          const ev = on(d), sun = new Date(d).getDay() === 0, hol = ev.some(e => e.kind === 'holiday')
          return <button key={d} onClick={() => setPick(pick === d ? null : d)} className={`flex min-h-[3rem] flex-col items-center rounded p-1 ${pick === d ? 'ring-2 ring-brand-500' : ''} ${d === today ? 'bg-brand-50 font-bold dark:bg-slate-700' : ''} ${hol || sun ? 'text-red-600' : ''}`}>
            <span>{Number(d.slice(8))}</span>
            <span className="mt-1 flex flex-wrap justify-center gap-0.5">{[...new Set(ev.map(e => e.kind))].map(k => <span key={k} className={`h-1.5 w-1.5 rounded-full ${KIND_STYLE[k]?.dot || 'bg-slate-400'}`} />)}</span>
          </button>
        })}
      </div>}
    </div>
    <div className="mt-3 card">
      <div className="border-b p-3 text-sm font-semibold">{pick ? fmtDate(pick) : 'This month'}</div>
      {list.length ? <ul className="divide-y divide-slate-100 dark:divide-slate-700">{list.map(e => <li key={e.id} className="flex items-start justify-between gap-2 p-3">
        <div><div className="font-medium">{e.title}</div><div className="text-xs text-slate-500">{fmtDate(e.start_date)}{e.end_date !== e.start_date ? ` to ${fmtDate(e.end_date)}` : ''}{e.description ? ` · ${e.description}` : ''}</div></div>
        <div className="flex shrink-0 items-center gap-2"><span className={`rounded-full px-2 py-0.5 text-xs ${KIND_STYLE[e.kind]?.chip || ''}`}>{KIND_STYLE[e.kind]?.label || e.kind}</span>
          {canEdit && !e.from_exams && <button className="text-xs text-brand-600" onClick={() => setAdding(e)}>Edit</button>}</div>
      </li>)}</ul> : <Empty title="Nothing on the calendar" />}
    </div>
    <Modal open={!!adding} title={adding?.id ? 'Edit event' : 'Add event'} onClose={() => setAdding(null)}>
      {adding && <form className="space-y-3" onSubmit={async e => {
        e.preventDefault()
        try {
          const body = { title: adding.title, description: adding.description || '', kind: adding.kind, start_date: adding.start_date, end_date: adding.end_date || adding.start_date, is_public: !!adding.is_public }
          if (adding.id) await api.patch(`/api/academics/events/${adding.id}`, body); else await api.post('/api/academics/events', body)
          toast('success', 'Saved'); setAdding(null); q.refetch()
        } catch (er: any) { toast('error', er.message) }
      }}>
        <Field label="Title"><input className="input" required value={adding.title || ''} onChange={e => setAdding({ ...adding, title: e.target.value })} /></Field>
        <Field label="Type"><select className="input" value={adding.kind} onChange={e => setAdding({ ...adding, kind: e.target.value })}>{Object.entries(KIND_STYLE).filter(([k]) => k !== 'exam').map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select></Field>
        <div className="grid grid-cols-2 gap-2"><Field label="From"><input type="date" className="input" required value={adding.start_date} onChange={e => setAdding({ ...adding, start_date: e.target.value })} /></Field>
          <Field label="To"><input type="date" className="input" value={adding.end_date} onChange={e => setAdding({ ...adding, end_date: e.target.value })} /></Field></div>
        <Field label="Details"><textarea className="input" rows={2} value={adding.description || ''} onChange={e => setAdding({ ...adding, description: e.target.value })} /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!adding.is_public} onChange={e => setAdding({ ...adding, is_public: e.target.checked })} /> Show on the school website</label>
        <div className="flex gap-2"><button className="btn-primary flex-1">Save</button>
          {adding.id && <button type="button" className="btn-ghost text-red-600" onClick={async () => { await api.del(`/api/academics/events/${adding.id}`); setAdding(null); q.refetch() }}>Remove</button>}</div>
      </form>}
    </Modal>
  </div>
}

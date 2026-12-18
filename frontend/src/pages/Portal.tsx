import { useQuery } from '@tanstack/react-query'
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
  const [childId, setChildId] = useState<number | undefined>(() => Number(localStorage.getItem('mo.child')) || undefined)
  useEffect(() => {
    const kids = q.data?.children || []
    if (kids.length && !kids.some((k: any) => k.id === childId)) setChildId(kids[0].id)
  }, [q.data, childId])
  useEffect(() => { if (childId) try { localStorage.setItem('mo.child', String(childId)) } catch { /* */ } }, [childId])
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
  const q = useQuery({ queryKey: ['fees', id], queryFn: () => api.get(`/api/fees/student/${id}`) })
  const online = useQuery({ queryKey: ['online-status'], queryFn: () => api.get('/api/fees/online/status') })
  const upi = useQuery({ queryKey: ['school-upi'], queryFn: () => api.get('/api/fees/upi') })
  const [upiInv, setUpiInv] = useState<any>(null)
  const [utr, setUtr] = useState('')
  const toast = useToast()
  const upiLink = (inv: any) => `upi://pay?pa=${encodeURIComponent(upi.data.vpa)}&pn=${encodeURIComponent(upi.data.payee)}&am=${Number(inv.balance).toFixed(2)}&cu=INR&tn=${encodeURIComponent(inv.invoice_no)}`
  const sendUtr = async () => {
    try {
      await api.post('/api/fees/upi/claim', { student_id: id, invoice_ids: [upiInv.id], utr })
      toast('success', 'Sent. The school office will check the payment and your receipt will appear here.')
      setUpiInv(null); setUtr(''); q.refetch()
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
      { key: 'net_amount', label: t('Amount'), render: r => inr(r.net_amount) }, { key: 'balance', label: t('Balance'), render: r => inr(r.balance) }, { key: 'status', label: '', render: r => <Badge value={r.status} /> },
      { key: 'x', label: '', render: r => online.data?.enabled && ['unpaid', 'partial'].includes(r.status) && <button className="btn-accent btn-sm" onClick={() => payOnline(r)}>{t('Pay online')}</button> },
      { key: 'u', label: '', render: r => upi.data?.enabled && ['unpaid', 'partial'].includes(r.status) && <button className="btn-ghost btn-sm" onClick={() => setUpiInv(r)}>{t('Pay by UPI')}</button> }]} /></Card>
    {upiInv && <Modal open title={`Pay ${inr(upiInv.balance)} by UPI`} onClose={() => setUpiInv(null)}>
      <ol className="list-decimal space-y-2 pl-5 text-sm">
        <li>Pay <b>{inr(upiInv.balance)}</b> to the school's UPI ID <b>{upi.data.vpa}</b> ({upi.data.payee}) from any UPI app.
          <a className="btn-accent btn-sm ml-2 inline-block" href={upiLink(upiInv)}>{t('Open UPI app')}</a></li>
        <li>Copy the 12-digit UPI reference (UTR) from the app after paying.</li>
        <li>Enter it below and press Send. The office checks it against the school's account and then issues your receipt.</li>
      </ol>
      <Field label={t("UPI reference (UTR)")}><input className="input" value={utr} onChange={e => setUtr(e.target.value)} placeholder="e.g. 4321 5678 9012" /></Field>
      <div className="mt-3 flex justify-end"><button className="btn-primary" disabled={utr.replace(/\W/g, '').length < 6} onClick={sendUtr}>{t('Send')}</button></div>
    </Modal>}
    <Card className="mt-4" title={t("Receipts")}><SimpleTable rows={q.data.payments} empty={t("No payments yet")} columns={[{ key: 'paid_on', label: t('Date'), render: r => fmtDate(r.paid_on) }, { key: 'amount', label: t('Amount'), render: r => inr(r.amount) }, { key: 'method', label: t('Method') },
      { key: 'status', label: t('Status'), render: r => <Badge value={r.status} /> }, { key: 'receipt_no', label: t('Receipt'), render: r => r.receipt_id ? <button className="text-brand-600" onClick={() => download(`/api/fees/receipts/${r.receipt_id}/pdf`, undefined, true)}>{r.receipt_no} ⬇</button> : '—' }]} /></Card>
  </>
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
        <Field label={t("Attach file (photo of work, PDF…)")}><input type="file" name="file" /></Field>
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
    { key: 'due_date', label: t('Due'), render: r => fmtDate(r.due_date) }, { key: 'status', label: t('Status'), render: r => <>{<Badge value={r.status} />} {r.overdue && <Badge value="late" />}</> }, { key: 'fine', label: t('Fine'), render: r => Number(r.fine) ? inr(r.fine) : '—' }]} /></div>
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

export function CalendarPage() {
  const q = useQuery({ queryKey: ['calendar'], queryFn: () => api.get('/api/academics/calendar') })
  return <div><PageHeader title={t('Calendar')} /><div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data} empty={t("No events")} columns={[{ key: 'start_date', label: t('From'), render: r => fmtDate(r.start_date) }, { key: 'end_date', label: t('To'), render: r => fmtDate(r.end_date) },
    { key: 'kind', label: t('Type'), render: r => <Badge value={r.kind} /> }, { key: 'title', label: t('Event') }, { key: 'description', label: t('Details') }]} />}</div></div>
}

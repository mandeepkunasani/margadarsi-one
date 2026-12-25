// Teacher and family classroom tools: substitutions, hall tickets and seats, discipline notes,
// parent-teacher meeting requests, live class and doubt sessions, and the class teacher's timetable and fees.
import { useQuery } from '@tanstack/react-query'
import { ReactNode, useMemo, useState } from 'react'
import { api, download, fmtDate, fmtDateTime, inr, today } from '../api'
import { useAuth } from '../auth'
import { Badge, Empty, ErrorBox, Field, Modal, PageHeader, SimpleTable, Spinner, Stat, Tabs, useConfirm, useToast } from '../components/ui'
import { joinLink } from './Meeting'

const LEADERS = ['super_admin', 'chairman', 'director', 'principal']

function Section({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  return <div className="card space-y-3 p-4"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold text-slate-800 dark:text-slate-100">{title}</h3>{actions}</div>{children}</div>
}

const when = (v?: string | null) => v ? new Date(v).toLocaleString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : ''
/** A value for <input type="datetime-local"> that the server reads as India time. */
const withIst = (v: string) => v ? `${v}:00+05:30` : null
const nowLocal = () => { const d = new Date(Date.now() + 5.5 * 3600e3); return d.toISOString().slice(0, 16) }

function useStaff() {
  const { user } = useAuth()
  return !!user?.roles.some(r => r !== 'parent' && r !== 'student')
}

// ═════════════ Substitutions (teacher) ═════════════
export function MySubstitutionsPage() {
  const toast = useToast()
  const q = useQuery({ queryKey: ['class-subs'], queryFn: () => api.get('/api/class/substitutions') })
  const [ask, setAsk] = useState<any>(null)
  const cols = (covering: boolean) => [
    { key: 'date', label: 'Day', render: (r: any) => `${r.day}, ${fmtDate(r.date)}` },
    { key: 'period', label: 'Period', render: (r: any) => `${r.period ?? ''} · ${r.start}–${r.end}` },
    { key: 'section', label: 'Class' }, { key: 'subject', label: 'Subject' },
    { key: covering ? 'absent_teacher' : 'substitute', label: covering ? 'For' : 'Covered by' },
    { key: 'pay', label: covering ? 'You get' : 'Cut from your pay', render: (r: any) => r.pay ? <b className={covering ? 'text-emerald-700' : 'text-red-600'}>{inr(r.pay)}</b> : <span className="text-xs text-slate-400">–</span> },
    { key: 'note', label: 'Note' },
    ...(covering ? [{ key: 'cancel_status', label: '', render: (r: any) => r.cancel_status === 'requested' ? <Badge value="cancel asked" /> :
      r.cancel_status === 'rejected' ? <span className="text-xs text-slate-500">Cancel not accepted{r.cancel_note ? `: ${r.cancel_note}` : ''}</span> :
      r.date >= today() ? <button className="text-red-600" onClick={() => setAsk({ id: r.id, reason: '' })}>Ask to cancel</button> : null }] : []),
  ]
  return (
    <div className="space-y-4">
      <PageHeader title="Substitute classes" subtitle="Classes you are taking for a teacher who is away, and your classes someone else is taking." />
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <>
        <Section title="Classes I'm taking">{q.data.covering.length ? <SimpleTable rows={q.data.covering} columns={cols(true)} /> : <p className="text-sm text-slate-500">None in the last week or coming up.</p>}</Section>
        <Section title="My classes someone else is taking">{q.data.covered.length ? <SimpleTable rows={q.data.covered} columns={cols(false)} /> : <p className="text-sm text-slate-500">None in the last week or coming up.</p>}</Section>
      </>}
      <Modal open={!!ask} title="Ask to cancel this substitution" onClose={() => setAsk(null)}>
        {ask && <div className="space-y-3">
          <p className="text-sm text-slate-600 dark:text-slate-300">Use this only in a serious situation. The class stays yours until the headmaster or the administrator accepts.</p>
          <Field label="Reason" required><textarea className="input" rows={3} value={ask.reason} onChange={e => setAsk({ ...ask, reason: e.target.value })} /></Field>
          <div className="flex justify-end"><button className="btn-primary" disabled={ask.reason.trim().length < 5} onClick={async () => {
            try { await api.post(`/api/class/substitutions/${ask.id}/cancel-request`, { reason: ask.reason }); toast('success', 'Request sent to the headmaster.'); setAsk(null); q.refetch() } catch (e: any) { toast('error', e.message) }
          }}>Send request</button></div>
        </div>}
      </Modal>
    </div>
  )
}

// Leaders: decide on substitutes' cancel requests.
export function SubCancelRequestsPage() {
  const toast = useToast()
  const q = useQuery({ queryKey: ['sub-cancel'], queryFn: () => api.get('/api/class/substitutions/cancel-requests') })
  const [d, setD] = useState<any>(null)
  const open = (q.data || []).filter((r: any) => r.cancel_status === 'requested')
  const past = (q.data || []).filter((r: any) => r.cancel_status !== 'requested')
  return (
    <div className="space-y-4">
      <PageHeader title="Substitution cancel requests" subtitle="A substitute teacher can ask to be let off a class in a serious situation. The class stays with them until you accept." />
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <>
        <Section title={`Waiting for you (${open.length})`}>{open.length === 0 ? <p className="text-sm text-slate-500">Nothing waiting.</p> :
          <div className="divide-y divide-slate-100 dark:divide-slate-700">{open.map((r: any) => <div key={r.id} className="space-y-1 py-2 text-sm">
            <div><b>{r.substitute}</b> asks to be let off <b>{r.section}</b> {r.subject}, {r.day} {fmtDate(r.date)}, period {r.period} ({r.start}–{r.end}), covering for {r.absent_teacher}.</div>
            <div className="text-slate-600 dark:text-slate-300">Reason: {r.cancel_reason}</div>
            <div className="flex gap-3"><button className="btn-primary btn-sm" onClick={() => setD({ r, accept: true, note: '' })}>Accept</button><button className="btn-sm rounded-lg px-3 ring-1 ring-slate-300 dark:ring-slate-600" onClick={() => setD({ r, accept: false, note: '' })}>Reject</button></div>
          </div>)}</div>}</Section>
        {past.length > 0 && <Section title="Decided"><SimpleTable rows={past} columns={[{ key: 'date', label: 'Day', render: r => fmtDate(r.date) }, { key: 'section', label: 'Class' }, { key: 'substitute', label: 'Substitute' },
          { key: 'cancel_reason', label: 'Reason' }, { key: 'cancel_status', label: 'Decision', render: r => <Badge value={r.cancel_status} /> }, { key: 'cancel_note', label: 'Note' }]} /></Section>}
      </>}
      <Modal open={!!d} title={d?.accept ? 'Accept the cancel request' : 'Reject the cancel request'} onClose={() => setD(null)}>
        {d && <div className="space-y-3">
          <p className="text-sm">{d.accept ? 'The substitution is removed and both teachers are told. Assign someone else from Substitute teachers if the class still needs cover.' : 'The substitute keeps the class and sees your note.'}</p>
          <Field label="Note (optional)"><input className="input" value={d.note} onChange={e => setD({ ...d, note: e.target.value })} /></Field>
          <div className="flex justify-end"><button className="btn-primary" onClick={async () => {
            try { await api.post(`/api/class/substitutions/${d.r.id}/cancel-decision`, { accept: d.accept, note: d.note }); toast('success', d.accept ? 'Accepted. Both teachers have been told.' : 'Rejected. The substitute has been told.'); setD(null); q.refetch() } catch (e: any) { toast('error', e.message) }
          }}>{d.accept ? 'Accept' : 'Reject'}</button></div>
        </div>}
      </Modal>
    </div>
  )
}

// ═════════════ Class teacher: my class ═════════════
function useMyClasses() {
  const q = useQuery({ queryKey: ['class-mine'], queryFn: () => api.get('/api/class/my-classes') })
  const [sel, setSel] = useState<number | null>(null)
  const list = (q.data || []) as { section_id: number; section: string }[]
  const id = sel ?? list[0]?.section_id ?? null
  const picker = list.length > 1 ? <select className="input w-40" value={id ?? ''} onChange={e => setSel(Number(e.target.value))}>{list.map(c => <option key={c.section_id} value={c.section_id}>{c.section}</option>)}</select> : null
  return { list, id, picker, loading: q.isLoading }
}

export function MyClassPage() {
  const { list, id, picker, loading } = useMyClasses()
  const [tab, setTab] = useState('fees')
  if (loading) return <Spinner />
  if (!list.length) return <div className="space-y-4"><PageHeader title="My class" /><div className="card"><Empty title="You are not a class teacher" hint="These pages are for the class teacher of a section." /></div></div>
  return (
    <div className="space-y-4">
      <PageHeader title={`My class ${list.find(c => c.section_id === id)?.section || ''}`} subtitle="Fees, timetable, hall tickets and exam seats for the class you look after." actions={picker} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'fees', label: 'Fees' }, { key: 'tt', label: 'Timetable' }, { key: 'exams', label: 'Hall tickets & seats' }]} />
      {id && tab === 'fees' && <ClassFees sectionId={id} />}
      {id && tab === 'tt' && <ClassTimetable sectionId={id} />}
      {tab === 'exams' && <ClassExams sectionId={id} />}
    </div>
  )
}

function ClassFees({ sectionId }: { sectionId: number }) {
  const toast = useToast()
  const confirm = useConfirm()
  const q = useQuery({ queryKey: ['class-fees', sectionId], queryFn: () => api.get(`/api/class/fees?section_id=${sectionId}`) })
  const [filter, setFilter] = useState('')
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const d = q.data
  const rows = (d.rows as any[]).filter(r => !filter || r.status === filter)
  return <div className="space-y-4">
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      <Stat label="Paid in full" value={d.paid_count} tone="green" /><Stat label="Still owe" value={d.owing_count} tone={d.owing_count ? 'amber' : 'slate'} />
      <Stat label="Collected" value={inr(d.totals.paid)} /><Stat label="Due" value={inr(d.totals.due)} tone={d.totals.due ? 'red' : 'slate'} />
    </div>
    <Section title="Students" actions={<div className="flex flex-wrap gap-2">
      <select className="input w-36" value={filter} onChange={e => setFilter(e.target.value)}><option value="">Everyone</option><option>Paid</option><option>Due</option><option>Overdue</option></select>
      {d.owing_count > 0 && <button className="btn-primary btn-sm" onClick={async () => {
        if (!await confirm({ title: 'Send a fee reminder?', message: `Each family that still owes (${d.owing_count}) gets a reminder in their portal with their own amount. No SMS or WhatsApp is sent.` })) return
        try { const r = await api.post('/api/class/fees/remind', { section_id: sectionId }); toast('success', `Reminder sent to ${r.families_notified} families in their portal.`) } catch (e: any) { toast('error', e.message) }
      }}>Remind families who owe</button>}</div>}>
      <SimpleTable rows={rows} columns={[{ key: 'roll', label: 'Roll' }, { key: 'name', label: 'Student' }, { key: 'billed', label: 'Billed', render: r => inr(r.billed) },
        { key: 'paid', label: 'Paid', render: r => inr(r.paid) }, { key: 'due', label: 'Due', render: r => r.due ? <b className="text-red-600 dark:text-red-400">{inr(r.due)}</b> : '—' },
        { key: 'status', label: 'Status', render: r => <Badge value={r.status.toLowerCase()} /> }, { key: 'next_due', label: 'Next due', render: r => r.next_due ? fmtDate(r.next_due) : '' }]} />
    </Section>
  </div>
}

function ClassTimetable({ sectionId }: { sectionId: number }) {
  const q = useQuery({ queryKey: ['class-tt', sectionId], queryFn: () => api.get(`/api/class/timetable?section_id=${sectionId}`) })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const d = q.data
  return <div className="card overflow-x-auto p-0"><table className="min-w-full text-xs">
    <thead><tr className="bg-slate-50 dark:bg-slate-800"><th className="p-2 text-left">Day</th>{d.periods.map((p: any) => <th key={p.id} className="p-2 text-left font-medium">{p.is_break ? 'Break' : `P${p.number}`}<div className="font-normal text-slate-500">{p.start}</div></th>)}</tr></thead>
    <tbody>{d.days.map((day: any) => <tr key={day.day} className="border-t border-slate-100 dark:border-slate-700"><td className="p-2 font-semibold">{day.day}</td>
      {day.slots.map((s: any, i: number) => <td key={i} className="p-2 align-top">{d.periods[i].is_break ? <span className="text-slate-400">—</span> : s ? <><div className="font-medium">{s.subject}</div><div className="text-slate-500">{s.teacher}</div></> : <span className="text-slate-400">Free</span>}</td>)}</tr>)}</tbody>
  </table></div>
}

function ExamPapers({ papers }: { papers: any[] }) {
  return <div className="flex flex-wrap gap-2 text-xs">{papers.map((p: any, i: number) => <span key={i} className="rounded bg-slate-100 px-2 py-1 dark:bg-slate-700">{p.date ? fmtDate(p.date) : ''} {p.subject}{p.start ? ` · ${p.start}` : ''}</span>)}</div>
}

function ClassExams({ sectionId }: { sectionId: number | null }) {
  const q = useQuery({ queryKey: ['class-exams'], queryFn: () => api.get('/api/class/exams') })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const rows = (q.data.exams as any[]).filter(e => !sectionId || e.section_id === sectionId)
  if (!rows.length) return <div className="card"><Empty title="No coming exams with a timetable" hint="Hall tickets show here once the exam timetable is set." /></div>
  return <div className="space-y-4">{rows.map(e => <Section key={`${e.exam_id}-${e.section_id}`} title={`${e.exam} · ${e.section}`}
    actions={<button className="btn-primary btn-sm" onClick={() => download(`/api/class/exams/${e.exam_id}/hall-ticket?section_id=${e.section_id}`, `hall-tickets-${e.section}.pdf`, true)}>Print hall tickets</button>}>
    <ExamPapers papers={e.papers} />
    {e.seats.length ? <SimpleTable rows={e.seats} columns={[{ key: 'roll', label: 'Roll' }, { key: 'name', label: 'Student' }, { key: 'room', label: 'Room' }, { key: 'seat', label: 'Seat' }]} /> :
      <p className="text-sm text-slate-500">Seats are shown once the office sets the exam rooms.</p>}
  </Section>)}</div>
}

// Families: hall tickets and seats.
export function FamilyExamsPage() {
  const q = useQuery({ queryKey: ['class-exams'], queryFn: () => api.get('/api/class/exams') })
  return <div className="space-y-4">
    <PageHeader title="Hall tickets & exam seats" subtitle="Download the hall ticket and see the exam room and seat." />
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : !q.data.exams.length ? <div className="card"><Empty title="No coming exams yet" hint="Hall tickets show here once the exam timetable is set." /></div> :
      q.data.exams.map((e: any) => <Section key={`${e.exam_id}-${e.student_id}`} title={`${e.exam} · ${e.student}`}
        actions={<button className="btn-primary btn-sm" onClick={() => download(`/api/class/exams/${e.exam_id}/hall-ticket?student_id=${e.student_id}`, `hall-ticket-${e.student}.pdf`, true)}>Download hall ticket</button>}>
        <div className="text-sm">{e.room ? <>Room <b>{e.room}</b>, seat <b>{e.seat}</b></> : <span className="text-slate-500">The exam room and seat are shown once the office sets them.</span>}</div>
        <ExamPapers papers={e.papers} />
      </Section>)}
  </div>
}

// ═════════════ Discipline notes ═════════════
const CATEGORIES = ['Late coming', 'Homework not done', 'Uniform', 'Behaviour in class', 'Fighting', 'Mobile phone', 'Absent without leave', 'Good conduct', 'Other']

export function DisciplinePage() {
  const toast = useToast()
  const confirm = useConfirm()
  const staff = useStaff()
  const { user } = useAuth()
  const q = useQuery({ queryKey: ['discipline'], queryFn: () => api.get('/api/class/discipline') })
  const kids = useQuery({ queryKey: ['class-students'], queryFn: () => api.get('/api/class/discipline/students'), enabled: staff })
  const [form, setForm] = useState<any>(null)
  const [search, setSearch] = useState('')
  const rows = ((q.data || []) as any[]).filter(r => !search || `${r.student} ${r.section} ${r.category}`.toLowerCase().includes(search.toLowerCase()))
  const students = (kids.data || []) as any[]
  return <div className="space-y-4">
    <PageHeader title="Discipline notes" subtitle={staff ? 'Notes on your students. Parents see each note in their portal straight away.' : 'Notes from the teachers about your child.'}
      actions={staff && students.length > 0 && <button className="btn-primary" onClick={() => setForm({ student_id: '', category: CATEGORIES[0], description: '', action_taken: '', on_date: today() })}>+ Add a note</button>} />
    {staff && <input className="input max-w-xs" placeholder="Search student, class or kind" value={search} onChange={e => setSearch(e.target.value)} />}
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : rows.length === 0 ? <div className="card"><Empty title="No discipline notes" /></div> :
      <div className="card divide-y divide-slate-100 dark:divide-slate-700">{rows.map(r => <div key={r.id} className="space-y-1 p-3 text-sm">
        <div className="flex flex-wrap items-center gap-2"><b>{r.student}</b><span className="text-slate-500">{r.section}</span><Badge value={r.category} /><span className="ml-auto text-xs text-slate-500">{fmtDate(r.date)} · {r.by}</span></div>
        <div>{r.description}</div>
        {r.action_taken && <div className="text-slate-600 dark:text-slate-300">Action taken: {r.action_taken}</div>}
        {staff && (r.by === user?.full_name || user?.roles.some(x => LEADERS.includes(x))) && <button className="text-xs text-red-600" onClick={async () => { if (await confirm({ title: 'Remove this note?', message: 'Parents will no longer see it.', danger: true })) { await api.del(`/api/class/discipline/${r.id}`); q.refetch() } }}>Remove</button>}
      </div>)}</div>}
    <Modal open={!!form} title="Add a discipline note" onClose={() => setForm(null)}>
      {form && <div className="space-y-3">
        <Field label="Student" required><select className="input" value={form.student_id} onChange={e => setForm({ ...form, student_id: e.target.value })}><option value="">Choose…</option>{students.map(s => <option key={s.id} value={s.id}>{s.name} · {s.section}</option>)}</select></Field>
        <div className="grid grid-cols-2 gap-2"><Field label="Kind"><select className="input" value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}>{CATEGORIES.map(c => <option key={c}>{c}</option>)}</select></Field>
          <Field label="Date"><input type="date" className="input" max={today()} value={form.on_date} onChange={e => setForm({ ...form, on_date: e.target.value })} /></Field></div>
        <Field label="What happened" required><textarea className="input" rows={3} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} /></Field>
        <Field label="Action taken (optional)"><input className="input" value={form.action_taken} onChange={e => setForm({ ...form, action_taken: e.target.value })} /></Field>
        <p className="text-xs text-slate-500">The parents see this note in their portal as soon as you save it.</p>
        <div className="flex justify-end"><button className="btn-primary" disabled={!form.student_id || form.description.trim().length < 3} onClick={async () => {
          try { await api.post('/api/class/discipline', { ...form, student_id: Number(form.student_id) }); toast('success', 'Note saved. The parents can see it now.'); setForm(null); q.refetch() } catch (e: any) { toast('error', e.message) }
        }}>Save note</button></div>
      </div>}
    </Modal>
  </div>
}

// ═════════════ Parent-teacher meeting requests ═════════════
export function MeetingRequestsPage() {
  const toast = useToast()
  const confirm = useConfirm()
  const staff = useStaff()
  const q = useQuery({ queryKey: ['meet-req'], queryFn: () => api.get('/api/class/meeting-requests') })
  const teachers = useQuery({ queryKey: ['meet-req-teachers'], queryFn: () => api.get('/api/class/meeting-requests/teachers'), enabled: !staff })
  const kids = useQuery({ queryKey: ['class-students'], queryFn: () => api.get('/api/class/discipline/students'), enabled: staff })
  const [form, setForm] = useState<any>(null)
  const [ans, setAns] = useState<any>(null)
  const rows = (q.data || []) as any[]
  const open = rows.filter(r => r.status === 'requested' || r.status === 'accepted')
  const past = rows.filter(r => !(r.status === 'requested' || r.status === 'accepted'))
  const fam = (teachers.data || []) as any[]
  const send = async () => {
    try {
      await api.post('/api/class/meeting-requests', { student_id: Number(form.student_id), staff_id: form.staff_id ? Number(form.staff_id) : null, reason: form.reason, mode: form.mode, proposed_at: withIst(form.at) })
      toast('success', staff ? 'Request sent to the parents in their portal.' : 'Request sent to the teacher.'); setForm(null); q.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  const answer = async (r: any, action: string, extra: any = {}) => {
    try { await api.post(`/api/class/meeting-requests/${r.id}/answer`, { action, ...extra }); setAns(null); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  const Row = ({ r }: { r: any }) => <div className="space-y-1 py-3 text-sm">
    <div className="flex flex-wrap items-center gap-2"><b>{r.student}</b><span className="text-slate-500">{r.section} · {r.teacher}</span><Badge value={r.status} />{r.mode === 'video' && <Badge value="video" />}</div>
    <div>{r.from === 'teacher' ? 'Teacher asked' : 'Parent asked'}: {r.reason}</div>
    {(r.scheduled_at || r.proposed_at) && <div className="text-slate-600 dark:text-slate-300">{r.scheduled_at ? `Fixed for ${when(r.scheduled_at)}` : `Suggested time: ${when(r.proposed_at)}`}</div>}
    {r.note && <div className="text-xs text-slate-500">Note: {r.note}</div>}
    <div className="flex flex-wrap gap-3 pt-1">
      {r.to_answer && <><button className="btn-primary btn-sm" onClick={() => r.proposed_at ? answer(r, 'accept') : setAns({ r, action: 'accept', at: '', note: '' })}>Accept</button>
        <button className="text-brand-600" onClick={() => setAns({ r, action: 'suggest', at: '', note: '' })}>Suggest another time</button>
        <button className="text-red-600" onClick={() => setAns({ r, action: 'decline', at: '', note: '' })}>Decline</button></>}
      {r.join_url && <a className="btn-primary btn-sm" href={r.join_url} target="_blank" rel="noopener noreferrer">🎥 Join video meeting</a>}
      {r.status === 'accepted' && staff && <button className="text-brand-600" onClick={() => answer(r, 'done')}>Mark done</button>}
      {(r.status === 'requested' || r.status === 'accepted') && !r.to_answer && <button className="text-red-600" onClick={async () => { if (await confirm({ title: 'Cancel this meeting request?', message: 'The other side is told in their portal.', danger: true })) answer(r, 'cancel') }}>Cancel</button>}
    </div>
  </div>
  return <div className="space-y-4">
    <PageHeader title="Meeting requests" subtitle={staff ? 'Ask a parent to meet, or answer a parent who asked to meet you, in person or by video in the portal.' : "Ask your child's class teacher or a subject teacher to meet, in person or by video in the portal."}
      actions={<button className="btn-primary" onClick={() => setForm({ student_id: '', staff_id: '', reason: '', mode: 'in_person', at: '' })}>+ Ask for a meeting</button>} />
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <>
      <Section title={`Open (${open.length})`}>{open.length ? <div className="divide-y divide-slate-100 dark:divide-slate-700">{open.map(r => <Row key={r.id} r={r} />)}</div> : <p className="text-sm text-slate-500">No open requests.</p>}</Section>
      {past.length > 0 && <Section title="Earlier"><div className="divide-y divide-slate-100 dark:divide-slate-700">{past.slice(0, 30).map(r => <Row key={r.id} r={r} />)}</div></Section>}
    </>}
    <Modal open={!!form} title="Ask for a meeting" onClose={() => setForm(null)}>
      {form && <div className="space-y-3">
        {staff ? <Field label="Student's parents" required><select className="input" value={form.student_id} onChange={e => setForm({ ...form, student_id: e.target.value })}><option value="">Choose…</option>{((kids.data || []) as any[]).map(s => <option key={s.id} value={s.id}>{s.name} · {s.section}</option>)}</select></Field> : <>
          <Field label="Child" required><select className="input" value={form.student_id} onChange={e => setForm({ ...form, student_id: e.target.value, staff_id: '' })}><option value="">Choose…</option>{fam.map(k => <option key={k.student_id} value={k.student_id}>{k.name} · {k.section}</option>)}</select></Field>
          {form.student_id && <Field label="Teacher" required><select className="input" value={form.staff_id} onChange={e => setForm({ ...form, staff_id: e.target.value })}><option value="">Choose…</option>{(fam.find(k => String(k.student_id) === String(form.student_id))?.teachers || []).map((t: any) => <option key={t.staff_id} value={t.staff_id}>{t.name} · {t.role}</option>)}</select></Field>}</>}
        <Field label="What about" required><textarea className="input" rows={3} value={form.reason} onChange={e => setForm({ ...form, reason: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="How"><select className="input" value={form.mode} onChange={e => setForm({ ...form, mode: e.target.value })}><option value="in_person">At school</option><option value="video">Video in the portal</option></select></Field>
          <Field label="Suggested time (optional)"><input type="datetime-local" className="input" min={nowLocal()} value={form.at} onChange={e => setForm({ ...form, at: e.target.value })} /></Field>
        </div>
        <div className="flex justify-end"><button className="btn-primary" disabled={!form.student_id || (!staff && !form.staff_id) || form.reason.trim().length < 3} onClick={send}>Send request</button></div>
      </div>}
    </Modal>
    <Modal open={!!ans} title={ans?.action === 'decline' ? 'Decline the request' : ans?.action === 'suggest' ? 'Suggest another time' : 'Pick the meeting time'} onClose={() => setAns(null)}>
      {ans && <div className="space-y-3">
        {ans.action !== 'decline' && <Field label="Time" required><input type="datetime-local" className="input" min={nowLocal()} value={ans.at} onChange={e => setAns({ ...ans, at: e.target.value })} /></Field>}
        <Field label="Note (optional)"><input className="input" value={ans.note} onChange={e => setAns({ ...ans, note: e.target.value })} /></Field>
        <div className="flex justify-end"><button className="btn-primary" disabled={ans.action !== 'decline' && !ans.at} onClick={() => answer(ans.r, ans.action, { at: withIst(ans.at), note: ans.note })}>Send</button></div>
      </div>}
    </Modal>
  </div>
}

// ═════════════ Live sessions ═════════════
export function SessionsPage() {
  const toast = useToast()
  const confirm = useConfirm()
  const { user, hasRole } = useAuth()
  const q = useQuery({ queryKey: ['class-sessions'], queryFn: () => api.get('/api/class/sessions'), refetchInterval: 20000 })
  const [doubt, setDoubt] = useState<any>(null)
  const [sched, setSched] = useState<any>(null)
  const [log, setLog] = useState<any>(null)
  const sessions = (q.data?.sessions || []) as any[]
  const live = sessions.filter(s => s.status === 'live')
  const groups = useMemo(() => ({
    waiting: sessions.filter(s => s.status === 'requested'),
    coming: sessions.filter(s => s.status === 'scheduled'),
    past: sessions.filter(s => ['ended', 'declined', 'cancelled'].includes(s.status)),
  }), [sessions])
  const go = async (s: any, path: 'start' | 'join') => {
    const w = window.open('', '_blank')
    try { const r = await api.post(`/api/class/sessions/${s.id}/${path}`); const url = joinLink(r.join_url, user?.full_name); if (w) w.location.href = url; else window.location.href = url; q.refetch() } catch (e: any) { w?.close(); toast('error', e.message) }
  }
  const startClass = async (sid: number) => {
    const w = window.open('', '_blank')
    try { const r = await api.post('/api/class/sessions/class', { section_id: sid }); const url = joinLink(r.join_url, user?.full_name); if (w) w.location.href = url; else window.location.href = url; toast('success', 'Meeting started. The parents of your class see a Join button now.'); q.refetch() } catch (e: any) { w?.close(); toast('error', e.message) }
  }
  const Row = ({ s }: { s: any }) => <div className="space-y-1 py-3 text-sm">
    <div className="flex flex-wrap items-center gap-2"><b>{s.kind === 'class' ? s.title : `Doubt: ${s.subject}`}</b><span className="text-slate-500">{s.section} · {s.teacher}{s.student ? ` · asked by ${s.student}` : ''}</span><Badge value={s.status} />{s.open_to_section && <Badge value="open to class" />}</div>
    {s.doubt && <div className="text-slate-600 dark:text-slate-300">“{s.doubt}”</div>}
    {s.scheduled_at && <div>{when(s.scheduled_at)} · {s.minutes} min</div>}
    {s.note && <div className="text-xs text-slate-500">Note: {s.note}</div>}
    <div className="flex flex-wrap gap-3 pt-1">
      {s.access === 'host' && s.status === 'requested' && <><button className="btn-primary btn-sm" onClick={() => setSched({ s, at: '', minutes: 30, open_to_section: false, note: '' })}>Set a time</button>
        <button className="text-red-600" onClick={async () => { const note = prompt('Reason for saying no (the student sees it)') ?? ''; await api.post(`/api/class/sessions/${s.id}/decline`, { note }); q.refetch() }}>Say no</button></>}
      {s.access === 'host' && s.status === 'scheduled' && <button className="btn-primary btn-sm" onClick={() => go(s, 'start')}>Start now</button>}
      {s.status === 'live' && s.access !== 'host' && <button className="btn-primary btn-sm" onClick={() => go(s, 'join')}>🎥 Join</button>}
      {s.status === 'live' && s.access === 'host' && <><button className="btn-primary btn-sm" onClick={() => go(s, 'start')}>Rejoin</button>
        <button className="text-red-600" onClick={async () => { if (await confirm({ title: 'End this session?', message: 'The room closes for everyone.', danger: true })) { await api.post(`/api/class/sessions/${s.id}/end`); q.refetch() } }}>End</button></>}
      {s.status === 'live' && s.access === 'watch' && <button className="text-red-600" onClick={async () => { if (await confirm({ title: 'End this session?', message: 'The room closes for everyone.', danger: true })) { await api.post(`/api/class/sessions/${s.id}/end`); q.refetch() } }}>End</button>}
      {s.log && <button className="text-brand-600" onClick={() => setLog(s)}>Who joined ({s.joined})</button>}
    </div>
  </div>
  const classSecs = (q.data?.class_sections || []) as any[]
  const subjects = (q.data?.doubt_subjects || []) as any[]
  return <div className="space-y-4">
    <PageHeader title="Live sessions" subtitle={hasRole('student') ? 'Ask a teacher for a doubt-clearing video session. Teachers hold them in their free periods or on holidays, and your parents can see and join.' :
      hasRole('parent') ? "Your child's class meetings and doubt sessions. Tap Join when one is live." : 'Video meetings with the parents of your class, and doubt sessions your students ask for. Every join is logged.'}
      actions={<div className="flex flex-wrap gap-2">
        {classSecs.map(c => <button key={c.section_id} className="btn-primary btn-sm" onClick={async () => { if (await confirm({ title: `Start a meeting with ${c.section} parents now?`, message: 'Every parent of the class gets a Join button in their portal.' })) startClass(c.section_id) }}>🎥 Meet {c.section} parents now</button>)}
        {subjects.length > 0 && <button className="btn-primary btn-sm" onClick={() => setDoubt({ subject_id: subjects[0].subject_id, doubt: '' })}>+ Ask a doubt</button>}
      </div>} />
    {live.filter(s => s.access === 'join').map(s => <div key={s.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-red-600 p-3 text-white">
      <span className="font-semibold">🔴 Live now: {s.kind === 'class' ? s.title : `${s.subject} doubt session`} with {s.teacher}</span>
      <button className="ml-auto rounded bg-white px-3 py-1 font-semibold text-red-700" onClick={() => go(s, 'join')}>Join</button></div>)}
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : sessions.length === 0 ? <div className="card"><Empty title="No sessions yet" /></div> : <>
      {live.length > 0 && <Section title="Live now"><div className="divide-y divide-slate-100 dark:divide-slate-700">{live.map(s => <Row key={s.id} s={s} />)}</div></Section>}
      {groups.waiting.length > 0 && <Section title="Asked, waiting for a time"><div className="divide-y divide-slate-100 dark:divide-slate-700">{groups.waiting.map(s => <Row key={s.id} s={s} />)}</div></Section>}
      {groups.coming.length > 0 && <Section title="Coming up"><div className="divide-y divide-slate-100 dark:divide-slate-700">{groups.coming.map(s => <Row key={s.id} s={s} />)}</div></Section>}
      {groups.past.length > 0 && <Section title="Earlier"><div className="divide-y divide-slate-100 dark:divide-slate-700">{groups.past.slice(0, 30).map(s => <Row key={s.id} s={s} />)}</div></Section>}
    </>}
    <Modal open={!!doubt} title="Ask a doubt" onClose={() => setDoubt(null)}>
      {doubt && <div className="space-y-3">
        <Field label="Subject"><select className="input" value={doubt.subject_id} onChange={e => setDoubt({ ...doubt, subject_id: Number(e.target.value) })}>{subjects.map(s => <option key={s.subject_id} value={s.subject_id}>{s.subject} · {s.teacher}</option>)}</select></Field>
        <Field label="Your doubt" required><textarea className="input" rows={4} value={doubt.doubt} onChange={e => setDoubt({ ...doubt, doubt: e.target.value })} /></Field>
        <p className="text-xs text-slate-500">The teacher picks a time in a free period or on a holiday. Your parents can see the request and join.</p>
        <div className="flex justify-end"><button className="btn-primary" disabled={doubt.doubt.trim().length < 5} onClick={async () => {
          try { await api.post('/api/class/sessions/doubt', doubt); toast('success', 'Sent to the teacher.'); setDoubt(null); q.refetch() } catch (e: any) { toast('error', e.message) }
        }}>Send</button></div>
      </div>}
    </Modal>
    <Modal open={!!sched} title="Set a time for the doubt session" onClose={() => setSched(null)}>
      {sched && <div className="space-y-3">
        <Field label="When" required hint="Only in your free periods on school days, or on a holiday"><input type="datetime-local" className="input" min={nowLocal()} value={sched.at} onChange={e => setSched({ ...sched, at: e.target.value })} /></Field>
        <Field label="Minutes"><input type="number" min={10} max={90} className="input" value={sched.minutes} onChange={e => setSched({ ...sched, minutes: Number(e.target.value) })} /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={sched.open_to_section} onChange={e => setSched({ ...sched, open_to_section: e.target.checked })} /> Let the whole class join (they get a notice)</label>
        <Field label="Note (optional)"><input className="input" value={sched.note} onChange={e => setSched({ ...sched, note: e.target.value })} /></Field>
        <div className="flex justify-end"><button className="btn-primary" disabled={!sched.at} onClick={async () => {
          try { await api.post(`/api/class/sessions/${sched.s.id}/schedule`, { at: withIst(sched.at), minutes: sched.minutes, open_to_section: sched.open_to_section, note: sched.note }); toast('success', 'Time set. The student and their parents have been told.'); setSched(null); q.refetch() } catch (e: any) { toast('error', e.message) }
        }}>Save</button></div>
      </div>}
    </Modal>
    <Modal open={!!log} title="Who joined" onClose={() => setLog(null)}>
      {log && <SimpleTable rows={log.log} empty="No one has joined yet" columns={[{ key: 'name', label: 'Name' }, { key: 'role', label: 'As' }, { key: 'at', label: 'Joined', render: r => fmtDateTime(r.at) }]} />}
    </Modal>
  </div>
}

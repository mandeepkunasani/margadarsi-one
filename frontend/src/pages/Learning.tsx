// Online tests, parent-teacher meetings, health records, lesson plans, results insights, the feedback box and database copies.
import { YearPicker, useYear } from '../components/YearPicker'
import { useQuery } from '@tanstack/react-query'
import { ReactNode, useEffect, useMemo, useState } from 'react'
import { api, download, fmtDate, fmtDateTime, qs, today } from '../api'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { Badge, Empty, ErrorBox, Field, Modal, PageHeader, SimpleTable, Spinner, Stat, Tabs, useConfirm, useToast } from '../components/ui'
import { useChild } from './Portal'
import { ProctorGate, useProctor } from './Proctor'

const LEADERS = ['super_admin', 'chairman', 'director', 'principal']

function useIsFamily() {
  const { hasRole } = useAuth()
  const staffRole = useAuth().user?.roles.some(r => r !== 'parent' && r !== 'student')
  return !staffRole && hasRole('parent', 'student')
}

/** The family member whose work to show: the parent's chosen child, or the student themself. */
function useKid() {
  const { hasRole } = useAuth()
  const { childId, setChildId, children } = useChild() as any
  const me = useQuery({ queryKey: ['dash', 'student'], queryFn: () => api.get('/api/dashboard/student'), enabled: hasRole('student') && !hasRole('parent') })
  if (hasRole('parent')) return { id: childId as number | undefined, kids: (children || []) as any[], setChildId }
  return { id: me.data?.student?.id as number | undefined, kids: [] as any[], setChildId: () => {} }
}

function KidPicker() {
  const { id, kids, setChildId } = useKid()
  if (kids.length < 2) return null
  return <div className="flex flex-wrap gap-2">{kids.map((c: any) => <button key={c.id} onClick={() => setChildId(c.id)}
    className={`rounded-full px-4 py-1.5 text-sm font-medium ${c.id === id ? 'bg-brand-700 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 dark:bg-slate-800 dark:text-slate-200'}`}>{c.name}</button>)}</div>
}

/** Classes and subjects this person can set work for: a teacher's own, or every class for school leaders. */
function useTeachOptions() {
  const { hasRole } = useAuth()
  const iit = hasRole('iit_admin') && !hasRole(...LEADERS)
  const leader = hasRole(...LEADERS) || iit  // the IIT admin sets tests for the IIT sections (the server only lists those)
  const t = useQuery({ queryKey: ['dash', 'teacher'], queryFn: () => api.get('/api/dashboard/teacher'), enabled: !leader && hasRole('teacher') })
  const secs = useQuery({ queryKey: ['all-sections'], queryFn: () => api.get('/api/academics/sections?academic_year_id=current&page_size=500'), enabled: leader })
  const subs = useQuery({ queryKey: ['all-subjects'], queryFn: () => api.get('/api/academics/subjects?page_size=500'), enabled: leader })
  return useMemo(() => {
    if (leader) {
      const S = (secs.data?.items || []) as any[]
      const U = ((subs.data?.items || []) as any[]).filter(u => !iit || /iit/i.test(`${u.code} ${u.name}`))
      const pairs: { section_id: number; section: string; subject_id: number; subject: string; grade_id: number }[] = []
      for (const s of S) for (const u of U) if ((u.grade_ids || []).includes(s.grade_id)) pairs.push({ section_id: s.id, section: s.label, subject_id: u.id, subject: u.name, grade_id: s.grade_id })
      return { pairs, sections: S.map(s => ({ id: s.id, label: s.label, grade_id: s.grade_id })), loading: secs.isLoading || subs.isLoading }
    }
    const C = ((t.data?.classes || []) as any[]).filter(c => c.subject_id)
    const sec = new Map<number, any>()
    for (const c of t.data?.classes || []) sec.set(c.section_id, { id: c.section_id, label: c.section, grade_id: c.grade_id })
    return { pairs: C.map(c => ({ section_id: c.section_id, section: c.section, subject_id: c.subject_id, subject: c.subject, grade_id: c.grade_id })), sections: [...sec.values()], loading: t.isLoading }
  }, [leader, iit, t.data, secs.data, subs.data, t.isLoading, secs.isLoading, subs.isLoading])
}

const pairKey = (p: { section_id: number; subject_id: number }) => `${p.section_id}:${p.subject_id}`

function Bar({ value, tone }: { value: number | null | undefined; tone?: string }) {
  const v = value ?? 0
  const c = tone || (v < 40 ? 'bg-red-500' : v < 60 ? 'bg-amber-500' : 'bg-emerald-500')
  return <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-700"><div className={`h-full ${c} transition-all`} style={{ width: `${Math.max(0, Math.min(100, v))}%` }} /></div>
}

function Section({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  return <div className="card space-y-3 p-4"><div className="flex items-center justify-between gap-2"><h3 className="font-semibold text-slate-800 dark:text-slate-100">{title}</h3>{actions}</div>{children}</div>
}

// ═════════════ Online tests ═════════════
type Q = { text: string; options: string[]; answer: number; topic: string; marks: number }
const blankQ = (): Q => ({ text: '', options: ['', '', '', ''], answer: 0, topic: '', marks: 1 })

export function TestsPage() {
  const family = useIsFamily()
  return family ? <FamilyTests /> : <StaffTests />
}

function StaffTests() {
  const opts = useTeachOptions()
  const toast = useToast()
  const confirm = useConfirm()
  const yr = useYear()
  const q = useQuery({ queryKey: ['quizzes', yr.year], queryFn: () => api.get('/api/learn/quizzes' + qs({ year_id: yr.year || undefined })), enabled: yr.ready })
  const [edit, setEdit] = useState<any>(null)
  const [results, setResults] = useState<number | null>(null)
  const open = async (id?: number) => {
    if (!id) return setEdit({ title: '', pair: opts.pairs[0] ? pairKey(opts.pairs[0]) : '', instructions: '', opens_on: today(), due_on: '', minutes: '', status: 'draft', show_answers: true, proctored: true, all_sections: true, questions: [blankQ()] })
    const d = await api.get(`/api/learn/quizzes/${id}`)
    setEdit({ id, title: d.title, pair: pairKey(d), instructions: d.instructions || '', opens_on: d.opens_on || '', due_on: d.due_on || '', minutes: d.minutes || '', status: d.status,
      show_answers: d.show_answers, proctored: d.proctored !== false, all_sections: (d.sections || 1) > 1, attempts: d.attempts, questions: d.items.map((x: any) => ({ text: x.text, options: [...x.options, '', '', ''].slice(0, Math.max(4, x.options.length)), answer: x.answer, topic: x.topic, marks: x.marks })) })
  }
  const save = async (status?: string) => {
    const [section_id, subject_id] = String(edit.pair).split(':').map(Number)
    if (!section_id) return toast('error', 'Choose the class and subject')
    const body = { title: edit.title, section_id, subject_id, instructions: edit.instructions, opens_on: edit.opens_on || null, due_on: edit.due_on || null,
      minutes: edit.minutes ? Number(edit.minutes) : null, status: status || edit.status, show_answers: edit.show_answers, proctored: !!edit.proctored, all_sections: !!edit.all_sections,
      questions: edit.questions.filter((x: Q) => x.text.trim()).map((x: Q) => {
        const kept = x.options.map((o, i) => ({ o: o.trim(), i })).filter(r => r.o)
        return { text: x.text, options: kept.map(r => r.o), answer: Math.max(0, kept.findIndex(r => r.i === x.answer)), topic: x.topic, marks: Number(x.marks) || 1 }
      }) }
    try {
      edit.id ? await api.put(`/api/learn/quizzes/${edit.id}`, body) : await api.post('/api/learn/quizzes', body)
      toast('success', body.status === 'open' ? 'Test is open. Students and parents can see it now.' : 'Test saved'); setEdit(null); q.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  const setQ = (i: number, patch: Partial<Q>) => setEdit({ ...edit, questions: edit.questions.map((x: Q, j: number) => j === i ? { ...x, ...patch } : x) })
  const rows = (q.data || []) as any[]
  return (
    <div className="space-y-4">
      <PageHeader title="Online tests" subtitle="Set quick multiple-choice tests. The app marks them and shows which topics each child finds hard."
        actions={<><YearPicker y={yr} />{opts.pairs.length > 0 && <button className="btn-primary" onClick={() => open()}>+ New test</button>}</>} />
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : rows.length === 0 ? <div className="card"><Empty title="No tests yet" hint={opts.pairs.length ? 'Tap "New test" to set the first one.' : 'Tests can be set by the teacher of a class and subject.'} /></div> :
        <div className="card"><SimpleTable rows={rows} columns={[
          { key: 'title', label: 'Test', render: r => <div><div className="font-medium">{r.title}</div><div className="text-xs text-slate-500">{r.subject} · {r.section}{r.teacher ? ` · ${r.teacher}` : ''}</div></div> },
          { key: 'status', label: 'Status', render: r => <Badge value={r.status} /> },
          { key: 'questions', label: 'Questions', render: r => `${r.questions} (${r.total} marks)` },
          { key: 'due_on', label: 'Last day', render: r => r.due_on ? fmtDate(r.due_on) : '–' },
          { key: 'attempts', label: 'Taken by' },
          { key: 'a', label: '', render: r => <div className="flex flex-wrap gap-2 text-sm">
            {r.proctored && r.status !== 'draft' && <Link className="font-medium text-red-600" to={`/tests/${r.id}/watch`}>● Watch live</Link>}
            <button className="text-brand-600" onClick={() => setResults(r.id)}>Results</button>
            <button className="text-brand-600" onClick={() => open(r.id)}>Edit</button>
            {r.status === 'draft' && <button className="text-emerald-700" onClick={async () => { try { const d = await api.get(`/api/learn/quizzes/${r.id}`); await api.put(`/api/learn/quizzes/${r.id}`, { ...d, questions: d.items, status: 'open' }); toast('success', 'Test is open'); q.refetch() } catch (e: any) { toast('error', e.message) } }}>Open</button>}
            {r.status === 'open' && <button className="text-amber-700" onClick={async () => { const d = await api.get(`/api/learn/quizzes/${r.id}`); await api.put(`/api/learn/quizzes/${r.id}`, { ...d, questions: d.items, status: 'closed' }); q.refetch() }}>Close</button>}
            {r.status !== 'draft' && <button className="text-red-600" onClick={async () => { const reason = window.prompt(`Cancel "${r.title}" for the whole class? Answers given so far are kept aside. Reason:`); if (!reason) return; try { const x = await api.post(`/api/learn/quizzes/${r.id}/cancel`, { reason }); toast('success', `Cancelled. ${x.attempts_set_aside} answers kept aside. Use “Hold again” to re-conduct.`); q.refetch() } catch (e: any) { toast('error', e.message) } }}>Cancel test</button>}
            {r.status === 'draft' && r.questions > 0 && <button className="text-emerald-700" onClick={async () => { const due = window.prompt('Hold this test again. Last day (YYYY-MM-DD), or leave empty:', ''); if (due === null) return; try { await api.post(`/api/learn/quizzes/${r.id}/reconduct`, { due_on: due || null }); toast('success', 'Test is open again. Students and parents are told.'); q.refetch() } catch (e: any) { toast('error', e.message) } }}>Hold again</button>}
            <button className="text-red-600" onClick={async () => { if (await confirm({ title: 'Remove test', message: `Remove "${r.title}"? Scores already given stay in the records.`, danger: true })) { await api.del(`/api/learn/quizzes/${r.id}`); q.refetch() } }}>Remove</button>
          </div> },
        ]} /></div>}
      <Modal open={!!edit} title={edit?.id ? 'Edit test' : 'New test'} onClose={() => setEdit(null)} wide>
        {edit && <div className="space-y-3">
          {edit.attempts > 0 && <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">{edit.attempts} students have taken this test, so you can fix wording but not add questions or change answers.</div>}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Test name" required><input className="input" value={edit.title} onChange={e => setEdit({ ...edit, title: e.target.value })} placeholder="e.g. Fractions quick check" /></Field>
            <Field label="Class and subject" required><select className="input" value={edit.pair} disabled={edit.attempts > 0} onChange={e => setEdit({ ...edit, pair: e.target.value })}>
              {opts.pairs.map(p => <option key={pairKey(p)} value={pairKey(p)}>{p.section} · {p.subject}</option>)}</select></Field>
            <Field label="Opens on"><input type="date" className="input" value={edit.opens_on} onChange={e => setEdit({ ...edit, opens_on: e.target.value })} /></Field>
            <Field label="Last day"><input type="date" className="input" value={edit.due_on} onChange={e => setEdit({ ...edit, due_on: e.target.value })} /></Field>
            <Field label="Time allowed (minutes)" hint="Leave empty for no limit"><input type="number" min={1} className="input" value={edit.minutes} onChange={e => setEdit({ ...edit, minutes: e.target.value })} /></Field>
            <label className="flex items-center gap-2 pt-6 text-sm"><input type="checkbox" checked={edit.show_answers} onChange={e => setEdit({ ...edit, show_answers: e.target.checked })} /> Show the right answers after they finish</label>
            <label className="flex items-start gap-2 text-sm sm:col-span-2"><input type="checkbox" className="mt-1" checked={!!edit.all_sections} disabled={edit.attempts > 0} onChange={e => setEdit({ ...edit, all_sections: e.target.checked })} />
              <span>Same test for every section of this class (one test; each teacher sees only the sections they teach, administrators see all)</span></label>
            <label className="flex items-start gap-2 text-sm sm:col-span-2"><input type="checkbox" className="mt-1" checked={!!edit.proctored} onChange={e => setEdit({ ...edit, proctored: e.target.checked })} />
              <span>Watch students while they write: they must allow their webcam and share their screen, and teachers see them live (needs a laptop or desktop).</span></label>
          </div>
          <Field label="Instructions"><textarea className="input" rows={2} value={edit.instructions} onChange={e => setEdit({ ...edit, instructions: e.target.value })} /></Field>
          <div className="space-y-3">
            {edit.questions.map((x: Q, i: number) => (
              <div key={i} className="rounded-xl border border-slate-200 p-3 dark:border-slate-700">
                <div className="mb-2 flex items-center justify-between"><b className="text-sm">Question {i + 1}</b>
                  {!edit.attempts && edit.questions.length > 1 && <button className="text-xs text-red-600" onClick={() => setEdit({ ...edit, questions: edit.questions.filter((_: any, j: number) => j !== i) })}>Remove</button>}</div>
                <textarea className="input mb-2" rows={2} value={x.text} onChange={e => setQ(i, { text: e.target.value })} placeholder="Type the question" />
                <div className="grid gap-2 sm:grid-cols-2">
                  {x.options.map((o, k) => <label key={k} className={`flex items-center gap-2 rounded-lg p-1 ${x.answer === k ? 'bg-emerald-50 dark:bg-emerald-900/30' : ''}`}>
                    <input type="radio" name={`ans${i}`} checked={x.answer === k} disabled={edit.attempts > 0} onChange={() => setQ(i, { answer: k })} title="Correct answer" />
                    <input className="input" value={o} onChange={e => setQ(i, { options: x.options.map((y, m) => m === k ? e.target.value : y) })} placeholder={`Option ${String.fromCharCode(65 + k)}`} /></label>)}
                </div>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <input className="input" value={x.topic} onChange={e => setQ(i, { topic: e.target.value })} placeholder="Topic, e.g. Fractions" />
                  <input type="number" min={1} className="input" value={x.marks} onChange={e => setQ(i, { marks: Number(e.target.value) })} placeholder="Marks" />
                </div>
                <p className="mt-1 text-xs text-slate-500">Tick the circle beside the correct option.</p>
              </div>))}
            {!edit.attempts && <button className="btn-secondary" onClick={() => setEdit({ ...edit, questions: [...edit.questions, blankQ()] })}>+ Add question</button>}
          </div>
          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <button className="btn-secondary" onClick={() => save(edit.status === 'open' ? 'open' : 'draft')}>{edit.status === 'open' ? 'Save' : 'Save as draft'}</button>
            {edit.status !== 'open' && <button className="btn-primary" onClick={() => save('open')}>Save and open to class</button>}
          </div>
        </div>}
      </Modal>
      <ResultsModal id={results} onClose={() => setResults(null)} />
    </div>
  )
}

function ResultsModal({ id, onClose }: { id: number | null; onClose: () => void }) {
  const q = useQuery({ queryKey: ['quiz-results', id], queryFn: () => api.get(`/api/learn/quizzes/${id}/results`), enabled: !!id })
  const d = q.data
  const done = (d?.students || []).filter((s: any) => s.score !== null)
  const avg = done.length ? Math.round(done.reduce((a: number, s: any) => a + s.percent, 0) / done.length) : null
  return <Modal open={!!id} title={d ? `Results: ${d.quiz.title}` : 'Results'} onClose={onClose} wide>
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : d && <div className="space-y-4">
      <div className="grid grid-cols-3 gap-3"><Stat label="Taken" value={`${done.length} of ${d.students.length}`} /><Stat label="Class average" value={avg === null ? '–' : `${avg}%`} tone="green" /><Stat label="Marks" value={d.total} tone="slate" /></div>
      {d.topics.length > 0 && <Section title="Topics, hardest first">{d.topics.map((t: any) => <div key={t.topic} className="space-y-1"><div className="flex justify-between text-sm"><span>{t.topic}</span><b>{t.percent ?? '–'}%</b></div><Bar value={t.percent} /></div>)}</Section>}
      <SimpleTable rows={d.students} columns={[{ key: 'section', label: 'Section' }, { key: 'roll', label: 'Roll' }, { key: 'name', label: 'Student' },
        { key: 'score', label: 'Score', render: r => r.score === null ? <span className="text-slate-400">Not taken</span> : `${r.score} / ${d.total}` },
        { key: 'percent', label: '%', render: r => r.percent === null ? '' : <span className={r.percent < 40 ? 'font-semibold text-red-600' : ''}>{r.percent}%</span> }]} />
      <Section title="Each question">{d.questions.map((x: any) => <div key={x.number} className="text-sm"><div className="flex justify-between gap-2"><span>{x.number}. {x.text}</span><span className="shrink-0 text-slate-500">{x.right}/{x.of} right</span></div><Bar value={x.of ? 100 * x.right / x.of : 0} /></div>)}</Section>
    </div>}
  </Modal>
}

function FamilyTests() {
  const kid = useKid()
  const toast = useToast()
  const confirm = useConfirm()
  const list = useQuery({ queryKey: ['quizzes', 'family'], queryFn: () => api.get('/api/learn/quizzes') })
  const weak = useQuery({ queryKey: ['weak', kid.id], queryFn: () => api.get('/api/learn/weak-topics' + qs({ student_id: kid.id })), enabled: !!kid.id })
  const [take, setTake] = useState<any>(null)
  const [answers, setAnswers] = useState<Record<string, number>>({})
  const rows = ((list.data || []) as any[]).filter(q => (q.children || []).some((c: any) => c.student_id === kid.id))
  const start = async (id: number) => { setAnswers({}); setTake(await api.get(`/api/learn/quizzes/${id}` + qs({ student_id: kid.id }))) }
  const submit = async () => {
    const left = take.items.filter((x: any) => answers[x.id] === undefined).length
    if (!(await confirm({ title: 'Hand in the test?', message: left ? `${left} questions have no answer yet. You can take the test only once.` : 'You can take the test only once.' }))) return
    try { setTake(await api.post(`/api/learn/quizzes/${take.id}/attempt`, { student_id: kid.id, answers })); list.refetch(); weak.refetch(); toast('success', 'Test handed in') } catch (e: any) { toast('error', e.message) }
  }
  const isOpen = (r: any) => r.status === 'open' && (!r.opens_on || r.opens_on <= today()) && (!r.due_on || r.due_on >= today())
  return (
    <div className="space-y-4">
      <PageHeader title="Online tests" subtitle="Quick tests from the teachers. They're marked straight away, and the topics to practise show below." />
      <KidPicker />
      {list.isLoading ? <Spinner /> : list.error ? <ErrorBox error={list.error} /> : rows.length === 0 ? <div className="card"><Empty title="No tests yet" hint="Tests from the class teachers show here." /></div> :
        <div className="grid gap-3 sm:grid-cols-2">{rows.map(r => { const me = r.children.find((c: any) => c.student_id === kid.id); return (
          <div key={r.id} className="card space-y-2 p-4">
            <div className="flex items-start justify-between gap-2"><div><div className="font-semibold">{r.title}</div><div className="text-xs text-slate-500">{r.subject} · {r.questions} questions{r.minutes ? ` · ${r.minutes} min` : ''}</div></div>
              {me?.done ? <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-sm font-semibold text-emerald-800">{me.score}/{r.total}</span> : <Badge value={isOpen(r) ? 'open' : 'closed'} />}</div>
            {r.due_on && <div className="text-xs text-slate-500">Last day {fmtDate(r.due_on)}</div>}
            {me?.done ? <button className="btn-secondary w-full" onClick={() => start(r.id)}>See answers</button> : isOpen(r) ? <button className="btn-primary w-full" onClick={() => start(r.id)}>Start test</button> : null}
          </div>) })}</div>}
      {weak.data?.topics?.length > 0 && <Section title="Topics to practise">
        {weak.data.weak.length === 0 ? <p className="text-sm text-emerald-700">No weak topics so far. Every topic is at 60% or above.</p> : null}
        {weak.data.topics.slice(0, 12).map((t: any) => <div key={t.subject + t.topic} className="space-y-1"><div className="flex justify-between text-sm"><span>{t.topic} <span className="text-xs text-slate-500">({t.subject})</span></span><b className={t.weak ? 'text-red-600' : ''}>{t.percent}%</b></div><Bar value={t.percent} /></div>)}
      </Section>}
      <Modal open={!!take} title={take?.title || ''} onClose={() => setTake(null)} wide>
        {take && <TakeBody take={take} kidId={kid.id} answers={answers} setAnswers={setAnswers} onSubmit={submit} />}
      </Modal>
    </div>
  )
}

function TakeBody({ take, kidId, answers, setAnswers, onSubmit }: { take: any; kidId?: number; answers: Record<string, number>; setAnswers: (a: Record<string, number>) => void; onSubmit: () => Promise<void> }) {
  const watched = !!take.proctored && !take.attempt
  const pr = useProctor(take.id, kidId, watched)
  useEffect(() => { if (take.attempt) pr.stopAll() }, [take.attempt])
  const blocked = watched && (!pr.sid || !pr.ready || !!pr.stopped)
  return <div className="space-y-4">
    {take.attempt && <div className="rounded-xl bg-emerald-50 p-3 text-center dark:bg-emerald-900/30"><div className="text-3xl font-bold text-emerald-700">{take.attempt.score} / {take.attempt.total}</div><div className="text-sm text-slate-600">Handed in {fmtDateTime(take.attempt.submitted_at)}</div></div>}
    {watched && (blocked ? <ProctorGate p={pr} /> : <div className="flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700"><span className="animate-pulse">●</span> Camera and screen are shared with your teachers. Stay on this page until you hand in.
      <video ref={pr.camV} className="ml-auto h-12 w-16 rounded object-cover" playsInline /><video ref={pr.scrV} className="hidden" playsInline /></div>)}
    {!blocked && <>
      {take.instructions && !take.attempt && <p className="text-sm text-slate-600">{take.instructions}</p>}
      {take.items.map((x: any) => (
        <div key={x.id} className="rounded-xl border border-slate-200 p-3 dark:border-slate-700">
          <div className="mb-2 text-sm font-medium">{x.number}. {x.text} <span className="text-xs text-slate-400">({x.marks} mark{x.marks > 1 ? 's' : ''})</span></div>
          <div className="space-y-1.5">{x.options.map((o: string, k: number) => {
            const chosen = take.attempt ? x.chosen === k : answers[x.id] === k
            const right = x.answer !== undefined && x.answer === k
            const cls = take.attempt ? (right ? 'bg-emerald-50 ring-emerald-400 dark:bg-emerald-900/30' : chosen ? 'bg-red-50 ring-red-300 dark:bg-red-900/30' : 'ring-slate-200 dark:ring-slate-700') : chosen ? 'bg-brand-50 ring-brand-500 dark:bg-brand-900/30' : 'ring-slate-200 dark:ring-slate-700'
            return <button key={k} disabled={!!take.attempt} onClick={() => setAnswers({ ...answers, [x.id]: k })} className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm ring-1 ${cls}`}>
              <span className="font-semibold">{String.fromCharCode(65 + k)}.</span> {o}{take.attempt && right && <span className="ml-auto text-emerald-700">✓</span>}{take.attempt && chosen && !right && <span className="ml-auto text-red-600">✗</span>}</button>
          })}</div>
        </div>))}
      {!take.attempt && <div className="flex justify-end"><button className="btn-primary" onClick={onSubmit}>Hand in</button></div>}
    </>}
  </div>
}

// ═════════════ Parent-teacher meetings ═════════════
export function StaffMeetingsPage() {
  const toast = useToast()
  const confirm = useConfirm()
  const opts = useTeachOptions()
  const q = useQuery({ queryKey: ['ptm'], queryFn: () => api.get('/api/learn/ptm') })
  const [form, setForm] = useState<any>(null)
  const [note, setNote] = useState<any>(null)
  const slots = (q.data?.slots || []) as any[]
  const byDay = useMemo(() => { const m = new Map<string, any[]>(); for (const s of slots) m.set(s.on_date, [...(m.get(s.on_date) || []), s]); return [...m.entries()] }, [slots])
  const make = async () => {
    try { const r = await api.post('/api/learn/ptm/slots', { ...form, minutes: Number(form.minutes), section_id: form.section_id ? Number(form.section_id) : null }); toast('success', `${r.made} meeting times added. Parents can book them now.`); setForm(null); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  return (
    <div className="space-y-4">
      <PageHeader title="Parent meetings" subtitle="Offer short meeting times. Parents of your class book one from their login, and you see who's coming."
        actions={<button className="btn-primary" onClick={() => setForm({ on_date: today(), start_time: '15:15', end_time: '16:15', minutes: 10, place: '', section_id: '' })}>+ Offer times</button>} />
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : byDay.length === 0 ? <div className="card"><Empty title="No meeting times yet" hint='Tap "Offer times" to add a block of 10-minute slots.' /></div> :
        byDay.map(([day, rows]) => <Section key={day} title={new Date(day + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })} actions={<span className="text-xs text-slate-500">{rows.filter(r => r.status === 'booked').length} booked of {rows.length}</span>}>
          <div className="divide-y divide-slate-100 dark:divide-slate-700">{rows.map(s => <div key={s.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
            <span className="w-28 font-mono">{s.start_time}–{s.end_time}</span>
            <span className="min-w-0 flex-1">{s.status === 'open' ? <span className="text-slate-400">Free</span> : <><b>{s.student}</b>{s.topic && <span className="text-slate-500"> · {s.topic}</span>}{s.teacher_note && <div className="text-xs text-slate-500">Note: {s.teacher_note}</div>}</>}
              <span className="block text-xs text-slate-400">{s.teacher}{s.section ? ` · ${s.section}` : ''}{s.place ? ` · ${s.place}` : ''}</span></span>
            <Badge value={s.status} />
            {s.status === 'booked' && <button className="text-brand-600" onClick={() => setNote({ id: s.id, teacher_note: s.teacher_note || '' })}>Mark done</button>}
            {s.status !== 'done' && <button className="text-red-600" onClick={async () => { if (await confirm({ title: 'Cancel this time?', message: s.status === 'booked' ? 'The parent is told in their portal and can book another time.' : 'This free time is taken off the list.', danger: true })) { await api.post(`/api/learn/ptm/${s.id}/cancel`); q.refetch() } }}>Cancel</button>}
          </div>)}</div>
        </Section>)}
      <Modal open={!!form} title="Offer meeting times" onClose={() => setForm(null)}>
        {form && <div className="space-y-3">
          <Field label="Date"><input type="date" className="input" min={today()} value={form.on_date} onChange={e => setForm({ ...form, on_date: e.target.value })} /></Field>
          <div className="grid grid-cols-3 gap-2">
            <Field label="From"><input type="time" className="input" value={form.start_time} onChange={e => setForm({ ...form, start_time: e.target.value })} /></Field>
            <Field label="To"><input type="time" className="input" value={form.end_time} onChange={e => setForm({ ...form, end_time: e.target.value })} /></Field>
            <Field label="Minutes each"><input type="number" min={5} max={60} className="input" value={form.minutes} onChange={e => setForm({ ...form, minutes: e.target.value })} /></Field>
          </div>
          {opts.sections.length > 1 && <Field label="Class" hint="Leave as your own class"><select className="input" value={form.section_id} onChange={e => setForm({ ...form, section_id: e.target.value })}><option value="">My class</option>{opts.sections.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</select></Field>}
          <Field label="Place"><input className="input" value={form.place} onChange={e => setForm({ ...form, place: e.target.value })} placeholder="e.g. Class 7A room" /></Field>
          <div className="flex justify-end"><button className="btn-primary" onClick={make}>Add times</button></div>
        </div>}
      </Modal>
      <Modal open={!!note} title="Meeting done" onClose={() => setNote(null)}>
        {note && <div className="space-y-3"><Field label="Note for the school record (optional)"><textarea className="input" rows={3} value={note.teacher_note} onChange={e => setNote({ ...note, teacher_note: e.target.value })} /></Field>
          <div className="flex justify-end"><button className="btn-primary" onClick={async () => { await api.patch(`/api/learn/ptm/${note.id}`, { status: 'done', teacher_note: note.teacher_note }); setNote(null); q.refetch() }}>Save</button></div></div>}
      </Modal>
    </div>
  )
}

export function ParentMeetingPage() {
  const toast = useToast()
  const confirm = useConfirm()
  const q = useQuery({ queryKey: ['ptm', 'family'], queryFn: () => api.get('/api/learn/ptm') })
  const [book, setBook] = useState<any>(null)
  const kids = (q.data?.children || []) as any[]
  const slots = (q.data?.slots || []) as any[]
  const mine = slots.filter(s => s.status === 'booked' || s.status === 'done')
  return (
    <div className="space-y-4">
      <PageHeader title="Meet the class teacher" subtitle="Book a short meeting with your child's class teacher at a time they've offered." />
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <>
        {mine.length > 0 && <Section title="Your meetings">{mine.map(s => <div key={s.id} className="flex flex-wrap items-center gap-2 text-sm">
          <b>{fmtDate(s.on_date)} {s.start_time}</b><span>with {s.teacher}</span><span className="text-slate-500">about {s.student}{s.place ? ` · ${s.place}` : ''}</span><Badge value={s.status} />
          {s.status === 'booked' && <button className="text-red-600" onClick={async () => { if (await confirm({ title: 'Cancel your meeting?', message: 'The teacher is told, and the time becomes free again.', danger: true })) { await api.post(`/api/learn/ptm/${s.id}/cancel`); q.refetch() } }}>Cancel</button>}
        </div>)}</Section>}
        {kids.map(k => { const free = slots.filter(s => s.status === 'open' && s.teacher === k.class_teacher); return (
          <Section key={k.student_id} title={`${k.name} · ${k.section}`} actions={<span className="text-xs text-slate-500">Class teacher: {k.class_teacher || 'not set'}</span>}>
            {free.length === 0 ? <p className="text-sm text-slate-500">No free times offered right now. The teacher's next times will show here.</p> :
              <div className="flex flex-wrap gap-2">{free.map(s => <button key={s.id} className="rounded-lg px-3 py-2 text-sm ring-1 ring-slate-200 hover:bg-brand-50 dark:ring-slate-700" onClick={() => setBook({ slot: s, student_id: k.student_id, name: k.name, topic: '' })}>
                <div className="font-medium">{new Date(s.on_date + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })}</div><div className="font-mono text-xs">{s.start_time}</div></button>)}</div>}
          </Section>) })}
        {kids.length === 0 && <div className="card"><Empty title="No child linked to this login" /></div>}
      </>}
      <Modal open={!!book} title="Book this meeting" onClose={() => setBook(null)}>
        {book && <div className="space-y-3">
          <p className="text-sm">{fmtDate(book.slot.on_date)} at <b>{book.slot.start_time}</b> with {book.slot.teacher}, about {book.name}.{book.slot.place ? ` Place: ${book.slot.place}.` : ''}</p>
          <Field label="What would you like to talk about? (optional)"><input className="input" value={book.topic} onChange={e => setBook({ ...book, topic: e.target.value })} /></Field>
          <div className="flex justify-end"><button className="btn-primary" onClick={async () => { try { await api.post(`/api/learn/ptm/${book.slot.id}/book`, { student_id: book.student_id, topic: book.topic }); toast('success', 'Meeting booked. The teacher has been told.'); setBook(null); q.refetch() } catch (e: any) { toast('error', e.message); q.refetch() } }}>Book</button></div>
        </div>}
      </Modal>
    </div>
  )
}

// ═════════════ Health records ═════════════
const blankHealth = () => ({ on_date: today(), height_cm: '', weight_kg: '', eye_left: '', eye_right: '', blood_group: '', allergies: '', notes: '' })

function HealthRecords({ d, onChange }: { d: any; onChange: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [form, setForm] = useState<any>(null)
  const save = async () => {
    const body = { ...form, height_cm: form.height_cm === '' ? null : Number(form.height_cm), weight_kg: form.weight_kg === '' ? null : Number(form.weight_kg) }
    try { form.id ? await api.patch(`/api/learn/health/records/${form.id}`, body) : await api.post(`/api/learn/health/student/${d.student.id}`, body); toast('success', 'Health check saved'); setForm(null); onChange() } catch (e: any) { toast('error', e.message) }
  }
  const last = d.records[0]
  return <div className="space-y-3">
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <Stat label="Height" value={last?.height_cm ? `${last.height_cm} cm` : '–'} tone="slate" /><Stat label="Weight" value={last?.weight_kg ? `${last.weight_kg} kg` : '–'} tone="slate" />
      <Stat label="BMI" value={last?.bmi ?? '–'} tone="slate" /><Stat label="Blood group" value={d.student.blood_group || last?.blood_group || '–'} tone="red" />
    </div>
    {last?.allergies && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-900/30 dark:text-red-200"><b>Allergies:</b> {last.allergies}</div>}
    {d.can_edit && <button className="btn-primary" onClick={() => setForm(blankHealth())}>+ Record a health check</button>}
    <SimpleTable rows={d.records} empty="No health checks recorded yet" columns={[
      { key: 'on_date', label: 'Date', render: r => fmtDate(r.on_date) }, { key: 'height_cm', label: 'Height', render: r => r.height_cm ? `${r.height_cm} cm` : '' },
      { key: 'weight_kg', label: 'Weight', render: r => r.weight_kg ? `${r.weight_kg} kg` : '' }, { key: 'bmi', label: 'BMI' },
      { key: 'eye', label: 'Eyes (L / R)', render: r => r.eye_left || r.eye_right ? `${r.eye_left || '–'} / ${r.eye_right || '–'}` : '' },
      { key: 'notes', label: 'Notes', render: r => [r.allergies && `Allergies: ${r.allergies}`, r.notes].filter(Boolean).join('. ') },
      ...(d.can_edit ? [{ key: 'a', label: '', render: (r: any) => <div className="flex gap-2 text-sm"><button className="text-brand-600" onClick={() => setForm({ ...r, height_cm: r.height_cm ?? '', weight_kg: r.weight_kg ?? '' })}>Edit</button>
        <button className="text-red-600" onClick={async () => { if (await confirm({ title: 'Remove this check?', message: 'It comes off the child\'s record.', danger: true })) { await api.del(`/api/learn/health/records/${r.id}`); onChange() } }}>Remove</button></div> }] : []),
    ]} />
    <Modal open={!!form} title={form?.id ? 'Edit health check' : `Health check: ${d.student.name}`} onClose={() => setForm(null)}>
      {form && <div className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Date"><input type="date" className="input" value={form.on_date} onChange={e => setForm({ ...form, on_date: e.target.value })} /></Field>
          <Field label="Blood group"><select className="input" data-native="1" value={form.blood_group} onChange={e => setForm({ ...form, blood_group: e.target.value })}><option value="">–</option>{['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'].map(b => <option key={b}>{b}</option>)}</select></Field>
          <Field label="Height (cm)"><input type="number" step="0.1" className="input" value={form.height_cm} onChange={e => setForm({ ...form, height_cm: e.target.value })} /></Field>
          <Field label="Weight (kg)"><input type="number" step="0.1" className="input" value={form.weight_kg} onChange={e => setForm({ ...form, weight_kg: e.target.value })} /></Field>
          <Field label="Left eye"><input className="input" value={form.eye_left} onChange={e => setForm({ ...form, eye_left: e.target.value })} placeholder="e.g. 6/6" /></Field>
          <Field label="Right eye"><input className="input" value={form.eye_right} onChange={e => setForm({ ...form, eye_right: e.target.value })} placeholder="e.g. 6/9" /></Field>
        </div>
        <Field label="Allergies"><input className="input" value={form.allergies} onChange={e => setForm({ ...form, allergies: e.target.value })} /></Field>
        <Field label="Notes"><textarea className="input" rows={2} value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} /></Field>
        <div className="flex justify-end"><button className="btn-primary" onClick={save}>Save</button></div>
      </div>}
    </Modal>
  </div>
}

export function HealthPage() {
  const { hasRole } = useAuth()
  const family = useIsFamily()
  if (family) return <ParentHealth />
  return <StaffHealth admin={hasRole('super_admin', 'principal', 'nurse')} />
}

function ParentHealth() {
  const q = useQuery({ queryKey: ['health-mine'], queryFn: () => api.get('/api/learn/health/mine') })
  return <div className="space-y-4"><PageHeader title="Health records" subtitle="Height, weight, eye checks, blood group and allergies from the school's health checks. Only you, the class teacher, the headmaster and the admin see these." />
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : (q.data || []).length === 0 ? <div className="card"><Empty title="No child linked to this login" /></div> :
      q.data.map((d: any) => <Section key={d.student.id} title={`${d.student.name} · ${d.student.section}`}><HealthRecords d={d} onChange={q.refetch} /></Section>)}</div>
}

function StaffHealth({ admin }: { admin: boolean }) {
  const secs = useQuery({ queryKey: ['health-secs'], queryFn: () => api.get('/api/learn/health/sections') })
  const [sec, setSec] = useState<number | undefined>()
  const [kid, setKid] = useState<number | null>(null)
  useEffect(() => { if (!sec && secs.data?.length) setSec(secs.data[0].id) }, [secs.data, sec])
  const list = useQuery({ queryKey: ['health-sec', sec], queryFn: () => api.get(`/api/learn/health/section/${sec}`), enabled: !!sec })
  const one = useQuery({ queryKey: ['health-kid', kid], queryFn: () => api.get(`/api/learn/health/student/${kid}`), enabled: !!kid })
  return <div className="space-y-4">
    <PageHeader title="Health records" subtitle={admin ? 'Every class. Records are private to the class teacher, the headmaster, the admin and the parents.' : 'Your class. Records are private to you, the headmaster, the admin and the parents.'} />
    {secs.isLoading ? <Spinner /> : secs.error ? <ErrorBox error={secs.error} /> : !secs.data.length ? <div className="card"><Empty title="Health records are kept by class teachers" hint="You aren't a class teacher of any class." /></div> : <>
      <select className="input w-auto" value={sec || ''} onChange={e => setSec(Number(e.target.value))}>{secs.data.map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
      <div className="card">{list.isLoading ? <Spinner /> : list.error ? <ErrorBox error={list.error} /> : <SimpleTable rows={list.data || []} columns={[
        { key: 'roll', label: 'Roll' }, { key: 'name', label: 'Student', render: r => <button className="font-medium text-brand-700" onClick={() => setKid(r.student_id)}>{r.name}</button> },
        { key: 'blood_group', label: 'Blood' }, { key: 'h', label: 'Height / weight', render: r => r.last ? `${r.last.height_cm ?? '–'} cm · ${r.last.weight_kg ?? '–'} kg` : '' },
        { key: 'bmi', label: 'BMI', render: r => r.last?.bmi ?? '' }, { key: 'd', label: 'Last check', render: r => r.last ? fmtDate(r.last.on_date) : <span className="text-slate-400">None yet</span> },
        { key: 'al', label: 'Allergies', render: r => r.last?.allergies ? <span className="text-red-700">{r.last.allergies}</span> : '' }]} />}</div>
    </>}
    <Modal open={!!kid} title={one.data ? `${one.data.student.name} · ${one.data.student.section}` : 'Health record'} onClose={() => { setKid(null); list.refetch() }} wide>
      {one.isLoading ? <Spinner /> : one.error ? <ErrorBox error={one.error} /> : one.data && <HealthRecords d={one.data} onChange={() => { one.refetch(); list.refetch() }} />}
    </Modal>
  </div>
}

// ═════════════ Lesson plans and syllabus ═════════════
const monday = (d: string) => { const x = new Date(d + 'T00:00:00'); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x.toLocaleDateString('en-CA') }

export function LessonPlansPage() {
  const { hasRole } = useAuth()
  const reviewer = hasRole('super_admin', 'principal')
  const opts = useTeachOptions()
  const [tab, setTab] = useState(reviewer ? 'review' : 'mine')
  const tabs = [...(reviewer ? [{ key: 'review', label: 'To review' }] : []), { key: 'mine', label: reviewer ? 'All plans' : 'My plans' }, { key: 'syllabus', label: 'Syllabus' }, { key: 'progress', label: 'Progress' }]
  return <div className="space-y-4">
    <PageHeader title="Lesson plans" subtitle="Teachers write a plan for each week. The headmaster approves it, and approved units count as covered in the syllabus." />
    <Tabs tabs={tabs} value={tab} onChange={setTab} />
    {tab === 'review' && <PlanList status="submitted" reviewer />}
    {tab === 'mine' && <MyPlans opts={opts} reviewer={reviewer} />}
    {tab === 'syllabus' && <SyllabusEditor opts={opts} />}
    {tab === 'progress' && <Progress opts={opts} />}
  </div>
}

function PlanCard({ p, reviewer, onChange, onEdit }: { p: any; reviewer?: boolean; onChange: () => void; onEdit?: () => void }) {
  const toast = useToast()
  const [note, setNote] = useState('')
  const act = async (action: string) => { try { await api.post(`/api/learn/lesson-plans/${p.id}/review`, { action, note }); toast('success', action === 'approve' ? 'Plan approved' : 'Plan returned to the teacher'); onChange() } catch (e: any) { toast('error', e.message) } }
  return <div className="card space-y-2 p-4">
    <div className="flex flex-wrap items-start justify-between gap-2"><div><div className="font-semibold">{p.subject} · {p.section}</div><div className="text-xs text-slate-500">Week of {fmtDate(p.week_start)}{p.teacher ? ` · ${p.teacher}` : ''}</div></div><Badge value={p.status} /></div>
    {p.units?.length > 0 && <div className="flex flex-wrap gap-1">{p.units.map((u: string) => <span key={u} className="rounded-full bg-brand-50 px-2 py-0.5 text-xs text-brand-800 dark:bg-brand-900/40 dark:text-brand-100">{u}</span>)}</div>}
    <p className="whitespace-pre-line text-sm"><b>Topics:</b> {p.topics}</p>
    {p.objectives && <p className="whitespace-pre-line text-sm"><b>Aims:</b> {p.objectives}</p>}
    {p.activities && <p className="whitespace-pre-line text-sm"><b>Activities:</b> {p.activities}</p>}
    {p.homework && <p className="whitespace-pre-line text-sm"><b>Homework:</b> {p.homework}</p>}
    {p.review_note && <p className="rounded-lg bg-amber-50 p-2 text-sm text-amber-800 dark:bg-amber-900/30 dark:text-amber-100">{p.reviewer || 'Headmaster'}: {p.review_note}</p>}
    <div className="flex flex-wrap gap-2 pt-1">
      {onEdit && p.status !== 'approved' && <button className="btn-secondary" onClick={onEdit}>Edit</button>}
      {reviewer && p.status !== 'approved' && <><input className="input min-w-0 flex-1" value={note} onChange={e => setNote(e.target.value)} placeholder="Note to the teacher (needed to return)" />
        <button className="btn-primary" onClick={() => act('approve')}>Approve</button><button className="btn-secondary" onClick={() => act('return')}>Return</button></>}
      {reviewer && p.status === 'approved' && <button className="btn-secondary" onClick={() => { if (!note) setNote('Please update this plan'); act('return') }}>Return for changes</button>}
    </div>
  </div>
}

function PlanList({ status, reviewer }: { status?: string; reviewer?: boolean }) {
  const yr = useYear()
  const q = useQuery({ queryKey: ['plans', status, yr.year], queryFn: () => api.get('/api/learn/lesson-plans' + qs({ status, year_id: yr.year || undefined })), enabled: yr.ready })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  return <div><div className="mb-3"><YearPicker y={yr} /></div>
    {!q.data.length ? <div className="card"><Empty title={status === 'submitted' ? 'No plans waiting for review' : 'No plans yet'} /></div>
      : <div className="grid gap-3 lg:grid-cols-2">{q.data.map((p: any) => <PlanCard key={p.id} p={p} reviewer={reviewer} onChange={q.refetch} />)}</div>}</div>
}

function MyPlans({ opts, reviewer }: { opts: ReturnType<typeof useTeachOptions>; reviewer: boolean }) {
  const toast = useToast()
  const yr = useYear()
  const q = useQuery({ queryKey: ['plans', 'all', yr.year], queryFn: () => api.get('/api/learn/lesson-plans' + qs({ year_id: yr.year || undefined })), enabled: yr.ready })
  const [form, setForm] = useState<any>(null)
  const pair = form ? opts.pairs.find(p => pairKey(p) === form.pair) : undefined
  const units = useQuery({ queryKey: ['syllabus', pair?.grade_id, pair?.subject_id], queryFn: () => api.get('/api/learn/syllabus' + qs({ grade_id: pair!.grade_id, subject_id: pair!.subject_id })), enabled: !!pair?.grade_id })
  const start = (p?: any) => setForm(p ? { ...p, pair: pairKey(p), unit_ids: p.unit_ids || [] } : { pair: opts.pairs[0] ? pairKey(opts.pairs[0]) : '', week_start: monday(today()), unit_ids: [], topics: '', objectives: '', activities: '', homework: '' })
  const save = async (submit: boolean) => {
    if (!pair) return toast('error', 'Choose the class and subject')
    try { await api.post('/api/learn/lesson-plans', { section_id: pair.section_id, subject_id: pair.subject_id, week_start: form.week_start, unit_ids: form.unit_ids, topics: form.topics, objectives: form.objectives, activities: form.activities, homework: form.homework, submit })
      toast('success', submit ? 'Plan sent to the headmaster' : 'Plan saved'); setForm(null); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  return <div className="space-y-3">
    {opts.pairs.length > 0 && <button className="btn-primary" onClick={() => start()}>+ Plan a week</button>}
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : !q.data.length ? <div className="card"><Empty title="No plans yet" hint={opts.pairs.length ? 'Tap "Plan a week" to write this week\'s plan.' : undefined} /></div> :
      <div className="grid gap-3 lg:grid-cols-2">{q.data.map((p: any) => <PlanCard key={p.id} p={p} reviewer={reviewer} onChange={q.refetch} onEdit={opts.pairs.some(x => pairKey(x) === pairKey(p)) ? () => start(p) : undefined} />)}</div>}
    <Modal open={!!form} title="Weekly lesson plan" onClose={() => setForm(null)} wide>
      {form && <div className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Class and subject"><select className="input" value={form.pair} onChange={e => setForm({ ...form, pair: e.target.value, unit_ids: [] })}>{opts.pairs.map(p => <option key={pairKey(p)} value={pairKey(p)}>{p.section} · {p.subject}</option>)}</select></Field>
          <Field label="Week starting (Monday)"><input type="date" className="input" value={form.week_start} onChange={e => setForm({ ...form, week_start: monday(e.target.value) })} /></Field>
        </div>
        <Field label="Syllabus units this week" hint={units.data?.length ? 'Tick the units you will cover' : 'No syllabus units yet. Add them in the Syllabus tab.'}>
          <div className="flex flex-wrap gap-2">{(units.data || []).map((u: any) => { const on = form.unit_ids.includes(u.id); return <button key={u.id} type="button" onClick={() => setForm({ ...form, unit_ids: on ? form.unit_ids.filter((x: number) => x !== u.id) : [...form.unit_ids, u.id] })}
            className={`rounded-full px-3 py-1 text-xs ring-1 ${on ? 'bg-brand-700 text-white ring-brand-700' : 'ring-slate-300 dark:ring-slate-600'}`}>{u.number}. {u.title}</button> })}</div></Field>
        <Field label="What you'll teach" required><textarea className="input" rows={3} value={form.topics} onChange={e => setForm({ ...form, topics: e.target.value })} /></Field>
        <Field label="Aims"><textarea className="input" rows={2} value={form.objectives} onChange={e => setForm({ ...form, objectives: e.target.value })} /></Field>
        <Field label="Activities"><textarea className="input" rows={2} value={form.activities} onChange={e => setForm({ ...form, activities: e.target.value })} /></Field>
        <Field label="Homework"><textarea className="input" rows={2} value={form.homework} onChange={e => setForm({ ...form, homework: e.target.value })} /></Field>
        <div className="flex justify-end gap-2"><button className="btn-secondary" onClick={() => save(false)}>Save draft</button><button className="btn-primary" onClick={() => save(true)}>Send to headmaster</button></div>
      </div>}
    </Modal>
  </div>
}

function SyllabusEditor({ opts }: { opts: ReturnType<typeof useTeachOptions> }) {
  const toast = useToast()
  const confirm = useConfirm()
  const choices = useMemo(() => { const m = new Map<string, any>(); for (const p of opts.pairs) if (p.grade_id) m.set(`${p.grade_id}:${p.subject_id}`, { key: `${p.grade_id}:${p.subject_id}`, label: `${p.section.replace(/\s*[A-Z]$/, '').replace(/-?[A-Z]$/, '')} · ${p.subject}`, grade_id: p.grade_id, subject_id: p.subject_id }); return [...m.values()].sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true })) }, [opts.pairs])
  const [pick, setPick] = useState('')
  const cur = choices.find(c => c.key === pick) || choices[0]
  const q = useQuery({ queryKey: ['syllabus', cur?.grade_id, cur?.subject_id], queryFn: () => api.get('/api/learn/syllabus' + qs({ grade_id: cur.grade_id, subject_id: cur.subject_id })), enabled: !!cur })
  const [text, setText] = useState('')
  if (!choices.length) return <div className="card"><Empty title="The syllabus is kept by subject teachers" /></div>
  return <div className="space-y-3">
    <select className="input w-auto" value={cur?.key} onChange={e => setPick(e.target.value)}>{choices.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}</select>
    <Section title="Units">
      {q.isLoading ? <Spinner /> : (q.data || []).length === 0 ? <p className="text-sm text-slate-500">No units yet.</p> :
        <ol className="space-y-1">{q.data.map((u: any) => <li key={u.id} className="flex items-center justify-between gap-2 text-sm"><span>{u.number}. {u.title}</span>
          <button className="text-xs text-red-600" onClick={async () => { if (await confirm({ title: 'Remove unit?', message: u.title, danger: true })) { await api.del(`/api/learn/syllabus/${u.id}`); q.refetch() } }}>Remove</button></li>)}</ol>}
      <Field label="Add units" hint="One unit per line"><textarea className="input" rows={4} value={text} onChange={e => setText(e.target.value)} placeholder={'Number systems\nPolynomials\nLinear equations'} /></Field>
      <div className="flex justify-end"><button className="btn-primary" onClick={async () => { const titles = text.split('\n').map(s => s.trim()).filter(Boolean); if (!titles.length) return; try { await api.post('/api/learn/syllabus', { grade_id: cur.grade_id, subject_id: cur.subject_id, titles }); setText(''); q.refetch(); toast('success', `${titles.length} units added`) } catch (e: any) { toast('error', e.message) } }}>Add</button></div>
    </Section>
  </div>
}

function Progress({ opts }: { opts: ReturnType<typeof useTeachOptions> }) {
  const [sec, setSec] = useState<number | undefined>()
  const cur = sec || opts.sections[0]?.id
  const q = useQuery({ queryKey: ['progress', cur], queryFn: () => api.get(`/api/learn/syllabus-progress?section_id=${cur}`), enabled: !!cur })
  if (!opts.sections.length) return <div className="card"><Empty title="No classes to show" /></div>
  return <div className="space-y-3">
    <select className="input w-auto" value={cur} onChange={e => setSec(Number(e.target.value))}>{opts.sections.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <Section title={`Syllabus covered: ${q.data.section}`}>
      {q.data.subjects.map((s: any) => <div key={s.subject_id} className="space-y-1"><div className="flex justify-between text-sm"><span>{s.subject}</span><span className="text-slate-500">{s.units ? `${s.covered} of ${s.units} units${s.planned ? `, ${s.planned} planned` : ''}` : 'No units yet'}</span></div><Bar value={s.percent} tone="bg-brand-600" /></div>)}
    </Section>}
  </div>
}

// ═════════════ Results insights ═════════════
export function InsightsPage() {
  const [aid, setAid] = useState<number | undefined>()
  const [sec, setSec] = useState<number | undefined>()
  const q = useQuery({ queryKey: ['insights', aid, sec], queryFn: () => api.get('/api/learn/insights' + qs({ assessment_id: aid, section_id: sec })) })
  const d = q.data
  return <div className="space-y-4">
    <PageHeader title="Results insights" subtitle="Class and subject averages for each exam, and the students who need help: under 40%, or 15 points or more below their last exam." />
    {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : !d.exam ? <div className="card"><Empty title="No exam marks yet" /></div> : <>
      <div className="flex flex-wrap gap-2">
        <select className="input w-auto" value={d.exam.id} onChange={e => setAid(Number(e.target.value))}>{d.exams.map((e: any) => <option key={e.id} value={e.id}>{e.name}</option>)}</select>
        <select className="input w-auto" value={sec || ''} onChange={e => setSec(Number(e.target.value) || undefined)}><option value="">All classes</option>{d.sections.map((s: any) => <option key={s.section_id} value={s.section_id}>{s.section}</option>)}</select>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3"><Stat label="School average" value={d.overall === null ? '–' : `${d.overall}%`} tone="brand" /><Stat label="Need help" value={d.behind.length} tone="red" />{d.exam.previous && <Stat label="Compared with" value={d.exam.previous} tone="slate" />}</div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Class averages">{d.sections.map((s: any) => <div key={s.section_id} className="space-y-1"><div className="flex justify-between text-sm"><span>{s.section}</span><span><b>{s.average}%</b> <span className="text-xs text-slate-500">· {s.pass_rate}% passed</span></span></div><Bar value={s.average} /></div>)}</Section>
        <Section title="Subjects, weakest first">{d.subjects.map((s: any) => <div key={s.subject_id} className="space-y-1"><div className="flex justify-between text-sm"><span>{s.subject}</span><b>{s.average}%</b></div><Bar value={s.average} /></div>)}</Section>
      </div>
      <Section title="Students who need help">
        <SimpleTable rows={d.behind} empty="No one is falling behind in this exam" columns={[{ key: 'name', label: 'Student' }, { key: 'section', label: 'Class' },
          { key: 'percent', label: 'Now', render: r => <b className={r.percent < 40 ? 'text-red-600' : ''}>{r.percent}%</b> }, { key: 'previous', label: 'Before', render: r => r.previous === null ? '–' : `${r.previous}%` },
          { key: 'reason', label: 'Why' }, { key: 'weak_subjects', label: 'Weak subjects', render: r => r.weak_subjects.join(', ') }]} />
      </Section>
    </>}
  </div>
}

// ═════════════ Feedback box ═════════════
export function FeedbackPage() {
  const { hasRole } = useAuth()
  const leader = hasRole(...LEADERS)
  return <div className="space-y-4">
    <PageHeader title="Complaints and feedback" subtitle={leader ? 'Complaints, suggestions and praise from parents, students and staff. Write how each was resolved and close it; the sender sees your note.' : 'Send a complaint, a suggestion or a word of praise to the school. You can choose to stay anonymous.'} />
    {leader ? <AllFeedback /> : <SendFeedback />}
  </div>
}

function SendFeedback() {
  const toast = useToast()
  const mine = useQuery({ queryKey: ['feedback-mine'], queryFn: () => api.get('/api/learn/feedback/mine') })
  const blank = { kind: 'suggestion', category: 'General', subject: '', body: '', anonymous: false }
  const [f, setF] = useState<any>(blank)
  const send = async () => {
    try { await api.post('/api/learn/feedback', f); toast('success', f.anonymous ? 'Sent without your name' : 'Sent. You\'ll see the school\'s reply here.'); setF(blank); mine.refetch() } catch (e: any) { toast('error', e.message) }
  }
  return <div className="grid gap-4 lg:grid-cols-2">
    <Section title="Send feedback">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Type"><select className="input" data-native="1" value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })}><option value="suggestion">Suggestion</option><option value="complaint">Complaint</option><option value="praise">Praise</option></select></Field>
        <Field label="About"><select className="input" data-native="1" value={f.category} onChange={e => setF({ ...f, category: e.target.value })}>{['General', 'Teaching', 'Transport', 'Fees', 'Facilities', 'Safety', 'Food', 'Other'].map(c => <option key={c}>{c}</option>)}</select></Field>
      </div>
      <Field label="Subject" required><input className="input" value={f.subject} onChange={e => setF({ ...f, subject: e.target.value })} /></Field>
      <Field label="Details" required><textarea className="input" rows={5} value={f.body} onChange={e => setF({ ...f, body: e.target.value })} /></Field>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.anonymous} onChange={e => setF({ ...f, anonymous: e.target.checked })} /> Don't show my name</label>
      {f.anonymous && <p className="text-xs text-slate-500">The school won't see who sent it, so it can't reply to you and it won't show in your list below.</p>}
      <div className="flex justify-end"><button className="btn-primary" onClick={send}>Send</button></div>
    </Section>
    <Section title="What you've sent">
      {mine.isLoading ? <Spinner /> : (mine.data || []).length === 0 ? <p className="text-sm text-slate-500">Nothing yet.</p> :
        mine.data.map((x: any) => <div key={x.id} className="rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-700"><div className="flex justify-between gap-2"><b>{x.subject}</b><Badge value={x.status} /></div>
          <div className="text-xs text-slate-500">{x.kind} · {x.category} · {fmtDate(x.created_at)}</div>{x.response && <p className="mt-2 rounded-lg bg-brand-50 p-2 dark:bg-brand-900/30">School: {x.response}</p>}
          {x.status === 'closed' && x.close_reason && <p className="mt-2 rounded-lg bg-emerald-50 p-2 text-emerald-900 dark:bg-emerald-900/30 dark:text-emerald-100">Closed{x.closed_by_name ? ` by ${x.closed_by_name}` : ''}{x.closed_at ? ` on ${fmtDateTime(x.closed_at)}` : ''}. Reason: {x.close_reason}</p>}</div>)}
    </Section>
  </div>
}

function AllFeedback() {
  const toast = useToast()
  const [status, setStatus] = useState('')
  const q = useQuery({ queryKey: ['feedback-all', status], queryFn: () => api.get('/api/learn/feedback' + qs({ status: status || undefined })) })
  const [open, setOpen] = useState<any>(null)
  const [reason, setReason] = useState('')
  const done = (msg: string) => { toast('success', msg); setOpen(null); setReason(''); q.refetch() }
  const save = async (patch: any) => { try { await api.patch(`/api/learn/feedback/${open.id}`, patch); done('Updated') } catch (e: any) { toast('error', e.message) } }
  const close = async () => { try { await api.post(`/api/learn/feedback/${open.id}/close`, { reason }); done('Closed. The sender sees the reason.') } catch (e: any) { toast('error', e.message) } }
  const reopen = async () => { try { await api.post(`/api/learn/feedback/${open.id}/reopen`); done('Reopened') } catch (e: any) { toast('error', e.message) } }
  const c = q.data?.counts || {}
  return <div className="space-y-3">
    <div className="grid grid-cols-3 gap-3"><Stat label="Open" value={c.open || 0} tone="red" /><Stat label="Being looked at" value={c.in_progress || 0} tone="amber" /><Stat label="Closed" value={c.closed || 0} tone="green" /></div>
    <select className="input w-auto" data-native="1" value={status} onChange={e => setStatus(e.target.value)}><option value="">All</option><option value="open">Open</option><option value="in_progress">Being looked at</option><option value="closed">Closed</option></select>
    <div className="card">{q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <SimpleTable rows={q.data.items} empty="No feedback yet" columns={[
      { key: 'subject', label: 'Subject', render: r => <button className="text-left font-medium text-brand-700" onClick={() => { setOpen({ ...r }); setReason('') }}>{r.subject}</button> },
      { key: 'kind', label: 'Type', render: r => <Badge value={r.kind} /> }, { key: 'category', label: 'About' },
      { key: 'from', label: 'From', render: r => `${r.from_name || '–'} (${r.from_role})` }, { key: 'created_at', label: 'Sent', render: r => fmtDate(r.created_at) },
      { key: 'status', label: 'Status', render: r => <div><Badge value={r.status} />{r.status === 'closed' && r.closed_by_name && <div className="mt-0.5 text-[11px] text-slate-500">by {r.closed_by_name}{r.closed_at ? `, ${fmtDateTime(r.closed_at)}` : ''}</div>}</div> },
      { key: 'act', label: '', render: r => r.status === 'closed' ? null : <button className="btn-primary btn-sm" onClick={() => { setOpen({ ...r }); setReason('') }}>Close</button> }]} />}</div>
    <Modal open={!!open} title={open?.subject || ''} onClose={() => setOpen(null)}>
      {open && <div className="space-y-3">
        <div className="text-xs text-slate-500">{open.kind} · {open.category} · from {open.from_name} ({open.from_role}) · {fmtDateTime(open.created_at)}</div>
        <p className="whitespace-pre-line text-sm">{open.body}</p>
        {open.status === 'closed' ? <>
          <div className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900 dark:bg-emerald-900/30 dark:text-emerald-100">
            <b>Closed{open.closed_by_name ? ` by ${open.closed_by_name}` : ''}{open.closed_at ? ` on ${fmtDateTime(open.closed_at)}` : ''}</b><div className="mt-1 whitespace-pre-line">Reason: {open.close_reason || open.response || '–'}</div></div>
          <div className="flex justify-end"><button className="btn-ghost" onClick={reopen}>Reopen</button></div>
        </> : <>
          {!open.anonymous && <Field label="Reply to the sender (optional, they see it)"><textarea className="input" rows={2} value={open.response || ''} onChange={e => setOpen({ ...open, response: e.target.value })} /></Field>}
          <div className="flex justify-end"><button className="btn-secondary" onClick={() => save({ status: 'in_progress', response: open.response ?? '' })}>Mark being looked at</button></div>
          <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
            <Field label="Reason for closing" required hint={open.anonymous ? 'Sent anonymously, so the sender can\'t be told.' : 'The sender sees this, with your name and the time.'}>
              <textarea className="input" rows={3} value={reason} onChange={e => setReason(e.target.value)} placeholder="e.g. Spoke to the bus driver; the bus now leaves 10 minutes earlier." /></Field>
            <div className="mt-2 flex justify-end"><button className="btn-primary" disabled={reason.trim().length < 3} onClick={close}>Close it</button></div>
          </div>
        </>}
        {open.handled_by_name && open.status !== 'closed' && <p className="text-xs text-slate-500">Last handled by {open.handled_by_name}</p>}
      </div>}
    </Modal>
  </div>
}

// ═════════════ Database copies ═════════════
export function BackupsPage() {
  const toast = useToast()
  const q = useQuery({ queryKey: ['backups'], queryFn: () => api.get('/api/backups') })
  const [busy, setBusy] = useState(false)
  const size = (b: number) => b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.round(b / 1e3)} KB`
  return <div className="space-y-4">
    <PageHeader title="Database copies" subtitle="The app copies the whole database every night after 1 AM and keeps the last 7. Download one now and then and keep it on your computer or Google Drive, so a copy lives outside the server too."
      actions={<button className="btn-primary" disabled={busy} onClick={async () => { setBusy(true); try { await api.post('/api/backups'); toast('success', 'Copy made'); q.refetch() } catch (e: any) { toast('error', e.message) } finally { setBusy(false) } }}>{busy ? 'Copying…' : 'Back up now'}</button>} />
    <div className="card">{q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <SimpleTable rows={q.data} empty="No copies yet. The first nightly copy runs after 1 AM, or tap Back up now." columns={[
      { key: 'taken_at', label: 'Taken', render: r => fmtDateTime(r.taken_at) }, { key: 'kind', label: 'Kind', render: r => r.kind === 'nightly' ? 'Nightly' : `By ${r.taken_by}` },
      { key: 'rows', label: 'Records', render: r => `${r.rows.toLocaleString('en-IN')} in ${r.tables} tables` }, { key: 'size_bytes', label: 'Size', render: r => size(r.size_bytes) },
      { key: 'd', label: '', render: r => <button className="text-brand-600" onClick={() => download(`/api/backups/${r.id}/download`)}>Download</button> }]} />}</div>
    <p className="text-xs text-slate-500">To restore a copy into a new, empty database, follow docs/BACKUPS.md in the project's code.</p>
  </div>
}

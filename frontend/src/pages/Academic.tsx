import { useQuery, useQueryClient } from '@tanstack/react-query'
import { YearPicker, useYear } from '../components/YearPicker'
import { AchievementsWall } from './Extras'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, download, fmtDate, fmtDateTime, inr, qs, today } from '../api'
import { useAuth } from '../auth'
import ResourcePage, { RecordForm } from '../components/ResourcePage'
import { Badge, Card, Empty, ErrorBox, Field, Modal, PageHeader, SimpleTable, Spinner, Stat, Tabs, useConfirm, useToast } from '../components/ui'
import { RESOURCES } from '../resources'

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
const STATUS = [['present', 'P', 'bg-emerald-600'], ['absent', 'A', 'bg-red-600'], ['late', 'L', 'bg-amber-500'], ['half_day', 'H', 'bg-amber-400'], ['leave', 'Lv', 'bg-violet-500']] as const

export function useStructure() {
  return useQuery({ queryKey: ['structure'], queryFn: () => api.get('/api/academics/current'), staleTime: 300_000 })
}
function useMyClasses() {
  const { hasRole, can } = useAuth()
  const s = useStructure()
  const t = useQuery({ queryKey: ['dash', 'teacher'], queryFn: () => api.get('/api/dashboard/teacher'), enabled: hasRole('teacher') && !can('attendance:write') })
  if (can('attendance:read')) return { sections: s.data?.sections || [], classes: null as any, loading: s.isLoading }
  const secs = new Map<number, any>()
  t.data?.classes?.forEach((c: any) => secs.set(c.section_id, { id: c.section_id, label: c.section }))
  return { sections: [...secs.values()], classes: t.data?.classes || [], loading: t.isLoading }
}

export function AttendanceRegister() {
  const { sections } = useMyClasses()
  const [sec, setSec] = useState<number | ''>('')
  const [on, setOn] = useState(today())
  const [rows, setRows] = useState<any[]>([])
  const [reason, setReason] = useState('')
  const toast = useToast()
  useEffect(() => { if (!sec && sections.length) setSec(sections[0].id) }, [sections, sec])
  const q = useQuery({ queryKey: ['register', sec, on], queryFn: () => api.get('/api/attendance/register' + qs({ section_id: sec, on })), enabled: !!sec })
  useEffect(() => { if (q.data) setRows(q.data.rows.map((r: any) => ({ ...r, status: r.status || (r.on_leave ? 'leave' : 'present') }))) }, [q.data])
  const save = async () => {
    try {
      const r = await api.post('/api/attendance/mark', { section_id: sec, date: on, correction_reason: reason, records: rows.map(r => ({ student_id: r.student_id, status: r.status, remarks: r.remarks || '' })) })
      toast('success', `Saved · ${r.created} new · ${r.corrected} corrected · ${r.absence_alerts} parent alerts`); q.refetch(); setReason('')
    } catch (e: any) { toast('error', e.message) }
  }
  const counts = useMemo(() => Object.fromEntries(STATUS.map(([s]) => [s, rows.filter(r => r.status === s).length])), [rows])
  return (
    <div>
      <PageHeader title="Attendance register" subtitle="Parents of absent students are notified automatically."
        actions={<><select className="input w-44" value={sec} onChange={e => setSec(Number(e.target.value))} aria-label="Class">{sections.map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
          <input type="date" className="input w-40" value={on} max={today()} onChange={e => setOn(e.target.value)} aria-label="Date" /></>} />
      {!sections.length ? <div className="card"><Empty title="No classes assigned to you" /></div> : q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : (
        <div className="card">
          <div className="flex flex-wrap items-center gap-3 border-b p-3 text-sm">
            {q.data?.already_marked ? <Badge value="submitted" /> : <Badge value="pending" />}
            {STATUS.map(([s, l]) => <span key={s}>{l}: <b>{counts[s]}</b></span>)}
            <button className="btn-ghost btn-sm ml-auto" onClick={() => setRows(rs => rs.map(r => ({ ...r, status: r.on_leave ? 'leave' : 'present' })))}>All present</button>
          </div>
          <ul className="divide-y">
            {rows.map((r, i) => (
              <li key={r.student_id} className="flex flex-wrap items-center gap-2 px-3 py-2">
                <span className="w-8 text-sm text-slate-500">{r.roll_number ?? '—'}</span>
                <span className="min-w-[10rem] flex-1 font-medium">{r.name}{r.on_leave && <span className="ml-2 text-xs text-violet-600">approved leave</span>}</span>
                <div className="flex gap-1" role="radiogroup" aria-label={`Status for ${r.name}`}>
                  {STATUS.map(([s, l, c]) => (
                    <button key={s} role="radio" aria-checked={r.status === s} title={s} onClick={() => setRows(rs => rs.map((x, j) => j === i ? { ...x, status: s } : x))}
                      className={`h-9 w-10 rounded-lg text-sm font-semibold ${r.status === s ? `${c} text-white` : 'bg-slate-100 text-slate-600'}`}>{l}</button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-3 border-t p-3">
            {q.data?.already_marked && <input className="input max-w-md" placeholder="Correction reason (required to change saved entries)" value={reason} onChange={e => setReason(e.target.value)} />}
            <button className="btn-primary ml-auto" onClick={save} disabled={!rows.length}>{q.data?.already_marked ? 'Save corrections' : 'Submit attendance'}</button>
          </div>
        </div>
      )}
    </div>
  )
}

export function AttendanceOverview() {
  const [tab, setTab] = useState('today')
  const s = useStructure()
  const [month, setMonth] = useState(today().slice(0, 7))
  const [sec, setSec] = useState<number | ''>('')
  const d = useQuery({ queryKey: ['att-day'], queryFn: () => api.get('/api/attendance/daily-overview'), enabled: tab === 'today' })
  const m = useQuery({ queryKey: ['att-month', month, sec], queryFn: () => api.get('/api/attendance/summary' + qs({ month, section_id: sec })), enabled: tab === 'month' && !!sec })
  return (
    <div>
      <PageHeader title="Attendance" actions={<Link className="btn-primary" to="/teacher/attendance">Open register</Link>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'today', label: 'Today' }, { key: 'month', label: 'Monthly summary' }]} />
      {tab === 'today' && (d.isLoading ? <Spinner /> : d.data && <>
        <div className="mb-4 grid grid-cols-3 gap-3"><Stat label="Marked" value={d.data.marked} /><Stat label="Present" value={d.data.present} tone="green" /><Stat label="Attendance" value={d.data.percentage != null ? d.data.percentage + '%' : '—'} /></div>
        <div className="card"><SimpleTable rows={d.data.sections} columns={[{ key: 'label', label: 'Class' }, { key: 'strength', label: 'Strength' }, { key: 'marked', label: 'Marked' }, { key: 'present', label: 'Present' }, { key: 'absent', label: 'Absent' }, { key: 'half_day', label: 'Half day' }, { key: 'leave', label: 'Leave' }]} /></div>
      </>)}
      {tab === 'month' && <>
        <div className="mb-3 flex gap-2"><input type="month" className="input w-44" value={month} onChange={e => setMonth(e.target.value)} />
          <select className="input w-44" value={sec} onChange={e => setSec(Number(e.target.value))}><option value="">Select class</option>{s.data?.sections.map((x: any) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>
          {sec && <button className="btn-ghost" onClick={() => download('/api/reports/attendance' + qs({ start: month + '-01', end: today(), section_id: sec, fmt: 'xlsx' }))}>Excel</button>}</div>
        <div className="card">{!sec ? <Empty title="Choose a class" /> : m.isLoading ? <Spinner /> : <SimpleTable rows={m.data?.rows || []} columns={[{ key: 'roll_number', label: 'Roll' }, { key: 'name', label: 'Student' }, { key: 'present', label: 'P' }, { key: 'absent', label: 'A' }, { key: 'late', label: 'L' }, { key: 'half_day', label: 'H' }, { key: 'leave', label: 'Lv' }, { key: 'days', label: 'Days' }, { key: 'percentage', label: '%', render: r => <b className={r.percentage < 75 ? 'text-red-600' : ''}>{r.percentage}%</b> }]} />}</div>
      </>}
    </div>
  )
}

export function StaffAttendanceRegister() {
  const [on, setOn] = useState(today())
  const q = useQuery({ queryKey: ['staff-reg', on], queryFn: () => api.get('/api/attendance/staff/register?on=' + on) })
  const [rows, setRows] = useState<any[]>([])
  const toast = useToast()
  useEffect(() => { if (q.data) setRows(q.data.map((r: any) => ({ ...r, status: r.status || 'present' }))) }, [q.data])
  return (
    <div>
      <PageHeader title="Staff day register" subtitle="Whole-day marks for payroll. These also show on the Staff attendance board." actions={<input type="date" className="input w-40" value={on} max={today()} onChange={e => setOn(e.target.value)} />} />
      <div className="mb-3 rounded-lg bg-sky-50 p-3 text-sm text-sky-900">To mark a teacher period by period, use <Link to="/staff-attendance" className="font-semibold underline">Staff attendance</Link> and tap a period box.</div>
      <div className="card">{q.isLoading ? <Spinner /> : <>
        <SimpleTable rows={rows} columns={[{ key: 'name', label: 'Staff' }, { key: 'designation', label: 'Designation' },
          { key: 'status', label: 'Status', render: r => <select className="input w-36" value={r.status} onChange={e => setRows(rs => rs.map(x => x.staff_id === r.staff_id ? { ...x, status: e.target.value } : x))}>{STATUS.map(([s]) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}</select> },
          { key: 'late', label: 'Late', render: r => <input type="checkbox" checked={r.late} onChange={e => setRows(rs => rs.map(x => x.staff_id === r.staff_id ? { ...x, late: e.target.checked } : x))} /> },
          { key: 'early', label: 'Left early', render: r => <input type="checkbox" checked={r.early_departure} onChange={e => setRows(rs => rs.map(x => x.staff_id === r.staff_id ? { ...x, early_departure: e.target.checked } : x))} /> }]} />
        <div className="border-t p-3 text-right"><button className="btn-primary" onClick={async () => { try { const r = await api.post('/api/attendance/staff/mark', { date: on, records: rows }); toast('success', `Saved for ${r.count} staff`); q.refetch() } catch (e: any) { toast('error', e.message || 'Could not save') } }}>Save</button></div>
      </>}</div>
    </div>
  )
}

export function TimetableGrid({ mode }: { mode: 'mine' | 'section' }) {
  const s = useStructure()
  const [sec, setSec] = useState<number | ''>('')
  const [on, setOn] = useState(today())
  const params = mode === 'mine' ? { mine: true, week_of: on } : { section_id: sec, week_of: on }
  const q = useQuery({ queryKey: ['tt', params], queryFn: () => api.get('/api/academics/timetable-grid' + qs(params)), enabled: mode === 'mine' || !!sec })
  const shift = (days: number) => { const d = new Date(on); d.setDate(d.getDate() + days); setOn(d.toLocaleDateString('en-CA')) }
  const taking = (q.data?.subs || []).filter((x: any) => x.kind === 'taking').length
  return (
    <div>
      <PageHeader title={mode === 'mine' ? 'My timetable' : 'Class timetable'}
        subtitle={mode === 'mine' ? 'Pick a date: the week shows your own periods, the substitute periods you take that day, and your periods someone else takes.' : 'Pick a date to see that week with any substitute teachers.'}
        actions={<>
          {mode === 'section' && <select className="input w-44" value={sec} onChange={e => setSec(Number(e.target.value))}><option value="">Select class</option>{s.data?.sections.map((x: any) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>}
          <button className="btn-ghost btn-sm" onClick={() => shift(-7)} aria-label="Previous week">◀</button>
          <input type="date" className="input w-40" value={on} onChange={e => e.target.value && setOn(e.target.value)} aria-label="Date" />
          <button className="btn-ghost btn-sm" onClick={() => shift(7)} aria-label="Next week">▶</button>
          {on !== today() && <button className="btn-ghost btn-sm" onClick={() => setOn(today())}>Today</button>}
          {mode === 'section' && <Link to="/principal/timetable/edit" className="btn-ghost">Edit entries</Link>}</>} />
      {mode === 'mine' && taking > 0 && <div className="mb-3 rounded-lg bg-violet-50 px-3 py-2 text-sm text-violet-800 dark:bg-violet-900/30 dark:text-violet-200">You take <b>{taking}</b> substitute period{taking > 1 ? 's' : ''} this week (purple).</div>}
      {q.isLoading ? <Spinner /> : !q.data ? <div className="card"><Empty title="Choose a class" /></div> : <TimetableTable data={q.data} showSection={mode === 'mine'} on={on} />}
    </div>
  )
}
export function TimetableTable({ data, showSection, on }: { data: any; showSection?: boolean; on?: string }) {
  const picked = on ? (new Date(on).getDay() + 6) % 7 : (new Date().getDay() + 6) % 7
  const todayIdx = picked
  if (!data.periods.length) return <div className="card"><Empty title="No periods configured" hint="The headmaster configures periods under Classes & subjects." /></div>
  return (
    <div className="card overflow-x-auto">
      <table className="min-w-full border-collapse text-sm">
        <thead><tr className="bg-slate-50"><th className="th">Day</th>{data.periods.map((p: any) => <th key={p.id} className="th">P{p.number}<div className="font-normal normal-case">{String(p.start_time).slice(0, 5)}</div></th>)}</tr></thead>
        <tbody>{DAYS.map((d, i) => (
          <tr key={d} className={i === todayIdx ? 'bg-saffron-50' : ''}><td className="td font-semibold">{d.slice(0, 3)}{data.week?.[i] && <div className="text-[11px] font-normal text-slate-500">{fmtDate(data.week[i])}</div>}</td>
            {data.periods.map((p: any) => {
              if (p.is_break) return <td key={p.id} className="td bg-slate-50 text-center text-xs text-slate-400">break</td>
              const e = data.entries.find((x: any) => x.day_of_week === i && x.period_id === p.id)
              const take = (data.subs || []).find((x: any) => x.day_of_week === i && x.period_id === p.id && x.kind === 'taking')
              const cov = (data.subs || []).find((x: any) => x.day_of_week === i && x.period_id === p.id && x.kind === 'covered')
              if (take) return <td key={p.id} className="td border-l border-slate-100 bg-violet-50 dark:bg-violet-900/30"><b className="text-violet-800 dark:text-violet-200">{take.subject_name}</b>
                <div className="text-xs text-violet-700 dark:text-violet-300">{take.section_label} · substitute for {take.other}</div></td>
              return <td key={p.id} className="td border-l border-slate-100">{e ? <div className={cov ? 'opacity-60' : ''}><b className={`text-brand-800 ${cov && showSection ? 'line-through' : ''}`}>{e.subject_name}</b>
                <div className="text-xs text-slate-500">{showSection ? e.section_label : (cov ? <span className="no-underline">{e.staff_name}</span> : e.staff_name)}{e.room && ` · ${e.room}`}</div>
                {cov && <div className="text-[11px] font-medium text-amber-700">{showSection ? `Taken by ${cov.other}` : `Substitute: ${cov.other}`}</div>}</div> : ''}</td>
            })}
          </tr>))}
        </tbody>
      </table>
    </div>
  )
}

export function MarksEntry() {
  const { can } = useAuth()
  const [params] = useSearchParams()
  const s = useStructure()
  const t = useQuery({ queryKey: ['dash', 'teacher'], queryFn: () => api.get('/api/dashboard/teacher'), enabled: !can('exams:write') })
  const yr = useYear()
  const ex = useQuery({ queryKey: ['assessments-open', yr.year], queryFn: () => api.get(`/api/exams/assessments?page_size=100&academic_year_id=${yr.year || 'current'}`), enabled: can('exams:read') && yr.ready })
  const [aid, setAid] = useState<number | ''>(params.get('aid') ? Number(params.get('aid')) : '')
  // Everyone sees only the classes and subjects that have a paper in the chosen exam (a teacher: only the ones they teach),
  // with how many marks are already in. Subjects with no paper, like Art or PE, are left out.
  const mo = useQuery({ queryKey: ['marks-options', aid], queryFn: () => api.get('/api/exams/marks-options?assessment_id=' + aid), enabled: !!aid })
  const options = (mo.data || []).map((o: any) => ({ ...o, label: `${o.label}${o.entered ? ` (${o.entered} entered)` : ''}` }))
  const exams = ex.data?.items?.length ? ex.data.items : t.data?.exams_open || []
  const [cls, setCls] = useState(params.get('section_id') && params.get('subject_id') ? `${params.get('section_id')}-${params.get('subject_id')}` : '')
  const pick = options.find((o: any) => o.key === cls)
  const q = useQuery({ queryKey: ['sheet', aid, cls], queryFn: () => api.get('/api/exams/marks-sheet' + qs({ assessment_id: aid, section_id: pick?.section_id, subject_id: pick?.subject_id })), enabled: !!aid && !!pick })
  const [rows, setRows] = useState<any[]>([])
  const [corr, setCorr] = useState<any>(null)
  const [reason, setReason] = useState('')
  const toast = useToast()
  useEffect(() => { if (q.data) { setRows(q.data.rows); setReason('') } }, [q.data])
  const changed = q.data ? rows.filter(r => { const o = q.data.rows.find((x: any) => x.student_id === r.student_id); return o && (o.marks_obtained !== r.marks_obtained || o.is_absent !== r.is_absent || (o.remarks || '') !== (r.remarks || '')) }).length : 0
  const needReason = !!q.data?.admin_override && changed > 0
  const save = async () => {
    if (needReason && !reason.trim()) { toast('error', 'Please write the reason for changing these marks'); return }
    try { await api.post('/api/exams/marks', { assessment_id: aid, section_id: pick.section_id, subject_id: pick.subject_id, reason: reason.trim(), entries: rows.map(r => ({ student_id: r.student_id, marks_obtained: r.marks_obtained, is_absent: r.is_absent, remarks: r.remarks })) }); toast('success', 'Marks saved'); q.refetch(); mo.refetch() }
    catch (e: any) { toast('error', e.message) }
  }
  return (
    <div>
      <PageHeader title="Marks entry" subtitle={can('exams:write') ? 'Enter or change marks for any class and subject. Every change is kept in the audit history.' : 'Every change is kept in the audit history. After approval, use a correction request.'}
        actions={<>{can('exams:read') && <YearPicker y={yr} onChange={() => { setAid(''); setCls('') }} />}<select className="input w-44" value={aid} onChange={e => { setAid(Number(e.target.value)); setCls('') }}><option value="">Exam</option>{exams.map((a: any) => <option key={a.id} value={a.id}>{a.name} ({a.status})</option>)}</select>
          <select className="input w-56" value={cls} onChange={e => setCls(e.target.value)}><option value="">Class & subject</option>{options.map((o: any) => <option key={o.key} value={o.key}>{o.label}</option>)}</select></>} />
      {!aid || !pick ? <div className="card"><Empty title={aid && mo.data && !mo.data.length ? (can('exams:write') ? 'This exam has no papers in the exam timetable yet' : 'None of the subjects you teach has a paper in this exam') : 'Choose an exam, class and subject'} /></div> : q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : (
        <div className="card">
          <div className="border-b p-3 text-sm">Max marks <b>{q.data.max_marks}</b> · pass <b>{q.data.pass_marks}</b> {q.data.locked && <span className="ml-2"><Badge value="approved" /> locked</span>}
            · <b>{q.data.entered}</b> of {rows.length} entered
            {q.data.admin_override && <span className="ml-2"><Badge value={q.data.status} /> These are the {q.data.status} marks. As admin you can change them; give a reason, and each change is recorded with your name and the time.</span>}
            {!q.data.has_paper && <span className="ml-2 text-amber-700">This subject has no paper in this exam's timetable.</span>}</div>
          <SimpleTable rows={rows} columns={[{ key: 'roll_number', label: 'Roll' }, { key: 'name', label: 'Student' },
            { key: 'm', label: 'Marks', render: r => <input type="number" min={0} max={q.data.max_marks} step="0.5" className={`input w-24 ${r.marks_obtained > q.data.max_marks ? 'border-red-500' : ''}`} disabled={q.data.locked || r.is_absent}
              value={r.marks_obtained ?? ''} onChange={e => setRows(rs => rs.map(x => x.student_id === r.student_id ? { ...x, marks_obtained: e.target.value === '' ? null : Number(e.target.value) } : x))} /> },
            { key: 'ab', label: 'Absent', render: r => <input type="checkbox" disabled={q.data.locked} checked={r.is_absent} onChange={e => setRows(rs => rs.map(x => x.student_id === r.student_id ? { ...x, is_absent: e.target.checked } : x))} /> },
            { key: 'rm', label: 'Remarks', render: r => <input className="input w-48" disabled={q.data.locked} value={r.remarks || ''} onChange={e => setRows(rs => rs.map(x => x.student_id === r.student_id ? { ...x, remarks: e.target.value } : x))} /> },
            { key: 'c', label: '', render: r => q.data.locked && r.mark_id && <button className="btn-ghost btn-sm" onClick={() => setCorr(r)}>Request correction</button> }]} />
          {!q.data.locked && <div className="flex flex-wrap items-center justify-end gap-2 border-t p-3">
            {q.data.admin_override && <input className={`input min-w-0 flex-1 ${needReason && !reason.trim() ? 'border-amber-500' : ''}`} placeholder={changed ? `Reason for changing ${changed} mark${changed > 1 ? 's' : ''} (required)` : 'Reason for any change'} value={reason} onChange={e => setReason(e.target.value)} />}
            <button className="btn-primary" disabled={needReason && !reason.trim()} onClick={save}>Save marks</button></div>}
        </div>
      )}
      <Modal open={!!corr} title={`Correction — ${corr?.name}`} onClose={() => setCorr(null)}>
        {corr && <RecordForm fields={[{ name: 'new_marks', label: 'Correct marks', type: 'number', required: true }, { name: 'reason', label: 'Reason', type: 'textarea', required: true }]} initial={{}}
          onSubmit={async d => { await api.post('/api/exams/corrections', { mark_id: corr.mark_id, ...d }); toast('success', 'Sent to headmaster'); setCorr(null) }} submitText="Send request" />}
      </Modal>
    </div>
  )
}

export function ExamControl() {
  const [tab, setTab] = useState('progress')
  return (
    <div>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'progress', label: 'Marks progress' }, { key: 'exams', label: 'Exams' }, { key: 'schedule', label: 'Exam timetable' }, { key: 'publish', label: 'Approve & publish' }, { key: 'corrections', label: 'Correction requests' }, { key: 'scale', label: 'Grading scale' }]} />
      {tab === 'progress' && <MarksProgress />}
      {tab === 'exams' && <ResourcePage def={RESOURCES.assessments} />}
      {tab === 'schedule' && <ResourcePage def={RESOURCES.schedules} />}
      {tab === 'publish' && <PublishPanel />}
      {tab === 'corrections' && <Corrections />}
      {tab === 'scale' && <ResourcePage def={RESOURCES.gradeScales} />}
    </div>
  )
}

function MarksProgress() {
  const yr = useYear()
  const ex = useQuery({ queryKey: ['assessments-all', yr.year], queryFn: () => api.get(`/api/exams/assessments?page_size=100&academic_year_id=${yr.year || 'current'}`), enabled: yr.ready })
  const [aid, setAid] = useState<number | ''>('')
  const [only, setOnly] = useState('all')
  const pr = useQuery({ queryKey: ['progress', aid], queryFn: () => api.get('/api/exams/progress?assessment_id=' + aid), enabled: !!aid })
  const rows = (pr.data || []).filter((r: any) => only === 'all' || (only === 'pending' ? r.entered < r.students : r.entered >= r.students))
  const done = (pr.data || []).filter((r: any) => r.students && r.entered >= r.students).length
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <YearPicker y={yr} onChange={() => setAid('')} />
        <select className="input w-56" value={aid} onChange={e => setAid(Number(e.target.value))}><option value="">Select exam</option>{ex.data?.items?.map((x: any) => <option key={x.id} value={x.id}>{x.name} ({x.status})</option>)}</select>
        <select className="input w-40" value={only} onChange={e => setOnly(e.target.value)}><option value="all">All subjects</option><option value="pending">Still to enter</option><option value="done">Entered</option></select>
        {pr.data && <span className="text-sm text-slate-500">{done} of {pr.data.length} class subjects fully entered</span>}
      </div>
      {!aid ? <div className="card"><Empty title="Choose an exam to see which marks are in" /></div> : pr.isLoading ? <Spinner /> : pr.error ? <ErrorBox error={pr.error} /> : (
        <div className="card"><SimpleTable rows={rows} columns={[{ key: 'section', label: 'Class' }, { key: 'subject', label: 'Subject' }, { key: 'teacher', label: 'Teacher' },
          { key: 'exam_date', label: 'Exam date', render: r => r.exam_date ? fmtDate(r.exam_date) : '' },
          { key: 'e', label: 'Entered', render: r => <span className={r.entered >= r.students && r.students ? 'text-emerald-700 font-medium' : 'text-amber-700'}>{r.entered} / {r.students}</span> },
          { key: 'go', label: '', render: r => <Link className="btn-ghost btn-sm" to={`/teacher/marks?aid=${aid}&section_id=${r.section_id}&subject_id=${r.subject_id}`}>Open marks</Link> }]} /></div>
      )}
    </div>
  )
}

function PublishPanel() {
  const yr = useYear()
  const ex = useQuery({ queryKey: ['assessments-all', yr.year], queryFn: () => api.get(`/api/exams/assessments?page_size=100&academic_year_id=${yr.year || 'current'}`), enabled: yr.ready })
  const [aid, setAid] = useState<number | ''>('')
  const [sec, setSec] = useState<number | ''>('')
  const cards = useQuery({ queryKey: ['cards', aid], queryFn: () => api.get('/api/exams/report-cards?assessment_id=' + aid), enabled: !!aid })
  const an = useQuery({ queryKey: ['analysis', aid], queryFn: () => api.get('/api/exams/analysis?assessment_id=' + aid), enabled: !!aid })
  const toast = useToast()
  const confirm = useConfirm()
  const a = ex.data?.items?.find((x: any) => x.id === aid)
  const act = async (path: string, msg: string) => { try { const r = await api.post(`/api/exams/assessments/${aid}/${path}`); toast('success', msg + (r.published != null ? ` (${r.published})` : r.report_cards != null ? ` (${r.report_cards})` : '')); ex.refetch(); cards.refetch(); an.refetch() } catch (e: any) { toast('error', e.message) } }
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <YearPicker y={yr} onChange={() => setAid('')} />
        <select className="input w-56" value={aid} onChange={e => setAid(Number(e.target.value))}><option value="">Select exam</option>{ex.data?.items?.map((x: any) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
        {a && <><Badge value={a.status} />
          <button className="btn-ghost" onClick={() => act('generate', 'Report cards computed')}>1. Compute report cards</button>
          <button className="btn-ghost" disabled={['approved', 'published'].includes(a.status)} onClick={async () => { if (await confirm({ title: 'Approve marks', message: 'Marks will be locked; teachers must request corrections after this.' })) act('approve-marks', 'Marks approved') }}>2. Approve & lock marks</button>
          {a.status !== 'published' ? <button className="btn-primary" disabled={a.status !== 'approved'} onClick={async () => { if (await confirm({ title: 'Publish results', message: 'Students and parents will see report cards and receive a notification.' })) act('publish', 'Published') }}>3. Publish to parents</button>
            : <button className="btn-ghost" onClick={() => act('unpublish', 'Unpublished')}>Unpublish</button>}
          <select className="input w-40" value={sec} onChange={e => setSec(e.target.value ? Number(e.target.value) : '')}><option value="">All classes</option>
            {[...new Map<number, string>((cards.data || []).map((c: any) => [c.section_id, c.section_label])).entries()].map(([id, l]) => <option key={id} value={id}>{l}</option>)}</select>
          {sec && <button className="btn-ghost" onClick={() => download(`/api/exams/assessments/${aid}/report-cards.pdf?section_id=${sec}`, undefined, true)}>🖨️ Print class report cards</button>}</>}
      </div>
      {aid && an.data && <div className="mb-4 grid gap-3 md:grid-cols-4"><Stat label="Pass" value={an.data.pass_count} tone="green" /><Stat label="Fail" value={an.data.fail_count} tone="red" />
        {an.data.subjects.slice(0, 2).map((s: any) => <Stat key={s.subject} label={s.subject} value={s.average_percent + '%'} hint="class average" />)}</div>}
      <div className="card">{!aid ? <Empty title="Select an exam" /> : cards.isLoading ? <Spinner /> : <SimpleTable rows={(cards.data || []).filter((c: any) => !sec || c.section_id === sec)} empty="No report cards yet — compute them first" columns={[
        { key: 'section_label', label: 'Class' }, { key: 'roll_number', label: 'Roll' }, { key: 'student_name', label: 'Student' }, { key: 'total_obtained', label: 'Total', render: r => `${r.total_obtained}/${r.total_max}` },
        { key: 'percentage', label: '%' }, { key: 'overall_grade', label: 'Grade' }, { key: 'result', label: 'Result', render: r => <Badge value={r.result} /> }, { key: 'rank', label: 'Rank' },
        { key: 'is_published', label: 'Published', render: r => r.is_published ? '✓' : '—' },
        { key: 'x', label: '', render: r => <div className="flex gap-1"><RemarksButton card={r} onDone={() => cards.refetch()} /><button className="btn-ghost btn-sm" onClick={() => download(`/api/exams/report-cards/${r.id}/pdf`, undefined, true)}>PDF</button></div> }]} />}</div>
    </div>
  )
}

function RemarksButton({ card, onDone }: { card: any; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const { can } = useAuth()
  return <>
    <button className="btn-ghost btn-sm" onClick={() => setOpen(true)}>Remarks</button>
    <Modal open={open} title={`Remarks — ${card.student_name}`} onClose={() => setOpen(false)}>
      <RecordForm fields={[{ name: 'teacher_remarks', label: 'Class teacher remarks', type: 'textarea' }, ...(can('exams:approve') ? [{ name: 'principal_remarks', label: 'Headmaster remarks', type: 'textarea' as const }] : [])]}
        initial={card} onSubmit={async d => { await api.patch(`/api/exams/report-cards/${card.id}/remarks`, d); setOpen(false); onDone() }} />
    </Modal>
  </>
}

function Corrections() {
  const q = useQuery({ queryKey: ['corrections'], queryFn: () => api.get('/api/exams/corrections') })
  const { can } = useAuth()
  return <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} empty="No pending correction requests" columns={[
    { key: 'exam', label: 'Exam' }, { key: 'student_name', label: 'Student' }, { key: 'subject', label: 'Subject' }, { key: 'old_marks', label: 'Current' }, { key: 'new_marks', label: 'Requested' }, { key: 'reason', label: 'Reason' },
    { key: 'x', label: '', render: r => can('exams:approve') && <div className="flex gap-1">
      <button className="btn-primary btn-sm" onClick={async () => { await api.post(`/api/exams/corrections/${r.id}/decide`, { approve: true }); q.refetch() }}>Approve</button>
      <button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/api/exams/corrections/${r.id}/decide`, { approve: false }); q.refetch() }}>Reject</button></div> }]} />}</div>
}

export function TeacherHomework() {
  const { classes } = useMyClasses()
  const yr = useYear()
  const q = useQuery({ queryKey: ['hw', yr.year], queryFn: () => api.get('/api/homework' + qs({ year_id: yr.year || undefined })), enabled: yr.ready })
  const [creating, setCreating] = useState(false)
  const [subs, setSubs] = useState<any>(null)
  const toast = useToast()
  const opts = (classes || []).filter((c: any) => c.subject_id)
  return (
    <div>
      <PageHeader title="Homework" actions={<><YearPicker y={yr} /><button className="btn-primary" onClick={() => setCreating(true)}>+ New homework</button></>} />
      <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} empty="No homework set yet" columns={[
        { key: 'section_label', label: 'Class' }, { key: 'subject_name', label: 'Subject' }, { key: 'title', label: 'Title' }, { key: 'due_date', label: 'Due', render: r => fmtDate(r.due_date) },
        { key: 'submissions', label: 'Submitted' }, { key: 'attachments', label: 'Files', render: r => r.attachments.length },
        { key: 'x', label: '', render: r => <div className="flex gap-1">
          <label className="btn-ghost btn-sm cursor-pointer">Attach<input type="file" className="hidden" onChange={async e => { const f = e.target.files?.[0]; if (!f) return; const fd = new FormData(); fd.append('file', f); try { await api.post(`/api/homework/${r.id}/attachments`, fd); toast('success', 'Attached'); q.refetch() } catch (er: any) { toast('error', er.message) } }} /></label>
          <button className="btn-ghost btn-sm" onClick={async () => setSubs({ hw: r, rows: await api.get(`/api/homework/${r.id}/submissions`) })}>Submissions</button></div> }]} />}</div>
      <Modal open={creating} title="New homework" onClose={() => setCreating(false)}>
        <RecordForm fields={[{ name: 'cls', label: 'Class & subject', type: 'select', required: true, options: opts.map((c: any) => [`${c.section_id}-${c.subject_id}`, `${c.section} · ${c.subject}`]) },
          { name: 'title', label: 'Title', required: true }, { name: 'description', label: 'Instructions', type: 'textarea' }, { name: 'due_date', label: 'Due date', type: 'date', required: true },
          { name: 'max_marks', label: 'Max marks (optional)', type: 'number' }, { name: 'links', label: 'Video / reference links (JSON list)', type: 'json', default: [] }, { name: 'allow_late', label: 'Accept late submissions', type: 'bool', default: true }]}
          initial={{ allow_late: true, links: [] }} onSubmit={async d => {
            const [section_id, subject_id] = d.cls.split('-').map(Number)
            await api.post('/api/homework', { ...d, cls: undefined, section_id, subject_id }); toast('success', 'Homework set — students & parents notified'); setCreating(false); q.refetch()
          }} />
      </Modal>
      <Modal open={!!subs} wide title={`Submissions — ${subs?.hw.title}`} onClose={() => setSubs(null)}>
        {subs && <SimpleTable rows={subs.rows} columns={[{ key: 'roll_number', label: 'Roll' }, { key: 'name', label: 'Student' },
          { key: 's', label: 'Submission', render: r => r.submission ? <div className="max-w-xs whitespace-normal text-xs">{r.submission.is_late && <Badge value="late" />} {r.submission.text} {r.submission.url && (/\.(jpe?g|png|webp|gif|heic)$/i.test(r.submission.original_name || '') ? <a href={r.submission.url} target="_blank" rel="noreferrer"><img src={r.submission.url} alt="Homework photo" className="mt-1 h-24 w-24 rounded border object-cover" /></a> : <a className="text-brand-600" href={r.submission.url} target="_blank" rel="noreferrer">file</a>)} <span className="text-slate-400">#{r.submission.attempt}</span></div> : <span className="text-slate-400">not submitted</span> },
          { key: 'st', label: 'Status', render: r => r.submission && <Badge value={r.submission.status} /> },
          { key: 'x', label: 'Review', render: r => r.submission && <ReviewInline sub={r.submission} max={subs.hw.max_marks} onDone={async () => setSubs({ ...subs, rows: await api.get(`/api/homework/${subs.hw.id}/submissions`) })} /> }]} />}
      </Modal>
    </div>
  )
}
function ReviewInline({ sub, max, onDone }: { sub: any; max: number | null; onDone: () => void }) {
  const [m, setM] = useState(sub.marks ?? '')
  const [fb, setFb] = useState(sub.feedback || '')
  const toast = useToast()
  const send = async (status: string) => { try { await api.post(`/api/homework/submissions/${sub.id}/review`, { marks: m === '' ? null : Number(m), feedback: fb, status }); onDone() } catch (e: any) { toast('error', e.message) } }
  return <div className="flex gap-1">{max != null && <input className="input w-16" type="number" placeholder={`/${max}`} value={m} onChange={e => setM(e.target.value)} />}
    <input className="input w-36" placeholder="Feedback" value={fb} onChange={e => setFb(e.target.value)} />
    <button className="btn-primary btn-sm" onClick={() => send('reviewed')}>✓</button><button className="btn-ghost btn-sm" title="Return for resubmission" onClick={() => send('returned')}>↩</button></div>
}

export function HomeworkCompletion() {
  const q = useQuery({ queryKey: ['hw-completion'], queryFn: () => api.get('/api/homework/report/completion') })
  return <div><PageHeader title="Homework monitor" /><div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} columns={[
    { key: 'section', label: 'Class' }, { key: 'subject', label: 'Subject' }, { key: 'title', label: 'Homework' }, { key: 'due_date', label: 'Due', render: r => fmtDate(r.due_date) },
    { key: 'submitted', label: 'Submitted', render: r => `${r.submitted}/${r.strength}` }, { key: 'late', label: 'Late' },
    { key: 'completion_percent', label: 'Completion', render: r => <div className="flex items-center gap-2"><div className="h-2 w-24 rounded bg-slate-100"><div className="h-2 rounded bg-brand-500" style={{ width: `${r.completion_percent}%` }} /></div>{r.completion_percent}%</div> }]} />}</div></div>
}

export function Materials({ readOnly }: { readOnly?: boolean }) {
  const s = useStructure()
  const q = useQuery({ queryKey: ['materials'], queryFn: () => api.get('/api/homework/materials') })
  const [open, setOpen] = useState(false)
  const [d, setD] = useState<any>({})
  const [file, setFile] = useState<File | null>(null)
  const toast = useToast()
  const upload = async () => {
    const fd = new FormData()
    Object.entries(d).forEach(([k, v]) => v != null && fd.append(k, String(v)))
    if (file) fd.append('file', file)
    try { await api.post('/api/homework/materials', fd); toast('success', 'Uploaded'); setOpen(false); setD({}); setFile(null); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  return (
    <div>
      <PageHeader title="Study materials" actions={!readOnly && <button className="btn-primary" onClick={() => setOpen(true)}>+ Upload</button>} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {q.data?.length === 0 && <div className="card col-span-full"><Empty title="No study materials yet" /></div>}
        {q.data?.map((m: any) => <div key={m.id} className="card p-4"><div className="text-xs text-slate-500">{m.grade_name} · {m.subject_name}</div><div className="mt-1 font-semibold">{m.title}</div>
          <p className="mt-1 text-sm text-slate-600">{m.description}</p>{m.url && <a className="btn-ghost btn-sm mt-3" href={m.url} target="_blank" rel="noreferrer">{m.file_key ? 'Download' : 'Open link'}</a>}
          {!readOnly && <button className="btn-ghost btn-sm ml-2 mt-3 text-red-600" onClick={async () => { await api.del(`/api/homework/materials/${m.id}`); q.refetch() }}>Remove</button>}</div>)}
      </div>
      <Modal open={open} title="Upload study material" onClose={() => setOpen(false)}>
        <div className="space-y-3">
          <Field label="Title" required><input className="input" value={d.title || ''} onChange={e => setD({ ...d, title: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Grade" required><select className="input" value={d.grade_id || ''} onChange={e => setD({ ...d, grade_id: e.target.value })}><option value="">—</option>{s.data?.grades.map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}</select></Field>
            <Field label="Subject" required><select className="input" value={d.subject_id || ''} onChange={e => setD({ ...d, subject_id: e.target.value })}><option value="">—</option>{s.data?.subjects.map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}</select></Field>
          </div>
          <Field label="Description"><textarea className="input" value={d.description || ''} onChange={e => setD({ ...d, description: e.target.value })} /></Field>
          <Field label="File (PDF, image, video, document)"><input type="file" onChange={e => setFile(e.target.files?.[0] || null)} /></Field>
          <Field label="…or a link (YouTube, DIKSHA, etc.)"><input className="input" value={d.link || ''} onChange={e => setD({ ...d, link: e.target.value })} /></Field>
          <button className="btn-primary w-full" disabled={!d.title || !d.grade_id || !d.subject_id} onClick={upload}>Upload</button>
        </div>
      </Modal>
    </div>
  )
}

function MyLeavePay() {
  const [month, setMonth] = useState(today().slice(0, 7))
  const q = useQuery({ queryKey: ['leave-pay', month], queryFn: () => api.get<any>(`/api/leave/my-pay?month=${month}`), retry: false })
  if (q.error) return null
  const d = q.data
  return <Card className="mb-4" title="My leave & pay" actions={<input type="month" className="input w-40" value={month} onChange={e => setMonth(e.target.value)} />}>
    {!d ? <Spinner /> : <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat label="Earned (paid) leave this month" value={d.earned_leave_used ? 'Used' : '1 available'} icon="🌴" tone={d.earned_leave_used ? 'slate' : 'green'} hint="One a month; unused, it lapses" />
        <Stat label={`Cut for other leave (${d.unpaid_days} days)`} value={inr(d.cut)} icon="➖" tone={d.cut ? 'red' : 'slate'} hint="Only periods a substitute took; it goes to them" />
        <Stat label={`Substitution pay (${d.substitution_periods} periods)`} value={inr(d.substitution_pay)} icon="➕" tone={d.substitution_pay ? 'green' : 'slate'} hint="Added to your next payslip" />
      </div>
      {(d.cut_days.length > 0 || d.substitution.length > 0) && <div className="mt-3 grid gap-3 md:grid-cols-2 text-sm">
        {d.cut_days.length > 0 && <SimpleTable rows={d.cut_days} columns={[{ key: 'date', label: 'Leave day', render: (r: any) => fmtDate(r.date) }, { key: 'covered', label: 'Covered', render: (r: any) => `${r.covered} of ${r.periods} periods` }, { key: 'cut', label: 'Cut', render: (r: any) => inr(r.cut) }, { key: 'to', label: 'To', render: (r: any) => r.to.join(', ') }]} />}
        {d.substitution.length > 0 && <SimpleTable rows={d.substitution} columns={[{ key: 'date', label: 'Day', render: (r: any) => fmtDate(r.date) }, { key: 'for', label: 'Covered for' }, { key: 'amount', label: 'You get', render: (r: any) => inr(r.amount) }]} />}
      </div>}
    </>}
  </Card>
}

export function LeavePage() {
  const { hasRole, can } = useAuth()
  const q = useQuery({ queryKey: ['leave'], queryFn: () => api.get('/api/leave') })
  const isStaff = !hasRole('parent') && !hasRole('student')
  const [lt, setLt] = useState({ type: 'casual', from: '' })
  const ep = useQuery({ queryKey: ['leave-pay', (lt.from || today()).slice(0, 7)], queryFn: () => api.get<any>(`/api/leave/my-pay?month=${(lt.from || today()).slice(0, 7)}`), enabled: isStaff, retry: false })
  const earnedFree = isStaff && ep.data && !ep.data.earned_leave_used
  const parent = useQuery({ queryKey: ['dash', 'parent'], queryFn: () => api.get('/api/dashboard/parent'), enabled: hasRole('parent') })
  const [open, setOpen] = useState(false)
  const toast = useToast()
  const decide = async (id: number, status: string) => { try { await api.post(`/api/leave/${id}/decide`, { status }); q.refetch() } catch (e: any) { toast('error', e.message) } }
  return (
    <div>
      <PageHeader title="Leave" actions={<button className="btn-primary" onClick={() => setOpen(true)}>+ Apply for leave</button>} />
      {isStaff && <MyLeavePay />}
      <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} empty="No leave requests" columns={[
        { key: 'for_name', label: 'For' }, { key: 'kind', label: 'Type', render: r => `${r.kind} · ${r.leave_type}` }, { key: 'from_date', label: 'From', render: r => fmtDate(r.from_date) }, { key: 'to_date', label: 'To', render: r => fmtDate(r.to_date) },
        { key: 'reason', label: 'Reason', render: r => <span className="whitespace-normal">{r.reason}</span> }, { key: 'status', label: 'Status', render: r => <Badge value={r.status} /> },
        { key: 'pay', label: 'Pay', render: r => !r.pay ? '' : r.pay.paid_leave ? <span className="text-xs text-emerald-700">Paid (earned leave)</span>
          : <span className="text-xs"><b className={r.pay.cut_now ? 'text-red-600' : ''}>{r.status === 'approved' ? `− ${inr(r.pay.cut_now)} so far` : 'Not cut yet'}</b>
            <div className="text-slate-500">up to {inr(r.pay.cut_max)} if all {r.pay.days} days' periods are covered; it goes to the substitutes</div></span> },
        { key: 'x', label: '', render: r => r.status === 'pending' && (can('leave:approve') || (r.kind === 'student' && hasRole('teacher'))) && <div className="flex gap-1">
          <button className="btn-primary btn-sm" onClick={() => decide(r.id, 'approved')}>Approve</button><button className="btn-ghost btn-sm" onClick={() => decide(r.id, 'rejected')}>Reject</button></div> }]} />}</div>
      <Modal open={open} title="Leave request" onClose={() => setOpen(false)}>
        <RecordForm fields={[
          ...(hasRole('parent') ? [{ name: 'student_id', label: 'Child', type: 'select' as const, required: true, options: (parent.data?.children || []).map((c: any) => [String(c.id), c.name] as [string, string]) }] : []),
          { name: 'from_date', label: 'From', type: 'date', required: true }, { name: 'to_date', label: 'To', type: 'date', required: true },
          { name: 'leave_type', label: 'Type', type: 'select', options: [...(earnedFree ? [['earned', 'Earned leave (paid, 1 a month, one day)'] as [string, string]] : []), ['casual', isStaff ? 'Casual (unpaid for periods a substitute takes)' : 'Casual'], ['sick', 'Sick'], ['other', 'Other']], required: true },
          { name: 'reason', label: 'Reason', type: 'textarea', required: true }]}
          initial={{ leave_type: 'casual' }} onChange={(d: any) => { if (d.from_date !== lt.from) setLt({ type: d.leave_type, from: d.from_date || '' }) }}
          onSubmit={async d => { try { await api.post('/api/leave', { ...d, student_id: d.student_id ? Number(d.student_id) : null }); toast('success', 'Submitted'); setOpen(false); q.refetch(); ep.refetch() } catch (e: any) { toast('error', e.message) } }} />
        {isStaff && <p className="mt-2 text-xs text-slate-500">{earnedFree ? 'You have 1 earned (paid) leave this month.' : 'Your earned leave for this month is used. Other leave days: the pay for each period a substitute takes goes to that substitute.'}</p>}
      </Modal>
    </div>
  )
}

export function Workload() {
  const q = useQuery({ queryKey: ['workload'], queryFn: () => api.get('/api/academics/workload') })
  return <div><PageHeader title="Teacher workload" actions={<button className="btn-ghost" onClick={() => download('/api/reports/teacher-workload?fmt=xlsx')}>Excel</button>} />
    <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} columns={[{ key: 'name', label: 'Teacher' }, { key: 'periods_per_week', label: 'Periods / week', render: r => <b className={r.periods_per_week > 36 ? 'text-red-600' : ''}>{r.periods_per_week}</b> }, { key: 'sections', label: 'Classes' }, { key: 'subjects', label: 'Subjects' }]} />}</div></div>
}

export function TeacherDashboard() {
  const q = useQuery({ queryKey: ['dash', 'teacher'], queryFn: () => api.get('/api/dashboard/teacher') })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const d = q.data
  return (
    <div className="space-y-5">
      <PageHeader title={`Good day, ${d.staff.full_name}`} subtitle={`${d.staff.designation} · ${d.periods_per_week} periods a week`} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="My classes" value={new Set(d.classes.map((c: any) => c.section_id)).size} icon="🏫" />
        <Stat label="Periods today" value={d.today.length} icon="🗓️" />
        <Stat label="To review" value={d.submissions_to_review} icon="📒" tone={d.submissions_to_review ? 'amber' : 'slate'} />
        <Stat label="Attendance pending" value={d.classes.filter((c: any) => c.is_class_teacher && !c.attendance_marked_today).length} icon="✔️" tone="amber" hint="classes I am class teacher of" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Today’s periods">{d.today.length ? <ul className="divide-y">{d.today.map((e: any) => <li key={e.id} className="flex justify-between py-2 text-sm"><span><b>P{e.period_number}</b> {e.time}</span><span>{e.subject_name} · {e.section_label}</span></li>)}</ul> : <p className="text-sm text-slate-500">No periods today.</p>}</Card>
        <Card title="My classes & subjects"><SimpleTable rows={d.classes} columns={[{ key: 'section', label: 'Class' }, { key: 'subject', label: 'Subject' }, { key: 'strength', label: 'Students' },
          { key: 'att', label: 'Attendance', render: r => r.attendance_marked_today ? '✓ marked' : <Link className="text-brand-600" to="/teacher/attendance">mark now</Link> }]} /></Card>
      </div>
      <Card title="Recent homework"><SimpleTable rows={d.recent_homework} columns={[{ key: 'title', label: 'Title' }, { key: 'due_date', label: 'Due', render: r => fmtDate(r.due_date) }]} /></Card>
      <AchievementsWall />
    </div>
  )
}

export function MyStudents() {
  const { sections } = useMyClasses()
  const [sec, setSec] = useState<number | ''>('')
  useEffect(() => { if (!sec && sections.length) setSec(sections[0].id) }, [sections, sec])
  const q = useQuery({ queryKey: ['my-students', sec], queryFn: () => api.get('/api/dashboard/teacher/students?section_id=' + sec), enabled: !!sec })
  const [view, setView] = useState<number | null>(null)
  return (
    <div>
      <PageHeader title="My students" actions={<select className="input w-44" value={sec} onChange={e => setSec(Number(e.target.value))}>{sections.map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>} />
      <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} columns={[{ key: 'roll_number', label: 'Roll' }, { key: 'name', label: 'Name' }, { key: 'admission_number', label: 'Adm. No' },
        { key: 'attendance_percent', label: 'Attendance', render: r => r.attendance_percent == null ? '—' : <span className={r.attendance_percent < 75 ? 'font-semibold text-red-600' : ''}>{r.attendance_percent}%</span> },
        { key: 'last_exam_percent', label: 'Last exam %' }, { key: 'x', label: '', render: r => <button className="btn-ghost btn-sm" onClick={() => setView(r.id)}>Profile</button> }]} />}</div>
      <StudentProfile id={view} onClose={() => setView(null)} />
    </div>
  )
}

export function StudentProfile({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { can } = useAuth()
  const p = useQuery({ queryKey: ['profile', id], queryFn: () => api.get(`/api/students/${id}/profile`), enabled: !!id })
  const h = useQuery({ queryKey: ['history', id], queryFn: () => api.get(`/api/students/${id}/history`), enabled: !!id })
  const docs = useQuery({ queryKey: ['docs', id], queryFn: () => api.get(`/api/students/${id}/documents`), enabled: !!id })
  const [tab, setTab] = useState('profile')
  const [medical, setMedical] = useState<any>(null)
  const [invite, setInvite] = useState<any>(null)
  const toast = useToast()
  const d = p.data
  return (
    <Modal open={!!id} wide title={d ? `${d.full_name} · ${d.admission_number}` : 'Student'} onClose={() => { onClose(); setTab('profile'); setMedical(null) }}>
      {!d ? <Spinner /> : <>
        <Tabs value={tab} onChange={setTab} tabs={[{ key: 'profile', label: 'Profile' }, { key: 'history', label: 'History' }, { key: 'docs', label: 'Documents' }, ...(can('medical:read') || can('students:write') ? [{ key: 'medical', label: 'Medical (restricted)' }] : [])]} />
        {tab === 'profile' && <div className="grid gap-4 md:grid-cols-2">
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">{[['Student ID', d.student_code], ['Class', d.section_label], ['Roll', d.roll_number], ['Status', d.status], ['DOB', fmtDate(d.dob)], ['Gender', d.gender], ['Blood group', d.blood_group],
            ['Admitted', fmtDate(d.admission_date)], ['Village', d.village], ['Mandal', d.mandal], ['District', d.district], ['PIN', d.pincode], ['Previous school', d.previous_school], ['Year', d.academic_year]].map(([k, v]) => <><dt className="text-slate-500">{k}</dt><dd>{v || '—'}</dd></>)}</dl>
          <div><div className="label">Guardians</div>{d.guardians.map((g: any) => <div key={g.id} className="mb-2 rounded-lg border p-2 text-sm"><b>{g.full_name}</b> ({g.relationship}) {g.verified ? <Badge value="verified" /> : <Badge value="pending" />}<br />📞 {g.phone} {g.guardian_code && <span className="text-xs text-slate-500">· code {g.guardian_code}</span>}</div>)}
            {can('students:read') && <div className="mt-3 flex flex-wrap gap-2">
              <Link className="btn-primary btn-sm" to={`/students/${d.id}/profile`}>Full profile, photo &amp; ID card</Link>
              <button className="btn-ghost btn-sm" onClick={() => download(`/api/students/${d.id}/admission-form.pdf`, undefined, true)}>Admission form</button>
              <button className="btn-ghost btn-sm" onClick={() => download(`/api/students/id-cards.pdf?ids=${d.id}`, undefined, true)}>ID card</button>
              {!d.has_account && (can('users:write') || can('admissions:write')) && <button className="btn-ghost btn-sm" onClick={async () => setInvite(await api.post('/api/admin/invitations', { kind: 'student', target_id: d.id }))}>Issue student login code</button>}
            </div>}
            {invite && <div className="mt-3 rounded-lg bg-saffron-50 p-3 text-sm">Activation code <b className="text-lg tracking-widest">{invite.code}</b><br />{invite.instructions}</div>}
          </div></div>}
        {tab === 'history' && <SimpleTable rows={h.data || []} columns={[{ key: 'created_at', label: 'Date', render: r => fmtDateTime(r.created_at) }, { key: 'event', label: 'Event', render: r => <Badge value={r.event} /> }, { key: 'year', label: 'Year' }, { key: 'from', label: 'From' }, { key: 'to', label: 'To' }, { key: 'notes', label: 'Notes' }]} />}
        {tab === 'docs' && <div>
          {(can('students:write') || can('admissions:write')) && <form className="mb-3 flex flex-wrap gap-2" onSubmit={async e => {
            e.preventDefault(); const fd = new FormData(e.currentTarget as HTMLFormElement)
            try { await api.post(`/api/students/${d.id}/documents`, fd); toast('success', 'Uploaded'); docs.refetch(); (e.target as HTMLFormElement).reset() } catch (er: any) { toast('error', er.message) }
          }}><select name="doc_type" className="input w-48"><option value="birth_certificate">Birth certificate</option><option value="transfer_certificate">Transfer certificate</option><option value="aadhaar">Aadhaar (masked copy)</option><option value="photo">Photo</option><option value="other">Other</option></select>
            <input type="file" name="file" required className="text-sm" /><button className="btn-primary btn-sm">Upload</button></form>}
          <SimpleTable rows={docs.data || []} empty="No documents" columns={[{ key: 'doc_type', label: 'Type' }, { key: 'original_name', label: 'File', render: r => <a className="text-brand-600" href={r.url} target="_blank" rel="noreferrer">{r.original_name}</a> },
            { key: 'verified', label: 'Verified', render: r => r.verified ? '✓' : (can('students:write') || can('admissions:write')) ? <button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/api/students/documents/${r.id}/verify`); docs.refetch() }}>Verify</button> : '—' }]} />
        </div>}
        {tab === 'medical' && <div>
          {!medical ? <button className="btn-ghost" onClick={async () => setMedical(await api.get(`/api/students/${d.id}/medical`))}>Show medical notes (access is logged)</button> : <>
            <textarea className="input" rows={4} value={medical.medical_notes} onChange={e => setMedical({ ...medical, medical_notes: e.target.value })} />
            <button className="btn-primary mt-2" onClick={async () => { await api.put(`/api/students/${d.id}/medical`, { medical_notes: medical.medical_notes }); toast('success', 'Saved') }}>Save</button></>}
        </div>}
      </>}
    </Modal>
  )
}

export function StudentsPage() {
  const [view, setView] = useState<number | null>(null)
  const [life, setLife] = useState<any>(null)
  const toast = useToast()
  const confirm = useConfirm()
  const def = {
    ...RESOURCES.students,
    rowActions: (r: any, refresh?: () => void) => <><button className="btn-ghost btn-sm" onClick={() => setView(r.id)}>Open</button>
      {['transferred', 'withdrawn', 'alumni'].includes(r.status)
        ? <button className="btn-ghost btn-sm text-emerald-700" onClick={async () => {
            if (!(await confirm({ title: `Undo for ${r.full_name}?`, message: `${r.full_name} becomes active again in ${r.section_label || 'the same class'} with the same roll number. Any transfer certificate issued is cancelled.` }))) return
            try { const x = await api.post(`/api/students/${r.id}/undo-exit`, {}); toast('success', `${r.full_name} is active again in ${x.section}`); refresh?.() } catch (e: any) { toast('error', e.message) } }}>Undo {r.status === 'alumni' ? 'passed out' : r.status === 'withdrawn' ? 'withdrawal' : 'transfer'}</button>
        : <button className="btn-ghost btn-sm" onClick={() => setLife(r)}>Promote / transfer</button>}</>,
    headerActions: () => <><Link className="btn-ghost" to="/admissions/import">Import</Link><button className="btn-ghost" onClick={() => download('/api/students/id-cards.pdf', undefined, true)}>ID cards</button></>,
  }
  return <>
    <ResourcePage def={def} />
    <StudentProfile id={view} onClose={() => setView(null)} />
    <Modal open={!!life} title={`Lifecycle — ${life?.full_name}`} onClose={() => setLife(null)}>
      <RecordForm fields={[{ name: 'action', label: 'Action', type: 'select', required: true, options: [['promote', 'Promote to next class'], ['section_change', 'Change section'], ['transfer', 'Transfer out (TC issued)'], ['withdraw', 'Withdraw'], ['alumni', 'Mark as alumni (passed out)']] },
        { name: 'to_section_id', label: 'To section (promote / change)', type: 'ref', ref: { url: '/api/academics/sections?page_size=500&sort=-academic_year_id', label: (x: any) => `${x.label} · ${x.year_name}` } }, { name: 'notes', label: 'Notes', type: 'textarea' }]}
        initial={{}} onSubmit={async d => { await api.post('/api/students/lifecycle', { ...d, student_ids: [life.id] }); toast('success', d.action === 'transfer' ? 'Transferred. If this was a mistake, use Undo transfer on the student row.' : 'Updated and recorded in history'); setLife(null) }} />
    </Modal>
  </>
}

export function ImportStudents() {
  const [file, setFile] = useState<File | null>(null)
  const [res, setRes] = useState<any>(null)
  const run = async (dry: boolean) => {
    const fd = new FormData(); fd.append('file', file!); fd.append('dry_run', String(dry))
    setRes(await api.post('/api/students/import', fd))
  }
  return (
    <div className="max-w-3xl">
      <PageHeader title="Import students" subtitle="CSV or Excel. The whole file is rejected if any row has an error, so nothing half-imports." />
      <Card>
        <ol className="mb-4 list-decimal space-y-1 pl-5 text-sm text-slate-600">
          <li><button className="text-brand-600 underline" onClick={() => download('/api/students/import/template')}>Download the template</button>; dates as DD-MM-YYYY; grade like “Class 6”, section like “A”.</li>
          <li>Run a <b>check</b> first; fix any listed rows; then <b>import</b>. Guardians are created and linked from guardian_phone.</li>
        </ol>
        <input type="file" accept=".csv,.xlsx" onChange={e => { setFile(e.target.files?.[0] || null); setRes(null) }} />
        <div className="mt-4 flex gap-2"><button className="btn-ghost" disabled={!file} onClick={() => run(true)}>Check file</button><button className="btn-primary" disabled={!file} onClick={() => run(false)}>Import</button></div>
        {res && <div className={`mt-4 rounded-lg p-3 text-sm ${res.errors.length ? 'bg-red-50 text-red-700' : 'bg-emerald-50 text-emerald-800'}`}>
          {res.errors.length ? <><b>{res.errors.length} problem(s):</b><ul className="mt-1 list-disc pl-5">{res.errors.map((e: any) => <li key={e.row}>Row {e.row}: {e.error}</li>)}</ul></>
            : res.dry_run ? `Looks good — ${res.would_create} students would be created.` : `Imported ${res.created} students.`}</div>}
      </Card>
    </div>
  )
}

export function AdmissionsApplications() {
  const toast = useToast()
  const s = useStructure()
  const [admit, setAdmit] = useState<any>(null)
  const [done, setDone] = useState<any>(null)
  const def = { ...RESOURCES.applications, rowActions: (r: any) => r.status === 'approved' && <button className="btn-primary btn-sm" onClick={() => setAdmit(r)}>Admit</button> }
  return <>
    <ResourcePage def={def} />
    <Modal open={!!admit} title={`Admit ${admit?.student_name}`} onClose={() => setAdmit(null)}>
      <RecordForm fields={[{ name: 'section_id', label: 'Class & section', type: 'select', required: true, options: (s.data?.sections || []).map((x: any) => [String(x.id), x.label]) },
        { name: 'admission_number', label: 'Admission number (auto if empty)' }, { name: 'relationship_type', label: 'Guardian relationship', type: 'select', options: [['father', 'Father'], ['mother', 'Mother'], ['guardian', 'Guardian']] }]}
        initial={{ relationship_type: 'father' }} submitText="Create student & guardian"
        onSubmit={async d => { const r = await api.post(`/api/admissions/applications/${admit.id}/admit`, { ...d, section_id: Number(d.section_id) }); setAdmit(null); setDone(r); toast('success', 'Admitted') }} />
    </Modal>
    <Modal open={!!done} title="Student admitted" onClose={() => setDone(null)}>{done && <div className="space-y-2 text-sm"><p>{done.message}</p>
      <div className="grid grid-cols-2 gap-3"><Stat label="Admission number" value={done.admission_number} /><Stat label="Guardian code" value={done.guardian_code} /></div></div>}</Modal>
  </>
}

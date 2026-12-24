// IIT Foundation programme (from 2027-28): fees and books per class, the end-of-Class-6 selection exam,
// scholarship bands on the IIT fee, and the exam results. The website reads the same settings.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, inr } from '../api'
import { useAuth } from '../auth'
import { Empty, ErrorBox, Field, PageHeader, SimpleTable, Spinner, Tabs, useConfirm, useToast } from '../components/ui'

type Cfg = {
  start_year: string
  classes: { class: string; fee: number; books: number; note: string }[]
  exam: { name: string; when: string; who: string; subjects: { name: string; marks: number }[]; total?: number }
  bands: { min_percent: number; off_percent: number }[]
  faculty: { designation: string; note: string }
}

export function bandRows(c: Pick<Cfg, 'bands' | 'exam'>) {
  const total = c.exam.total || c.exam.subjects.reduce((a, s) => a + Number(s.marks || 0), 0) || 300
  const bands = [...c.bands].sort((a, b) => b.min_percent - a.min_percent)
  return bands.map((b, i) => {
    const upper = i === 0 ? 100 : bands[i - 1].min_percent
    const lo = Math.ceil(total * b.min_percent / 100)
    const hi = i === 0 ? total : Math.ceil(total * upper / 100) - 1
    return { range: i === 0 ? `${b.min_percent}% and above` : `${b.min_percent}% to below ${upper}%`, marks: `${lo} to ${hi} of ${total}`, off: b.off_percent }
  }).concat(bands.length ? [{ range: `Below ${bands[bands.length - 1].min_percent}%`, marks: `Under ${Math.ceil(total * bands[bands.length - 1].min_percent / 100)} of ${total}`, off: 0 }] : [])
}

export default function IITFoundationPage() {
  const [tab, setTab] = useState('setup')
  return (
    <div>
      <PageHeader title="IIT Foundation" subtitle="Classes 6 to 10, from 2027-28. The website shows these same fees, exam and scholarship bands." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'setup', label: 'Fees and scholarships' }, { key: 'results', label: 'Selection exam results' }, { key: 'collections', label: 'IIT fee collections' }]} />
      <div className="mt-4">{tab === 'setup' ? <Setup /> : tab === 'results' ? <Results /> : <Collections />}</div>
    </div>
  )
}

function useEdit(perm: string) {
  const { can, hasRole } = useAuth()
  return hasRole('super_admin') || can(perm)
}

function Setup() {
  const toast = useToast()
  const edit = useEdit('settings:write')
  const q = useQuery({ queryKey: ['iit'], queryFn: () => api.get<Cfg>('/api/iit') })
  const [c, setC] = useState<Cfg | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (q.data) setC(JSON.parse(JSON.stringify(q.data))) }, [q.data])
  if (q.isLoading || !c) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const set = (f: (x: Cfg) => void) => setC(prev => { const n = JSON.parse(JSON.stringify(prev)); f(n); return n })
  const save = async () => {
    setBusy(true)
    try { await api.put('/api/iit', c); toast('success', 'Saved. The website shows the new numbers now.'); q.refetch() } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  const setup = async () => {
    setBusy(true)
    try {
      await api.put('/api/iit', c)
      const r = await api.post<any>('/api/iit/setup')
      toast('success', `${r.year}: ${r.fee_rows} fee rows set, ${r.sections_added} sections added.`)
    } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  const num = (v: string) => Number(v || 0)
  return (
    <div className="space-y-4">
      <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-800">Extra fees for the IIT stream, per year</h3>
        <p className="text-sm text-slate-500">These are on top of the normal school fees. The scholarship is taken off the IIT fee only, not the books.</p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[480px] text-sm">
            <thead className="text-left text-slate-500"><tr><th className="py-2">Class</th><th className="py-2">IIT fee (₹)</th><th className="py-2">IIT books (₹)</th><th className="py-2">Note</th></tr></thead>
            <tbody>{c.classes.map((r, i) => (
              <tr key={i} className="border-t border-slate-100">
                <td className="py-2 pr-2 font-medium">{r.class}</td>
                <td className="py-2 pr-2"><input className="input w-28" inputMode="numeric" value={r.fee} onChange={e => set(x => { x.classes[i].fee = num(e.target.value) })} /></td>
                <td className="py-2 pr-2"><input className="input w-28" inputMode="numeric" value={r.books} onChange={e => set(x => { x.classes[i].books = num(e.target.value) })} /></td>
                <td className="py-2"><input className="input" value={r.note} onChange={e => set(x => { x.classes[i].note = e.target.value })} /></td>
              </tr>))}</tbody>
          </table>
        </div>
      </div>

      <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-800">Selection exam</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="When"><input className="input" value={c.exam.when} onChange={e => set(x => { x.exam.when = e.target.value })} /></Field>
          <Field label="Who writes it"><input className="input" value={c.exam.who} onChange={e => set(x => { x.exam.who = e.target.value })} /></Field>
          <Field label="Starts in academic year"><input className="input" value={c.start_year} onChange={e => set(x => { x.start_year = e.target.value })} /></Field>
        </div>
        <div className="flex flex-wrap gap-3">{c.exam.subjects.map((s, i) => (
          <label key={i} className="flex items-center gap-2 text-sm"><span className="w-20 font-medium">{s.name}</span>
            <input className="input w-20" inputMode="numeric" value={s.marks} onChange={e => set(x => { x.exam.subjects[i].marks = num(e.target.value) })} /> marks</label>))}
        </div>
      </div>

      <div className="card space-y-3 p-4">
        <div className="flex items-center justify-between gap-2"><h3 className="font-semibold text-slate-800">Scholarship bands on the IIT fee</h3>
          <button className="btn-ghost" onClick={() => set(x => { x.bands.push({ min_percent: 70, off_percent: 10 }) })}>Add band</button></div>
        <div className="space-y-2">{c.bands.map((b, i) => (
          <div key={i} className="flex flex-wrap items-center gap-2 text-sm">
            <span>From</span><input className="input w-20" inputMode="decimal" value={b.min_percent} onChange={e => set(x => { x.bands[i].min_percent = num(e.target.value) })} /><span>% marks</span>
            <span className="ml-2">gets</span><input className="input w-20" inputMode="decimal" value={b.off_percent} onChange={e => set(x => { x.bands[i].off_percent = num(e.target.value) })} /><span>% off</span>
            <button className="btn-ghost text-red-600" onClick={() => set(x => { x.bands.splice(i, 1) })}>Remove</button>
          </div>))}
        </div>
        <SimpleTable columns={[{ key: 'range', label: 'Marks' }, { key: 'marks', label: 'Out of the total' }, { key: 'off', label: 'Off the IIT fee', render: r => r.off ? <b>{r.off}%</b> : 'No scholarship' }]} rows={bandRows(c)} />
      </div>

      <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-800">IIT faculty</h3>
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Staff designation"><input className="input" value={c.faculty.designation} onChange={e => set(x => { x.faculty.designation = e.target.value })} /></Field>
          <Field label="Note on the website"><input className="input" value={c.faculty.note} onChange={e => set(x => { x.faculty.note = e.target.value })} /></Field>
        </div>
        <p className="text-sm text-slate-500">When you hire them, add them under Staff with the designation "{c.faculty.designation}" and set their pay in Salary structures.</p>
      </div>

      {edit ? <><div className="flex flex-wrap gap-2">
        <button className="btn-primary" disabled={busy} onClick={save}>Save</button>
        <button className="btn-ghost" disabled={busy} onClick={setup}>Save and set up {c.start_year} fees and sections</button>
      </div>
      <p className="text-xs text-slate-500">Set up adds the IIT fee and IIT books fee to the {c.start_year} fee structure, copies this year's A and B sections into {c.start_year}, and adds an IIT section for each IIT class. You can run it again after changing the fees.</p></> : <p className="text-sm text-slate-500">Only the administrator can change these.</p>}
    </div>
  )
}

function Results() {
  const toast = useToast()
  const edit = useEdit('fees:write')
  const confirm = useConfirm()
  const cfg = useQuery({ queryKey: ['iit'], queryFn: () => api.get<Cfg>('/api/iit') })
  const q = useQuery({ queryKey: ['iit-results'], queryFn: () => api.get<any[]>('/api/iit/results') })
  const [search, setSearch] = useState('')
  const [pick, setPick] = useState<any>(null)
  const { hasRole, can } = useAuth()
  const qc = useQueryClient()
  const canFinal = hasRole('super_admin') || can('discounts:write')
  const [editing, setEditing] = useState<any>(null)
  const [filter, setFilter] = useState('')
  const saveFinal = async () => {
    try {
      const r = await api.patch(`/api/iit/results/${editing.id}/scholarship`, { scholarship_percent: Number(editing.pct), reason: editing.reason })
      toast('success', r.invoices_updated ? `Saved: ${r.scholarship_percent}% off the IIT fee. ${r.invoices_updated} unpaid bill(s) updated; Collect fee shows the new dues.` : `Saved: ${r.scholarship_percent}% off the IIT fee (the bills already had this figure).`)
      setEditing(null); q.refetch(); qc.invalidateQueries({ queryKey: ['fee-acc'] }); qc.invalidateQueries({ queryKey: ['iit-collections'] })
    } catch (e: any) { toast('error', e.message) }
  }
  const shown = (q.data || []).filter((r: any) => !filter || `${r.candidate_name} ${r.admission_no || ''} ${r.section_label || ''} ${r.for_class}`.toLowerCase().includes(filter.toLowerCase()))
  const [f, setF] = useState({ candidate_name: '', for_class: 'Class 7', maths: '', physics: '', chemistry: '' })
  const found = useQuery({ queryKey: ['iit-stu', search], queryFn: () => api.get<any>(`/api/students/records?q=${encodeURIComponent(search)}&page_size=8`), enabled: search.length >= 2 && !pick })
  const total = Number(f.maths || 0) + Number(f.physics || 0) + Number(f.chemistry || 0)
  const pct = cfg.data ? total * 100 / (cfg.data.exam.total || 300) : 0
  const off = cfg.data ? ([...cfg.data.bands].sort((a, b) => b.min_percent - a.min_percent).find(b => pct >= b.min_percent)?.off_percent || 0) : 0
  const add = async () => {
    try {
      await api.post('/api/iit/results', { student_id: pick?.id || null, candidate_name: pick ? '' : f.candidate_name, for_class: f.for_class,
        maths: Number(f.maths || 0), physics: Number(f.physics || 0), chemistry: Number(f.chemistry || 0) })
      toast('success', off ? `Saved with ${off}% off the IIT fee.` : 'Saved. No scholarship at this score.')
      setPick(null); setSearch(''); setF({ ...f, candidate_name: '', maths: '', physics: '', chemistry: '' }); q.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  return (
    <div className="space-y-4">
      {edit && <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-800">Add a result</h3>
        <Field label="Our student" hint="Type a name or admission number. For a new student, leave this empty and type the name below.">
          {pick ? <div className="flex items-center gap-2"><b>{pick.full_name}</b><button className="btn-ghost" onClick={() => setPick(null)}>Change</button></div>
            : <input className="input" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search students" />}
        </Field>
        {!pick && search.length >= 2 && (found.data?.items || []).length > 0 && (
          <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">{found.data.items.map((s: any) => (
            <button key={s.id} className="block w-full px-3 py-2 text-left text-sm hover:bg-slate-50" onClick={() => setPick(s)}>
              {s.full_name} <span className="text-slate-500">{s.admission_number} {s.section_label || ''}</span></button>))}</div>)}
        {!pick && <Field label="New student's name"><input className="input" value={f.candidate_name} onChange={e => setF({ ...f, candidate_name: e.target.value })} /></Field>}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Field label="Joining IIT in"><select className="input" value={f.for_class} onChange={e => setF({ ...f, for_class: e.target.value })}>{['Class 7', 'Class 8', 'Class 9', 'Class 10'].map(x => <option key={x}>{x}</option>)}</select></Field>
          {(['maths', 'physics', 'chemistry'] as const).map(k => <Field key={k} label={`${k[0].toUpperCase()}${k.slice(1)} (out of 100)`}><input className="input" inputMode="decimal" value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></Field>)}
        </div>
        <p className="text-sm text-slate-600">Total {total} of {cfg.data?.exam.total || 300} ({pct.toFixed(1)}%): {off ? <b>{off}% off the IIT fee</b> : 'no scholarship'}</p>
        <button className="btn-primary" disabled={!pick && !f.candidate_name.trim()} onClick={add}>Save result</button>
      </div>}
      {editing && <div className="card space-y-3 border-2 border-amber-300 p-4">
        <h3 className="font-semibold text-slate-800">Final scholarship for {editing.candidate_name}</h3>
        <p className="text-sm text-slate-600">Exam: {editing.total}/300 ({editing.percent}%). Band gives {editing.band}%. This is applied to the IIT fee only (never books) and becomes the final figure on this student's unpaid bills.</p>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="% off the IIT fee"><input className="input" inputMode="decimal" value={editing.pct} onChange={e => setEditing({ ...editing, pct: e.target.value })} /></Field>
          <Field label="Reason (kept in the record)"><input className="input" value={editing.reason} onChange={e => setEditing({ ...editing, reason: e.target.value })} placeholder="e.g. State rank in Olympiad" /></Field>
        </div>
        <div className="flex gap-2"><button className="btn-primary" disabled={editing.reason.trim().length < 3 || editing.pct === '' || Number(editing.pct) < 0 || Number(editing.pct) > 100} onClick={saveFinal}>Save final scholarship</button>
          <button className="btn-ghost" onClick={() => setEditing(null)}>Cancel</button></div>
      </div>}
      {!!(q.data || []).length && <input className="input max-w-sm" placeholder="Search name, admission no or section" value={filter} onChange={e => setFilter(e.target.value)} />}
      {q.isLoading ? <Spinner /> : !(q.data || []).length ? <Empty title="No selection exam results yet" /> :
        <SimpleTable rows={shown} columns={[
          { key: 'candidate_name', label: 'Student', render: r => <span>{r.candidate_name} {r.candidate_type === 'new' && <span className="ml-1 rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">New</span>}</span> },
          { key: 'for_class', label: 'IIT in' },
          { key: 'total', label: 'Marks', render: r => `${r.total} (${r.percent}%)` },
          { key: 'section_label', label: 'Section', render: r => r.section_label || '–' },
          { key: 'scholarship_percent', label: 'Scholarship', render: r => <span title={r.scholarship_note || ''}>{r.scholarship_percent ? <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">{r.scholarship_percent}% off</span> : '–'}{r.final && <span className="ml-1 rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">Final</span>}</span> },
          { key: 'edit', label: '', render: r => canFinal && r.student_id && <button className="btn-ghost btn-sm" onClick={() => setEditing({ ...r, pct: String(r.scholarship_percent ?? 0), reason: '', band: cfg.data ? ([...cfg.data.bands].sort((a, b) => b.min_percent - a.min_percent).find(b => r.percent >= b.min_percent)?.off_percent || 0) : 0 })}>Edit scholarship</button> },
          { key: 'id', label: '', render: r => edit && <button className="btn-ghost text-red-600" onClick={async () => { if (await confirm({ title: 'Remove this result?', message: 'Its scholarship is removed too.', confirmText: 'Remove', danger: true })) { await api.del(`/api/iit/results/${r.id}`); q.refetch() } }}>Remove</button> },
        ]} />}
      {cfg.data && <p className="text-xs text-slate-500">IIT fee per class: {cfg.data.classes.filter(c => c.fee).map(c => `${c.class} ${inr(c.fee)}`).join(', ')}.</p>}
    </div>
  )
}

// IIT fee and IIT books: charged (after scholarships) and collected, by class and by section, with each class teacher.
function Collections() {
  const years = useQuery({ queryKey: ['academics-current'], queryFn: () => api.get<any>('/api/academics/current') })
  const [year, setYear] = useState<string>('')
  const q = useQuery({ queryKey: ['iit-collections', year], queryFn: () => api.get<any>(`/api/iit/collections${year ? `?year_id=${year}` : ''}`) })
  const d = q.data
  const pct = (a: number, b: number) => (b ? `${Math.round(a * 100 / b)}%` : '–')
  const money = (k: string) => ({ key: k, label: '', render: (r: any) => inr(r[k] || 0) })
  const cols = (first: any[]) => [...first,
    { key: 'students', label: 'Students' },
    { key: 'scholarships', label: 'Scholarships' },
    { ...money('fee_charged'), label: 'IIT fee due (after scholarship)' },
    { ...money('fee_collected'), label: 'IIT fee collected', render: (r: any) => <span className="font-medium text-emerald-700">{inr(r.fee_collected || 0)} <span className="text-xs text-slate-500">({pct(r.fee_collected, r.fee_charged)})</span></span> },
    { ...money('fee_due'), label: 'IIT fee balance' },
    { ...money('books_charged'), label: 'IIT books due' },
    { ...money('books_collected'), label: 'IIT books collected', render: (r: any) => <span className="font-medium text-emerald-700">{inr(r.books_collected || 0)} <span className="text-xs text-slate-500">({pct(r.books_collected, r.books_charged)})</span></span> },
    { ...money('books_due'), label: 'IIT books balance' }]
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Academic year"><select className="input w-48" value={year || d?.year?.id || ''} onChange={e => setYear(e.target.value)}>
          {(years.data?.years || []).map((y: any) => <option key={y.id} value={y.id}>{y.name}{y.is_current ? ' (current)' : ''}</option>)}
        </select></Field>
      </div>
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} retry={q.refetch} /> : !d?.sections?.length ? <Empty title="No IIT sections in this year" /> : <>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {[['IIT students', String(d.totals.students)], ['IIT fee collected', `${inr(d.totals.fee_collected)} of ${inr(d.totals.fee_charged)}`],
            ['Scholarships given', inr(d.totals.fee_discount)], ['IIT books collected', `${inr(d.totals.books_collected)} of ${inr(d.totals.books_charged)}`]].map(([l, v]) => (
            <div key={l} className="card p-4"><div className="text-xs uppercase tracking-wide text-slate-500">{l}</div><div className="mt-1 text-lg font-semibold text-slate-800">{v}</div></div>))}
        </div>
        <div className="card p-4"><h3 className="mb-2 font-semibold text-slate-800">Class by class</h3>
          <SimpleTable rows={d.classes} columns={cols([{ key: 'class', label: 'Class' }, { key: 'sections', label: 'IIT sections' }])} /></div>
        <div className="card p-4"><h3 className="mb-2 font-semibold text-slate-800">Section by section, with class teachers</h3>
          <SimpleTable rows={d.sections} columns={cols([{ key: 'class', label: 'Class' }, { key: 'section', label: 'Section' }, { key: 'class_teacher', label: 'Class teacher', render: (r: any) => r.class_teacher || '–' }])} /></div>
        <p className="text-xs text-slate-500">When an invoice is paid in part, the payment is shared across its fee lines in proportion. Scholarships apply to the IIT fee only, never to IIT books.</p>
      </>}
    </div>
  )
}

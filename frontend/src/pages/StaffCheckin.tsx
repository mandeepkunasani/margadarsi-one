// Staff attendance by QR scan: the scan page, each staff member's own day, and the approvers' screen.
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, download, fmtDate, qs, today } from '../api'
import { useAuth } from '../auth'
import { Card, Empty, ErrorBox, Field, Modal, PageHeader, Spinner, useToast } from '../components/ui'

type Spot = { lat?: number; lng?: number; accuracy?: number; error?: string }

/** Read the phone's location once, only at the moment of marking. Nothing runs in the background. */
export function readLocation(): Promise<Spot> {
  return new Promise(ok => {
    if (!('geolocation' in navigator)) return ok({ error: 'This phone or browser cannot share location.' })
    navigator.geolocation.getCurrentPosition(
      p => ok({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: Math.round(p.coords.accuracy) }),
      e => ok({ error: e.code === 1 ? 'Location is turned off for this site. Allow location in your browser settings, then try again.'
        : 'Your location could not be read. Step outside or near a window and try again.' }),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 })
  })
}

const STATE: Record<string, [string, string]> = {
  approved: ['Present', 'bg-emerald-100 text-emerald-800'], pending: ['Waiting for approval', 'bg-amber-100 text-amber-800'],
  rejected: ['Not accepted', 'bg-red-100 text-red-700'], missed: ['Missed', 'bg-red-50 text-red-600'],
  now: ['On now', 'bg-sky-100 text-sky-800'], upcoming: ['Later', 'bg-slate-100 text-slate-500'],
  absent: ['Absent', 'bg-red-100 text-red-700'], leave: ['On leave', 'bg-violet-100 text-violet-800'],
}
const Pill = ({ s }: { s: string }) => { const [t, c] = STATE[s] || [s, 'bg-slate-100'] ; return <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${c}`}>{t}</span> }
const LOC_NOTE = 'Your location is checked only at the moment you mark attendance. It is not tracked, and only your distance from school is kept.'

// ───────── the page a poster's QR code opens ─────────
export function CheckinScan() {
  const token = new URLSearchParams(location.search).get('p') || ''
  const place = useQuery({ queryKey: ['checkin-place', token], queryFn: () => api.get('/api/staff-checkins/place' + qs({ token })), enabled: !!token, retry: false })
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<any>(null)
  const [err, setErr] = useState('')
  const mark = async () => {
    setBusy(true); setErr('')
    try {
      const at = await readLocation()
      if (at.error && place.data?.location_check) { setErr(at.error); return }
      setDone(await api.post('/api/staff-checkins/scan', { token, lat: at.lat, lng: at.lng, accuracy: at.accuracy }))
    } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  if (!token) return <div className="card"><Empty title="Scan the attendance poster with your phone camera" /></div>
  return (
    <div className="mx-auto max-w-md space-y-4">
      <PageHeader title="Mark my attendance" />
      {place.isLoading ? <Spinner /> : place.error ? <ErrorBox error={place.error} /> :
        <div className="card space-y-4 text-center">
          <div className="text-sm text-slate-500">{place.data.place === 'class' ? 'Classroom' : 'Staff check-in'}</div>
          <div className="text-3xl font-bold">{place.data.label}</div>
          {done ? <div className="space-y-2">
            <div className="text-5xl">{done.status === 'approved' ? '✅' : '🕘'}</div>
            <div className="font-semibold">{done.already ? 'Already marked' : done.status === 'approved' ? 'Marked present' : 'Sent for approval'}</div>
            <div className="text-sm text-slate-600">{done.period ? `Period ${done.period} (${done.period_time}) · ${done.subject}` : 'For today'} · {done.time}</div>
            {done.status === 'pending' && <div className="text-xs text-slate-500">The school's location isn't set yet, so the headmaster will accept this.</div>}
            <Link className="btn-ghost btn-sm" to="/my-attendance">See my day</Link>
          </div> : <>
            <button className="btn-primary w-full py-3 text-lg" disabled={busy} onClick={mark}>{busy ? 'Checking your location…' : '📍 Mark me present'}</button>
            {err && <div className="rounded-lg bg-red-50 p-3 text-left text-sm text-red-700">{err}
              <div className="mt-2"><Link className="font-semibold underline" to="/my-attendance">Ask the headmaster for a manual entry</Link></div></div>}
            <p className="text-xs text-slate-500">{place.data.location_check ? `You need to be within ${place.data.radius_m} m of the school. ` : ''}{LOC_NOTE}</p>
          </>}
        </div>}
    </div>
  )
}

// ───────── a staff member's own day ─────────
export function MyStaffAttendance() {
  const q = useQuery({ queryKey: ['my-checkins'], queryFn: () => api.get('/api/staff-checkins/mine') })
  const [form, setForm] = useState({ on_date: today(), period_id: '', reason: '' })
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  const ask = async () => {
    setBusy(true)
    try {
      const at = form.on_date === today() ? await readLocation() : {}
      await api.post('/api/staff-checkins/manual', { on_date: form.on_date, period_id: form.period_id ? Number(form.period_id) : null, reason: form.reason,
        lat: (at as Spot).lat, lng: (at as Spot).lng, accuracy: (at as Spot).accuracy })
      toast('success', 'Sent to the headmaster')
      setForm({ ...form, period_id: '', reason: '' }); q.refetch()
    } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const d = q.data
  const open = d.day.periods.filter((p: any) => ['missed', 'now', 'upcoming', 'rejected'].includes(p.state))
  return (
    <div className="space-y-5">
      <PageHeader title="My attendance" subtitle="Scan the poster in each class you teach (other staff: the poster in the headmaster's room). A scan at school counts straight away." />
      <Card title={`Today, ${fmtDate(d.date)}`}>
        {d.holiday ? <Empty title={`No school today: ${d.holiday}`} /> : d.teacher ?
          <div className="divide-y divide-slate-100">{d.day.periods.length ? d.day.periods.map((p: any) => (
            <div key={p.period_id} className="flex items-center gap-3 py-2 text-sm">
              <div className="w-20 font-semibold">Period {p.period}<div className="text-xs font-normal text-slate-500">{p.time}</div></div>
              <div className="flex-1">{p.class} · {p.subject}{p.at && <span className="text-xs text-slate-500"> · {p.method === 'manual' ? 'manual' : 'scanned'} {p.at}</span>}</div>
              <Pill s={p.state} />
            </div>)) : <Empty title="No periods on your timetable today" />}</div> :
          <div className="flex items-center justify-between text-sm"><span>Check-in{d.day.office.at ? ` at ${d.day.office.at}` : ''}</span><Pill s={d.day.office.state} /></div>}
      </Card>
      <Card title="Couldn't scan? Ask for a manual entry">
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Day"><input type="date" className="input" max={today()} value={form.on_date} onChange={e => setForm({ ...form, on_date: e.target.value, period_id: '' })} /></Field>
          {d.teacher && <Field label="Period"><select className="input" value={form.period_id} onChange={e => setForm({ ...form, period_id: e.target.value })}>
            <option value="">Choose a period</option>
            {(form.on_date === d.date ? open : d.day.periods).map((p: any) => <option key={p.period_id} value={p.period_id}>Period {p.period} · {p.class} · {p.subject}</option>)}</select></Field>}
          <Field label="Reason"><input className="input" placeholder="e.g. phone battery was dead" value={form.reason} onChange={e => setForm({ ...form, reason: e.target.value })} /></Field>
        </div>
        {form.on_date !== d.date && d.teacher && <p className="mt-1 text-xs text-slate-500">For an earlier day the periods shown are today's; pick the period number you taught.</p>}
        <button className="btn-primary mt-3" disabled={busy || form.reason.trim().length < 3 || (d.teacher && !form.period_id)} onClick={ask}>{busy ? 'Sending…' : 'Send to the headmaster'}</button>
        <p className="mt-2 text-xs text-slate-500">{LOC_NOTE}</p>
      </Card>
      <Card title="Recent">
        {!d.recent.length ? <Empty title="Nothing marked yet" /> : <div className="divide-y divide-slate-100">{d.recent.map((r: any) => (
          <div key={r.id} className="flex items-center gap-3 py-2 text-sm">
            <div className="w-24 text-slate-500">{fmtDate(r.date)}</div>
            <div className="flex-1">{r.period ? `Period ${r.period} · ${r.where}` : r.where} · {r.method === 'manual' ? 'manual' : 'scan'}{r.time && ` ${r.time}`}</div>
            <Pill s={r.status} />
          </div>))}</div>}
      </Card>
    </div>
  )
}

// ───────── approvers: admin, chairman, directors, headmaster ─────────
const TABS = [['grid', 'Period by period'], ['requests', 'Manual requests'], ['month', 'Monthly summary'], ['posters', 'Posters & location']] as const

export function StaffAttendanceBoard() {
  const [tab, setTab] = useState<string>('grid')
  const [on, setOn] = useState(today())
  const pend = useQuery({ queryKey: ['checkin-pending'], queryFn: () => api.get('/api/staff-checkins/pending-count'), refetchInterval: 60000 })
  return (
    <div className="space-y-4">
      <PageHeader title="Staff attendance" subtitle="Teachers scan the QR poster in each class at the start of every period; other staff scan the poster in the headmaster's room. Scans at school count automatically. Manual entries wait for you."
        actions={<input type="date" className="input" value={on} onChange={e => setOn(e.target.value)} />} />
      <div className="flex flex-wrap gap-2">{TABS.map(([k, l]) => (
        <button key={k} className={tab === k ? 'btn-primary btn-sm' : 'btn-ghost btn-sm'} onClick={() => setTab(k)}>
          {l}{k === 'requests' && pend.data?.pending ? <span className="ml-1 rounded-full bg-amber-500 px-1.5 text-[10px] text-white">{pend.data.pending}</span> : null}</button>))}</div>
      {tab === 'grid' && <Grid on={on} />}
      {tab === 'requests' && <Requests on={on} setOn={setOn} days={pend.data?.days || {}} onChange={() => pend.refetch()} />}
      {tab === 'month' && <Month on={on} />}
      {tab === 'posters' && <Posters />}
    </div>
  )
}

type Target = { staff_id: number; name: string; period_id?: number; label: string; teacher: boolean }

function MarkModal({ t, on, onClose, onDone }: { t: Target | null; on: string; onClose: () => void; onDone: () => void }) {
  const [status, setStatus] = useState('present')
  const [whole, setWhole] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const toast = useToast()
  const save = async () => {
    if (!t) return
    if (reason.trim().length < 3) { setErr('Write a short reason, at least 3 letters.'); return }
    setBusy(true); setErr('')
    try {
      const r = await api.post('/api/staff-checkins/mark', { staff_id: t.staff_id, on_date: on, status, reason,
        period_id: t.period_id && !whole ? t.period_id : null })
      const word = status === 'present' ? 'present' : status === 'absent' ? 'absent' : 'on leave'
      toast('success', `Saved: ${r.name} marked ${word}${t.period_id && !whole ? ' for this period' : ' for the whole day'}`)
      setReason(''); setWhole(false); setStatus('present'); onDone(); onClose()
    } catch (e: any) { setErr(e.message || 'Could not save. Check your connection and try again.') } finally { setBusy(false) }
  }
  return (
    <Modal open={!!t} title={t ? `Mark ${t.name}` : ''} onClose={onClose}>
      {t && <div className="space-y-3 text-sm">
        <div className="text-slate-600">{fmtDate(on)} · {t.period_id && !whole ? t.label : 'Whole day'}</div>
        <div className="grid grid-cols-3 gap-2">{[['present', '✓ Present'], ['absent', '✗ Absent'], ['leave', '🏖️ Leave']].map(([k, l]) =>
          <button key={k} type="button" className={status === k ? 'btn-primary' : 'btn-ghost'} onClick={() => setStatus(k)}>{l}</button>)}</div>
        {t.period_id && t.teacher && <label className="flex items-center gap-2"><input type="checkbox" checked={whole} onChange={e => setWhole(e.target.checked)} /> Apply to all their periods today</label>}
        <Field label="Reason (kept in the record)"><input className="input" value={reason} placeholder="For example: taught the class, scanner not working" onChange={e => setReason(e.target.value)} /></Field>
        {err && <div className="rounded-lg bg-red-50 p-2 text-red-700">{err}</div>}
        <button className="btn-primary w-full" disabled={busy} onClick={save}>{busy ? 'Saving…' : 'Save'}</button>
      </div>}
    </Modal>
  )
}

function Grid({ on }: { on: string }) {
  const q = useQuery({ queryKey: ['checkin-grid', on], queryFn: () => api.get('/api/staff-checkins/grid' + qs({ on })), refetchInterval: 60000 })
  const [find, setFind] = useState('')
  const [target, setTarget] = useState<Target | null>(null)
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const g = q.data
  if (g.holiday) return <div className="card"><Empty title={`No school on ${fmtDate(g.date)}: ${g.holiday}`} /></div>
  const f = find.trim().toLowerCase()
  const t = g.teachers.filter((r: any) => !f || r.name.toLowerCase().includes(f))
  const o = g.others.filter((r: any) => !f || `${r.name} ${r.role}`.toLowerCase().includes(f))
  const cell = (r: any, pid: number) => {
    const p = r.periods.find((x: any) => x.period_id === pid)
    if (!p) return <td key={pid} className="border-l border-slate-100 p-1 text-center text-slate-300">·</td>
    const c = { approved: 'bg-emerald-100 text-emerald-800', pending: 'bg-amber-100 text-amber-800', missed: 'bg-red-100 text-red-700',
      rejected: 'bg-red-100 text-red-700', now: 'bg-sky-100 text-sky-800', upcoming: 'bg-slate-50 text-slate-400',
      absent: 'bg-red-100 text-red-700', leave: 'bg-violet-100 text-violet-800' }[p.state as string]
    const how = p.method === 'manual' ? '✓ manual' : p.method === 'admin' ? '✓ marked' : p.method === 'register' ? '✓ register' : `✓ ${p.at}`
    return <td key={pid} className="border-l border-slate-100 p-1"><button type="button" className={`w-full rounded px-1 py-0.5 text-center text-[10px] leading-tight ${c}`}
      title={`${p.subject} · ${STATE[p.state]?.[0]}${p.at ? ' · ' + p.at : ''} · tap to mark`}
      onClick={() => setTarget({ staff_id: r.staff_id, name: r.name, period_id: pid, label: `Period ${p.period} · ${p.class} · ${p.subject}`, teacher: true })}>
      {p.class.replace('Class ', '')}<br />{p.state === 'approved' ? how : STATE[p.state]?.[0]}</button></td>
  }
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[['Periods taught', `${g.totals.attended} of ${g.totals.scheduled}`], ['Periods missed', g.totals.missed], ['Waiting for you', g.totals.pending],
          ['Other staff checked in', `${g.totals.staff_checked_in} of ${g.totals.staff}`]].map(([l, v]) =>
          <div key={l as string} className="card p-3"><div className="text-xs text-slate-500">{l}</div><div className="text-xl font-bold">{v}</div></div>)}
      </div>
      <div className="rounded-lg bg-sky-50 p-3 text-sm text-sky-900">To mark someone yourself, tap a period box or a <b>Mark</b> button, choose Present, Absent or Leave, write a reason and press Save. It counts straight away, no request needed.</div>
      <input className="input" placeholder="Search a name" value={find} onChange={e => setFind(e.target.value)} />
      <MarkModal t={target} on={on} onClose={() => setTarget(null)} onDone={() => q.refetch()} />
      <Card title="Teachers, period by period">
        <div className="overflow-x-auto"><table className="w-full text-sm">
          <thead><tr className="text-xs text-slate-500"><th className="p-1 text-left">Teacher</th>{g.periods.map((p: any) => <th key={p.id} className="p-1">P{p.number}<div className="font-normal">{p.time.split('–')[0]}</div></th>)}<th className="p-1">Done</th></tr></thead>
          <tbody>{t.map((r: any) => <tr key={r.staff_id} className="border-t border-slate-100">
            <td className="whitespace-nowrap p-1 font-medium">{r.name}
              <button className="ml-1 rounded bg-slate-100 px-1.5 text-[10px] font-semibold text-slate-700" onClick={() => setTarget({ staff_id: r.staff_id, name: r.name, label: 'Whole day', teacher: true })}>Mark</button>
              {r.day_status && <span className="ml-1 text-[10px] text-slate-500">{r.day_status.replace('_', ' ')}</span>}</td>{g.periods.map((p: any) => cell(r, p.id))}
            <td className="p-1 text-center text-xs font-semibold">{r.attended}/{r.scheduled}</td></tr>)}</tbody>
        </table></div>
        {!t.length && <Empty title="No teachers with periods on this day" />}
      </Card>
      <Card title="Office, transport and other staff">
        <div className="divide-y divide-slate-100">{o.map((r: any) => (
          <div key={r.staff_id} className="flex items-center gap-3 py-1.5 text-sm">
            <div className="flex-1">{r.name} <span className="text-xs text-slate-500">· {r.role}</span></div>
            {(r.office.at || r.office.method) && <span className="text-xs text-slate-500">{({ manual: 'manual', admin: 'marked', register: 'register', scan: 'scanned' } as any)[r.office.method] || ''} {r.office.at || ''}</span>}
            <Pill s={r.office.state === 'upcoming' ? 'upcoming' : r.office.state} />
            <button className="btn-ghost btn-sm" onClick={() => setTarget({ staff_id: r.staff_id, name: r.name, label: 'Whole day', teacher: false })}>Mark</button>
          </div>))}</div>
      </Card>
    </div>
  )
}

function Requests({ on, setOn, days, onChange }: { on: string; setOn: (d: string) => void; days: Record<string, number>; onChange: () => void }) {
  const q = useQuery({ queryKey: ['checkin-list', on], queryFn: () => api.get('/api/staff-checkins' + qs({ on })) })
  const toast = useToast()
  const [note, setNote] = useState<Record<number, string>>({})
  const act = async (id: number, decision: string) => {
    try { await api.post(`/api/staff-checkins/${id}/decide`, { decision, note: note[id] || '' }); q.refetch(); onChange() } catch (e: any) { toast('error', e.message) }
  }
  const all = async () => {
    try { const r = await api.post('/api/staff-checkins/approve-all', { on }); toast('success', `${r.approved} accepted`); q.refetch(); onChange() } catch (e: any) { toast('error', e.message) }
  }
  const other = Object.entries(days).filter(([d]) => d !== on)
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const pending = q.data.items.filter((r: any) => r.status === 'pending')
  const rest = q.data.items.filter((r: any) => r.status !== 'pending' && r.method === 'manual')
  const loc = (r: any) => r.location === 'ok' ? `${r.distance_m} m from school` : r.location === 'unavailable' ? '⚠️ location was off' :
    r.location === 'earlier_day' ? 'for an earlier day' : r.location === 'not_set' ? 'school location not set' : ''
  return (
    <div className="space-y-4">
      {other.length > 0 && <div className="card flex flex-wrap items-center gap-2 p-3 text-sm">Also waiting:{other.map(([d, n]) =>
        <button key={d} className="btn-ghost btn-sm" onClick={() => setOn(d)}>{fmtDate(d)} ({n})</button>)}</div>}
      <Card title={`Waiting for approval, ${fmtDate(on)}`} actions={pending.length > 1 && <button className="btn-primary btn-sm" onClick={all}>Accept all {pending.length}</button>}>
        {!pending.length ? <Empty title="Nothing waiting for this day" /> : <div className="divide-y divide-slate-100">{pending.map((r: any) => (
          <div key={r.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
            <div className="min-w-[12rem] flex-1"><div className="font-medium">{r.name} <span className="text-xs text-slate-500">· {r.role}</span></div>
              <div className="text-xs text-slate-500">{r.period ? `Period ${r.period} (${r.period_time}) · ${r.where} · ${r.subject}` : r.where} · {r.method}{r.time && ` at ${r.time}`} · {loc(r)}</div>
              {r.reason && <div className="text-xs">“{r.reason}”</div>}</div>
            <input className="input w-40 py-1 text-xs" placeholder="Note (optional)" value={note[r.id] || ''} onChange={e => setNote({ ...note, [r.id]: e.target.value })} />
            <button className="btn-primary btn-sm" onClick={() => act(r.id, 'approve')}>Accept</button>
            <button className="btn-ghost btn-sm text-red-600" onClick={() => act(r.id, 'reject')}>Turn down</button>
          </div>))}</div>}
      </Card>
      {rest.length > 0 && <Card title="Manual entries already decided">
        <div className="divide-y divide-slate-100">{rest.map((r: any) => (
          <div key={r.id} className="flex items-center gap-3 py-1.5 text-sm"><div className="flex-1">{r.name} · {r.period ? `Period ${r.period} · ${r.where}` : r.where}{r.decision_note && <span className="text-xs text-slate-500"> · {r.decision_note}</span>}</div>
            <Pill s={r.status} />
            <button className="btn-ghost btn-sm" onClick={() => act(r.id, r.status === 'approved' ? 'reject' : 'approve')}>{r.status === 'approved' ? 'Turn down' : 'Accept'}</button></div>))}</div>
      </Card>}
    </div>
  )
}

function Month({ on }: { on: string }) {
  const [y, m] = on.split('-').map(Number)
  const q = useQuery({ queryKey: ['checkin-month', y, m], queryFn: () => api.get('/api/staff-checkins/month' + qs({ year: y, month: m })) })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const rows = q.data.rows
  const csv = () => {
    const head = ['Name', 'Role', 'Counted in', 'Scheduled', 'Attended', 'Waiting', 'Missed', 'Rate %', 'Days present', 'Days on leave']
    const body = rows.map((r: any) => [r.name, r.role, r.unit, r.scheduled, r.attended, r.pending, r.missed, r.rate ?? '', r.days_present, r.days_leave])
    const text = [head, ...body].map(l => l.map((v: any) => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n')
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' })); a.download = `staff-attendance-${y}-${m}.csv`; a.click()
  }
  return (
    <Card title={`${new Date(y, m - 1).toLocaleString('en-IN', { month: 'long', year: 'numeric' })} · ${q.data.school_days} school days so far`} actions={<button className="btn-ghost btn-sm" onClick={csv}>⬇️ Download</button>}>
      <div className="overflow-x-auto"><table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-slate-500"><th className="p-1">Name</th><th className="p-1">Role</th><th className="p-1">Attended</th><th className="p-1">Waiting</th><th className="p-1">Missed</th><th className="p-1">Rate</th><th className="p-1">Days present</th><th className="p-1">Leave</th></tr></thead>
        <tbody>{rows.map((r: any) => <tr key={r.staff_id} className="border-t border-slate-100">
          <td className="p-1 font-medium">{r.name}</td><td className="p-1 text-xs text-slate-500">{r.role}</td>
          <td className="p-1">{r.attended} of {r.scheduled} {r.unit}</td><td className="p-1">{r.pending || ''}</td>
          <td className={`p-1 ${r.missed ? 'text-red-600' : ''}`}>{r.missed}</td>
          <td className="p-1">{r.rate == null ? '–' : <span className={r.rate >= 90 ? 'text-emerald-700' : r.rate >= 75 ? 'text-amber-700' : 'text-red-600'}>{r.rate}%</span>}</td>
          <td className="p-1">{r.days_present}</td><td className="p-1">{r.days_leave || ''}</td></tr>)}</tbody>
      </table></div>
    </Card>
  )
}

function Posters() {
  const { can } = useAuth()
  const toast = useToast()
  const set = useQuery({ queryKey: ['checkin-settings'], queryFn: () => api.get('/api/staff-checkins/settings') })
  const list = useQuery({ queryKey: ['checkin-posters'], queryFn: () => api.get('/api/staff-checkins/posters') })
  const [radius, setRadius] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const go = async (which: string) => { try { await download('/api/staff-checkins/posters.pdf' + qs({ which }), undefined, true) } catch (e: any) { toast('error', e.message) } }
  const here = async () => {
    setBusy(true)
    try {
      const at = await readLocation()
      if (at.error) throw new Error(at.error)
      await api.put('/api/staff-checkins/settings', { lat: at.lat, lng: at.lng, radius_m: radius ?? set.data?.radius_m ?? 50 })
      toast('success', `School location saved (your phone was accurate to about ${at.accuracy} m)`); set.refetch()
    } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  const saveRadius = async () => {
    try { await api.put('/api/staff-checkins/settings', { lat: set.data.lat, lng: set.data.lng, radius_m: radius }); toast('success', 'Saved'); set.refetch() } catch (e: any) { toast('error', e.message) }
  }
  const replace = async (which: string) => {
    if (!confirm('Replace this poster? The old printed one stops working, so put up the new one straight away.')) return
    try { await api.post('/api/staff-checkins/posters/rotate', { which }); toast('success', 'Replaced. Print the new poster now.'); list.refetch(); go(which) } catch (e: any) { toast('error', e.message) }
  }
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title="School location">
        {set.isLoading ? <Spinner /> : set.error ? <ErrorBox error={set.error} /> : <div className="space-y-3 text-sm">
          {set.data.set ? <p>Scans count only within <b>{set.data.radius_m} m</b> of the point saved at the school.</p>
            : <p className="rounded-lg bg-amber-50 p-3 text-amber-800">The school's exact location isn't saved yet, so scans wait for approval instead of counting straight away. Stand in the middle of the school campus and press the button below.</p>}
          {can('settings:write') ? <>
            <button className="btn-primary" disabled={busy} onClick={here}>{busy ? 'Reading location…' : '📍 Use my current location as the school'}</button>
            <Field label="Allowed distance (metres)"><div className="flex gap-2"><input type="number" min={20} max={1000} className="input w-28" value={radius ?? set.data.radius_m} onChange={e => setRadius(Number(e.target.value))} />
              {set.data.set && <button className="btn-ghost btn-sm" disabled={radius == null} onClick={saveRadius}>Save</button>}</div></Field>
          </> : <p className="text-xs text-slate-500">Only the admin can change the school's location.</p>}
          <p className="text-xs text-slate-500">Phones are often 10 to 25 m off indoors, so up to 25 m of that error is allowed on top of this distance.</p>
        </div>}
      </Card>
      <Card title="QR posters" actions={<button className="btn-primary btn-sm" onClick={() => go('all')}>🖨️ Print all</button>}>
        <p className="mb-2 text-xs text-slate-500">One poster for each classroom, plus one for the headmaster's room. If a poster is copied or photographed, replace it: the old one stops working.</p>
        {list.isLoading ? <Spinner /> : list.error ? <ErrorBox error={list.error} /> : <div className="max-h-96 divide-y divide-slate-100 overflow-y-auto">{list.data.posters.map((p: any) => (
          <div key={p.code} className="flex items-center gap-2 py-1.5 text-sm"><div className="flex-1">{p.label}{p.version > 1 && <span className="text-xs text-slate-400"> · version {p.version}</span>}</div>
            <button className="btn-ghost btn-sm" onClick={() => go(p.code)}>Print</button>
            <button className="btn-ghost btn-sm" onClick={() => replace(p.code)}>Replace</button></div>))}</div>}
      </Card>
    </div>
  )
}

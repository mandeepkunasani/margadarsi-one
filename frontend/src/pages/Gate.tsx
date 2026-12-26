// QR gate passes. The office, administrators or the class teacher make a pass; parents and students only see it.
// The watchman, the office or the class teacher scans it. Someone not registered collecting: the watchman takes their photo.
import { useQuery } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { api, fmtDate, today } from '../api'
import { useAuth } from '../auth'
import { QrScanner } from '../components/QrScanner'
import { Card, Empty, ErrorBox, Field, PageHeader, Spinner, useToast } from '../components/ui'
import { uploadImage } from './Extras'

const STATUS: Record<string, string> = { active: 'Ready to scan', used: 'Used', cancelled: 'Cancelled' }

export function MyGatePasses() {
  const { hasRole } = useAuth()
  const asStudent = hasRole('student') && !hasRole('parent')
  const q = useQuery({ queryKey: ['gate-mine'], queryFn: () => api.get<any>('/api/gate/passes/mine') })
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  return (
    <div className="space-y-4">
      <PageHeader title="Gate pass" subtitle={asStudent
        ? 'Passes are made by the school office or your class teacher. When one is made for you it shows here; show the QR at the gate.'
        : 'Need to take your child home early or visit the school? Ask the office or the class teacher: they make the pass and it shows here. Show the QR to the watchman; it works once, on its day.'} />
      {(q.data?.passes || []).length === 0 ? <div className="card"><Empty title="No passes yet" /></div> :
        <div className="grid gap-3 md:grid-cols-2">{q.data.passes.map((t: any) => <PassCard key={t.id} t={t} />)}</div>}
    </div>
  )
}

function PassCard({ t, onCancel }: { t: any; onCancel?: () => void }) {
  return (
    <div className={`card flex gap-4 p-4 ${t.status !== 'active' ? 'opacity-70' : ''}`}>
      {t.qr_svg ? <div className="h-32 w-32 shrink-0 rounded-lg bg-white p-1 [&>svg]:h-full [&>svg]:w-full" dangerouslySetInnerHTML={{ __html: t.qr_svg }} />
        : <div className="grid h-32 w-32 shrink-0 place-items-center rounded-lg bg-slate-100 text-xs text-slate-500">{STATUS[t.status]}</div>}
      <div className="min-w-0 text-sm">
        <div className="font-semibold text-slate-800">{t.kind === 'visit' ? 'Visit' : 'Early pickup'} · {fmtDate(t.valid_on)}</div>
        <div>{t.student} · {t.section}</div>
        <div className="text-slate-600">{t.kind === 'visit' ? 'Visitor' : 'Collected by'}: <b>{t.collector_name}</b>{t.collector_relation ? ` (${t.collector_relation})` : ''}</div>
        {t.needs_photo && <div className="text-xs text-amber-700">Not a registered parent: the watchman will take a photo</div>}
        <div className={`mt-1 inline-block rounded-full px-2 py-0.5 text-xs ${t.status === 'active' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-600'}`}>{STATUS[t.status] || t.status}</div>
        {onCancel && t.status === 'active' && <button className="ml-2 text-xs text-red-600 underline" onClick={onCancel}>Cancel</button>}
      </div>
    </div>
  )
}

/** Office, administrators and class teachers make the pass; it appears in the parent and student portals. */
export function IssuePass() {
  const toast = useToast()
  const [qs, setQs] = useState('')
  const kids = useQuery({ queryKey: ['gate-students', qs], queryFn: () => api.get<any[]>(`/api/gate/students?q=${encodeURIComponent(qs)}`), retry: false })
  const [f, setF] = useState<any>({ kind: 'pickup', who: '', valid_on: today() })
  const [made, setMade] = useState<any>(null)
  if (kids.error) return null  // not allowed to make passes
  const list: any[] = kids.data || []
  const kid = list.find(k => k.id === f.student_id)
  const make = async (e: React.FormEvent) => {
    e.preventDefault()
    const body: any = { student_id: f.student_id, kind: f.kind, reason: f.reason || '', to_meet: f.to_meet || '', valid_on: f.valid_on }
    if (f.who === 'other') Object.assign(body, { collector_name: f.name || '', collector_relation: f.relation || '', collector_phone: f.phone || '' })
    else body.guardian_id = Number(f.who) || undefined
    try { const t = await api.post('/api/gate/passes', body); setMade(t); toast('success', 'Pass made. The parents see it in their portal.'); setF({ kind: 'pickup', who: '', valid_on: today() }) }
    catch (err: any) { toast('error', err.message) }
  }
  return (
    <Card title="Make a gate pass">
      <form onSubmit={make} className="grid gap-3 md:grid-cols-2">
        <Field label="Find student (name or admission no.)"><input className="input" value={qs} onChange={e => setQs(e.target.value)} placeholder="Type to search" /></Field>
        <Field label="Student"><select className="input" required value={f.student_id || ''} onChange={e => setF({ ...f, student_id: Number(e.target.value), who: '' })}>
          <option value="">Choose…</option>{list.map(k => <option key={k.id} value={k.id}>{k.name} · {k.section} · {k.admission_number}</option>)}</select></Field>
        <Field label="Pass for"><select className="input" value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })}>
          <option value="pickup">Taking the child home early</option><option value="visit">Parent visiting the school</option></select></Field>
        <Field label={f.kind === 'visit' ? 'Who is visiting?' : 'Who is collecting?'}><select className="input" required value={f.who} onChange={e => setF({ ...f, who: e.target.value })}>
          <option value="">Choose…</option>
          {(kid?.guardians || []).map((g: any) => <option key={g.id} value={g.id}>{g.name} ({g.relation}, registered)</option>)}
          <option value="other">Someone else (photo at the gate)</option></select></Field>
        {f.who === 'other' && <>
          <Field label="Their name"><input className="input" required value={f.name || ''} onChange={e => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Relation to the child"><input className="input" required placeholder="Uncle, aunt, grandfather…" value={f.relation || ''} onChange={e => setF({ ...f, relation: e.target.value })} /></Field>
          <Field label="Their mobile"><input className="input" type="tel" required value={f.phone || ''} onChange={e => setF({ ...f, phone: e.target.value })} /></Field>
        </>}
        {f.kind === 'visit' && <Field label="To meet"><input className="input" placeholder="Class teacher, headmaster, office…" value={f.to_meet || ''} onChange={e => setF({ ...f, to_meet: e.target.value })} /></Field>}
        <Field label="Date"><input className="input" type="date" min={today()} value={f.valid_on} onChange={e => setF({ ...f, valid_on: e.target.value || today() })} /></Field>
        <Field label="Reason"><input className="input" value={f.reason || ''} onChange={e => setF({ ...f, reason: e.target.value })} /></Field>
        <div className="md:col-span-2"><button className="btn-primary" disabled={!f.student_id || !f.who}>Make pass</button></div>
      </form>
      {made && <div className="mt-4"><PassCard t={made} onCancel={async () => { await api.post(`/api/gate/passes/${made.id}/cancel`); setMade({ ...made, status: 'cancelled', qr_svg: '' }) }} /></div>}
    </Card>
  )
}

export function GateScanner() {
  const toast = useToast()
  const { can } = useAuth()
  const gate = can('gate:write')
  const [res, setRes] = useState<any>(null)
  const [err, setErr] = useState('')
  const [photo, setPhoto] = useState<{ url: string; view_url: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [scanning, setScanning] = useState(true)
  const fileRef = useRef<HTMLInputElement>(null)
  const today_ = useQuery({ queryKey: ['gate-today'], queryFn: () => api.get<any[]>('/api/gate/today'), refetchInterval: 30_000 })
  const check = async (code: string) => {
    setScanning(false); setErr(''); setPhoto(null)
    try { setRes(await api.get(`/api/gate/scan?code=${encodeURIComponent(code)}`)) } catch (e: any) { setRes(null); setErr(e.message) }
  }
  const reset = () => { setRes(null); setErr(''); setPhoto(null); setScanning(true) }
  const take = async (file?: File) => {
    if (!file) return
    setBusy(true)
    try { setPhoto(await uploadImage(file, 'gate_photo', 900)) } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  const admit = async () => {
    setBusy(true)
    try {
      const r = await api.post('/api/gate/scan/admit', { code: res.code, photo_url: photo?.url || '' })
      toast('success', r.kind === 'visit' ? `${r.collector} let in at ${r.at}` : `${r.student} let go with ${r.collector} at ${r.at}. Parents told.`)
      today_.refetch(); reset()
    } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-4">
      <PageHeader title="Gate scanner" subtitle={gate
        ? "Scan the QR pass on the parent's or student's phone. Let the child go only when it says OK. Not a registered parent? Take their photo first."
        : 'Parent at your classroom door with a QR pass? Scan it here. You can let a child go from your own class, or the class you are teaching right now. Not a registered parent? Take their photo first.'} />
      <IssuePass />
      {scanning && <Card title="Scan a pass"><QrScanner onCode={check} /><p className="mt-2 text-xs text-slate-500">Hold the phone's QR code inside the box.</p></Card>}
      {err && <div className="card border-2 border-red-400 p-4"><div className="text-lg font-bold text-red-700">✗ {err}</div>
        <button className="btn-ghost mt-3" onClick={reset}>Scan again</button></div>}
      {res && (
        <div className={`card border-2 p-4 ${res.ok ? 'border-emerald-400' : 'border-red-400'}`}>
          <div className={`mb-3 text-xl font-bold ${res.ok ? 'text-emerald-700' : 'text-red-700'}`}>{res.ok ? '✓ Valid pass' : '✗ Do not let go'}</div>
          {!res.ok && <ul className="mb-3 list-disc pl-5 text-sm text-red-700">{res.problems.map((x: string) => <li key={x}>{x}</li>)}</ul>}
          <div className="flex gap-4">
            {res.student_photo ? <img src={res.student_photo} alt="" className="h-24 w-20 rounded object-cover" /> : <div className="grid h-24 w-20 place-items-center rounded bg-slate-100 text-2xl">🧒</div>}
            <div className="text-sm">
              <div className="text-base font-semibold">{res.student}</div>
              <div>{res.section} · Adm. {res.admission_number}</div>
              <div className="mt-2">{res.kind === 'visit' ? 'Visitor' : 'Collected by'}: <b>{res.collector_name}</b>{res.collector_relation ? ` (${res.collector_relation})` : ''}</div>
              <div>Phone: {res.collector_phone || '—'}</div>
              {res.kind === 'visit' && res.to_meet && <div>To meet: {res.to_meet}</div>}
              {res.reason && <div className="text-slate-600">Reason: {res.reason}</div>}
              <div className={`mt-1 inline-block rounded-full px-2 py-0.5 text-xs ${res.registered ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}`}>
                {res.registered ? 'Registered parent / guardian' : 'NOT a registered parent: take a photo'}</div>
            </div>
          </div>
          {res.ok && res.needs_photo && (
            <div className="mt-4">
              <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={e => take(e.target.files?.[0])} />
              {photo ? <div className="flex items-center gap-3"><img src={photo.view_url} alt="" className="h-24 w-24 rounded object-cover" />
                <button className="btn-ghost btn-sm" onClick={() => fileRef.current?.click()}>Take again</button></div>
                : <button className="btn-primary" disabled={busy} onClick={() => fileRef.current?.click()}>📷 Take photo of {res.collector_name}</button>}
            </div>
          )}
          <div className="mt-4 flex gap-2">
            {res.ok && <button className="btn-primary" disabled={busy || (res.needs_photo && !photo)} onClick={admit}>{res.kind === 'visit' ? 'Let in' : 'Let the child go'}</button>}
            <button className="btn-ghost" onClick={reset}>Scan next</button>
          </div>
        </div>
      )}
      <Card title={gate ? "Today's passes" : "Today's passes for your classes"}>
        {today_.isLoading ? <Spinner /> : !(today_.data || []).length ? <Empty title="No passes for today" /> :
          <ul className="divide-y text-sm">{today_.data!.map((t: any) => (
            <li key={t.id} className="flex items-center gap-3 py-2">
              {t.photo_view ? <img src={t.photo_view} alt="" className="h-10 w-10 rounded object-cover" /> : <span className="grid h-10 w-10 place-items-center rounded bg-slate-100">{t.kind === 'visit' ? '🚪' : '🧒'}</span>}
              <span className="min-w-0 flex-1"><b>{t.student}</b> · {t.section} — {t.collector_name}{t.collector_relation ? ` (${t.collector_relation})` : ''}</span>
              <span className={`rounded-full px-2 py-0.5 text-xs ${t.status === 'used' ? 'bg-slate-100 text-slate-600' : t.status === 'active' ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-700'}`}>{STATUS[t.status] || t.status}</span>
            </li>))}</ul>}
      </Card>
    </div>
  )
}

// QR gate passes. Parents and students make a pass in their portal; the watchman scans it at the gate.
// A registered parent collecting: parent portal. Anyone else collecting: student portal, and the watchman takes their photo.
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
  const toast = useToast()
  const q = useQuery({ queryKey: ['gate-mine'], queryFn: () => api.get<any>('/api/gate/passes/mine') })
  const kids: any[] = q.data?.students || []
  const [f, setF] = useState<any>({ kind: 'pickup', who: 'me', valid_on: today() })
  const sid = f.student_id || kids[0]?.id
  const kid = kids.find(k => k.id === sid)
  const make = async (e: React.FormEvent) => {
    e.preventDefault()
    const body: any = { student_id: sid, kind: f.kind, reason: f.reason || '', to_meet: f.to_meet || '', valid_on: f.valid_on }
    if (asStudent) {
      if (f.who === 'other') Object.assign(body, { collector_name: f.name || '', collector_relation: f.relation || '', collector_phone: f.phone || '' })
      else body.guardian_id = Number(f.who) || undefined
    }
    try { await api.post('/api/gate/passes', body); toast('success', 'Pass ready. Show the QR code to the watchman.'); setF({ ...f, reason: '', to_meet: '' }); q.refetch() }
    catch (err: any) { toast('error', err.message) }
  }
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  return (
    <div className="space-y-4">
      <PageHeader title="Gate pass" subtitle={asStudent
        ? 'Going home early? Make a pass for the person collecting you. If it is not your registered parent, give their name and phone: the watchman will take their photo at the gate.'
        : 'Make a QR pass to collect your child early, or to come into the school. Show it to the watchman; it works once, on its day. Someone else collecting? Make the pass from the student portal.'} />
      <Card title="New pass">
        <form onSubmit={make} className="grid gap-3 md:grid-cols-2">
          {kids.length > 1 && <Field label="Child"><select className="input" value={sid} onChange={e => setF({ ...f, student_id: Number(e.target.value) })}>
            {kids.map(k => <option key={k.id} value={k.id}>{k.name} · {k.section}</option>)}</select></Field>}
          {!asStudent && <Field label="Pass for"><select className="input" value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })}>
            <option value="pickup">Taking my child home early</option><option value="visit">Visiting the school</option></select></Field>}
          {asStudent && <Field label="Who is collecting you?"><select className="input" value={f.who} onChange={e => setF({ ...f, who: e.target.value })}>
            <option value="me" disabled>Choose…</option>
            {(kid?.guardians || []).map((g: any) => <option key={g.id} value={g.id}>{g.name} ({g.relation}, registered)</option>)}
            <option value="other">Someone else (photo at the gate)</option></select></Field>}
          {asStudent && f.who === 'other' && <>
            <Field label="Their name"><input className="input" required value={f.name || ''} onChange={e => setF({ ...f, name: e.target.value })} /></Field>
            <Field label="Relation to you"><input className="input" required placeholder="Uncle, aunt, grandfather…" value={f.relation || ''} onChange={e => setF({ ...f, relation: e.target.value })} /></Field>
            <Field label="Their mobile"><input className="input" type="tel" required value={f.phone || ''} onChange={e => setF({ ...f, phone: e.target.value })} /></Field>
          </>}
          {f.kind === 'visit' && <Field label="To meet"><input className="input" placeholder="Class teacher, headmaster, office…" value={f.to_meet || ''} onChange={e => setF({ ...f, to_meet: e.target.value })} /></Field>}
          <Field label="Date"><input className="input" type="date" min={today()} value={f.valid_on} onChange={e => setF({ ...f, valid_on: e.target.value || today() })} /></Field>
          <Field label="Reason"><input className="input" placeholder={f.kind === 'visit' ? 'Why you are coming' : 'Doctor, function at home…'} value={f.reason || ''} onChange={e => setF({ ...f, reason: e.target.value })} /></Field>
          <div className="md:col-span-2"><button className="btn-primary" disabled={!sid || (asStudent && f.who === 'me')}>Make pass</button></div>
        </form>
      </Card>
      {(q.data?.passes || []).length === 0 ? <div className="card"><Empty title="No passes yet" /></div> :
        <div className="grid gap-3 md:grid-cols-2">{q.data.passes.map((t: any) => (
          <div key={t.id} className={`card flex gap-4 p-4 ${t.status !== 'active' ? 'opacity-70' : ''}`}>
            {t.qr_svg ? <div className="h-32 w-32 shrink-0 rounded-lg bg-white p-1 [&>svg]:h-full [&>svg]:w-full" dangerouslySetInnerHTML={{ __html: t.qr_svg }} />
              : <div className="grid h-32 w-32 shrink-0 place-items-center rounded-lg bg-slate-100 text-xs text-slate-500">{STATUS[t.status]}</div>}
            <div className="min-w-0 text-sm">
              <div className="font-semibold text-slate-800">{t.kind === 'visit' ? 'Visit' : 'Early pickup'} · {fmtDate(t.valid_on)}</div>
              <div>{t.student} · {t.section}</div>
              <div className="text-slate-600">{t.kind === 'visit' ? 'Visitor' : 'Collected by'}: <b>{t.collector_name}</b>{t.collector_relation ? ` (${t.collector_relation})` : ''}</div>
              {t.needs_photo && <div className="text-xs text-amber-700">Not a registered parent: the watchman will take a photo</div>}
              <div className={`mt-1 inline-block rounded-full px-2 py-0.5 text-xs ${t.status === 'active' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-600'}`}>{STATUS[t.status] || t.status}</div>
              {t.status === 'active' && <button className="ml-2 text-xs text-red-600 underline" onClick={async () => { await api.post(`/api/gate/passes/${t.id}/cancel`); q.refetch() }}>Cancel</button>}
            </div>
          </div>))}</div>}
    </div>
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

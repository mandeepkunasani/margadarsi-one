// Office tools: substitute teachers, certificates, exam hall tickets and seating, gate passes and visitors.
import { IssuePass } from './Gate'
import { YearPicker, useYear } from '../components/YearPicker'
import { QrScanButton } from '../components/QrScanner'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, download, fmtDate, today } from '../api'
import { useAuth } from '../auth'
import ResourcePage, { RecordForm } from '../components/ResourcePage'
import { Badge, Card, Empty, ErrorBox, Modal, PageHeader, SimpleTable, Spinner, Stat, Tabs, useConfirm, useToast } from '../components/ui'
import { refs } from '../resources'
import type { FieldDef, ResourceDef } from '../components/ResourcePage'
import { useStructure } from './Academic'

// ───────── substitute teachers ─────────
export function SubstitutesPage() {
  const { can } = useAuth()
  const manage = can('timetable:write')
  const [d, setD] = useState(today())
  const q = useQuery({ queryKey: ['subs', d], queryFn: () => api.get(`/api/office/substitutes?on_date=${d}`) })
  const [absent, setAbsent] = useState('')
  const toast = useToast()
  const confirm = useConfirm()
  const run = async (fn: () => Promise<any>, msg: string) => { try { await fn(); toast('success', msg); q.refetch() } catch (e: any) { toast('error', e.message) } }
  const data = q.data
  return (
    <div>
      <PageHeader title="Substitute teachers" subtitle="When a teacher is away, pick a free teacher for each of their periods. The substitute sees it in their portal." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <label className="text-sm">Day<input type="date" className="input mt-1" value={d} onChange={e => setD(e.target.value || today())} /></label>
        {manage && data && <div className="flex items-end gap-2">
          <label className="text-sm">Teacher away today<select className="input mt-1 w-56" value={absent} onChange={e => setAbsent(e.target.value)}>
            <option value="">Choose a teacher</option>{data.teachers.map((t: any) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label>
          <button className="btn-ghost" disabled={!absent} onClick={() => run(() => api.post('/api/office/substitutes/absent', { staff_id: Number(absent), on_date: d }), 'Marked away')}>Mark away</button>
        </div>}
      </div>
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <>
        <div className="mb-4 grid grid-cols-3 gap-3 md:w-1/2"><Stat label="Teachers away" value={data.absent.length} /><Stat label="Periods covered" value={data.covered} tone="brand" /><Stat label="Still to cover" value={data.uncovered} tone={data.uncovered ? 'red' : 'slate'} /></div>
        {data.absent.length === 0 ? <Empty title={`No teacher is away on ${data.day}`} /> : data.absent.map((a: any) => (
          <Card key={a.staff_id} title={`${a.name} · ${a.reason}`} className="mb-4">
            {a.pay_note && <p className={`mb-2 text-xs ${a.pay_per_period ? 'text-amber-800' : 'text-slate-500'}`}>💰 {a.pay_note}</p>}
            {a.periods.length === 0 ? <div className="text-sm text-slate-500">No periods in the timetable that day.</div> :
              <SimpleTable rows={a.periods} columns={[{ key: 'period', label: 'Period', render: r => `${r.period} · ${r.start}–${r.end}` }, { key: 'section', label: 'Class' }, { key: 'subject', label: 'Subject' },
                { key: 'x', label: 'Substitute', render: r => r.assigned ? <div className="flex items-center gap-2"><span className="font-medium text-emerald-700">✓ {r.assigned.name}</span>
                  {manage && <button className="btn-ghost btn-sm" onClick={async () => { if (await confirm({ title: 'Remove substitute', message: `Take ${r.assigned.name} off this period?` })) run(() => api.del(`/api/office/substitutes/${r.assigned.id}`), 'Removed') }}>Remove</button>}</div>
                  : manage ? (r.free.length ? <select className="input w-64" defaultValue="" onChange={e => e.target.value && run(() => api.post('/api/office/substitutes', { on_date: d, period_id: r.period_id, section_id: r.section_id, substitute_staff_id: Number(e.target.value) }), 'Substitute confirmed')}>
                    <option value="">Pick a free teacher</option>{r.free.map((f: any) => <option key={f.staff_id} value={f.staff_id}>{f.name} · {f.periods_today} periods today{f.fit ? ` · ${f.fit}` : ''}</option>)}</select>
                    : <span className="text-sm text-red-600">No teacher is free this period</span>) : <span className="text-sm text-amber-700">Not covered yet</span> }]} />}
          </Card>))}
      </>}
    </div>
  )
}

export function MySubstitutions() {
  const q = useQuery({ queryKey: ['my-subs'], queryFn: () => api.get('/api/office/substitutes/mine') })
  return (
    <div>
      <PageHeader title="My substitute classes" subtitle="Classes the headmaster asked you to take for a teacher who is away." />
      {q.isLoading ? <Spinner /> : !q.data?.length ? <Empty title="No substitute classes coming up" /> :
        <div className="card"><SimpleTable rows={q.data} columns={[{ key: 'date', label: 'Day', render: r => `${r.day}, ${fmtDate(r.date)}` }, { key: 'period', label: 'Period', render: r => `${r.period} · ${r.start}–${r.end}` },
          { key: 'section', label: 'Class' }, { key: 'subject', label: 'Subject' }, { key: 'for', label: 'For' }, { key: 'note', label: 'Note' }]} /></div>}
    </div>
  )
}

// ───────── certificates ─────────
const KIND: [string, string][] = [['bonafide', 'Bonafide certificate'], ['study', 'Study certificate'], ['transfer', 'Transfer certificate (TC)']]

export function CertificatesPage() {
  const { can } = useAuth()
  const [tab, setTab] = useState('list')
  const [kind, setKind] = useState('')
  const [search, setSearch] = useState('')
  const q = useQuery({ queryKey: ['certs', kind, search], queryFn: () => api.get(`/api/office/certificates?kind=${kind}&q=${encodeURIComponent(search)}`) })
  const sig = useQuery({ queryKey: ['hm-signature'], queryFn: () => api.get('/api/office/signature') })
  const reqs = useQuery({ queryKey: ['cert-reqs'], queryFn: () => api.get('/api/office/certificate-requests') })
  const [issue, setIssue] = useState<string | null>(null)
  const [revoke, setRevoke] = useState<any>(null)
  const toast = useToast()
  const print = (c: any) => download(`/api/office/certificates/${c.id}/pdf`, `${c.serial_no.replace(/\//g, '-')}.pdf`, true)
  const signed = !!sig.data?.set
  const openReqs = (reqs.data || []).filter((r: any) => r.status === 'requested' || r.status === 'in_progress').length
  return (
    <div>
      <PageHeader title="Certificates" subtitle="Bonafide, study and transfer certificates, signed by the headmaster, with the school seal, a date stamp and a QR code anyone can scan to check them."
        actions={can('certificates:write') && signed && <div className="flex flex-wrap gap-2">{KIND.map(([k, l]) => <button key={k} className="btn-primary btn-sm" onClick={() => setIssue(k)}>+ {l.split(' (')[0]}</button>)}</div>} />
      {sig.data && !signed && <div className="mb-4 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
        <b>Signature pending.</b> Certificates can be issued once the headmaster's signature is added{sig.data.can_set ? ', in the Headmaster\'s signature tab.' : '. The headmaster or the administrator can add it.'}</div>}
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'list', label: 'Issued' }, { key: 'requests', label: `Requests${openReqs ? ` (${openReqs})` : ''}` },
        ...(sig.data?.can_set ? [{ key: 'sign', label: "Headmaster's signature" }] : []), ...(can('settings:write') ? [{ key: 'words', label: 'Wording' }] : [])]} />
      {tab === 'list' && <div className="card">
        <div className="flex flex-wrap gap-2 border-b p-3 dark:border-slate-700"><input className="input max-w-xs" placeholder="Search name, admission or certificate no." onChange={e => setSearch(e.target.value)} />
          <select className="input w-56" value={kind} onChange={e => setKind(e.target.value)}><option value="">All kinds</option>{KIND.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
        {q.isLoading ? <Spinner /> : <SimpleTable rows={q.data} empty="No certificates yet" columns={[{ key: 'serial_no', label: 'No.' }, { key: 'kind_label', label: 'Kind' },
          { key: 'student', label: 'Student', render: r => `${r.student} · ${r.section}` }, { key: 'issued_on', label: 'Date', render: r => fmtDate(r.issued_on) }, { key: 'purpose', label: 'Purpose' },
          { key: 'revoked', label: 'Status', render: r => r.revoked ? <Badge value="cancelled" /> : <Badge value="valid" /> },
          { key: 'x', label: '', render: r => <div className="flex gap-1"><button className="btn-ghost btn-sm" onClick={() => print(r)}>Print</button>
            {!r.revoked && can('certificates:write') && <button className="btn-ghost btn-sm text-red-600" onClick={() => setRevoke(r)}>Cancel</button>}</div> }]} />}
      </div>}
      {tab === 'requests' && <RequestsTab q={reqs} signed={signed} onIssued={() => q.refetch()} print={print} />}
      {tab === 'sign' && <SignatureCard q={sig} />}
      {tab === 'words' && <TemplatesEditor />}
      <Modal open={!!issue} title={KIND.find(k => k[0] === issue)?.[1] || ''} onClose={() => setIssue(null)}>
        {issue && <RecordForm submitText="Issue and print" initial={{ kind: issue, conduct: 'good' }} fields={[
          { name: 'student_id', label: 'Student', type: 'ref', ref: refs.student, required: true },
          { name: 'purpose', label: 'Purpose', hint: 'For example: bank account, scholarship, passport' },
          { name: 'issued_on', label: 'Date', type: 'date' },
          ...(issue === 'transfer' ? TC_FIELDS : [])]}
          onSubmit={async d => { const c = await api.post('/api/office/certificates', { ...d, kind: issue }); toast('success', `Certificate ${c.serial_no} issued`); setIssue(null); q.refetch(); print(c) }} />}
      </Modal>
      <Modal open={!!revoke} title={`Cancel ${revoke?.serial_no}`} onClose={() => setRevoke(null)}>
        <RecordForm submitText="Cancel certificate" initial={{}} fields={[{ name: 'reason', label: 'Why', required: true }]}
          onSubmit={async d => { await api.post(`/api/office/certificates/${revoke.id}/revoke`, d); toast('success', 'Cancelled. Its check page now says it is not valid.'); setRevoke(null); q.refetch() }} />
      </Modal>
    </div>
  )
}

const TC_FIELDS: FieldDef[] = [{ name: 'leaving_date', label: 'Date of leaving (dd-mm-yyyy)' }, { name: 'conduct', label: 'Conduct and character' },
  { name: 'reason', label: 'Reason for leaving' }, { name: 'promotion', label: 'Qualified for promotion?', hint: 'For example: Yes, or Result awaited' },
  { name: 'fees', label: 'All dues paid?', hint: 'For example: Yes' }, { name: 'remarks', label: 'Remarks' }]

function RequestsTab({ q, signed, onIssued, print }: { q: any; signed: boolean; onIssued: () => void; print: (c: any) => void }) {
  const { can } = useAuth()
  const [show, setShow] = useState('open')
  const [make, setMake] = useState<any>(null)
  const [no, setNo] = useState<any>(null)
  const toast = useToast()
  const rows = (q.data || []).filter((r: any) => show === 'all' || r.status === 'requested' || r.status === 'in_progress')
  const act = async (fn: () => Promise<any>, msg: string) => { try { await fn(); toast('success', msg); q.refetch() } catch (e: any) { toast('error', e.message) } }
  return (
    <div className="card">
      <div className="flex flex-wrap gap-2 border-b p-3 dark:border-slate-700">
        {[['open', 'Waiting'], ['all', 'All']].map(([k, l]) => <button key={k} onClick={() => setShow(k)} className={`rounded-full px-3 py-1 text-sm ${show === k ? 'bg-brand-700 text-white' : 'bg-slate-100 dark:bg-slate-700'}`}>{l}</button>)}
      </div>
      {q.isLoading ? <Spinner /> : <SimpleTable rows={rows} empty="No certificate requests" columns={[
        { key: 'created_at', label: 'Asked on', render: r => fmtDate(r.created_at) }, { key: 'kind_label', label: 'Certificate' },
        { key: 'student', label: 'Student', render: r => `${r.student} · ${r.section}` }, { key: 'purpose', label: 'Purpose', render: r => r.purpose || r.reason || '—' },
        { key: 'requested_by_name', label: 'Asked by' }, { key: 'status', label: 'Status', render: r => <Badge value={r.status_label} /> },
        { key: 'x', label: '', render: r => r.status === 'ready' ? <span className="text-sm">{r.serial_no}</span> : (r.status !== 'rejected' && can('certificates:write')) ? <div className="flex flex-wrap gap-1">
          {r.status === 'requested' && <button className="btn-ghost btn-sm" onClick={() => act(() => api.post(`/api/office/certificate-requests/${r.id}/start`), 'Marked as being prepared')}>Start</button>}
          <button className="btn-primary btn-sm" disabled={!signed} title={signed ? '' : 'Signature pending'} onClick={() => setMake(r)}>Make certificate</button>
          <button className="btn-ghost btn-sm text-red-600" onClick={() => setNo(r)}>Say no</button></div> : <span className="text-sm text-slate-500">{r.note}</span> }]} />}
      <Modal open={!!make} title={`${make?.kind_label} for ${make?.student}`} onClose={() => setMake(null)}>
        {make && <RecordForm submitText="Make, sign and send to the family" initial={{ purpose: make.purpose, reason: make.reason, conduct: 'good' }} fields={[
          { name: 'purpose', label: 'Purpose' }, ...(make.kind === 'transfer' ? TC_FIELDS : []),
          { name: 'note', label: 'Note to the family (optional)', type: 'textarea', full: true }]}
          onSubmit={async d => { const out = await api.post(`/api/office/certificate-requests/${make.id}/issue`, d); toast('success', `Certificate ${out.serial_no} is ready, and the family can download it`); setMake(null); q.refetch(); onIssued(); print(out.certificate) }} />}
      </Modal>
      <Modal open={!!no} title={`Say no to ${no?.kind_label}`} onClose={() => setNo(null)}>
        {no && <RecordForm submitText="Send reason to the family" initial={{}} fields={[{ name: 'note', label: 'Reason', type: 'textarea', required: true, full: true }]}
          onSubmit={async d => { await api.post(`/api/office/certificate-requests/${no.id}/reject`, d); toast('success', 'The family has been told'); setNo(null); q.refetch() }} />}
      </Modal>
    </div>
  )
}

function SignatureCard({ q }: { q: any }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [busy, setBusy] = useState(false)
  const [draw, setDraw] = useState(false)
  const d = q.data || {}
  const send = async (image: string) => {
    setBusy(true)
    try { await api.put('/api/office/signature', { image }); toast('success', 'Signature saved. It goes on every certificate from now on.'); setDraw(false); q.refetch() }
    catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  const pick = (f?: File) => {
    if (!f) return
    if (f.size > 6_000_000) { toast('error', 'That picture is too big. Try a smaller photo.'); return }
    const r = new FileReader()
    r.onload = () => send(String(r.result))
    r.readAsDataURL(f)
  }
  return (
    <Card title="Headmaster's signature">
      <p className="mb-3 text-sm text-slate-600 dark:text-slate-300">This signature is placed on every certificate when it is made, with the words "Digitally signed by Headmaster" and the date. Only the headmaster or the administrator can change it, and each change is recorded.</p>
      {q.isLoading ? <Spinner /> : d.set ? <div className="mb-4">
        <div className="keep-light inline-block rounded-xl border bg-white p-3"><img src={d.image} alt="Headmaster's signature" className="h-20 max-w-full object-contain" /></div>
        <div className="mt-1 text-xs text-slate-500">Headmaster {d.name} · set on {fmtDate(d.set_on)}{d.set_by ? ` by ${d.set_by}` : ''}</div>
      </div> : <div className="mb-4 text-sm font-medium text-amber-700">No signature yet. Certificates wait until one is added.</div>}
      <div className="flex flex-wrap gap-2">
        <label className={`btn-primary cursor-pointer ${busy ? 'opacity-60' : ''}`}>{d.set ? 'Change with a photo' : 'Add from a photo'}
          <input type="file" accept="image/*" className="hidden" disabled={busy} onChange={e => pick(e.target.files?.[0])} /></label>
        <button className="btn-ghost" onClick={() => setDraw(true)}>Sign on the screen</button>
        {d.set && <button className="btn-ghost text-red-600" onClick={async () => { if (await confirm({ title: 'Remove the signature?', message: 'New certificates will wait until a new one is added.', confirmText: 'Remove', danger: true })) { await api.del('/api/office/signature'); q.refetch() } }}>Remove</button>}
      </div>
      <p className="mt-2 text-xs text-slate-500">For a photo, sign in dark ink on plain white paper. The white is made see-through automatically.</p>
      <Modal open={draw} title="Sign with your finger" onClose={() => setDraw(false)}>{draw && <SignPad busy={busy} onSave={send} />}</Modal>
    </Card>
  )
}

function SignPad({ onSave, busy }: { onSave: (img: string) => void; busy: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const last = useRef<{ x: number; y: number } | null>(null)
  const [dirty, setDirty] = useState(false)
  useEffect(() => {
    const c = ref.current!
    const w = c.parentElement!.clientWidth
    c.width = w * 2; c.height = 200 * 2
    c.style.width = `${w}px`; c.style.height = '200px'
    const ctx = c.getContext('2d')!
    ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height)
    ctx.lineWidth = 5; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = '#111'
  }, [])
  const pos = (e: React.PointerEvent) => { const r = ref.current!.getBoundingClientRect(); return { x: (e.clientX - r.left) * 2, y: (e.clientY - r.top) * 2 } }
  const clear = () => { const c = ref.current!; const ctx = c.getContext('2d')!; ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height); setDirty(false) }
  return (
    <div>
      <div className="rounded-xl border-2 border-dashed border-slate-300 bg-white" style={{ touchAction: 'none' }}>
        <canvas ref={ref} className="block w-full"
          onPointerDown={e => { (e.target as HTMLElement).setPointerCapture(e.pointerId); last.current = pos(e) }}
          onPointerMove={e => { if (!last.current) return; const p = pos(e); const ctx = ref.current!.getContext('2d')!; ctx.beginPath(); ctx.moveTo(last.current.x, last.current.y); ctx.lineTo(p.x, p.y); ctx.stroke(); last.current = p; setDirty(true) }}
          onPointerUp={() => { last.current = null }} onPointerCancel={() => { last.current = null }} />
      </div>
      <div className="mt-3 flex justify-end gap-2"><button className="btn-ghost" onClick={clear}>Clear</button>
        <button className="btn-primary" disabled={!dirty || busy} onClick={() => onSave(ref.current!.toDataURL('image/png'))}>Save signature</button></div>
    </div>
  )
}

/** Parents and students: certificates already issued, and asking the school for a new one. */
export function MyCertificatesPage() {
  const q = useQuery({ queryKey: ['my-certs'], queryFn: () => api.get('/api/office/my-certificates') })
  const kids = useQuery({ queryKey: ['my-kids-certs'], queryFn: () => api.get('/api/dashboard/parent').catch(() => null) })
  const me = useQuery({ queryKey: ['dash', 'student'], queryFn: () => api.get('/api/dashboard/student').catch(() => null) })
  const [ask, setAsk] = useState(false)
  const toast = useToast()
  const children: any[] = kids.data?.children?.length ? kids.data.children.map((c: any) => ({ id: c.id ?? c.student_id, name: c.name ?? c.full_name }))
    : me.data?.student ? [{ id: me.data.student.id, name: me.data.student.full_name || me.data.student.name }] : []
  const d = q.data || { certificates: [], requests: [] }
  return (
    <div>
      <PageHeader title="Certificates" subtitle="Download certificates the school has issued, or ask for a new one. The office prepares it and you are told here when it is ready."
        actions={<button className="btn-primary" disabled={!children.length} onClick={() => setAsk(true)}>Ask for a certificate</button>} />
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Issued certificates">
          {d.certificates.length ? <div className="divide-y dark:divide-slate-700">{d.certificates.map((c: any) => <div key={c.id} className="flex items-center justify-between gap-2 py-2">
            <div className="min-w-0"><div className="font-medium">{c.kind_label}</div><div className="text-xs text-slate-500">{c.student} · No. {c.serial_no} · {fmtDate(c.issued_on)}</div></div>
            {c.revoked ? <Badge value="cancelled" /> : <button className="btn-primary btn-sm shrink-0" onClick={() => download(`/api/office/my-certificates/${c.id}/pdf`, `${c.serial_no.replace(/\//g, '-')}.pdf`, true)}>Download</button>}
          </div>)}</div> : <Empty title="No certificates yet" />}
        </Card>
        <Card title="My requests">
          {d.requests.length ? <div className="divide-y dark:divide-slate-700">{d.requests.map((r: any) => <div key={r.id} className="py-2">
            <div className="flex items-center justify-between gap-2"><div className="font-medium">{r.kind_label}</div><Badge value={r.status_label} /></div>
            <div className="text-xs text-slate-500">{r.student} · asked on {fmtDate(r.created_at)}{r.purpose ? ` · ${r.purpose}` : ''}</div>
            {r.note && <div className="mt-1 text-sm text-slate-600 dark:text-slate-300">School: {r.note}</div>}
          </div>)}</div> : <Empty title="You haven't asked for any certificate" />}
        </Card>
      </div>}
      <Modal open={ask} title="Ask for a certificate" onClose={() => setAsk(false)}>
        {ask && <RecordForm submitText="Send to the school" initial={{ student_id: String(children[0]?.id ?? ''), kind: 'bonafide' }} fields={[
          ...(children.length > 1 ? [{ name: 'student_id', label: 'Child', type: 'select', options: children.map(c => [String(c.id), c.name] as [string, string]), required: true } as FieldDef] : []),
          { name: 'kind', label: 'Certificate', type: 'select', required: true, options: KIND },
          { name: 'purpose', label: 'What is it for?', hint: 'For example: scholarship, bank account, passport' },
          { name: 'reason', label: 'Reason for leaving (transfer certificate only)', type: 'textarea', full: true }] as FieldDef[]}
          onSubmit={async v => { await api.post('/api/office/certificate-requests', { ...v, student_id: Number(v.student_id || children[0]?.id) }); toast('success', 'Sent. The school office will prepare it.'); setAsk(false); q.refetch() }} />}
      </Modal>
    </div>
  )
}

function TemplatesEditor() {
  const q = useQuery({ queryKey: ['cert-tpl'], queryFn: () => api.get('/api/office/certificate-templates') })
  const [t, setT] = useState<any>(null)
  const toast = useToast()
  if (q.isLoading) return <Spinner />
  const cur = t || q.data.templates
  return (
    <Card title="Certificate wording">
      <p className="mb-3 text-sm text-slate-600">Words in curly brackets are filled in for each student: {q.data.placeholders.map((p: string) => `{${p}}`).join(', ')}.</p>
      {KIND.map(([k, l]) => <label key={k} className="mb-3 block text-sm font-medium">{l}
        <textarea className="input mt-1 h-28 font-normal" value={cur[k]} onChange={e => setT({ ...cur, [k]: e.target.value })} />
        <button className="mt-1 text-xs text-brand-600" onClick={() => setT({ ...cur, [k]: q.data.defaults[k] })}>Use the standard wording</button></label>)}
      <button className="btn-primary" onClick={async () => { try { await api.put('/api/office/certificate-templates', { templates: cur }); toast('success', 'Wording saved'); q.refetch() } catch (e: any) { toast('error', e.message) } }}>Save wording</button>
    </Card>
  )
}

export function VerifyCertificate() {
  const { a, b, c, sig } = useParams()
  const q = useQuery({ queryKey: ['verify-cert', a, b, c, sig], queryFn: () => api.get(`/api/public/certificates/${a}/${b}/${c}/${sig}`) })
  const d = q.data
  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-b from-brand-900 to-brand-700 p-4">
      <div className="w-full max-w-sm rounded-2xl bg-white p-6 text-center shadow-xl">
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Certificate check</div>
        {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : d.valid ? <>
          <div className="mx-auto mt-3 grid h-16 w-16 place-items-center rounded-full bg-emerald-100 text-3xl">✓</div>
          <div className="mt-3 text-lg font-bold text-slate-800">{d.name}</div>
          <div className="text-sm text-slate-600">{d.kind} · No. {d.serial}</div>
          <div className="text-sm text-slate-600">Issued {fmtDate(d.issued_on)}</div>
          <div className="mt-3 text-sm text-emerald-700">Genuine certificate of {d.school}.</div>
        </> : <>
          <div className="mx-auto mt-3 grid h-16 w-16 place-items-center rounded-full bg-red-100 text-3xl">✕</div>
          <div className="mt-3 text-sm text-red-700">{d.reason}</div>
        </>}
        <a href="/" className="mt-5 inline-block text-xs text-brand-600">Margadarsi High School website</a>
      </div>
    </div>
  )
}

// ───────── hall tickets and seating ─────────
export function ExamPrintPage() {
  const { can } = useAuth()
  const yr = useYear()
  const exams = useQuery({ queryKey: ['assess-all', yr.year], queryFn: () => api.get(`/api/exams/assessments?page_size=200&sort=start_date&academic_year_id=${yr.year || 'current'}`), enabled: yr.ready })
  const st = useStructure()
  const [aid, setAid] = useState('')
  const rooms = useQuery({ queryKey: ['exam-rooms'], queryFn: () => api.get('/api/office/exam-rooms') })
  const plan = useQuery({ queryKey: ['seating', aid], queryFn: () => api.get(`/api/office/exams/${aid}/seating`), enabled: !!aid })
  const [edit, setEdit] = useState<any[] | null>(null)
  const toast = useToast()
  const list = exams.data?.items || exams.data || []
  const r = edit || rooms.data || []
  return (
    <div>
      <PageHeader title="Hall tickets and seating" subtitle="Print a hall ticket for every student and a seating plan for every room. Classes are mixed so neighbours come from different classes." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <label className="text-sm">Academic year<div className="mt-1"><YearPicker y={yr} onChange={() => setAid('')} /></div></label>
        <label className="text-sm">Exam<select className="input mt-1 w-64" value={aid} onChange={e => setAid(e.target.value)}><option value="">Choose an exam</option>{list.map((a: any) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
        {aid && <button className="btn-primary" onClick={() => download(`/api/office/exams/${aid}/seating?fmt=pdf`, 'seating-plan.pdf', true)}>Print seating plan</button>}
      </div>
      {aid && <Card title="Hall tickets by class" className="mb-4">
        {plan.data && <p className="mb-3 text-sm text-slate-600">{plan.data.students} students seated in {plan.data.rooms.length} rooms{plan.data.unseated ? <span className="font-semibold text-red-600"> · {plan.data.unseated} still need a seat, add rooms below</span> : ''}.</p>}
        <div className="flex flex-wrap gap-2">{(st.data?.sections || []).filter((s: any) => list.find((a: any) => String(a.id) === aid)?.category !== 'iit' || String(s.name || s.label).toUpperCase().includes('IIT')).map((s: any) => <button key={s.id} className="btn-ghost btn-sm" onClick={() => download(`/api/office/exams/${aid}/hall-tickets?section_id=${s.id}`, `hall-tickets-${s.label}.pdf`, true)}>{s.label}</button>)}</div>
      </Card>}
      <Card title="Exam rooms">
        {rooms.isLoading ? <Spinner /> : <div className="space-y-2">
          {r.map((x: any, i: number) => <div key={i} className="flex items-center gap-2">
            <input className="input w-48" value={x.name} disabled={!can('exams:write')} onChange={e => setEdit(r.map((y: any, j: number) => j === i ? { ...y, name: e.target.value } : y))} />
            <input className="input w-24" type="number" value={x.capacity} disabled={!can('exams:write')} onChange={e => setEdit(r.map((y: any, j: number) => j === i ? { ...y, capacity: Number(e.target.value) } : y))} /><span className="text-sm text-slate-500">seats</span>
            {can('exams:write') && <button className="text-sm text-red-600" onClick={() => setEdit(r.filter((_: any, j: number) => j !== i))}>Remove</button>}</div>)}
          {can('exams:write') && <div className="flex gap-2 pt-2"><button className="btn-ghost btn-sm" onClick={() => setEdit([...r, { name: `Room ${r.length + 1}`, capacity: 30 }])}>+ Add room</button>
            {edit && <button className="btn-primary btn-sm" onClick={async () => { try { await api.put('/api/office/exam-rooms', edit); toast('success', 'Rooms saved'); setEdit(null); rooms.refetch(); plan.refetch() } catch (e: any) { toast('error', e.message) } }}>Save rooms</button>}</div>}
        </div>}
      </Card>
    </div>
  )
}

// ───────── gate passes and visitors ─────────
const VISITORS: ResourceDef = {
  title: 'Visitor log', endpoint: '/api/office/visitors', module: 'gate', sort: '-id',
  columns: [{ key: 'on_date', label: 'Date', type: 'date' }, { key: 'name', label: 'Name' }, { key: 'phone', label: 'Phone' }, { key: 'purpose', label: 'Purpose' },
    { key: 'to_meet', label: 'To meet' }, { key: 'in_time', label: 'In' }, { key: 'out_time', label: 'Out' }],
  fields: [{ name: 'name', label: 'Name', required: true }, { name: 'phone', label: 'Phone', type: 'tel' }, { name: 'purpose', label: 'Purpose' }, { name: 'to_meet', label: 'To meet' },
    { name: 'badge_no', label: 'Visitor badge no.' }, { name: 'in_time', label: 'Time in (blank = now)', type: 'time' }, { name: 'out_time', label: 'Time out', type: 'time', editOnly: true }, { name: 'notes', label: 'Notes', type: 'textarea', full: true }],
  filters: [{ name: 'on_date', label: 'Date', type: 'date' }],
  rowActions: (row: any, refresh: () => void) => !row.out_time ? <button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/api/office/visitors/${row.id}/out`); refresh() }}>Left now</button> : null,
}

export function GatePage() {
  const { can } = useAuth()
  const [tab, setTab] = useState('pickup')
  const [d, setD] = useState(today())
  const q = useQuery({ queryKey: ['gate', d], queryFn: () => api.get(`/api/office/gate-passes?on_date=${d}`), enabled: tab === 'pickup' })
  const [open, setOpen] = useState(false)
  const toast = useToast()
  return (
    <div>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'pickup', label: 'Early pickups' }, { key: 'visitors', label: 'Visitors' }]} />
      {tab === 'pickup' && <div>
        <div className="mb-4"><IssuePass /></div>
        <PageHeader title="Early pickups" subtitle="Record who took a child home before school ended. The child's parents are told in the app straight away."
          actions={can('gate:write') && <><Link to="/gate/scan" className="btn-ghost">📷 Scan QR pass</Link><button className="btn-primary" onClick={() => setOpen(true)}>+ Gate pass</button></>} />
        <input type="date" className="input mb-3 w-44" value={d} onChange={e => setD(e.target.value || today())} />
        <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data} empty="No early pickups that day" columns={[{ key: 'out_time', label: 'Time' }, { key: 'student', label: 'Child', render: r => `${r.student} · ${r.section}` },
          { key: 'collected_by', label: 'Collected by', render: r => `${r.collected_by}${r.relation ? ` (${r.relation})` : ''}` }, { key: 'phone', label: 'Phone' }, { key: 'reason', label: 'Reason' },
          { key: 'photo_view', label: 'Photo', render: r => r.photo_view ? <a href={r.photo_view} target="_blank" rel="noreferrer"><img src={r.photo_view} alt="" className="h-10 w-10 rounded object-cover" /></a> : (r.by_qr ? <span className="text-xs text-slate-500">QR · parent</span> : '') },
          { key: 'parents_told', label: 'Parents told', render: r => r.parents_told ? `✓ ${r.parents_told}` : 'No parent login' }]} />}</div>
        <Modal open={open} title="Gate pass" onClose={() => setOpen(false)}>
          <RecordForm submitText="Let the child go" initial={{}} fields={[{ name: 'student_id', label: 'Child', type: 'ref', ref: refs.student, required: true },
            { name: 'collected_by', label: 'Collected by (name)', required: true }, { name: 'relation', label: 'Relation to child' }, { name: 'phone', label: 'Their phone', type: 'tel' }, { name: 'reason', label: 'Reason', full: true }]}
            onSubmit={async v => { const r = await api.post('/api/office/gate-passes', v); toast('success', r.parents_told ? 'Recorded, and parents told in the app' : 'Recorded. This child has no parent login yet.'); setOpen(false); q.refetch() }} />
        </Modal>
      </div>}
      {tab === 'visitors' && <ResourcePage def={VISITORS} />}
    </div>
  )
}

// ───────── library: find a student by ID card ─────────
export function LibraryScan({ onIssue }: { onIssue: (studentId: number) => void }) {
  const [code, setCode] = useState(() => new URLSearchParams(window.location.search).get('card') || '')
  const [s, setS] = useState<any>(null)
  const toast = useToast()
  const look = async (c = code) => { if (!c.trim()) return; try { setS(await api.get(`/api/office/library-lookup?code=${encodeURIComponent(c.trim())}`)) } catch (e: any) { setS(null); toast('error', e.message) } }
  useEffect(() => { if (code) look(code) }, [])
  const ret = async (id: number) => { try { const r = await api.post(`/api/library/loans/${id}/return`); toast('success', 'Returned' + (Number(r.fine) ? ` · fine ₹${r.fine}` : '')); look() } catch (e: any) { toast('error', e.message) } }
  return (
    <div className="card mb-4 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">🪪 Student ID card</span>
        <input className="input max-w-sm flex-1" placeholder="Type the student ID, or tap Scan" value={code} onChange={e => setCode(e.target.value)} onKeyDown={e => e.key === 'Enter' && look()} />
        <button className="btn-ghost btn-sm" onClick={() => look()}>Find</button>
        <QrScanButton label="📷 Scan ID card" onCode={t => { setCode(t); look(t) }} />
      </div>
      {s && <div className="mt-3 rounded-lg bg-slate-50 p-3 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-2"><div><b>{s.name}</b> · Class {s.section} · {s.admission_number}</div>
          <button className="btn-primary btn-sm" onClick={() => onIssue(s.student_id)}>Issue a book</button></div>
        {s.loans.length === 0 ? <div className="mt-2 text-slate-500">No books with this student.</div> : <ul className="mt-2 space-y-1">{s.loans.map((l: any) => <li key={l.id} className="flex items-center justify-between gap-2">
          <span>{l.book_title} · due {fmtDate(l.due_date)}{l.late_days ? <span className="font-semibold text-red-600"> · {l.late_days} days late</span> : ''}</span>
          <button className="btn-ghost btn-sm" onClick={() => ret(l.id)}>Return</button></li>)}</ul>}
      </div>}
    </div>
  )
}

import { createPortal } from 'react-dom'
// Student profiles, photo gallery, achievements wall, digital ID cards, the daily class diary and the theme switch.
import { useQuery } from '@tanstack/react-query'
import { ReactNode, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, download, fmtDate, qs, today } from '../api'
import { useAuth } from '../auth'
import { Card, Empty, ErrorBox, Field, Modal, PageHeader, Spinner, useConfirm, useToast } from '../components/ui'
import { useChild } from './Portal'
import { StudentPicker } from '../components/StudentPicker'
import { useStructure } from './Academic'

// ───────── pictures ─────────
/** Shrink a picture in the browser (phones take 4–12 MB photos) and store it. */
export async function uploadImage(file: File, purpose: string, max = 1280, aspect?: number): Promise<{ url: string; view_url: string }> {
  if (!/^image\/(jpeg|png|webp|heic|heif)$/i.test(file.type) && !/\.(jpe?g|png|webp|heic)$/i.test(file.name)) throw new Error('Please choose a photo (JPEG or PNG)')
  const src = URL.createObjectURL(file)
  try {
    const img = await new Promise<HTMLImageElement>((ok, bad) => {
      const i = new Image()
      i.onload = () => ok(i)
      i.onerror = () => bad(new Error('This photo could not be opened. Try a JPEG or PNG.'))
      i.src = src
    })
    // optional crop to a fixed shape (ID photos: 4:5 passport style), keeping the centre and a little more of the top
    let sx = 0, sy = 0, sw = img.naturalWidth, sh = img.naturalHeight
    if (aspect) {
      if (sw / sh > aspect) { const w = sh * aspect; sx = (sw - w) / 2; sw = w } else { const h = sw / aspect; sy = Math.max(0, (sh - h) * 0.3); sh = h }
    }
    const scale = Math.min(1, max / Math.max(sw, sh))
    const c = document.createElement('canvas')
    c.width = Math.max(1, Math.round(sw * scale))
    c.height = Math.max(1, Math.round(sh * scale))
    const ctx = c.getContext('2d')!
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, c.width, c.height)
    ctx.drawImage(img, sx, sy, sw, sh, 0, 0, c.width, c.height)
    let q = 0.85
    let blob: Blob | null = null
    do {
      blob = await new Promise<Blob | null>(r => c.toBlob(r, 'image/jpeg', q))
      q -= 0.12
    } while (blob && blob.size > 1_900_000 && q > 0.3)
    if (!blob) throw new Error('This photo could not be prepared')
    const fd = new FormData()
    fd.append('file', blob, 'photo.jpg')
    fd.append('purpose', purpose)
    return await api.post('/api/media', fd)
  } finally {
    URL.revokeObjectURL(src)
  }
}

function PickPhotos({ label, onFiles, multiple, busy, className = 'btn-ghost btn-sm' }: { label: string; onFiles: (f: File[]) => void; multiple?: boolean; busy?: boolean; className?: string }) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <>
      <button type="button" className={className} disabled={busy} onClick={() => ref.current?.click()}>{busy ? 'Uploading…' : label}</button>
      <input ref={ref} type="file" accept="image/*" multiple={multiple} className="hidden"
        onChange={e => { const f = Array.from(e.target.files || []); e.target.value = ''; if (f.length) onFiles(f) }} />
    </>
  )
}

export function Avatar({ src, name, size = 64, className = '' }: { src?: string | null; name?: string; size?: number; className?: string }) {
  const [bad, setBad] = useState(false)
  const initials = (name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase()
  if (src && !bad) return <img src={src} alt="" onError={() => setBad(true)} style={{ width: size, height: size }} className={`shrink-0 rounded-full object-cover ring-4 ring-white/70 ${className}`} />
  return <div style={{ width: size, height: size, fontSize: size * 0.36 }} className={`grid shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand-100 to-brand-200 font-bold text-brand-700 ring-4 ring-white/70 ${className}`}>{initials}</div>
}

// ───────── student profile ─────────
function Ring({ value, size = 132, label }: { value: number | null; size?: number; label: string }) {
  const r = size / 2 - 10
  const c = 2 * Math.PI * r
  const v = value ?? 0
  const color = value == null ? '#cbd5e1' : v >= 90 ? '#10b981' : v >= 75 ? '#f59e0b' : '#ef4444'
  return (
    <div className="flex flex-col items-center">
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`${label}: ${value ?? 'not yet'}%`}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="currentColor" className="text-slate-100" strokeWidth="12" />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth="12" strokeLinecap="round"
          strokeDasharray={`${(c * v) / 100} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} className="ring-anim" />
        <text x="50%" y="48%" textAnchor="middle" className="fill-slate-800 text-2xl font-bold" style={{ fontSize: size / 5 }}>{value == null ? '—' : `${Math.round(v)}%`}</text>
        <text x="50%" y="64%" textAnchor="middle" className="fill-slate-500" style={{ fontSize: 11 }}>{label}</text>
      </svg>
    </div>
  )
}

function TrendChart({ points }: { points: { exam: string; percent: number; grade?: string }[] }) {
  if (!points.length) return <div className="p-6 text-center text-sm text-slate-500">Marks appear here once the school publishes a report card.</div>
  const W = 560, H = 200, pl = 34, pr = 14, pt = 16, pb = 46
  const x = (i: number) => pl + (points.length === 1 ? (W - pl - pr) / 2 : (i * (W - pl - pr)) / (points.length - 1))
  const y = (p: number) => pt + ((100 - p) * (H - pt - pb)) / 100
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(i)},${y(p.percent)}`).join(' ')
  const area = `${path} L${x(points.length - 1)},${y(0)} L${x(0)},${y(0)} Z`
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Marks across exams">
      <defs><linearGradient id="trendfill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#4f86c4" stopOpacity=".35" /><stop offset="100%" stopColor="#4f86c4" stopOpacity="0" /></linearGradient></defs>
      {[0, 25, 50, 75, 100].map(g => <g key={g}><line x1={pl} x2={W - pr} y1={y(g)} y2={y(g)} stroke="currentColor" className="text-slate-100" /><text x={pl - 6} y={y(g) + 4} textAnchor="end" className="fill-slate-400" style={{ fontSize: 10 }}>{g}</text></g>)}
      <path d={area} fill="url(#trendfill)" />
      <path d={path} fill="none" stroke="#21528a" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" />
      {points.map((p, i) => (
        <g key={i}>
          <circle cx={x(i)} cy={y(p.percent)} r="5" fill="#fff" stroke="#e8891a" strokeWidth="3"><title>{p.exam}: {p.percent}%</title></circle>
          <text x={x(i)} y={y(p.percent) - 10} textAnchor="middle" className="fill-slate-700 font-semibold" style={{ fontSize: 11 }}>{Math.round(p.percent)}%</text>
          <text x={x(i)} y={H - pb + 18} textAnchor="middle" className="fill-slate-500" style={{ fontSize: 10 }}>{p.exam.length > 14 ? p.exam.slice(0, 13) + '…' : p.exam}</text>
          {p.grade && <text x={x(i)} y={H - pb + 32} textAnchor="middle" className="fill-slate-400" style={{ fontSize: 10 }}>{p.grade}</text>}
        </g>
      ))}
    </svg>
  )
}

export function StudentProfileView({ studentId }: { studentId?: number }) {
  const q = useQuery({ queryKey: ['profile', studentId], queryFn: () => api.get(`/api/profiles/students/${studentId}`), enabled: !!studentId })
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  if (!studentId) return <div className="card"><Empty title="No child selected" /></div>
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} retry={q.refetch} />
  const d = q.data
  const setPhoto = async (files: File[]) => {
    setBusy(true)
    try {
      const up = await uploadImage(files[0], 'student_photo', 600)
      await api.put(`/api/profiles/students/${d.id}/photo`, { url: up.url })
      toast('success', 'Photo updated'); q.refetch()
    } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  const a = d.attendance
  const hw = d.homework
  return (
    <div className="space-y-5 fade-in">
      <div className="card overflow-hidden">
        <div className="relative bg-gradient-to-r from-brand-800 via-brand-700 to-brand-500 px-5 pb-5 pt-6 text-white">
          <div className="absolute right-0 top-0 h-full w-40 bg-[radial-gradient(circle_at_top_right,rgba(246,165,49,.45),transparent_70%)]" />
          <div className="relative flex flex-wrap items-center gap-4">
            <Avatar src={d.photo} name={d.name} size={96} />
            <div className="min-w-0 flex-1">
              <div className="text-2xl font-bold leading-tight">{d.name}</div>
              <div className="mt-1 text-sm text-brand-100">Class {d.class || '—'} · Roll {d.roll_number ?? '—'} · Adm. {d.admission_number}</div>
              <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
                {d.blood_group && <span className="rounded-full bg-white/15 px-2 py-0.5">Blood {d.blood_group}</span>}
                {d.dob && <span className="rounded-full bg-white/15 px-2 py-0.5">Born {fmtDate(d.dob)}</span>}
                {d.village && <span className="rounded-full bg-white/15 px-2 py-0.5">{d.village}</span>}
                {d.year && <span className="rounded-full bg-saffron-500/90 px-2 py-0.5">{d.year}</span>}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link to={`/id-card?student=${d.id}`} className="btn btn-sm bg-white/15 text-white hover:bg-white/25">🪪 ID card</Link>
              {d.can_edit && <PickPhotos label={d.photo ? '📷 Change photo' : '📷 Add photo'} onFiles={setPhoto} busy={busy} className="btn btn-sm bg-white text-brand-800 hover:bg-brand-50" />}
              {d.can_edit && d.photo && <button className="btn btn-sm bg-white/15 text-white hover:bg-white/25" onClick={async () => { await api.put(`/api/profiles/students/${d.id}/photo`, { url: '' }); q.refetch() }}>Remove</button>}
            </div>
          </div>
        </div>
        <div className="grid gap-4 p-5 md:grid-cols-[auto_1fr]">
          <div className="flex items-center justify-center gap-6">
            <Ring value={a.percent} label="Attendance" />
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Mini label="School days" value={a.days} />
            <Mini label="Present" value={a.present} tone="text-emerald-600" />
            <Mini label="Absent" value={a.absent} tone="text-red-600" />
            <Mini label="On leave" value={a.leave} tone="text-violet-600" />
            <div className="col-span-2 sm:col-span-4">
              <div className="mb-1 flex justify-between text-xs text-slate-500"><span>Homework done this year</span><span>{hw.done} of {hw.total}</span></div>
              <div className="h-2.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-gradient-to-r from-saffron-400 to-saffron-600 transition-all duration-700" style={{ width: `${hw.total ? (hw.done * 100) / hw.total : 0}%` }} /></div>
            </div>
          </div>
        </div>
      </div>
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Marks across exams" className="lg:col-span-2"><TrendChart points={d.marks_trend} /></Card>
        <Card title="Badges">
          {d.badges.length ? <div className="grid grid-cols-2 gap-2">
            {d.badges.map((b: any, i: number) => (
              <div key={i} className="pop-in rounded-xl border border-amber-100 bg-gradient-to-br from-amber-50 to-white p-3 text-center" style={{ animationDelay: `${i * 60}ms` }}>
                <div className="text-3xl">{b.icon}</div>
                <div className="mt-1 text-xs font-semibold text-slate-700">{b.label}</div>
                {b.hint && <div className="text-[11px] text-slate-500">{b.hint.length === 10 && /^\d{4}-/.test(b.hint) ? fmtDate(b.hint) : b.hint}</div>}
              </div>))}
          </div> : <div className="text-sm text-slate-500">Badges come from attendance, marks, homework and school awards. Keep going!</div>}
        </Card>
      </div>
    </div>
  )
}
function Mini({ label, value, tone = 'text-slate-800' }: { label: string; value: ReactNode; tone?: string }) {
  return <div className="rounded-xl bg-slate-50 p-3"><div className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</div><div className={`text-xl font-bold ${tone}`}>{value ?? '—'}</div></div>
}

export function StaffStudentProfile() {
  const { id } = useParams()
  return <div><PageHeader title="Student profile" actions={<Link to="/students" className="btn-ghost btn-sm">← Students</Link>} /><StudentProfileView studentId={Number(id)} /></div>
}
export function MyChildProfile() {
  const { hasRole } = useAuth()
  const { childId, children } = useChild()
  const me = useQuery({ queryKey: ['dash', 'student'], queryFn: () => api.get('/api/dashboard/student'), enabled: hasRole('student') && !hasRole('parent') })
  const id = hasRole('parent') ? childId : me.data?.student?.id
  return (
    <div>
      <PageHeader title="Profile" />
      {children.length > 1 && <ChildChips />}
      <StudentProfileView studentId={id} />
    </div>
  )
}
function ChildChips() {
  const { childId, setChildId, children } = useChild()
  return (
    <div className="mb-4 flex flex-wrap gap-2">
      {children.map((c: any) => <button key={c.id} onClick={() => setChildId(c.id)}
        className={`flex items-center gap-2 rounded-full py-1 pl-1 pr-3 text-sm font-medium ${c.id === childId ? 'bg-brand-700 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>
        <Avatar src={c.photo_url} name={c.name} size={26} className="!ring-0" />{c.name}</button>)}
    </div>
  )
}

// ───────── photo gallery ─────────
function Lightbox({ photos, index, onClose }: { photos: any[]; index: number; onClose: () => void }) {
  const [i, setI] = useState(index)
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); if (e.key === 'ArrowRight') setI(v => Math.min(photos.length - 1, v + 1)); if (e.key === 'ArrowLeft') setI(v => Math.max(0, v - 1)) }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [photos.length, onClose])
  const p = photos[i]
  if (!p) return null
  return createPortal(
    <div className="fixed inset-0 z-[1600] flex flex-col bg-black/90" onClick={onClose}>
      <div className="flex items-center justify-between p-3 text-sm text-white/80"><span>{i + 1} / {photos.length}</span><button className="rounded px-3 py-1 text-2xl" aria-label="Close">✕</button></div>
      <div className="flex flex-1 items-center justify-center gap-2 px-2" onClick={e => e.stopPropagation()}>
        <button className="hidden rounded-full bg-white/10 px-3 py-2 text-2xl text-white disabled:opacity-20 sm:block" disabled={!i} onClick={() => setI(i - 1)} aria-label="Previous">‹</button>
        <img src={p.view_url || p.image_url} alt={p.caption || p.title} className="max-h-[80vh] max-w-full rounded-lg object-contain"
          onTouchStart={e => ((e.currentTarget as any)._x = e.touches[0].clientX)}
          onTouchEnd={e => { const dx = e.changedTouches[0].clientX - (e.currentTarget as any)._x; if (dx < -40) setI(v => Math.min(photos.length - 1, v + 1)); if (dx > 40) setI(v => Math.max(0, v - 1)) }} />
        <button className="hidden rounded-full bg-white/10 px-3 py-2 text-2xl text-white disabled:opacity-20 sm:block" disabled={i >= photos.length - 1} onClick={() => setI(i + 1)} aria-label="Next">›</button>
      </div>
      {(p.caption || p.title) && <div className="p-4 text-center text-sm text-white/90">{p.caption || p.title}</div>}
    </div>, document.body)
}

export function AlbumGrid({ albums, manage }: { albums: any[]; manage?: (p: any) => ReactNode }) {
  const [open, setOpen] = useState<{ photos: any[]; i: number } | null>(null)
  return (
    <div className="space-y-6">
      {albums.map(a => (
        <section key={a.album}>
          <div className="mb-2 flex items-baseline justify-between"><h3 className="font-semibold text-slate-700">{a.album}</h3><span className="text-xs text-slate-500">{a.date ? fmtDate(a.date) + ' · ' : ''}{a.photos.length} photo{a.photos.length === 1 ? '' : 's'}</span></div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
            {a.photos.map((p: any, i: number) => (
              <figure key={p.id} className="group relative overflow-hidden rounded-xl bg-slate-100">
                <button className="block aspect-square w-full" onClick={() => setOpen({ photos: a.photos, i })}>
                  <img loading="lazy" src={p.view_url || p.image_url} alt={p.caption || p.title} className="h-full w-full object-cover transition duration-300 group-hover:scale-105" />
                </button>
                {manage && <div className="absolute inset-x-0 bottom-0 flex flex-wrap items-center gap-1 bg-gradient-to-t from-black/70 to-transparent p-1.5 pt-5">{manage(p)}</div>}
              </figure>
            ))}
          </div>
        </section>
      ))}
      {open && <Lightbox photos={open.photos} index={open.i} onClose={() => setOpen(null)} />}
    </div>
  )
}

export function GalleryPage() {
  const q = useQuery({ queryKey: ['gallery'], queryFn: () => api.get('/api/gallery') })
  return (
    <div>
      <PageHeader title="Photo gallery" subtitle="Photos from school events and class activities." />
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : q.data.length ? <AlbumGrid albums={q.data} /> : <div className="card"><Empty title="No photos yet" hint="Photos from school events will appear here." /></div>}
    </div>
  )
}

export function GalleryManager() {
  const { can } = useAuth()
  const q = useQuery({ queryKey: ['gallery'], queryFn: () => api.get('/api/gallery') })
  const toast = useToast()
  const confirm = useConfirm()
  const [form, setForm] = useState({ album: '', event_date: today(), caption: '', is_public: true, visible_to_parents: true })
  const [busy, setBusy] = useState('')
  const [edit, setEdit] = useState<any>(null)
  const isAdmin = can('website:write')
  const albums = q.data || []
  const add = async (files: File[]) => {
    if (!form.album.trim()) { toast('error', 'Type an album name first, like "Annual Day 2026"'); return }
    const urls: string[] = []
    try {
      for (let i = 0; i < files.length; i++) {
        setBusy(`Uploading ${i + 1} of ${files.length}…`)
        urls.push((await uploadImage(files[i], 'gallery')).url)
      }
      for (let i = 0; i < urls.length; i += 40) {
        await api.post('/api/gallery/photos', { ...form, event_date: form.event_date || null, urls: urls.slice(i, i + 40) })
      }
      toast('success', `${urls.length} photo${urls.length === 1 ? '' : 's'} added to ${form.album}`)
      q.refetch()
    } catch (e: any) { toast('error', e.message) } finally { setBusy('') }
  }
  const patch = async (p: any, body: any) => {
    try { await api.patch(`/api/website/gallery/${p.id}`, body); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  return (
    <div className="space-y-5">
      <PageHeader title="Photo gallery" subtitle="Add event photos. Choose which go on the public website and which parents see in their app." />
      <Card title="Add photos">
        <div className="grid gap-3 md:grid-cols-4">
          <Field label="Album" required><input className="input" list="albums" value={form.album} placeholder="Annual Day 2026" onChange={e => setForm({ ...form, album: e.target.value })} />
            <datalist id="albums">{albums.map((a: any) => <option key={a.album} value={a.album} />)}</datalist></Field>
          <Field label="Event date"><input type="date" className="input" value={form.event_date} onChange={e => setForm({ ...form, event_date: e.target.value })} /></Field>
          <Field label="Caption (optional)"><input className="input" value={form.caption} onChange={e => setForm({ ...form, caption: e.target.value })} /></Field>
          <div className="flex flex-col justify-end gap-1.5 text-sm">
            {isAdmin && <label className="flex items-center gap-2"><input type="checkbox" checked={form.is_public} onChange={e => setForm({ ...form, is_public: e.target.checked })} /> Show on the school website</label>}
            <label className="flex items-center gap-2"><input type="checkbox" checked={form.visible_to_parents} onChange={e => setForm({ ...form, visible_to_parents: e.target.checked })} /> Show to parents and students</label>
          </div>
        </div>
        <div className="mt-3 flex items-center gap-3"><PickPhotos label="📷 Choose photos" multiple onFiles={add} busy={!!busy} className="btn-primary" />{busy && <span className="text-sm text-slate-500">{busy}</span>}</div>
        <p className="mt-2 text-xs text-slate-500">Photos are made smaller before upload, so phone pictures are fine. Avoid close-ups of children whose parents have not agreed to photos online.</p>
      </Card>
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : albums.length === 0 ? <div className="card"><Empty title="No photos yet" /></div> :
        <AlbumGrid albums={albums} manage={p => <>
          {isAdmin && <button title={p.is_public ? 'On the website: tap to hide' : 'Not on the website: tap to show'} onClick={() => patch(p, { is_public: !p.is_public })}
            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${p.is_public ? 'bg-emerald-500 text-white' : 'bg-white/80 text-slate-700'}`}>🌐 {p.is_public ? 'Website' : 'Hidden'}</button>}
          <button title="Parents and students see it" onClick={() => patch(p, { visible_to_parents: !p.visible_to_parents })}
            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${p.visible_to_parents ? 'bg-sky-500 text-white' : 'bg-white/80 text-slate-700'}`}>👪 {p.visible_to_parents ? 'Parents' : 'Staff only'}</button>
          {isAdmin && <button className="ml-auto rounded-full bg-white/80 px-2 py-0.5 text-[10px] text-slate-700" onClick={() => setEdit({ ...p })}>Edit</button>}
          {isAdmin && <button className="rounded-full bg-red-500 px-2 py-0.5 text-[10px] text-white" onClick={async () => { if (await confirm({ title: 'Please confirm', message: 'Remove this photo from the gallery?', danger: true })) { await api.del(`/api/website/gallery/${p.id}`); q.refetch() } }}>✕</button>}
        </>} />}
      <Modal open={!!edit} title="Edit photo" onClose={() => setEdit(null)}>
        {edit && <div className="space-y-3">
          <Field label="Album"><input className="input" value={edit.album || ''} onChange={e => setEdit({ ...edit, album: e.target.value })} /></Field>
          <Field label="Caption"><input className="input" value={edit.caption || ''} onChange={e => setEdit({ ...edit, caption: e.target.value })} /></Field>
          <Field label="Event date"><input type="date" className="input" value={edit.event_date || ''} onChange={e => setEdit({ ...edit, event_date: e.target.value })} /></Field>
          <button className="btn-primary w-full" onClick={async () => { await patch(edit, { album: edit.album, caption: edit.caption, title: edit.album, event_date: edit.event_date || null }); setEdit(null) }}>Save</button>
        </div>}
      </Modal>
    </div>
  )
}

// ───────── achievements ─────────
const CAT: Record<string, { icon: string; label: string; tone: string }> = {
  topper: { icon: '🥇', label: 'Topper', tone: 'from-amber-100 to-amber-50 border-amber-200' },
  sports: { icon: '⚽', label: 'Sports', tone: 'from-emerald-100 to-emerald-50 border-emerald-200' },
  star: { icon: '🌟', label: 'Star of the week', tone: 'from-violet-100 to-violet-50 border-violet-200' },
  cultural: { icon: '🎭', label: 'Cultural', tone: 'from-pink-100 to-pink-50 border-pink-200' },
  alumni: { icon: '🎓', label: 'Alumni', tone: 'from-teal-100 to-teal-50 border-teal-200' },
  other: { icon: '🎖️', label: 'Award', tone: 'from-sky-100 to-sky-50 border-sky-200' },
}

export function AchievementTile({ a }: { a: any }) {
  const c = CAT[a.category] || CAT.other
  const img = a.view_url || a.image
  return (
    <div className={`pop-in flex items-center gap-3 rounded-xl border bg-gradient-to-br p-3 ${c.tone}`}>
      {img ? <img src={img} alt="" className="h-14 w-14 shrink-0 rounded-full object-cover ring-2 ring-white" /> : <div className="grid h-14 w-14 shrink-0 place-items-center rounded-full bg-white text-3xl shadow-sm">{c.icon}</div>}
      <div className="min-w-0">
        <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{c.label}{a.is_featured ? ' · ⭐' : ''}</div>
        <div className="truncate font-semibold text-slate-800">{a.name || a.title}</div>
        <div className="truncate text-xs text-slate-600">{a.name ? a.title : ''}{a.class ? ` · ${a.class}` : ''}</div>
      </div>
    </div>
  )
}

export function AchievementsWall({ limit = 6 }: { limit?: number }) {
  const q = useQuery({ queryKey: ['wall', limit], queryFn: () => api.get(`/api/wall/achievements?limit=${limit}`), staleTime: 60_000 })
  if (!q.data?.length) return null
  return (
    <Card title="🏆 Achievements wall" actions={<Link to="/achievements" className="text-xs text-brand-600">See all</Link>}>
      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">{q.data.map((a: any) => <AchievementTile key={a.id} a={a} />)}</div>
    </Card>
  )
}

export function AchievementsPage() {
  const { can } = useAuth()
  const isAdmin = can('website:write')
  const [fq, setFq] = useState({ q: '', grade_id: '', section_id: '' })
  const [term, setTerm] = useState('')
  useEffect(() => { const t = setTimeout(() => setFq(f => ({ ...f, q: term })), 300); return () => clearTimeout(t) }, [term])
  const struct = useStructure()
  const secs = (struct.data?.sections || []).filter((x: any) => !fq.grade_id || String(x.grade_id) === fq.grade_id)
  const q = useQuery({ queryKey: ['wall', 50, fq], queryFn: () => api.get('/api/wall/achievements' + qs({ limit: 50, q: fq.q || undefined, grade_id: fq.grade_id || undefined, section_id: fq.section_id || undefined })) })
  const toast = useToast()
  const confirm = useConfirm()
  const [edit, setEdit] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const save = async () => {
    const body: any = { title: edit.title, category: edit.category, description: edit.description || '', award_date: edit.award_date || null,
      is_public: !!edit.is_public, is_featured: !!edit.is_featured, image_url: edit.image_url || '', student_id: edit.student_id || null,
      name_text: edit.student_id ? '' : edit.name_text || '', class_label: edit.class_label || '' }
    try {
      edit.id ? await api.patch(`/api/achievements/${edit.id}`, body) : await api.post('/api/achievements', body)
      toast('success', 'Saved'); setEdit(null); q.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  return (
    <div className="space-y-5">
      <PageHeader title="Achievements wall" subtitle={isAdmin ? 'Toppers, sports winners, stars of the week and alumni. Tick "Show on website" to put one on the public site.' : 'Celebrating our students and staff.'}
        actions={isAdmin && <button className="btn-primary" onClick={() => { setEdit({ category: 'star', award_date: today(), is_public: false })}}>+ Add achievement</button>} />
      <div className="card grid gap-2 p-3 sm:grid-cols-3">
        <select className="input" aria-label="Class" value={fq.grade_id} onChange={e => setFq({ ...fq, grade_id: e.target.value, section_id: '' })}>
          <option value="">All classes</option>{(struct.data?.grades || []).map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}</select>
        <select className="input" aria-label="Section" value={fq.section_id} onChange={e => setFq({ ...fq, section_id: e.target.value })}>
          <option value="">{fq.grade_id ? 'All sections of this class' : 'All sections'}</option>{secs.map((x: any) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>
        <input className="input" placeholder="Search a name or title…" value={term} onChange={e => setTerm(e.target.value)} />
      </div>
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : !q.data.length ? (fq.q || fq.grade_id || fq.section_id) ? <div className="card"><Empty title="No achievements match" hint="Try another name, class or section." /></div> : <div className="card"><Empty title="No achievements yet" hint={isAdmin ? 'Add the first one: a class topper or this week\'s star.' : undefined} /></div> :
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {q.data.map((a: any) => (
            <div key={a.id} className="relative">
              <AchievementTile a={a} />
              {a.description && <p className="mt-1 px-1 text-xs text-slate-500">{a.description}</p>}
              {isAdmin && <div className="absolute right-2 top-2 flex gap-1">
                {a.is_public && <span className="rounded-full bg-emerald-500 px-2 py-0.5 text-[10px] text-white">Website</span>}
                <button className="rounded-full bg-white px-2 py-0.5 text-[10px] shadow" onClick={() => { setEdit({ ...a, name_text: a.student_id ? '' : a.name_text })}}>Edit</button>
                <button className="rounded-full bg-white px-2 py-0.5 text-[10px] text-red-600 shadow" onClick={async () => { if (await confirm({ title: 'Please confirm', message: 'Remove this achievement?', danger: true })) { await api.del(`/api/achievements/${a.id}`); q.refetch() } }}>✕</button>
              </div>}
            </div>))}
        </div>}
      <Modal open={!!edit} title={edit?.id ? 'Edit achievement' : 'New achievement'} onClose={() => setEdit(null)}>
        {edit && <div className="space-y-3">
          <Field label="Type"><select className="input" value={edit.category} onChange={e => setEdit({ ...edit, category: e.target.value })}>
            {Object.entries(CAT).map(([k, v]) => <option key={k} value={k}>{v.icon} {v.label}</option>)}</select></Field>
          {edit.category === 'alumni' ? <>
            <Field label="Alumnus name" required><input className="input" value={edit.name_text || ''} onChange={e => setEdit({ ...edit, name_text: e.target.value, student_id: null })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Year passed out" hint="For example 2012"><input className="input" value={edit.class_label || ''} onChange={e => setEdit({ ...edit, class_label: e.target.value })} /></Field>
              <Field label="Where now" required hint="For example Scientist, ISRO"><input className="input" value={edit.title || ''} onChange={e => setEdit({ ...edit, title: e.target.value })} /></Field>
            </div>
            <p className="text-xs text-slate-500">Add only real alumni, with their consent to appear on the website.</p>
          </> : <>
          <Field label="Title" required><input className="input" value={edit.title || ''} placeholder="Class 10 topper, FA1" onChange={e => setEdit({ ...edit, title: e.target.value })} /></Field>
          <Field label="Student" hint="Pick the class and section, then search the name. Or type a name below for a team or staff member">
            <StudentPicker value={edit.student_id || null} onChange={async id => {
              if (!id) { setEdit({ ...edit, student_id: null, name: '' }); return }
              const r: any = await api.get(`/api/students/records/${id}`).catch(() => null)
              setEdit({ ...edit, student_id: id, name: r?.full_name || '', class: r?.section_label || r?.section || '', name_text: '' })
            }} />
          </Field>
          {!edit.student_id && <div className="grid grid-cols-2 gap-3">
            <Field label="Or name"><input className="input" value={edit.name_text || ''} placeholder="Kabaddi team" onChange={e => setEdit({ ...edit, name_text: e.target.value })} /></Field>
            <Field label="Class or group"><input className="input" value={edit.class_label || ''} onChange={e => setEdit({ ...edit, class_label: e.target.value })} /></Field>
          </div>}
          </>}
          <Field label="Date"><input type="date" className="input" value={edit.award_date || ''} onChange={e => setEdit({ ...edit, award_date: e.target.value })} /></Field>
          <Field label="A line about it"><textarea className="input" rows={2} value={edit.description || ''} onChange={e => setEdit({ ...edit, description: e.target.value })} /></Field>
          <div className="flex items-center gap-3">
            {edit.view_url || edit._preview ? <img src={edit._preview || edit.view_url} alt="" className="h-14 w-14 rounded-full object-cover" /> : null}
            <PickPhotos label={edit.image_url ? 'Change photo' : 'Add a photo (optional)'} busy={busy} onFiles={async f => {
              setBusy(true)
              try { const up = await uploadImage(f[0], 'achievement', 800); setEdit({ ...edit, image_url: up.url, _preview: up.view_url }) } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
            }} />
          </div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!edit.is_public} onChange={e => setEdit({ ...edit, is_public: e.target.checked })} /> Show on the school website</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!edit.is_featured} onChange={e => setEdit({ ...edit, is_featured: e.target.checked })} /> Pin to the top</label>
          <button className="btn-primary w-full" disabled={!edit.title} onClick={save}>Save</button>
        </div>}
      </Modal>
    </div>
  )
}

// ───────── digital ID cards ─────────
export function IdCardView({ c }: { c: any }) {
  return (
    <div className="keep-light mx-auto w-full max-w-sm overflow-hidden rounded-2xl bg-white shadow-xl ring-1 ring-slate-200 pop-in">
      <div className={`px-4 py-3 text-center text-white ${c.band ? '' : 'bg-gradient-to-r from-brand-900 to-brand-700'}`} style={c.band ? { background: `linear-gradient(90deg, ${c.band}, ${c.band}cc)` } : undefined}>
        <div className="text-sm font-bold tracking-wide">MARGADARSI HIGH SCHOOL</div>
        <div className="text-[11px] text-white/80">Bantumilli · {c.role || (c.kind === 's' ? 'Student' : 'Staff')} ID card</div>
      </div>
      <div className="h-1 bg-saffron-500" />
      <div className="flex gap-4 p-4">
        {c.photo ? <img src={c.photo} alt="" className="h-28 w-24 shrink-0 rounded-lg object-cover ring-1 ring-slate-200" /> : <div className="grid h-28 w-24 shrink-0 place-items-center rounded-lg bg-brand-50 text-3xl font-bold text-brand-700">{(c.name || '?').split(' ').slice(0, 2).map((w: string) => w[0]).join('')}</div>}
        <div className="min-w-0 text-sm text-slate-800">
          <div className="text-base font-bold leading-tight">{c.name}</div>
          {c.line1 && <div className="text-slate-600">{c.line1}</div>}
          {c.line2 && <div className="text-slate-600">{c.line2}</div>}
          <div className="mt-1 text-xs text-slate-500">ID {c.code}</div>
          {c.role && <span className="mt-1.5 inline-block rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white" style={{ background: c.band }}>{c.role}</span>}
          {c.dob && <div className="text-xs text-slate-500">DOB {fmtDate(c.dob)}</div>}
          {c.blood && <div className="text-xs text-slate-500">Blood group {c.blood}</div>}
        </div>
      </div>
      <div className="flex items-end justify-between border-t border-slate-100 px-4 py-3">
        <div className="text-[11px] text-slate-500">Valid for {c.valid}<br />Scan to check this card</div>
        <div className="h-24 w-24 [&>svg]:h-full [&>svg]:w-full" dangerouslySetInnerHTML={{ __html: c.qr_svg }} />
      </div>
    </div>
  )
}

export const ID_ASPECT = 4 / 5

// Every login: an ID photo (set once; after that only the office changes it, except the chairman, directors and admin)
// and a private profile picture they can change any time, which only they see.
export function MyPhotos() {
  const q = useQuery({ queryKey: ['my-photos'], queryFn: () => api.get('/api/profiles/me/photos') })
  const { reload } = useAuth()
  const toast = useToast()
  const confirm = useConfirm()
  const [busy, setBusy] = useState('')
  if (q.isLoading || q.error || !q.data) return null
  const d = q.data
  const setId = async (f: File[]) => {
    if (!d.leader && !await confirm({ title: 'Use this as your ID photo?', message: 'You can add your ID photo only once. After that, only the school office can change it.', confirmText: 'Save ID photo' })) return
    setBusy('id')
    try { const up = await uploadImage(f[0], 'id_photo', 600, ID_ASPECT); await api.put('/api/profiles/me/photo', { url: up.url }); toast('success', 'ID photo saved'); q.refetch() }
    catch (e: any) { toast('error', e.message) } finally { setBusy('') }
  }
  const setProfile = async (f: File[] | null) => {
    setBusy('p')
    try {
      const url = f ? (await uploadImage(f[0], 'profile_photo', 400, 1)).url : ''
      await api.put('/api/profiles/me/profile-photo', { url }); toast('success', f ? 'Profile photo updated' : 'Profile photo removed'); q.refetch(); reload()
    } catch (e: any) { toast('error', e.message) } finally { setBusy('') }
  }
  return (
    <div className="mb-6 grid gap-4 md:grid-cols-2">
      <div className="card flex items-center gap-4 p-4">
        {d.id_photo ? <img src={d.id_photo} alt="" className="h-24 w-20 rounded-lg object-cover" /> : <div className="grid h-24 w-20 place-items-center rounded-lg bg-slate-100 text-2xl text-slate-400 dark:bg-slate-700">🪪</div>}
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold text-slate-800">ID photo</h3>
          <p className="mt-1 text-xs text-slate-500">{d.leader ? 'Goes on your ID card. You can change it any time.' : d.id_locked ? 'Set. To change it, ask the school office.' : 'Goes on your ID card. You can add it once, so choose a clear, recent face photo.'}</p>
          {(d.leader || !d.id_locked) && <div className="mt-2"><PickPhotos label={d.id_photo ? '📷 Change ID photo' : '📷 Add ID photo'} busy={busy === 'id'} className="btn-primary btn-sm" onFiles={setId} /></div>}
        </div>
      </div>
      <div className="card flex items-center gap-4 p-4">
        {d.profile_photo ? <img src={d.profile_photo} alt="" className="h-20 w-20 rounded-full object-cover" /> : <div className="grid h-20 w-20 place-items-center rounded-full bg-slate-100 text-2xl text-slate-400 dark:bg-slate-700">🙂</div>}
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold text-slate-800">Profile photo</h3>
          <p className="mt-1 text-xs text-slate-500">Shows at the top of your portal. Only you see it. Change it whenever you like.</p>
          <div className="mt-2 flex flex-wrap gap-2"><PickPhotos label={d.profile_photo ? '📷 Change' : '📷 Add profile photo'} busy={busy === 'p'} onFiles={f => setProfile(f)} />
            {d.profile_photo && <button className="btn-ghost btn-sm" onClick={() => setProfile(null)}>Remove</button>}</div>
        </div>
      </div>
    </div>
  )
}

export function MyIdCards() {
  const params = new URLSearchParams(location.search)
  const sid = params.get('student')
  const q = useQuery({ queryKey: ['idcards', sid], queryFn: () => sid ? api.get(`/api/id-cards/student/${sid}`).then(c => [c]) : api.get('/api/id-cards/me') })
  return (
    <div>
      <PageHeader title="ID card" subtitle="Show this on your phone, or ask the office for a printed card."
        actions={<div className="flex gap-2"><button className="btn-ghost btn-sm" onClick={() => window.print()}>🖨️ Print</button></div>} />
      {!sid && <MyPhotos />}
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : !q.data.length ? <div className="card"><Empty title="No ID card for this login" /></div> :
        <div className="grid gap-6 md:grid-cols-2">{q.data.map((c: any) => <IdCardView key={c.kind + c.id} c={c} />)}</div>}
    </div>
  )
}

function StudentPhotos({ section }: { section: string }) {
  const q = useQuery({ queryKey: ['student-cards', section], queryFn: () => api.get('/api/id-cards/students' + qs({ section_id: section })) })
  const { can } = useAuth()
  const toast = useToast()
  const [busy, setBusy] = useState(0)
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const missing = q.data.filter((s: any) => !s.photo).length
  return (
    <div className="mt-4">
      <div className="mb-1 text-xs text-slate-500">{q.data.length} students · {missing ? `${missing} without a photo` : 'all have photos'}</div>
      <div className="max-h-72 divide-y divide-slate-100 overflow-y-auto">{q.data.map((s: any) => (
        <div key={s.id} className="flex items-center gap-2 py-1.5">
          <Avatar name={s.name} src={s.photo} size={30} />
          <div className="min-w-0 flex-1 truncate text-sm">{s.name} <span className="text-xs text-slate-400">· {s.code}</span></div>
          {can('students:write') && <PickPhotos label={s.photo ? 'Change' : 'Add photo'} busy={busy === s.id} onFiles={async f => {
            setBusy(s.id)
            try { const up = await uploadImage(f[0], 'student_photo', 600, ID_ASPECT); await api.put(`/api/profiles/students/${s.id}/photo`, { url: up.url }); toast('success', 'Photo saved'); q.refetch() }
            catch (e: any) { toast('error', e.message) } finally { setBusy(0) }
          }} />}
        </div>))}</div>
    </div>
  )
}


function ParentPhotos() {
  const { can, hasRole } = useAuth()
  const toast = useToast()
  const [find, setFind] = useState('')
  const [busy, setBusy] = useState(0)
  const q = useQuery({ queryKey: ['parent-photos', find], queryFn: () => api.get('/api/profiles/guardians' + qs({ q: find })), enabled: find.length >= 2 })
  if (!(hasRole('super_admin') || can('students:write'))) return null
  return (
    <Card title="Parent photos">
      <input className="input mb-3" placeholder="Search a parent's name or phone" value={find} onChange={e => setFind(e.target.value)} />
      {find.length < 2 ? <p className="text-sm text-slate-500">Parents add their own photo once. Search to change one.</p> : q.isLoading ? <Spinner /> :
        <div className="divide-y divide-slate-100">{(q.data || []).map((g: any) => (
          <div key={g.id} className="flex items-center gap-3 py-2">
            <Avatar name={g.name} src={g.photo} size={36} />
            <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{g.name}</div><div className="truncate text-xs text-slate-500">{g.phone}</div></div>
            <PickPhotos label={g.photo ? 'Change photo' : 'Add photo'} busy={busy === g.id} onFiles={async f => {
              setBusy(g.id)
              try { const up = await uploadImage(f[0], 'staff_photo', 600, ID_ASPECT); await api.put(`/api/profiles/users/${g.user_id}/photo`, { url: up.url }); toast('success', 'Photo saved'); q.refetch() }
              catch (e: any) { toast('error', e.message) } finally { setBusy(0) }
            }} />
          </div>))}
          {!(q.data || []).length && <p className="py-3 text-sm text-slate-500">No parent with a login matches.</p>}
        </div>}
    </Card>
  )
}

export function IdCardsPrint() {
  const secs = useQuery({ queryKey: ['diary-sections'], queryFn: () => api.get('/api/diary') })
  const [section, setSection] = useState('')
  const [type, setType] = useState('')
  const [find, setFind] = useState('')
  const [open, setOpen] = useState<any>(null)
  const [busy, setBusy] = useState(0)
  const { can } = useAuth()
  const staff = useQuery({ queryKey: ['staff-cards'], queryFn: () => api.get('/api/id-cards/staff') })
  const f = find.trim().toLowerCase()
  const shown = (staff.data?.cards || []).filter((c: any) => !f || `${c.name} ${c.role} ${c.line1} ${c.code}`.toLowerCase().includes(f))
  const toast = useToast()
  const go = async (url: string) => { try { await download(url, undefined, true) } catch (e: any) { toast('error', e.message) } }
  return (
    <div className="space-y-5">
      <PageHeader title="Print ID cards" subtitle="Credit-card size, ten to a page, with photo and a QR code anyone can scan to check the card." />
      <div className="grid gap-5 md:grid-cols-2">
        <Card title="Students">
          <Field label="Class"><select className="input" value={section} onChange={e => setSection(e.target.value)}>
            <option value="">Choose a class</option>{(secs.data?.sections || []).map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></Field>
          <button className="btn-primary mt-3" disabled={!section} onClick={() => go(`/api/students/id-cards.pdf?section_id=${section}`)}>🪪 Make PDF</button>
          {section && <StudentPhotos section={section} />}
        </Card>
        <Card title="Staff and management">
          <Field label="Who"><select className="input" value={type} onChange={e => setType(e.target.value)}>
            <option value="">Everyone</option><option value="management">Chairman, directors and admin</option>
            {(staff.data?.roles || []).filter((r: any) => !['Chairman', 'Director', 'Administrator'].includes(r.role)).map((r: any) => <option key={r.role} value={r.role}>{r.role} ({r.count})</option>)}</select></Field>
          <button className="btn-primary mt-3" onClick={() => go('/api/id-cards/staff.pdf' + qs({ staff_type: type }))}>🪪 Make PDF</button>
        </Card>
      </div>
      <Card title="Staff cards" actions={<div className="flex flex-wrap gap-1">{(staff.data?.roles || []).filter((r: any) => r.count).map((r: any) => <span key={r.role} className="rounded-full px-2 py-0.5 text-[10px] font-semibold text-white" style={{ background: r.band }}>{r.role} {r.count}</span>)}</div>}>
        <input className="input mb-3" placeholder="Search a name or role" value={find} onChange={e => setFind(e.target.value)} />
        {staff.isLoading ? <Spinner /> : staff.error ? <ErrorBox error={staff.error} /> :
          <div className="divide-y divide-slate-100">{shown.map((c: any) => (
            <div key={c.id} className="flex items-center gap-3 py-2">
              <Avatar name={c.name} src={c.photo} size={36} />
              <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{c.name}</div><div className="truncate text-xs text-slate-500">{c.line1} · {c.code}</div></div>
              <span className="hidden rounded-full px-2 py-0.5 text-[10px] font-semibold text-white sm:inline" style={{ background: c.band }}>{c.role}</span>
              <button className="btn-ghost btn-sm" onClick={async () => { try { setOpen(await api.get(`/api/id-cards/staff/${c.id}`)) } catch (e: any) { toast('error', e.message) } }}>View</button>
              <button className="btn-ghost btn-sm" onClick={() => go('/api/id-cards/staff.pdf' + (c.user_id ? qs({ users: c.user_id }) : qs({ ids: c.id })))}>Print</button>
              {can('staff:write') && <PickPhotos label={c.photo ? 'Change photo' : 'Add photo'} busy={busy === c.id} onFiles={async f => {
                setBusy(c.id)
                try { const up = await uploadImage(f[0], 'staff_photo', 600, ID_ASPECT); await api.put(c.id > 0 ? `/api/profiles/staff/${c.id}/photo` : `/api/profiles/users/${c.user_id}/photo`, { url: up.url }); toast('success', 'Photo saved'); staff.refetch() }
                catch (e: any) { toast('error', e.message) } finally { setBusy(0) }
              }} />}
            </div>))}
            {!shown.length && <p className="py-3 text-sm text-slate-500">No one matches.</p>}
          </div>}
        <p className="mt-3 text-xs text-slate-500">To change a name, designation or employee ID, edit the person on the <Link className="text-brand-600" to="/hr/staff">Staff page</Link>. The card updates by itself.</p>
      </Card>
      <ParentPhotos />
      <p className="text-sm text-slate-500">Cards without a photo show the person's initials. Add student photos from each student's profile page (Students → Profile).</p>
      <Modal open={!!open} title="ID card" onClose={() => setOpen(null)}>{open && <IdCardView c={open} />}</Modal>
    </div>
  )
}

export function VerifyCard() {
  const { kind, code, sig } = useParams()
  const { user, can } = useAuth()
  const q = useQuery({ queryKey: ['verify', kind, code, sig], queryFn: () => api.get(`/api/public/verify/${kind}/${encodeURIComponent(code || '')}/${sig}`) })
  const d = q.data
  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-b from-brand-900 to-brand-700 p-4">
      <div className="w-full max-w-sm rounded-2xl bg-white p-6 text-center shadow-xl">
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">ID card check</div>
        {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : d.valid ? <>
          <div className="mx-auto mt-3 grid h-16 w-16 place-items-center rounded-full bg-emerald-100 text-3xl">✓</div>
          <div className="mt-3 text-lg font-bold text-slate-800">{d.name}</div>
          <div className="text-sm text-slate-600">{d.type}{d.detail ? ` · ${d.detail}` : ''}</div>
          <div className="mt-3 text-sm text-emerald-700">Valid card of {d.school}{d.year ? ` for ${d.year}` : ''}.</div>
          {user && kind === 's' && can('library:write') && <Link to={`/library?card=${encodeURIComponent(code || '')}`} className="btn-primary mt-4 inline-block">Issue or return books</Link>}
        </> : <>
          <div className="mx-auto mt-3 grid h-16 w-16 place-items-center rounded-full bg-red-100 text-3xl">✕</div>
          <div className="mt-3 text-sm text-red-700">{d.reason}</div>
        </>}
        <a href="/" className="mt-5 inline-block text-xs text-brand-600">Margadarsi High School website</a>
      </div>
    </div>
  )
}

// ───────── daily diary ─────────
export function DiaryPage() {
  const { hasRole } = useAuth()
  const parentish = hasRole('parent') || (hasRole('student') && !hasRole('teacher'))
  const { childId } = useChild()
  const me = useQuery({ queryKey: ['dash', 'student'], queryFn: () => api.get('/api/dashboard/student'), enabled: hasRole('student') && !hasRole('parent') })
  const studentId = parentish ? (hasRole('parent') ? childId : me.data?.student?.id) : undefined
  const [section, setSection] = useState<number | undefined>(() => Number(localStorage.getItem('mo.diary.sec')) || undefined)
  const q = useQuery({
    queryKey: ['diary', studentId, section, parentish],
    queryFn: () => api.get('/api/diary' + qs(parentish ? { student_id: studentId } : { section_id: section })),
    enabled: parentish ? !!studentId : true,
  })
  const toast = useToast()
  const confirm = useConfirm()
  const [form, setForm] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (section) localStorage.setItem('mo.diary.sec', String(section)) }, [section])
  useEffect(() => { // a saved class that this login cannot open is dropped
    const d = q.data
    if (!parentish && d && section && d.sections?.length && !d.section && !d.sections.some((s: any) => s.id === section)) setSection(undefined)
  }, [q.data, section, parentish])
  useEffect(() => { if (q.error && section) setSection(undefined) }, [q.error]) // eslint-disable-line react-hooks/exhaustive-deps
  const d = q.data
  const save = async () => {
    try {
      const body = { section_id: d.section.id, entry_date: form.entry_date, note: form.note || '', image_url: form.image_url || '' }
      form.id ? await api.put(`/api/diary/${form.id}`, body) : await api.post('/api/diary', body)
      toast('success', 'Diary saved'); setForm(null); q.refetch()
    } catch (e: any) { toast('error', e.message) }
  }
  return (
    <div className="space-y-4">
      <PageHeader title="Daily diary" subtitle={parentish ? 'What happened in class today: the teacher\'s note, a class photo and the homework.' : 'Post a short note and a class photo for parents. Homework given that day shows with it.'}
        actions={!parentish && d?.can_post && <button className="btn-primary" onClick={() => setForm({ entry_date: today(), note: '' })}>+ Today's diary</button>} />
      {!parentish && d?.sections?.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <select className="input w-auto" value={d.section?.id || section || ''} onChange={e => setSection(Number(e.target.value) || undefined)}>
            <option value="">Choose a class</option>{d.sections.map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
        </div>)}
      {q.isLoading ? <Spinner /> : q.error ? <ErrorBox error={q.error} /> : !d.section ? <div className="card"><Empty title="Choose a class to see its diary" /></div> : d.days.length === 0 ?
        <div className="card"><Empty title={`Nothing in ${d.section.label}'s diary in the last two weeks`} hint={d.can_post ? 'Tap "Today\'s diary" to post the first note.' : undefined} /></div> :
        <div className="relative space-y-4 border-l-2 border-brand-100 pl-5">
          {d.days.map((day: any) => (
            <div key={day.date} className="relative fade-in">
              <span className="absolute -left-[27px] top-1 h-3 w-3 rounded-full bg-saffron-500 ring-4 ring-saffron-100" />
              <div className="mb-2 text-sm font-semibold text-slate-700">{new Date(day.date + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })}</div>
              <div className="card space-y-3 p-4">
                {day.entries.map((e: any) => (
                  <div key={e.id} className="space-y-2">
                    {e.note && <p className="whitespace-pre-line text-sm text-slate-700">{e.note}</p>}
                    {e.view_url && <img src={e.view_url} alt="Class photo" loading="lazy" className="max-h-80 w-full rounded-xl object-cover" />}
                    {d.can_post && <div className="flex gap-2 text-xs">
                      <button className="text-brand-600" onClick={() => setForm({ ...e, _preview: e.view_url })}>Edit</button>
                      <button className="text-red-600" onClick={async () => { if (await confirm({ title: 'Please confirm', message: 'Remove this diary entry?', danger: true })) { await api.del(`/api/diary/${e.id}`); q.refetch() } }}>Remove</button>
                    </div>}
                  </div>))}
                {day.homework.length > 0 && <div className="rounded-lg bg-amber-50 p-3">
                  <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-amber-800">📒 Homework</div>
                  {day.homework.map((h: any) => <div key={h.id} className="text-sm text-slate-700"><b>{h.subject}</b>: {h.title} <span className="text-xs text-slate-500">(due {fmtDate(h.due_date)})</span></div>)}
                </div>}
              </div>
            </div>))}
        </div>}
      <Modal open={!!form} title={form?.id ? 'Edit diary entry' : `Diary for ${d?.section?.label || ''}`} onClose={() => setForm(null)}>
        {form && <div className="space-y-3">
          <Field label="Date"><input type="date" className="input" max={today()} value={form.entry_date} onChange={e => setForm({ ...form, entry_date: e.target.value })} /></Field>
          <Field label="Note for parents"><textarea className="input" rows={4} value={form.note} placeholder="Today we practised fractions and planted saplings in the school garden." onChange={e => setForm({ ...form, note: e.target.value })} /></Field>
          <div className="flex items-center gap-3">
            {form._preview && <img src={form._preview} alt="" className="h-16 w-24 rounded-lg object-cover" />}
            <PickPhotos label={form.image_url ? 'Change photo' : '📷 Add a class photo'} busy={busy} onFiles={async f => {
              setBusy(true)
              try { const up = await uploadImage(f[0], 'diary'); setForm({ ...form, image_url: up.url, _preview: up.view_url }) } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
            }} />
            {form.image_url && <button className="text-xs text-red-600" onClick={() => setForm({ ...form, image_url: '', _preview: '' })}>Remove photo</button>}
          </div>
          <button className="btn-primary w-full" disabled={busy || (!form.note?.trim() && !form.image_url)} onClick={save}>Save</button>
        </div>}
      </Modal>
    </div>
  )
}

// ───────── theme ─────────
export function applyTheme(mode?: string) {
  const m = mode ?? localStorage.getItem('mo.theme') ?? 'light'
  document.documentElement.classList.toggle('dark', m === 'dark')
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', m === 'dark' ? '#0b1626' : '#1c4370')
}
export function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains('dark'))
  return (
    <button className="rounded-lg p-2 text-lg hover:bg-slate-100" title={dark ? 'Light mode' : 'Dark mode'} aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
      onClick={() => { const m = dark ? 'light' : 'dark'; try { localStorage.setItem('mo.theme', m) } catch { /* */ } applyTheme(m); setDark(!dark) }}>{dark ? '☀️' : '🌙'}</button>
  )
}

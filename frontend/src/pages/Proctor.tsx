import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, request } from '../api'
import { Badge, ErrorBox, PageHeader, Spinner, useToast } from '../components/ui'

const EVERY_MS = 8000

function grab(video: HTMLVideoElement | null, width: number, quality: number): Promise<Blob | null> {
  return new Promise(res => {
    if (!video || !video.videoWidth) return res(null)
    const c = document.createElement('canvas')
    c.width = width; c.height = Math.round(width * video.videoHeight / video.videoWidth)
    c.getContext('2d')!.drawImage(video, 0, 0, c.width, c.height)
    c.toBlob(b => res(b), 'image/jpeg', quality)
  })
}

export const proctorSupported = () => typeof navigator !== 'undefined' && !!navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === 'function' && typeof (navigator.mediaDevices as any).getDisplayMedia === 'function'

/** Student side of a watched test: ask for the camera and the screen, keep sending pictures, report leaving the tab. */
export function useProctor(quizId: number, studentId: number | undefined, enabled: boolean) {
  const toast = useToast()
  const cam = useRef<MediaStream | null>(null)
  const scr = useRef<MediaStream | null>(null)
  const camV = useRef<HTMLVideoElement | null>(null)
  const scrV = useRef<HTMLVideoElement | null>(null)
  const [sid, setSid] = useState<number | null>(null)
  const [camOn, setCamOn] = useState(false)
  const [scrOn, setScrOn] = useState(false)
  const [stopped, setStopped] = useState('')
  const [busy, setBusy] = useState(false)
  const sidRef = useRef<number | null>(null)
  sidRef.current = sid

  const event = (kind: string, note = '') => { if (sidRef.current) api.post(`/api/learn/proctor/${sidRef.current}/event`, { kind, note }).catch(() => {}) }
  const attach = (v: HTMLVideoElement | null, s: MediaStream | null) => { if (v && s) { v.srcObject = s; v.muted = true; v.play().catch(() => {}) } }

  const askCamera = async () => {
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: false })
      cam.current = s; setCamOn(true); attach(camV.current, s)
      s.getVideoTracks()[0].onended = () => { setCamOn(false); event('camera_off', 'Camera stopped') }
      if (sidRef.current) event('shared_again', 'Camera on again')
    } catch { toast('error', 'Camera permission was not given. The test needs your camera.') }
  }
  const askScreen = async () => {
    try {
      const s = await (navigator.mediaDevices as any).getDisplayMedia({ video: { displaySurface: 'monitor' }, audio: false }) as MediaStream
      const surface = (s.getVideoTracks()[0].getSettings() as any).displaySurface
      if (surface && surface !== 'monitor') toast('info', 'Please share your entire screen, not just one window or tab.')
      scr.current = s; setScrOn(true); attach(scrV.current, s)
      s.getVideoTracks()[0].onended = () => { setScrOn(false); event('screen_off', 'Screen sharing stopped') }
      if (sidRef.current) event('shared_again', 'Screen shared again')
    } catch { toast('error', 'Screen sharing was not allowed. The test needs your screen.') }
  }
  const start = async () => {
    setBusy(true)
    try {
      const r = await api.post<any>(`/api/learn/quizzes/${quizId}/proctor/start`, { student_id: studentId, camera: camOn, screen: scrOn })
      setSid(r.session_id)
      document.documentElement.requestFullscreen?.().catch(() => {})
    } catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  const stopAll = () => { cam.current?.getTracks().forEach(t => t.stop()); scr.current?.getTracks().forEach(t => t.stop()); cam.current = scr.current = null; setCamOn(false); setScrOn(false) }

  useEffect(() => { attach(camV.current, cam.current); attach(scrV.current, scr.current) })
  useEffect(() => {
    if (!enabled || !sid) return
    const send = async () => {
      for (const [kind, v, w, q] of [['camera', camV.current, 320, 0.6], ['screen', scrV.current, 960, 0.5]] as const) {
        const b = await grab(v, w, q)
        if (b) request('POST', `/api/learn/proctor/${sid}/frame?kind=${kind}`, b).catch(() => {})
      }
    }
    send()
    const t = setInterval(send, EVERY_MS)
    const st = setInterval(async () => { try { const r = await api.get<any>(`/api/learn/proctor/${sid}/status`); if (r.status === 'stopped') { setStopped(r.reason || 'Stopped by the teacher'); stopAll() } } catch { /* offline for a moment */ } }, 15000)
    const vis = () => event(document.hidden ? 'tab_hidden' : 'tab_back', document.hidden ? 'Left the test page' : 'Came back')
    const blur = () => event('window_blur', 'Clicked outside the test window')
    const fs = () => { if (!document.fullscreenElement) event('fullscreen_exit', 'Left full screen') }
    document.addEventListener('visibilitychange', vis); window.addEventListener('blur', blur); document.addEventListener('fullscreenchange', fs)
    return () => { clearInterval(t); clearInterval(st); document.removeEventListener('visibilitychange', vis); window.removeEventListener('blur', blur); document.removeEventListener('fullscreenchange', fs) }
  }, [enabled, sid])
  useEffect(() => () => stopAll(), [])
  return { sid, camOn, scrOn, stopped, busy, askCamera, askScreen, start, stopAll, camV, scrV, ready: camOn && scrOn }
}

/** Shown before the questions of a watched test, and over them whenever the camera or screen stops. */
export function ProctorGate({ p }: { p: ReturnType<typeof useProctor> }) {
  if (!proctorSupported()) return <div className="rounded-xl bg-amber-50 p-4 text-sm text-amber-900">This test is watched by your teachers through your camera and screen. Please open it on a laptop or desktop computer in Chrome, Edge or Firefox — phones can't share the screen.</div>
  if (p.stopped) return <div className="rounded-xl bg-red-50 p-4 text-sm text-red-800"><b>Your test was stopped by the teacher.</b> {p.stopped}</div>
  const live = !!p.sid
  return <div className={`rounded-xl p-4 text-sm ${live ? 'bg-amber-50 text-amber-900' : 'bg-brand-50 text-slate-700 dark:bg-brand-900/30 dark:text-slate-200'}`}>
    <p className="mb-3"><b>{live ? 'Sharing stopped.' : 'This test is watched.'}</b> {live ? 'Share your camera and screen again to continue writing.' : 'Your class teacher, subject teacher and the school administrators see your face and your screen while you write. Nothing is recorded except a picture every few seconds during the test. You can write only after you allow both.'}</p>
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="space-y-2"><video ref={p.camV} className="aspect-video w-full rounded-lg bg-slate-900 object-cover" playsInline />
        <button className={p.camOn ? 'btn-secondary w-full' : 'btn-primary w-full'} disabled={p.camOn} onClick={p.askCamera}>{p.camOn ? '✓ Camera on' : '1. Allow camera'}</button></div>
      <div className="space-y-2"><video ref={p.scrV} className="aspect-video w-full rounded-lg bg-slate-900 object-contain" playsInline />
        <button className={p.scrOn ? 'btn-secondary w-full' : 'btn-primary w-full'} disabled={p.scrOn} onClick={p.askScreen}>{p.scrOn ? '✓ Screen shared' : '2. Share entire screen'}</button></div>
    </div>
    {!live && <button className="btn-accent mt-3 w-full" disabled={!p.ready || p.busy} onClick={p.start}>{p.busy ? 'Starting…' : 'Start the test'}</button>}
  </div>
}

function LiveImg({ sid, kind, at }: { sid: number; kind: string; at: string | null }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    if (!at) return
    let gone = false, made = ''
    request<Response>('GET', `/api/learn/proctor/${sid}/frame/${kind}`, undefined, { raw: true }).then(r => r.blob()).then(b => { if (!gone) { made = URL.createObjectURL(b); setUrl(made) } }).catch(() => {})
    return () => { gone = true; if (made) setTimeout(() => URL.revokeObjectURL(made), 30000) }
  }, [sid, kind, at])
  return url ? <img src={url} alt={kind} className={`w-full rounded bg-slate-900 ${kind === 'camera' ? 'aspect-[4/3] object-cover' : 'aspect-video object-contain'}`} />
    : <div className={`flex w-full items-center justify-center rounded bg-slate-800 text-xs text-slate-400 ${kind === 'camera' ? 'aspect-[4/3]' : 'aspect-video'}`}>{kind === 'camera' ? 'No camera' : 'No screen'}</div>
}

const FLAG: Record<string, string> = { allowed_again: 'Allowed again', tab_hidden: 'Left the page', window_blur: 'Clicked outside', fullscreen_exit: 'Left full screen', camera_off: 'Camera off', screen_off: 'Screen share off',
  shared_again: 'Shared again', tab_back: 'Came back', started: 'Started', stopped: 'Stopped by teacher' }

/** Teachers and administrators: every student writing the test, with their face and screen, refreshed every few seconds. */
export function ProctorWatchPage() {
  const { id } = useParams()
  const toast = useToast()
  const [show, setShow] = useState<'all' | 'live' | 'warn'>('all')
  const q = useQuery({ queryKey: ['proctor', id], queryFn: () => api.get<any>(`/api/learn/quizzes/${id}/proctor`), refetchInterval: 6000 })
  const stop = async (r: any) => {
    const reason = window.prompt(`Stop ${r.name}'s test? Write the reason (they will see it):`)
    if (!reason) return
    try { await api.post(`/api/learn/proctor/${r.session_id}/stop`, { reason }); toast('success', `${r.name}'s test stopped`); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  const again = async (r: any) => { try { await api.post(`/api/learn/proctor/${r.session_id}/allow-again`); toast('success', `${r.name} can write the test again`); q.refetch() } catch (e: any) { toast('error', e.message) } }
  const cancelAll = async () => {
    const reason = window.prompt('Cancel this test for the whole class? Every camera stops and answers so far are kept aside. Reason:')
    if (!reason) return
    try { const x = await api.post<any>(`/api/learn/quizzes/${id}/cancel`, { reason }); toast('success', `Test cancelled (${x.sessions_stopped} stopped). Hold it again from Online tests.`); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  const holdAgain = async () => { try { await api.post(`/api/learn/quizzes/${id}/reconduct`, {}); toast('success', 'Test is open again'); q.refetch() } catch (e: any) { toast('error', e.message) } }
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const d = q.data
  const rows = (d.students as any[]).filter(r => show === 'all' || (show === 'live' ? r.online : r.warnings > 0))
  const count = (f: (r: any) => boolean) => (d.students as any[]).filter(f).length
  return <div>
    <PageHeader title={`Watching: ${d.quiz.title}`} subtitle={`${d.quiz.subject} · ${d.quiz.section}${d.quiz.minutes ? ` · ${d.quiz.minutes} min` : ''} · you see: ${(d.quiz.watching || []).join(', ')} — pictures refresh every few seconds`}
      actions={<><select className="input w-44" value={show} onChange={e => setShow(e.target.value as any)}><option value="all">Everyone</option><option value="live">Writing now</option><option value="warn">With warnings</option></select>
        {d.quiz.status === 'draft' ? <button className="btn-primary" onClick={holdAgain}>Hold test again</button> : <button className="btn-ghost text-red-600" onClick={cancelAll}>Cancel whole test</button>}</>} />
    {!d.quiz.proctored && <div className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">This test does not ask for camera and screen. Edit the test and tick “Watch students” to watch it.</div>}
    <div className="mb-4 flex flex-wrap gap-2 text-sm">
      <span className="rounded-full bg-emerald-100 px-3 py-1 text-emerald-800">Writing now: {count(r => r.online)}</span>
      <span className="rounded-full bg-slate-100 px-3 py-1">Handed in: {count(r => r.status === 'handed_in')}</span>
      <span className="rounded-full bg-slate-100 px-3 py-1">Not started: {count(r => r.status === 'not_started')}</span>
      <span className="rounded-full bg-red-100 px-3 py-1 text-red-800">With warnings: {count(r => r.warnings > 0)}</span>
      <span className="rounded-full bg-slate-100 px-3 py-1">Camera allowed: {count(r => r.camera_ok)} · Screen shared: {count(r => r.screen_ok)}</span>
    </div>
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{rows.map(r => (
      <div key={r.student_id} className={`card space-y-2 p-3 ${r.warnings > 0 ? 'ring-2 ring-red-300' : ''}`}>
        <div className="flex items-center justify-between gap-2"><div><b>{r.roll ? `${r.roll}. ` : ''}{r.name}</b> <span className="text-xs text-slate-500">{r.section}</span>
          <div className="text-xs text-slate-500">{r.online ? <span className="text-emerald-700">● live</span> : r.last_seen ? `last seen ${new Date(r.last_seen).toLocaleTimeString('en-IN')}` : ''}</div></div>
          <Badge value={r.status} /></div>
        {r.session_id ? <div className="grid grid-cols-3 gap-2"><LiveImg sid={r.session_id} kind="camera" at={r.camera_at} /><div className="col-span-2"><LiveImg sid={r.session_id} kind="screen" at={r.screen_at} /></div></div> : null}
        {r.session_id && <div className="flex flex-wrap gap-1 text-[11px]">
          {!r.camera_ok && <span className="rounded bg-red-100 px-1.5 text-red-700">camera off</span>}{!r.screen_ok && <span className="rounded bg-red-100 px-1.5 text-red-700">screen off</span>}
          {(r.flags || []).filter((f: any) => !['started', 'tab_back', 'shared_again'].includes(f.kind)).slice(-4).map((f: any, i: number) =>
            <span key={i} className="rounded bg-amber-100 px-1.5 text-amber-800" title={f.note}>{FLAG[f.kind] || f.kind} {new Date(f.at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}</span>)}
        </div>}
        {r.session_id && <div className="flex gap-3 text-xs"><span className={r.camera_ok ? 'text-emerald-700' : 'text-red-600'}>{r.camera_ok ? '✓ Camera allowed' : '✗ Camera not shared'}</span>
          <span className={r.screen_ok ? 'text-emerald-700' : 'text-red-600'}>{r.screen_ok ? '✓ Screen shared' : '✗ Screen not shared'}</span></div>}
        <div className="flex flex-wrap gap-2">
          {r.session_id && r.status === 'live' && <button className="btn-ghost btn-sm text-red-600" onClick={() => stop(r)}>Stop camera & test</button>}
          {r.session_id && r.status === 'stopped' && <button className="btn-ghost btn-sm text-emerald-700" onClick={() => again(r)}>Allow to write again</button>}
        </div>
      </div>))}</div>
  </div>
}

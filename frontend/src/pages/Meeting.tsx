import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, fmtDateTime } from '../api'
import { useAuth } from '../auth'
import { Card, ErrorBox, Field, PageHeader, Spinner, useConfirm, useToast } from '../components/ui'

const NOT_STAFF = ['parent', 'student']

export function isStaffUser(roles: string[] = []) { return roles.some(r => !NOT_STAFF.includes(r)) }

// Link to the call with the person's name filled in. The call opens on Jitsi Meet (free, no school account needed).
export function joinLink(url: string, name?: string) {
  return name ? `${url}#userInfo.displayName=${encodeURIComponent(JSON.stringify(name))}` : url
}

// Only the admin starts or ends a meeting; every staff member and leader can join.
export function MeetingPage() {
  const { user } = useAuth()
  const toast = useToast()
  const confirmBox = useConfirm()
  const [title, setTitle] = useState('Staff meeting')
  const [busy, setBusy] = useState(false)
  const q = useQuery({ queryKey: ['meeting'], queryFn: () => api.get('/api/meetings/current'), refetchInterval: 20_000 })
  if (q.isLoading) return <Spinner />
  if (q.isError) return <ErrorBox error={q.error} />
  const m: any = q.data
  const start = async () => {
    setBusy(true)
    try { await api.post('/api/meetings/start', { title: title.trim() || 'Staff meeting' }); await q.refetch(); toast('success', 'Meeting started. Staff can join now.') }
    catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  const end = async () => {
    if (!(await confirmBox({ title: 'End the meeting?', message: 'The Join button disappears for everyone. People already in the call should hang up.' }))) return
    setBusy(true)
    try { await api.post('/api/meetings/end', {}); await q.refetch(); toast('success', 'Meeting ended') }
    catch (e: any) { toast('error', e.message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Staff meeting" subtitle="Live video meetings for staff and school leaders. Parents and students can't see or join them." />
      {m.live ? (
        <Card title={`🔴 Live now: ${m.title}`}>
          <p className="text-sm text-slate-600">Started by {m.started_by}{m.started_at ? ` at ${fmtDateTime(m.started_at)}` : ''}.</p>
          <div className="mt-4 flex flex-wrap gap-3">
            <a className="btn-primary" href={joinLink(m.join_url, user?.full_name)} target="_blank" rel="noopener noreferrer">🎥 Join the meeting</a>
            {m.can_start && <button type="button" className="btn-ghost" disabled={busy} onClick={end}>End meeting</button>}
          </div>
          <p className="mt-4 text-xs text-slate-500">The call opens in a new tab with your camera and microphone. On an iPhone it opens in the free Jitsi Meet app, or in Safari if you choose that.
            {m.can_start ? ' As the admin, please join first: the call asks the first person to sign in once (with Google, for example) before others are let in.' : ''}</p>
        </Card>
      ) : m.can_start ? (
        <Card title="Start a meeting">
          <div className="space-y-3">
            <Field label="Meeting title"><input className="input sm:w-96" value={title} onChange={e => setTitle(e.target.value)} /></Field>
            <button type="button" className="btn-primary" disabled={busy} onClick={start}>{busy ? 'Starting…' : 'Start meeting'}</button>
            <p className="text-xs text-slate-500">Every staff member and leader with a login gets a notification and a Join button. Nothing goes by SMS or WhatsApp.</p>
          </div>
        </Card>
      ) : (
        <Card title="No meeting right now"><p className="text-sm text-slate-600">When the admin starts a meeting, a Join button shows at the top of every page.</p></Card>
      )}
    </div>
  )
}

// Shown at the top of every page for staff while a meeting is running.
export function MeetingBanner() {
  const { user } = useAuth()
  const staff = isStaffUser(user?.roles)
  const q = useQuery({ queryKey: ['meeting'], queryFn: () => api.get('/api/meetings/current'), refetchInterval: 30_000, enabled: staff, retry: false })
  const m: any = q.data
  if (!staff || !m?.live) return null
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 bg-red-600 px-4 py-2 text-sm text-white">
      <span>🔴 Meeting live: <b>{m.title}</b></span>
      <a className="rounded bg-white px-3 py-1 font-semibold text-red-700" href={joinLink(m.join_url, user?.full_name)} target="_blank" rel="noopener noreferrer">Join</a>
    </div>
  )
}

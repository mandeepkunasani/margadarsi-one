import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtDateTime } from '../api'
import { Card, Empty, ErrorBox, Field, PageHeader, Spinner, Stat, useConfirm, useToast } from '../components/ui'

// Leaders message every parent or chosen classes; a class teacher messages the parents of their own class.
export function ParentMessages() {
  const toast = useToast()
  const confirmBox = useConfirm()
  const [problem, setProblem] = useState('')
  const classes = useQuery({ queryKey: ['my-classes'], queryFn: () => api.get('/api/comms/my-classes') })
  const [picked, setPicked] = useState<number[]>([])
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [wa, setWa] = useState(true)
  const [sending, setSending] = useState(false)
  const [result, setResult] = useState<any>(null)
  const preview = useQuery({ queryKey: ['broadcast-preview', picked], queryFn: () => api.get(`/api/comms/broadcast/preview?section_ids=${picked.join(',')}`), placeholderData: keepPreviousData })
  const history = useQuery({ queryKey: ['broadcasts'], queryFn: () => api.get('/api/comms/broadcasts') })
  if (classes.isLoading || (preview.isLoading && !preview.data)) return <Spinner />
  if (preview.isError) return <ErrorBox error={preview.error} />
  const p: any = preview.data
  const list: any[] = (classes.data as any[] || []).filter(c => p.can_message_all || c.i_am_class_teacher)
  const toggle = (id: number) => setPicked(v => v.includes(id) ? v.filter(x => x !== id) : [...v, id])
  const send = async () => {
    // Say plainly what is missing instead of leaving the button dead.
    if (title.trim().length < 2) { setProblem('Please type a title for the message.'); return }
    if (body.trim().length < 2) { setProblem('Please type the message.'); return }
    setProblem('')
    // In-app confirm box: the phone browser's own pop-up can be blocked inside apps, which made the button look dead.
    if (!(await confirmBox({ title: 'Send to parents?', message: `This goes to the parents of ${p.classes} (${p.families} families) in the parent portal.` }))) return
    setSending(true)
    try {
      const r = await api.post('/api/comms/broadcast', { title: title.trim(), body: body.trim(), section_ids: picked, send_whatsapp: wa })
      setResult(r); setTitle(''); setBody(''); setPicked([]); history.refetch()
      toast('success', 'Message sent to parents')
    } catch (e: any) { setProblem(`Not sent: ${e.message}`); toast('error', e.message) } finally { setSending(false) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Message parents" subtitle={p.can_message_all ? 'Send a message to every parent, or to the parents of the classes you pick.' : 'Send a message to the parents of your class.'} actions={p.can_message_all ? <Link to="/comms/staff" className="btn-ghost btn-sm">👥 Message staff</Link> : undefined} />
      {p.whatsapp !== 'configured' && (
        <div className="card border-amber-200 bg-amber-50 text-sm text-amber-900">
          WhatsApp sending is not switched on yet. Messages still reach parents in the portal, and after sending you can open WhatsApp with the message ready to post in a class group.
          Automatic WhatsApp starts once the school's WhatsApp Business account keys are added to the server (see <Link className="underline" to="/admin/integrations">Integrations</Link>).
        </div>)}
      <div className="grid gap-4 md:grid-cols-3">
        <Stat label="Classes" value={p.classes.length > 40 ? `${picked.length || 'All'} sections` : p.classes} icon="🏫" />
        <Stat label="Families (WhatsApp numbers)" value={String(p.families)} icon="📱" />
        <Stat label="Parents with a portal login" value={String(p.parents_with_login)} icon="🔔" />
      </div>
      <Card title="Who gets it">
        <p className="mb-3 text-sm text-slate-600">{picked.length ? 'Only the classes ticked below.' : p.can_message_all ? 'Nothing ticked means every class in the school.' : 'Nothing ticked means your whole class.'}</p>
        <div className="flex flex-wrap gap-2">{list.map(c => (
          <button key={c.id} type="button" onClick={() => toggle(c.id)} className={`rounded-full border px-3 py-1 text-sm ${picked.includes(c.id) ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-300 bg-white text-slate-700'}`}>{c.label}</button>))}</div>
      </Card>
      <Card title="Message">
        <div className="space-y-3">
          <Field label="Title" required><input className="input" value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. Parent–teacher meeting on Saturday" /></Field>
          <Field label="Message" required><textarea className="input min-h-[140px]" value={body} onChange={e => setBody(e.target.value)} /></Field>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={wa} onChange={e => setWa(e.target.checked)} /> Also send on WhatsApp{p.whatsapp !== 'configured' ? ' (once it is switched on)' : ''}</label>
          {problem && <p className="rounded bg-red-50 p-2 text-sm text-red-700">{problem}</p>}
          <button type="button" className="btn-primary w-full sm:w-auto" disabled={sending} onClick={send}>{sending ? 'Sending…' : `Send to ${p.families} families`}</button>
        </div>
      </Card>
      {result && (
        <Card title="Sent">
          <p className="text-sm text-emerald-800">✓ Sent to the parents of {result.classes}. It is on the parent portal's notice board{result.portal_notified ? `, and ${result.portal_notified} parents with a login got a notification` : ' (no parent has a portal login yet, so nobody got a phone notification)'}. WhatsApp: {result.whatsapp}.</p>
          <a className="btn-ghost mt-3 inline-block" href={result.share_link} target="_blank" rel="noreferrer">Open in WhatsApp to post in a group</a>
        </Card>)}
      <Card title="Messages sent before">
        {(history.data as any[] || []).length === 0 ? <Empty title="No messages yet" /> : (
          <ul className="divide-y">{(history.data as any[]).map(m => (
            <li key={m.id} className="py-3"><div className="flex flex-wrap justify-between gap-2"><b>{m.title}</b><span className="text-xs text-slate-500">{m.sent_at ? fmtDateTime(m.sent_at) : ''} · {m.sent_by}</span></div>
              <div className="text-xs text-slate-500">{m.classes}</div><p className="mt-1 whitespace-pre-line text-sm text-slate-700">{m.body}</p></li>))}</ul>)}
      </Card>
    </div>
  )
}

// A subject teacher tells the class teacher about the class or one student; the class teacher sees it in Messages.
export function ClassTeacherUpdate() {
  const toast = useToast()
  const classes = useQuery({ queryKey: ['my-classes'], queryFn: () => api.get('/api/comms/my-classes') })
  const [section, setSection] = useState<number | ''>('')
  const [student, setStudent] = useState<number | ''>('')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const students = useQuery({ queryKey: ['class-students', section], enabled: !!section,
    queryFn: () => api.get(`/api/class/discipline/students?section_id=${section}`) })
  if (classes.isLoading) return <Spinner />
  if (classes.isError) return <ErrorBox error={classes.error} />
  const list: any[] = (classes.data as any[] || []).filter(c => !c.i_am_class_teacher)
  const cls = list.find(c => c.id === section)
  const send = async () => {
    try {
      const r = await api.post('/api/comms/class-update', { section_id: section, student_id: student || null, subject, body })
      toast('success', `Sent to ${r.class_teacher}`); setSubject(''); setBody(''); setStudent('')
    } catch (e: any) { toast('error', e.message) }
  }
  const rows: any[] = (students.data as any)?.items || (Array.isArray(students.data) ? students.data : [])
  return (
    <div className="space-y-6">
      <PageHeader title="Update the class teacher" subtitle="Tell a class teacher about their class or one of their students. Their replies come back in Messages." />
      <Card>
        {list.length === 0 ? <Empty title="No classes to update" hint="You are the class teacher of every class you teach." /> : (
          <div className="space-y-3">
            <Field label="Class" required><select className="input" value={section} onChange={e => { setSection(e.target.value ? Number(e.target.value) : ''); setStudent('') }}>
              <option value="">Choose a class</option>{list.map(c => <option key={c.id} value={c.id}>{c.label}{c.class_teacher ? ` (class teacher: ${c.class_teacher})` : ''}</option>)}</select></Field>
            {section !== '' && <Field label="Student (leave empty for the whole class)"><select className="input" value={student} onChange={e => setStudent(e.target.value ? Number(e.target.value) : '')}>
              <option value="">{students.isLoading ? 'Loading students…' : 'Whole class'}</option>{rows.map((s: any) => <option key={s.id} value={s.id}>{s.roll ? `${s.roll}. ` : ''}{s.name || s.full_name}</option>)}</select></Field>}
            <Field label="About" required><input className="input" value={subject} onChange={e => setSubject(e.target.value)} placeholder="e.g. Maths homework not submitted" /></Field>
            <Field label="Update" required><textarea className="input min-h-[120px]" value={body} onChange={e => setBody(e.target.value)} /></Field>
            <button className="btn-primary" disabled={!section || subject.trim().length < 2 || body.trim().length < 2} onClick={send}>Send to {cls?.class_teacher || 'the class teacher'}</button>
          </div>)}
      </Card>
    </div>
  )
}


// Admin, chairman, directors and headmaster message a staff group, or people picked in it, in the staff portal.
export function StaffMessages() {
  const toast = useToast()
  const confirmBox = useConfirm()
  const [group, setGroup] = useState('all')
  const staff = useQuery({ queryKey: ['message-staff', group], queryFn: () => api.get(`/api/comms/staff?group=${group}`), placeholderData: keepPreviousData })
  const history = useQuery({ queryKey: ['staff-messages'], queryFn: () => api.get('/api/comms/staff-messages') })
  const [picked, setPicked] = useState<number[]>([])
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [problem, setProblem] = useState('')
  const [sending, setSending] = useState(false)
  const [result, setResult] = useState<any>(null)
  if (staff.isLoading && !staff.data) return <Spinner />
  if (staff.isError) return <ErrorBox error={staff.error} />
  const d: any = staff.data
  const list: any[] = d.staff || []
  const groupLabel = (d.groups.find((g: any) => g.key === group) || {}).label || 'Staff'
  const toggle = (id: number) => setPicked(v => v.includes(id) ? v.filter(x => x !== id) : [...v, id])
  const chosen = picked.length ? list.filter(x => picked.includes(x.id)) : list
  const reach = chosen.filter(x => x.has_login).length
  const send = async () => {
    if (title.trim().length < 2) { setProblem('Please type a title for the message.'); return }
    if (body.trim().length < 2) { setProblem('Please type the message.'); return }
    if (!reach) { setProblem('None of the staff chosen has a portal login yet, so nobody would get it.'); return }
    setProblem('')
    if (!(await confirmBox({ title: 'Send to staff?', message: `This goes to ${reach} ${groupLabel.toLowerCase()} in the staff portal.` }))) return
    setSending(true)
    try {
      const r = await api.post('/api/comms/staff-message', { title: title.trim(), body: body.trim(), group, staff_ids: picked })
      setResult(r); setTitle(''); setBody(''); setPicked([]); history.refetch()
      toast('success', 'Message sent to staff')
    } catch (e: any) { setProblem(`Not sent: ${e.message}`); toast('error', e.message) } finally { setSending(false) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Message staff" subtitle="Pick a staff group, then send to everyone in it or only the people you tick. It shows on their notice board and as a notification in their portal." />
      <Card title="Who gets it">
        <Field label="Staff group">
          <select className="input sm:w-72" value={group} onChange={e => { setGroup(e.target.value); setPicked([]) }}>
            {d.groups.map((g: any) => <option key={g.key} value={g.key}>{g.label}</option>)}
          </select>
        </Field>
        <p className="my-3 text-sm text-slate-600">{picked.length ? 'Only the people ticked below.' : `Nothing ticked means everyone in ${groupLabel.toLowerCase()}.`} Grey names have no portal login yet, so they can't get messages.</p>
        <div className="flex flex-wrap gap-2">{list.map(t => (
          <button key={t.id} type="button" title={`${t.designation}${t.has_login ? '' : ' · no login yet'}`} onClick={() => toggle(t.id)}
            className={`rounded-full border px-3 py-1 text-sm ${picked.includes(t.id) ? 'border-brand-600 bg-brand-600 text-white' : t.has_login ? 'border-slate-300 bg-white text-slate-700' : 'border-dashed border-slate-300 bg-slate-50 text-slate-400'}`}>{t.name}</button>))}</div>
        <p className="mt-3 text-xs text-slate-500">{d.with_login} with a login · {d.without_login} without a login</p>
      </Card>
      <Card title="Message">
        <div className="space-y-3">
          <Field label="Title" required><input className="input" value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. Staff meeting after school on Friday" /></Field>
          <Field label="Message" required><textarea className="input min-h-[140px]" value={body} onChange={e => setBody(e.target.value)} /></Field>
          {problem && <p className="rounded bg-red-50 p-2 text-sm text-red-700">{problem}</p>}
          <button type="button" className="btn-primary w-full sm:w-auto" disabled={sending} onClick={send}>{sending ? 'Sending…' : `Send to ${reach} ${groupLabel.toLowerCase()}`}</button>
        </div>
      </Card>
      {result && (
        <Card title="Sent">
          <p className="text-sm text-emerald-800">✓ Sent to {result.reached} ({result.to.toLowerCase()}). They see it on their notice board and get a notification in the portal.</p>
          {result.no_login.length > 0 && <p className="mt-2 text-sm text-amber-800">Not reached, no portal login yet: {result.no_login.join(', ')}.</p>}
        </Card>)}
      <Card title="Messages sent before">
        {(history.data as any[] || []).length === 0 ? <Empty title="No messages yet" /> : (
          <ul className="divide-y">{(history.data as any[]).map(m => (
            <li key={m.id} className="py-3"><div className="flex flex-wrap justify-between gap-2"><b>{m.title}</b><span className="text-xs text-slate-500">{m.sent_at ? fmtDateTime(m.sent_at) : ''} · {m.sent_by}</span></div>
              <div className="text-xs text-slate-500">{m.to} · read by {m.read}</div><p className="mt-1 whitespace-pre-line text-sm text-slate-700">{m.body}</p></li>))}</ul>)}
      </Card>
    </div>
  )
}

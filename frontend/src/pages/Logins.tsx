import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, download, fmtDateTime, qs } from '../api'
import { Card, PageHeader, Spinner, useToast } from '../components/ui'

const GROUPS = [['', 'Everyone'], ['staff', 'Staff'], ['parent', 'Parents'], ['student', 'Students']]

export function LoginsPage() {
  const toast = useToast()
  const [group, setGroup] = useState('')
  const [q, setQ] = useState('')
  const [show, setShow] = useState(false)
  const [making, setMaking] = useState<string | null>(null)
  const list = useQuery({ queryKey: ['logins', group, q], queryFn: () => api.get('/api/admin/logins' + qs({ group, q })), placeholderData: keepPreviousData })
  const d = list.data
  async function createMissing() {
    let total = 0
    try {
      for (;;) {
        const r = await api.post('/api/admin/logins/create-missing?limit=60')
        total += r.created
        setMaking(`Created ${total} so far, ${r.remaining} to go…`)
        if (!r.created || !r.remaining) break
      }
      toast('success', total ? `Created ${total} new logins` : 'Everyone already has a login')
      list.refetch()
    } catch (e: any) { toast('error', e.message) } finally { setMaking(null) }
  }
  const rows = d?.items || []
  return (
    <div className="space-y-4">
      <PageHeader title="Logins for everyone" subtitle="Usernames and first passwords for staff, parents and students. Only you, as admin, can see this page."
        actions={<>
          <button className="btn-ghost btn-sm" onClick={() => setShow(s => !s)}>{show ? '🙈 Hide passwords' : '👁️ Show passwords'}</button>
          <button className="btn-ghost btn-sm" onClick={() => download('/api/admin/logins.csv' + qs({ group }))}>⬇️ Download list (Excel/CSV)</button>
          <button className="btn-primary btn-sm" disabled={!!making} onClick={createMissing}>{making ? 'Creating…' : '➕ Create logins for anyone new'}</button>
        </>} />
      {making && <div className="card text-sm">{making}</div>}
      <Card>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {GROUPS.map(([k, l]) => <button key={k} className={group === k ? 'btn-primary btn-sm' : 'btn-ghost btn-sm'} onClick={() => setGroup(k)}>{l}</button>)}
          <input className="input w-56" placeholder="Search name, username or class" value={q} onChange={e => setQ(e.target.value)} />
          {d && <span className="text-sm text-slate-500">{d.total} logins · {d.changed} have set their own password</span>}
        </div>
        <p className="mb-3 text-xs text-slate-500">Everyone signs in on the app's login page with the username and first password below, then the app asks them to set their own password. After that, their password is no longer shown here. Parents use their mobile number as the username, students their admission number, staff their employee ID.</p>
        {list.isLoading ? <Spinner /> : (
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Group</th><th>Name</th><th>Class / role</th><th>Username</th><th>First password</th><th>Last sign-in</th></tr></thead>
            <tbody>{rows.slice(0, 500).map((r: any) => (
              <tr key={r.group + r.username} className="border-b last:border-0">
                <td className="py-1.5">{r.group}</td><td>{r.name}</td><td className="max-w-xs truncate text-slate-600">{r.detail}</td>
                <td className="font-mono">{r.username}</td>
                <td className="font-mono">{r.changed ? <span className="text-xs text-emerald-700">Own password set</span> : r.password ? (show ? r.password : '••••••••') : <span className="text-xs text-slate-400">Not stored</span>}</td>
                <td className="text-xs text-slate-500">{r.last_login_at ? fmtDateTime(r.last_login_at) : 'Never'}</td>
              </tr>))}</tbody>
          </table>{rows.length > 500 && <p className="mt-2 text-xs text-slate-500">Showing 500 of {rows.length}. Search, pick a group or download the list to see all.</p>}</div>
        )}
      </Card>
    </div>
  )
}

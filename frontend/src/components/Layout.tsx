import { createPortal } from 'react-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ThemeToggle } from '../pages/Extras'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api, ago } from '../api'
import { useAuth } from '../auth'
import { getLang, setLang, t } from '../i18n'
import { connectLive, disconnectLive, subscribe } from '../live'
import { navFor } from '../nav'
import { ErrorBoundary, useToast } from './ui'
import { MeetingBanner } from '../pages/Meeting'

const ROLE_LABEL: Record<string, string> = {
  super_admin: 'Super Admin', chairman: 'Chairman', director: 'Director', principal: 'Headmaster', accountant: 'Accounts', admissions: 'Admissions', teacher: 'Teacher',
  student: 'Student', parent: 'Parent', transport_manager: 'Transport', driver: 'Driver', attendant: 'Attendant', librarian: 'Librarian', hr: 'HR',
  receptionist: 'Reception', nurse: 'Nurse', it_admin: 'IT Admin', iit_admin: 'IIT Admin', admissions_pro: 'Admissions PRO', accountant_assistant: 'Accounts Asst.', support_staff: 'Staff', watchman: 'Watchman',
}

export function Logo({ light = false, compact = false }: { light?: boolean; compact?: boolean }) {
  return (
    <div className="flex min-w-0 items-center gap-2">
      <img src="/logo.svg" alt="" className={compact ? 'h-8 w-8 shrink-0' : 'h-9 w-9 shrink-0'} />
      <div className="min-w-0 leading-tight">
        <div className={`truncate font-bold ${compact ? 'text-sm' : 'text-[15px]'} ${light ? 'text-white' : 'text-brand-800 dark:text-brand-100'}`}>{compact ? 'Margadarsi' : 'Margadarsi High School'}</div>
        <div className={`truncate text-[11px] ${light ? 'text-brand-200' : 'text-slate-500'}`}>{compact ? 'High School' : 'Bantumilli · Krishna District'}</div>
      </div>
    </div>
  )
}

function Bell() {
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['notifications'], queryFn: () => api.get('/api/comms/notifications'), refetchInterval: 60_000 })
  useEffect(() => subscribe(ev => {
    if (ev.type === 'notification') { qc.invalidateQueries({ queryKey: ['notifications'] }); toast('info', ev.title) }
    if (ev.type === 'alert' && ev.severity === 'critical') toast('error', ev.message)
  }), [qc, toast])
  const items = q.data?.items || []
  return (
    <div className="relative">
      <button className="relative rounded-lg p-2 hover:bg-slate-100" onClick={() => setOpen(o => !o)} aria-label="Notifications">
        🔔{q.data?.unread > 0 && <span className="absolute -right-0.5 -top-0.5 rounded-full bg-red-600 px-1.5 text-[10px] font-bold text-white">{q.data.unread}</span>}
      </button>
      {/* The panel is drawn on <body>, not inside the header: the header's blur would trap a fixed panel inside it,
          and the page's entry animation must not slide it in like a page card. */}
      {open && createPortal(<>
        <div className="fixed inset-0 z-[1190]" onClick={() => setOpen(false)} aria-hidden />
        <div role="dialog" aria-label="Notifications" className="card fixed inset-x-2 top-16 z-[1200] shadow-xl sm:inset-x-auto sm:right-4 sm:top-[4.5rem] sm:w-96">
          <div className="flex items-center justify-between border-b px-3 py-2 text-sm font-semibold">
            {t('Notifications')}
            <button className="text-xs text-brand-600" onClick={async () => { await api.post('/api/comms/notifications/read-all'); qc.invalidateQueries({ queryKey: ['notifications'] }) }}>Mark all read</button>
          </div>
          <ul className="max-h-[70dvh] overflow-y-auto overscroll-contain sm:max-h-[min(28rem,calc(100dvh-9rem))]">
            {items.length === 0 && <li className="p-4 text-sm text-slate-500">No notifications</li>}
            {items.map((n: any) => (
              <li key={n.id} className={`border-b border-slate-100 px-3 py-2 text-sm ${n.read_at ? '' : 'bg-brand-50'} ${n.link ? 'cursor-pointer hover:bg-slate-50' : ''}`}
                onClick={() => { if (!n.link) return; setOpen(false); api.post(`/api/comms/notifications/${n.id}/read`).catch(() => {}).finally(() => qc.invalidateQueries({ queryKey: ['notifications'] })); navigate(n.link) }}>
                <div className="break-words font-medium">{n.title}{n.link && <span className="ml-1 text-xs text-brand-600">Open →</span>}</div>
                {n.body && <div className="break-words text-xs text-slate-600">{n.body}</div>}
                <div className="mt-0.5 flex flex-wrap gap-1 text-[10px] text-slate-400">
                  {ago(n.created_at)} · {Object.entries(n.delivery || {}).map(([ch, st]) => `${ch}: ${st}`).join(' · ')}
                </div>
              </li>
            ))}
          </ul>
          <Link to="/notifications" className="block p-2 text-center text-xs text-brand-600" onClick={() => setOpen(false)}>View all</Link>
        </div>
      </>, document.body)}
    </div>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const nav = navFor(user?.roles || [])
  const [menu, setMenu] = useState(false)
  const [lang, setL] = useState(getLang())
  const navigate = useNavigate()
  const loc = useLocation()
  useEffect(() => { connectLive(); return () => disconnectLive() }, [])
  const mustChange = !!(user as any)?.notification_prefs?.must_change_password
  useEffect(() => { if (mustChange && loc.pathname !== '/profile') navigate('/profile') }, [mustChange, loc.pathname, navigate])
  let lastSection: string | undefined
  return (
    <div className="flex min-h-screen">
      <aside className={`fixed inset-y-0 left-0 z-[1100] w-64 transform bg-brand-900 text-brand-50 transition md:static md:translate-x-0 ${menu ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-16 items-center border-b border-brand-800 px-4"><Logo light /></div>
        <nav className="h-[calc(100dvh-4rem)] overflow-y-auto p-3 pb-10" aria-label="Main">
          <div className="mb-3 rounded-lg bg-brand-800/60 p-3 text-xs sm:hidden">
            <b className="block text-sm text-white">{user?.full_name}</b>
            <span className="text-brand-200">{user?.roles.map(r => ROLE_LABEL[r] || r).join(', ')}</span>
            <div className="mt-2 flex gap-2">
              <Link to="/profile" onClick={() => setMenu(false)} className="rounded-md bg-brand-700 px-2 py-1 text-white">My profile</Link>
              <a href="/" target="_blank" rel="noopener" className="rounded-md bg-brand-700 px-2 py-1 text-white">🌐 Website</a>
              <button className="ml-auto rounded-md bg-white/10 px-2 py-1 text-white" onClick={async () => { await logout(); navigate('/login') }}>{t('Sign out')}</button>
            </div>
          </div>
          {nav.map(item => {
            const head = item.section && item.section !== lastSection ? item.section : null
            lastSection = item.section
            return (
              <div key={item.to}>
                {head && <div className="mb-1 mt-4 px-3 text-[10px] font-semibold uppercase tracking-widest text-brand-300">{head}</div>}
                <NavLink to={item.to} end onClick={() => setMenu(false)}
                  className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${isActive ? 'bg-brand-700 font-semibold text-white' : 'text-brand-100 hover:bg-brand-800'}`}>
                  <span aria-hidden>{item.icon}</span>{t(item.label)}
                </NavLink>
              </div>
            )
          })}
        </nav>
      </aside>
      {menu && <div className="fixed inset-0 z-[1050] bg-black/30 md:hidden" onClick={() => setMenu(false)} />}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-[1000] flex h-14 items-center gap-2 border-b border-slate-200 bg-white/95 px-2 backdrop-blur dark:border-slate-700 dark:bg-slate-900/95 sm:h-16 sm:gap-3 sm:px-4" style={{ paddingTop: 'env(safe-area-inset-top, 0px)' }}>
          <button className="rounded-lg p-2 hover:bg-slate-100 md:hidden" onClick={() => setMenu(true)} aria-label="Open menu">☰</button>
          <div className="min-w-0 md:hidden"><Logo compact /></div>
          <div className="ml-auto flex shrink-0 items-center gap-1 sm:gap-2">
            <select data-native="1" className="w-[4.5rem] rounded-lg border border-slate-200 bg-transparent px-1 py-1 text-xs dark:border-slate-600 sm:w-auto sm:px-2" value={lang} aria-label="Language"
              onChange={e => { setLang(e.target.value); setL(e.target.value); api.patch('/api/auth/me', { preferred_language: e.target.value }).catch(() => {}) }}>
              <option value="en">English</option><option value="te">తెలుగు</option>
            </select>
            <a href="/" target="_blank" rel="noopener" className="btn-ghost btn-sm hidden sm:inline-flex" title="Open the school website">🌐 School website</a>
            <ThemeToggle />
            <Bell />
            <Link to="/profile" className="hidden items-center gap-2 rounded-lg px-2 py-1 hover:bg-slate-100 sm:flex">
              {(user as any)?.profile_photo ? <img src={(user as any).profile_photo} alt="" className="h-8 w-8 rounded-full object-cover" /> : <span className="grid h-8 w-8 place-items-center rounded-full bg-brand-100 text-sm font-semibold text-brand-700">{user?.full_name?.[0]}</span>}
              <span className="text-left text-xs leading-tight"><b className="block text-slate-700">{user?.full_name}</b>
                <span className="text-slate-500">{user?.roles.map(r => ROLE_LABEL[r] || r).join(', ')}</span></span>
            </Link>
            <button className="btn-ghost btn-sm hidden sm:inline-flex" onClick={async () => { await logout(); navigate('/login') }}>{t('Sign out')}</button>
          </div>
        </header>
        {mustChange && <div className="bg-amber-100 px-4 py-2 text-sm text-amber-900">You're signed in with the first password the school gave you. Please set your own password under <b>Change password</b> below.</div>}
        <MeetingBanner />
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 md:p-6"><ErrorBoundary key={loc.pathname}><Outlet /></ErrorBoundary></main>
      </div>
    </div>
  )
}

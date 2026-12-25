import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, fmtDate, inr } from '../api'
import { bandRows } from './IIT'
import { useAuth } from '../auth'
import { Logo } from '../components/Layout'
import { Field, Spinner } from '../components/ui'
import { AchievementTile, AlbumGrid } from './Extras'
import { LEADERSHIP, MESSAGES, SCHOOL_NAME, SCHOOL_PHONE, telHref } from '../schoolContacts'

function PublicShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-white">
      <header className="sticky top-0 z-50 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4">
          <Link to="/"><Logo /></Link>
          <nav className="ml-auto hidden gap-5 text-sm font-medium text-slate-600 md:flex">
            <a href="/#about">About</a><a href="/#leadership">Leadership</a><a href="/#academics">Academics</a><a href="/#iit" className="font-semibold text-amber-600">IIT Foundation</a><a href="/#day">School day</a><a href="/#transport">Transport</a><a href="/#exams">Exams</a><a href="/#events">Events</a><a href="/#contact">Contact</a>
            <Link to="/apply">Admissions</Link>
          </nav>
          <Link to="/login" className="btn-primary ml-auto md:ml-0">Portal sign in</Link>
        </div>
      </header>
      {children}
      <footer className="mt-16 bg-brand-900 py-10 text-sm text-brand-100">
        <div className="mx-auto grid max-w-6xl gap-6 px-4 md:grid-cols-3">
          <div><Logo light /><p className="mt-3 text-brand-200">Andhra Pradesh State Board · LKG to Class 10</p></div>
          <div><b className="text-white">Contact</b><p className="mt-2">{SCHOOL_NAME}<br />Bantumilli, Krishna District<br />Andhra Pradesh – 521324<br /><a href={telHref(SCHOOL_PHONE)} className="underline">📞 {SCHOOL_PHONE}</a></p></div>
          <div><b className="text-white">Parents</b><p className="mt-2"><Link to="/register/parent" className="underline">Register as a parent</Link><br /><Link to="/apply/status" className="underline">Check application status</Link></p></div>
        </div>
      </footer>
    </div>
  )
}

const fmtTime = (hm: string) => {
  const [h, m] = hm.split(':').map(Number)
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`
}

const STAGES = [
  { icon: '🧸', title: 'Pre-primary', classes: 'LKG and UKG', subjects: ['Telugu', 'English', 'Numbers', 'EVS', 'Rhymes & Stories', 'Art', 'Physical Education'], note: 'Learning through rhymes, stories, drawing and play.' },
  { icon: '✏️', title: 'Primary', classes: 'Classes 1 to 5', subjects: ['Telugu', 'English', 'Hindi', 'Mathematics', 'EVS', 'Computers', 'Art', 'Physical Education'], note: 'Hindi and Computers begin in Class 3.' },
  { icon: '🔬', title: 'High school', classes: 'Classes 6 to 10', subjects: ['Telugu', 'Hindi', 'English', 'Mathematics', 'Physical Science', 'Biological Science', 'Social Studies', 'Computer Science', 'Coding Basics', 'Physical Education'], note: 'Computer Science and Coding Basics classes every week.' },
]
const DAY = [
  { time: '8:00 AM', what: 'Morning assembly with the Headmaster', accent: true },
  { time: '8:30 AM', what: 'Classes begin, 45-minute periods' },
  { time: '10:00 AM', what: 'Short break', accent: true },
  { time: '12:00 PM', what: 'Lunch break until 1:00 PM', accent: true },
  { time: '3:00 PM', what: 'Short break', accent: true },
  { time: '4:00 PM', what: 'Day ends for LKG to Class 8' },
  { time: '5:30 PM', what: 'Day ends for Classes 9 and 10 after extra study' },
]
const TRANSPORT = [
  { icon: '🗺️', title: '23 village routes', text: 'Buses reach the villages and localities around Bantumilli, with a set stop for every child.' },
  { icon: '📍', title: 'Live GPS tracking', text: 'Parents can follow their own child’s bus live on the map in the school app.' },
  { icon: '🧑‍✈️', title: 'Driver and attendant', text: 'Every bus has a driver and an attendant on board.' },
  { icon: '🕓', title: 'Two evening drops', text: 'Buses leave at 4:05 PM, and at 5:35 PM for Classes 9 and 10.' },
]
const EXAMS = [
  { when: 'August', name: 'FA1', text: 'First formative assessment.' },
  { when: 'Every month', name: 'Unit tests', text: 'A short test each month to check each subject.' },
  { when: 'January', name: 'FA2', text: 'Second formative assessment.' },
  { when: 'First week of April', name: 'Summative', text: 'End-of-year exam for every class.' },
]
const PARENT_FEATURES = [
  { icon: '📝', title: 'Homework', text: 'Daily homework for each subject, with due dates.' },
  { icon: '📊', title: 'Marks and report cards', text: 'Exam marks, grades and report cards once published.' },
  { icon: '🧾', title: 'Fee receipts', text: 'Fees paid and receipts, any time.' },
  { icon: '🚌', title: 'Bus tracking', text: 'Your child’s bus and stop, live on the map.' },
  { icon: '📅', title: 'Timetable and holidays', text: 'The class timetable and school calendar.' },
  { icon: '📣', title: 'Notices', text: 'Announcements from the school.' },
  { icon: '📲', title: 'Messages on WhatsApp', text: 'The headmaster, chairman, directors and class teachers send school news straight to parents, on WhatsApp and in the portal.' },
  { icon: '🧑‍🏫', title: 'A class teacher for every class', text: 'Each class teacher looks after their own students, and subject teachers keep them updated on every child.' },
]

function IITSection({ iit }: { iit: any }) {
  const year = String(iit.start_year || '').replace(/^(\d{4})-\d{2}(\d{2})$/, '$1-$2')
  const rows = bandRows(iit)
  const paid = (iit.classes || []).filter((c: any) => c.fee)
  return (
    <section id="iit" className="bg-gradient-to-br from-amber-50 via-white to-brand-50 py-14 dark:from-slate-900 dark:via-slate-900 dark:to-slate-800">
      <div className="mx-auto max-w-6xl px-4">
        <span className="inline-block rounded-full bg-amber-500 px-3 py-1 text-xs font-bold uppercase tracking-wide text-white">New from {year}</span>
        <h2 className="mt-3 text-2xl font-bold text-brand-800 md:text-3xl">IIT Foundation, Classes 6 to 10</h2>
        <p className="mt-3 max-w-3xl text-slate-700">IIT Foundation builds strong Maths, Physics and Chemistry from Class 6, so children are ready early for JEE, NEET and the Olympiads. Students learn concepts deeply, practise problem solving every week, and take regular tests, alongside the normal State syllabus.</p>
        <div className="mt-6 grid gap-4 md:grid-cols-3">
          <div className="rounded-2xl border-2 border-emerald-400 bg-white p-5 shadow-sm dark:bg-slate-800"><div className="text-3xl">🎁</div><h3 className="mt-2 text-lg font-bold text-emerald-700">Class 6: free for everyone</h3><p className="mt-1 text-sm text-slate-600">Every Class 6 student gets foundation classes at no extra cost.</p></div>
          <div className="rounded-2xl border-2 border-brand-400 bg-white p-5 shadow-sm dark:bg-slate-800"><div className="text-3xl">📝</div><h3 className="mt-2 text-lg font-bold text-brand-700">{iit.exam?.name}</h3><p className="mt-1 text-sm text-slate-600">{iit.exam?.when}, for {String(iit.exam?.who || '').toLowerCase()}. <b>{iit.exam?.total || 300} marks</b>: {(iit.exam?.subjects || []).map((x: any) => `${x.name} ${x.marks}`).join(', ')}.</p></div>
          <div className="rounded-2xl border-2 border-amber-400 bg-white p-5 shadow-sm dark:bg-slate-800"><div className="text-3xl">🏫</div><h3 className="mt-2 text-lg font-bold text-amber-700">Separate IIT sections</h3><p className="mt-1 text-sm text-slate-600">From {year}, Classes 7 to 10 have IIT sections apart from the State syllabus sections. {iit.faculty?.note}</p></div>
        </div>
        <div className="mt-8 grid gap-6 md:grid-cols-2">
          <div className="overflow-hidden rounded-2xl border-2 border-amber-400 bg-white shadow-md dark:bg-slate-800">
            <div className="bg-amber-500 px-4 py-3 text-white"><h3 className="text-lg font-bold">🏆 Scholarships on the IIT fee</h3><p className="text-sm text-amber-50">Based on the selection exam marks out of {iit.exam?.total || 300}</p></div>
            <table className="w-full text-sm"><thead className="bg-amber-50 text-left text-amber-900 dark:bg-slate-700 dark:text-amber-200"><tr><th className="px-4 py-2">Score</th><th className="px-4 py-2">Marks</th><th className="px-4 py-2 text-right">Off the IIT fee</th></tr></thead>
              <tbody>{rows.map((r, i) => <tr key={i} className={`border-t border-amber-100 ${i === 0 ? 'bg-amber-50/60 dark:bg-slate-700/40' : ''}`}><td className="px-4 py-2.5 font-medium">{r.range}</td><td className="px-4 py-2.5 tabular-nums">{r.marks}</td>
                <td className="px-4 py-2.5 text-right">{r.off ? <span className="rounded-full bg-emerald-600 px-3 py-1 text-sm font-bold text-white">{r.off}% off</span> : <span className="text-slate-500">Regular fee</span>}</td></tr>)}</tbody></table>
          </div>
          <div className="overflow-hidden rounded-2xl border-2 border-brand-400 bg-white shadow-md dark:bg-slate-800">
            <div className="bg-brand-700 px-4 py-3 text-white"><h3 className="text-lg font-bold">💳 IIT stream fees per year</h3><p className="text-sm text-brand-100">On top of the normal school fees</p></div>
            <table className="w-full text-sm"><thead className="bg-brand-50 text-left text-brand-800 dark:bg-slate-700 dark:text-brand-200"><tr><th className="px-4 py-2">Class</th><th className="px-4 py-2 text-right">IIT fee</th><th className="px-4 py-2 text-right">IIT books</th></tr></thead>
              <tbody>
                <tr className="border-t border-brand-100"><td className="px-4 py-2.5 font-medium">Class 6</td><td className="px-4 py-2.5 text-right font-semibold text-emerald-700" colSpan={2}>Free foundation</td></tr>
                {paid.map((c: any) => <tr key={c.class} className="border-t border-brand-100"><td className="px-4 py-2.5 font-medium">{c.class}</td><td className="px-4 py-2.5 text-right tabular-nums">{inr(c.fee)}</td><td className="px-4 py-2.5 text-right tabular-nums">{inr(c.books)}</td></tr>)}
              </tbody></table>
          </div>
        </div>
        <p className="mt-4 text-sm text-slate-600">The scholarship is taken off the IIT fee. Books are charged in full. Admissions to the IIT sections open for {year}.</p>
      </div>
    </section>
  )
}

export function Home() {
  const q = useQuery({ queryKey: ['site'], queryFn: () => api.get('/api/public/site') })
  const s = q.data?.school || {}
  const [showRoutes, setShowRoutes] = useState(false)
  const [routeQ, setRouteQ] = useState('')
  const routes = useQuery({ queryKey: ['public-routes'], queryFn: () => api.get('/api/public/routes'), enabled: showRoutes })
  return (
    <PublicShell>
      <section className="relative overflow-hidden bg-gradient-to-br from-brand-800 via-brand-700 to-brand-900 text-white">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-16 md:grid-cols-2 md:py-24">
          <div>
            <span className="rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-saffron-100">Bantumilli · Krishna District</span>
            <h1 className="mt-4 text-4xl font-bold leading-tight md:text-5xl">{SCHOOL_NAME}</h1>
            <p className="mt-4 max-w-lg text-lg text-brand-100">{s.about || 'Quality education from LKG to Class 10 under the Andhra Pradesh State Board.'}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/apply" className="btn-accent px-5 py-3 text-base">Apply for admission</Link>
              <Link to="/apply?kind=enquiry" className="btn px-5 py-3 text-base bg-white text-brand-800 hover:bg-brand-50">Admission enquiry</Link>
              <Link to="/login" className="btn px-5 py-3 text-base bg-white/10 text-white hover:bg-white/20">Parent & staff portal</Link>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            {[['Students', q.data?.stats?.students], ['Teachers', q.data?.stats?.teachers], ['School buses', q.data?.stats?.buses]].map(([l, v]) => (
              <div key={l as string} className="rounded-2xl bg-white/10 p-5 text-center"><div className="text-3xl font-bold">{v ?? '—'}</div><div className="mt-1 text-xs text-brand-100">{l}</div></div>
            ))}
            <div className="col-span-3 rounded-2xl bg-white/10 p-5 text-sm text-brand-100">🛰️ Every school bus can be followed live by parents during its trip, with stop-arrival alerts.</div>
          </div>
        </div>
      </section>
      {q.isLoading && <Spinner />}
      <section id="about" className="mx-auto max-w-6xl px-4 py-14">
        <h2 className="text-2xl font-semibold text-brand-800">Welcome to {SCHOOL_NAME}</h2>
        <div className="mx-auto mt-6 grid max-w-3xl gap-6">
          {MESSAGES.map(m => {
            const text = (m.key === 'headmaster' && s.principal_message) || (m.key === 'chairman' && s.director_message) || m.text
            return (
              <figure key={m.key} className="card flex flex-col p-6">
                <div className="text-4xl leading-none text-saffron-500">“</div>
                <h3 className="text-lg font-semibold text-brand-800">{m.title}</h3>
                <blockquote className="mt-3 flex-1 whitespace-pre-line text-sm leading-relaxed text-slate-600">{text}</blockquote>
                <figcaption className="mt-5 flex items-center gap-3 border-t border-slate-100 pt-4">
                  {m.photo ? <img src={m.photo} alt={m.from} className="h-12 w-12 rounded-full object-cover ring-2 ring-brand-100" />
                    : <div className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-100 text-lg font-semibold text-brand-800">{m.from.charAt(0)}</div>}
                  <div><b className="text-brand-900">{m.from}</b><div className="text-xs text-slate-500">{m.role}</div></div>
                </figcaption>
              </figure>)
          })}
        </div>
      </section>
      <section id="leadership" className="mx-auto max-w-6xl px-4 pb-14">
        <h2 className="text-2xl font-semibold text-brand-800">Our leadership</h2>
        <p className="mt-2 text-slate-600">The people who founded and guide {SCHOOL_NAME}.</p>
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          {LEADERSHIP.filter(c => c.photo).map(c => (
            <div key={c.name} className={`card flex flex-col items-center p-6 text-center ${LEADERSHIP.some(x => !x.photo) ? 'lg:row-span-2' : ''}`}>
              <div className="rounded-full bg-gradient-to-br from-saffron-400 to-brand-600 p-1 shadow-lg">
                <img src={c.photo} alt={`${c.name}, ${c.role}`} className="h-40 w-40 rounded-full border-4 border-white object-cover" />
              </div>
              <div className="mt-4 text-xs font-semibold uppercase tracking-wide text-saffron-600">{c.role}</div>
              <div className="mt-1 text-xl font-bold text-brand-800">{c.name}</div>
              <div className="mt-4 space-y-1 text-sm text-slate-600">
                <a className="block hover:text-brand-700" href={telHref(c.phone)}>📞 {c.phone}</a>
                <a className="block break-all hover:text-brand-700" href={`mailto:${c.email}`}>✉️ {c.email}</a>
              </div>
            </div>))}
          {LEADERSHIP.filter(c => !c.photo).map(c => (
            <div key={c.name} className="card flex items-center gap-4 p-5 lg:col-span-2">
              <div className="grid h-14 w-14 shrink-0 place-items-center rounded-full bg-brand-100 text-lg font-bold text-brand-700">{c.name.split(' ').pop()?.[0]}</div>
              <div className="min-w-0">
                <div className="text-xs font-semibold uppercase tracking-wide text-saffron-600">{c.role}</div>
                <div className="text-lg font-semibold text-brand-800">{c.name}</div>
                <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-600">
                  <a className="hover:text-brand-700" href={telHref(c.phone)}>📞 {c.phone}</a>
                  <a className="break-all hover:text-brand-700" href={`mailto:${c.email}`}>✉️ {c.email}</a>
                </div>
              </div>
            </div>))}
        </div>
      </section>
      <section id="academics" className="bg-slate-50 py-14">
        <div className="mx-auto max-w-6xl px-4">
          <h2 className="text-2xl font-semibold text-brand-800">Academics</h2>
          <p className="mt-2 text-slate-600">{s.board || 'Andhra Pradesh State Board'} curriculum, LKG to Class 10, with sections A and B in every class.</p>
          <div className="mt-5 flex flex-wrap gap-2">{(q.data?.grades || []).map((g: any) => <span key={g.id} className="rounded-full bg-white px-4 py-1.5 text-sm shadow-sm">{g.name}</span>)}</div>
          <div className="mt-8 grid gap-5 md:grid-cols-3">
            {STAGES.map(st => (
              <div key={st.title} className="card p-6">
                <div className="text-3xl">{st.icon}</div>
                <h3 className="mt-2 text-lg font-semibold text-brand-800">{st.title}</h3>
                <p className="text-sm text-slate-500">{st.classes}</p>
                <div className="mt-4 flex flex-wrap gap-1.5">{st.subjects.map(x => <span key={x} className="rounded-md bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-800">{x}</span>)}</div>
                {st.note && <p className="mt-4 text-sm text-slate-600">{st.note}</p>}
              </div>))}
          </div>
        </div>
      </section>
      <section id="day" className="mx-auto max-w-6xl px-4 py-14">
        <h2 className="text-2xl font-semibold text-brand-800">A day at {SCHOOL_NAME}</h2>
        <p className="mt-2 text-slate-600">Monday to Saturday. Every day starts together at morning assembly, led by our Headmaster.</p>
        <div className="mt-8 grid gap-8 md:grid-cols-2">
          <ol className="relative border-l-2 border-brand-100 pl-6">
            {DAY.map(d => (
              <li key={d.time} className="mb-5 last:mb-0">
                <span className={`absolute -left-[9px] mt-1.5 h-4 w-4 rounded-full border-2 border-white ${d.accent ? 'bg-saffron-500' : 'bg-brand-600'}`} />
                <div className="text-sm font-semibold text-brand-800">{d.time}</div>
                <div className="text-slate-700">{d.what}</div>
              </li>))}
          </ol>
          <div className="space-y-4">
            <div className="card p-6"><div className="text-2xl">🕗</div><h3 className="mt-2 font-semibold text-brand-800">45-minute periods</h3><p className="mt-1 text-sm text-slate-600">A planned weekly timetable for every section, with a subject teacher for every subject and two short breaks plus a lunch hour.</p></div>
            <div className="card p-6"><div className="text-2xl">📚</div><h3 className="mt-2 font-semibold text-brand-800">Extra study time for Classes 9 and 10</h3><p className="mt-1 text-sm text-slate-600">LKG to Class 8 go home at 4:00 PM. Classes 9 and 10 stay until 5:30 PM for extra study periods as they prepare for board exams.</p></div>
          </div>
        </div>
      </section>
      <section id="transport" className="bg-gradient-to-br from-brand-50 to-white py-14">
        <div className="mx-auto max-w-6xl px-4">
          <h2 className="text-2xl font-semibold text-brand-800">Safe school transport</h2>
          <p className="mt-2 text-slate-600">School buses cover 23 village routes around Bantumilli, with a pickup each morning and a drop each evening.</p>
          <div className="mt-8 grid gap-5 sm:grid-cols-2 md:grid-cols-4">
            {TRANSPORT.map((t, i) => i === 0
              ? <button key={t.title} type="button" onClick={() => setShowRoutes(v => !v)} aria-expanded={showRoutes}
                  className={`card p-6 text-left transition hover:shadow-md ${showRoutes ? 'ring-2 ring-brand-600' : ''}`}>
                  <div className="text-3xl">{t.icon}</div><h3 className="mt-2 font-semibold text-brand-800">{t.title}</h3><p className="mt-1 text-sm text-slate-600">{t.text}</p>
                  <span className="mt-3 inline-block text-sm font-semibold text-brand-700">{showRoutes ? 'Hide routes ▲' : 'See all routes and stops ▼'}</span>
                </button>
              : <div key={t.title} className="card p-6"><div className="text-3xl">{t.icon}</div><h3 className="mt-2 font-semibold text-brand-800">{t.title}</h3><p className="mt-1 text-sm text-slate-600">{t.text}</p></div>)}
          </div>
          {showRoutes && (
            <div className="mt-6">
              {routes.isLoading && <Spinner />}
              {routes.data && (
                <>
                  <input className="input mb-4 max-w-sm" placeholder="Search your village…" value={routeQ} onChange={e => setRouteQ(e.target.value)} />
                  <div className="grid gap-4 md:grid-cols-2">
                    {(routes.data as any[]).filter(r => !routeQ.trim() || [r.name, r.start_location, ...r.stops.map((x: any) => x.name)].join(' ').toLowerCase().includes(routeQ.trim().toLowerCase())).map((r: any) => (
                      <div key={r.route_number} className="card p-5">
                        <div className="flex items-baseline justify-between gap-3">
                          <h3 className="text-lg font-semibold text-brand-800">{r.name}</h3>
                          <span className="text-xs text-slate-500">{r.stops.length} stops</span>
                        </div>
                        {(r.morning_start || r.evening_start) && <p className="mt-1 text-xs text-slate-500">{r.morning_start && <>Morning pickup from {fmtTime(r.morning_start)}</>}{r.morning_start && r.evening_start && ' · '}{r.evening_start && <>Evening drop from {fmtTime(r.evening_start)}</>}</p>}
                        <ol className="mt-3 space-y-1.5 text-sm">
                          {r.stops.map((x: any, j: number) => (
                            <li key={j} className="flex items-center justify-between gap-3 border-b border-slate-100 pb-1.5 last:border-0">
                              <span className="flex items-center gap-2"><span className="flex h-5 w-5 items-center justify-center rounded-full bg-brand-100 text-[10px] font-semibold text-brand-800">{j + 1}</span>{x.name}</span>
                              <span className="whitespace-nowrap text-xs text-slate-500">{x.pickup_time && fmtTime(x.pickup_time)}{x.pickup_time && x.drop_time && ' / '}{x.drop_time && fmtTime(x.drop_time)}</span>
                            </li>))}
                        </ol>
                      </div>))}
                  </div>
                  <p className="mt-3 text-xs text-slate-500">Times are morning pickup / evening drop at each stop.</p>
                </>)}
            </div>)}
        </div>
      </section>
      <section id="exams" className="mx-auto max-w-6xl px-4 py-14">
        <h2 className="text-2xl font-semibold text-brand-800">Exams and assessment</h2>
        <p className="mt-2 text-slate-600">Regular checks through the year, so every child's progress is followed closely.</p>
        <div className="mt-8 grid gap-4 md:grid-cols-4">
          {EXAMS.map(e => <div key={e.name} className="card border-t-4 border-t-brand-600 p-5"><div className="text-xs font-semibold uppercase tracking-wide text-saffron-600">{e.when}</div><h3 className="mt-1 text-lg font-semibold text-brand-800">{e.name}</h3><p className="mt-1 text-sm text-slate-600">{e.text}</p></div>)}
        </div>
        <p className="mt-5 text-sm text-slate-600">Grades follow the State Board scale from A1 to E. Marks and report cards are shared with parents in the school app once results are published.</p>
      </section>
      <section id="parents" className="bg-slate-50 py-14">
        <div className="mx-auto max-w-6xl px-4">
          <h2 className="text-2xl font-semibold text-brand-800">Everything for parents in one app</h2>
          <p className="mt-2 text-slate-600">Parents sign in to the Margadarsi One portal to follow their own child's school life.</p>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 md:grid-cols-3">
            {PARENT_FEATURES.map(f => <div key={f.title} className="card flex gap-4 p-5"><div className="text-2xl">{f.icon}</div><div><h3 className="font-semibold text-brand-800">{f.title}</h3><p className="mt-1 text-sm text-slate-600">{f.text}</p></div></div>)}
          </div>
          <div className="mt-6 flex flex-wrap gap-3"><Link to="/register/parent" className="btn-primary">Register as a parent</Link><Link to="/login" className="btn-ghost">Portal sign in</Link></div>
        </div>
      </section>
      {q.data?.iit && <IITSection iit={q.data.iit} />}
      {(q.data?.fees?.classes || []).length > 0 && (
        <section id="fees" className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-2xl font-semibold text-brand-800">Fee structure {q.data.fees.year}</h2>
          <p className="mt-2 text-slate-600">What one student pays in a year, class by class. Bus transport is separate and depends on the stop.</p>
          <div className="card mt-6 overflow-x-auto p-0">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="bg-brand-50 text-left text-brand-800"><tr><th className="px-4 py-3">Class</th>{q.data.fees.heads.map((h: string) => <th key={h} className="px-4 py-3 text-right">{h}</th>)}<th className="px-4 py-3 text-right">Total per year</th></tr></thead>
              <tbody>{q.data.fees.classes.map((c: any) => <tr key={c.grade} className="border-t border-slate-100"><td className="px-4 py-2.5 font-medium">{c.grade}</td>
                {q.data.fees.heads.map((h: string) => <td key={h} className="px-4 py-2.5 text-right tabular-nums">{c.amounts[h] ? inr(c.amounts[h]) : '–'}</td>)}
                <td className="px-4 py-2.5 text-right font-semibold tabular-nums">{inr(c.total)}</td></tr>)}</tbody>
            </table>
          </div>
          {q.data.fees.transport && <p className="mt-4 text-sm text-slate-600">🚌 Bus transport: {inr(q.data.fees.transport.min)} to {inr(q.data.fees.transport.max)} a year, depending on how far the stop is from school.</p>}
        </section>)}
      {(q.data?.holidays || []).length > 0 && (
        <section id="holidays" className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-2xl font-semibold text-brand-800">Holidays 2026-27</h2>
          <p className="mt-2 text-slate-600">Festival and national holidays for the school year. Dates for Ramzan, Milad-un-Nabi and Moharrum depend on the moon and may move by a day.</p>
          <div className="mt-6 grid gap-3 sm:grid-cols-2 md:grid-cols-3">{(q.data?.holidays || []).map((e: any) => {
            const past = (e.end_date || e.start_date) < new Date().toISOString().slice(0, 10)
            return (
              <div key={e.id} className={`card flex items-center gap-4 p-4 ${past ? 'opacity-50' : ''}`}><div className="text-2xl">{past ? '✓' : '🎉'}</div><div><b className="text-brand-800">{e.title}</b><div className="text-sm text-slate-600">{fmtDate(e.start_date)}{e.end_date && e.end_date !== e.start_date ? ` to ${fmtDate(e.end_date)}` : ''}</div></div></div>)
          })}</div>
          <p className="mt-4 text-sm text-slate-500">School buses do not run on holidays, Sundays or second Saturdays.</p>
        </section>)}
      {(s.facilities || []).length > 0 && (
        <section id="facilities" className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-2xl font-semibold text-brand-800">Facilities</h2>
          <div className="mt-5 grid gap-4 sm:grid-cols-2 md:grid-cols-3">{(s.facilities || []).map((f: string) => <div key={f} className="card p-5 font-medium">✔ {f}</div>)}</div>
        </section>)}
      <section id="events" className="mx-auto grid max-w-6xl gap-8 px-4 py-4 md:grid-cols-2">
        <div><h2 className="text-xl font-semibold text-brand-800">Announcements</h2>
          <ul className="mt-4 space-y-3">{(q.data?.notices || []).map((n: any) => <li key={n.id} className="card p-4"><b>{n.title}</b><p className="mt-1 text-sm text-slate-600">{n.body}</p></li>)}
            {!q.data?.notices?.length && <li className="text-sm text-slate-500">No announcements right now.</li>}</ul></div>
        <div><h2 className="text-xl font-semibold text-brand-800">Upcoming events</h2>
          <ul className="mt-4 space-y-3">{(q.data?.events || []).map((e: any) => <li key={e.id} className="card flex gap-4 p-4"><div className="text-sm font-semibold text-saffron-600">{fmtDate(e.start_date)}</div><div><b>{e.title}</b><div className="text-xs capitalize text-slate-500">{e.kind}</div></div></li>)}
            {!q.data?.events?.length && <li className="text-sm text-slate-500">No upcoming events.</li>}</ul></div>
      </section>
      <section id="contact" className="mx-auto max-w-6xl px-4 pt-14">
        <div className="card grid gap-6 bg-gradient-to-br from-brand-800 to-brand-900 p-8 text-white md:grid-cols-3">
          <div><h2 className="text-2xl font-semibold">Contact us</h2><p className="mt-2 text-brand-100">{SCHOOL_NAME}<br />Bantumilli, Krishna District<br />Andhra Pradesh – 521324</p></div>
          <div><div className="text-xs uppercase tracking-wide text-brand-200">School office</div>
            <a href={telHref(SCHOOL_PHONE)} className="mt-1 block text-2xl font-bold hover:underline">📞 {SCHOOL_PHONE}</a></div>
          <div className="space-y-2 text-sm">{LEADERSHIP.map(c => (
            <div key={c.name}><b>{c.name}</b> <span className="text-brand-200">· {c.role}</span><br />
              <a className="hover:underline" href={telHref(c.phone)}>{c.phone}</a> · <a className="break-all hover:underline" href={`mailto:${c.email}`}>{c.email}</a></div>))}</div>
        </div>
      </section>
      {q.data?.achievements?.length > 0 && (
        <section className="mx-auto max-w-6xl px-4 py-14"><h2 className="text-xl font-semibold text-brand-800">🏆 Our achievers</h2>
          <p className="mt-1 text-sm text-slate-500">Toppers, sports winners and stars of the week at {SCHOOL_NAME}.</p>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{q.data.achievements.map((a: any) => <AchievementTile key={a.id} a={a} />)}</div>
        </section>)}
      {q.data?.gallery?.length > 0 && (
        <section className="mx-auto max-w-6xl px-4 py-14"><h2 className="text-xl font-semibold text-brand-800">📸 Gallery</h2>
          <p className="mb-4 mt-1 text-sm text-slate-500">Moments from school events. Tap a photo to see it full size.</p>
          <AlbumGrid albums={albumsOf(q.data.gallery)} />
        </section>)}
    </PublicShell>
  )
}

export function Apply() {
  const site = useQuery({ queryKey: ['site'], queryFn: () => api.get('/api/public/site') })
  const [params] = useSearchParams()
  const [d, setD] = useState<any>({ kind: params.get('kind') === 'enquiry' ? 'enquiry' : 'application' })
  const [done, setDone] = useState<any>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k: string) => (e: any) => setD((x: any) => ({ ...x, [k]: e.target.value }))
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr('')
    if (!/^[6-9]\d{9}$/.test(d.guardian_phone || '')) return setErr('Enter a valid 10-digit mobile number')
    setBusy(true)
    try { setDone(await api.post('/api/public/admissions', { ...d, grade_applied_id: d.grade_applied_id ? Number(d.grade_applied_id) : null, dob: d.dob || null })) }
    catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <PublicShell>
      <div className="mx-auto max-w-2xl px-4 py-12">
        <h1 className="text-2xl font-semibold text-brand-800">Admission enquiry & application</h1>
        {done ? (
          <div className="card mt-6 p-6"><div className="text-lg font-semibold text-emerald-700">Submitted ✔</div>
            <p className="mt-2">Your application number is <b className="text-xl">{done.application_no}</b>. {done.message}</p>
            <Link className="btn-primary mt-4" to="/apply/status">Check status</Link></div>
        ) : (
          <form onSubmit={submit} className="card mt-6 grid gap-4 p-6 sm:grid-cols-2">
            <Field label="Type"><select className="input" value={d.kind} onChange={set('kind')}><option value="application">Application</option><option value="enquiry">Enquiry only</option></select></Field>
            <Field label="Class applying for"><select className="input" value={d.grade_applied_id || ''} onChange={set('grade_applied_id')}><option value="">—</option>{(site.data?.grades || []).map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}</select></Field>
            <Field label="Student name" required><input className="input" required minLength={2} value={d.student_name || ''} onChange={set('student_name')} /></Field>
            <Field label="Date of birth"><input type="date" className="input" value={d.dob || ''} onChange={set('dob')} /></Field>
            <Field label="Gender"><select className="input" value={d.gender || ''} onChange={set('gender')}><option value="">—</option><option>Male</option><option>Female</option><option>Other</option></select></Field>
            <Field label="Previous school"><input className="input" value={d.previous_school || ''} onChange={set('previous_school')} /></Field>
            <Field label="Parent / guardian name" required><input className="input" required minLength={2} value={d.guardian_name || ''} onChange={set('guardian_name')} /></Field>
            <Field label="Mobile number" required><input className="input" required inputMode="numeric" value={d.guardian_phone || ''} onChange={set('guardian_phone')} /></Field>
            <Field label="Email"><input type="email" className="input" value={d.guardian_email || ''} onChange={set('guardian_email')} /></Field>
            <div className="sm:col-span-2"><Field label="Address"><textarea className="input" rows={2} value={d.address || ''} onChange={set('address')} /></Field></div>
            <div className="sm:col-span-2"><Field label="Message"><textarea className="input" rows={2} value={d.message || ''} onChange={set('message')} /></Field></div>
            <input type="text" name="website" className="hidden" tabIndex={-1} autoComplete="off" onChange={set('website')} />
            {err && <div className="text-sm text-red-600 sm:col-span-2" role="alert">{err}</div>}
            <div className="sm:col-span-2"><button className="btn-primary" disabled={busy}>{busy ? 'Submitting…' : 'Submit'}</button></div>
          </form>
        )}
      </div>
    </PublicShell>
  )
}

export function ApplicationStatus() {
  const [d, setD] = useState({ application_no: '', guardian_phone: '' })
  const [res, setRes] = useState<any>(null)
  const [err, setErr] = useState('')
  const check = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(''); setRes(null)
    try { setRes(await api.post('/api/public/admissions/status', d)) } catch (e: any) { setErr(e.message) }
  }
  return (
    <PublicShell>
      <div className="mx-auto max-w-md px-4 py-12">
        <h1 className="text-2xl font-semibold text-brand-800">Application status</h1>
        <form onSubmit={check} className="card mt-6 space-y-4 p-6">
          <Field label="Application number"><input className="input" required value={d.application_no} onChange={e => setD({ ...d, application_no: e.target.value })} /></Field>
          <Field label="Registered mobile number"><input className="input" required value={d.guardian_phone} onChange={e => setD({ ...d, guardian_phone: e.target.value })} /></Field>
          <button className="btn-primary w-full">Check</button>
          {err && <div className="text-sm text-red-600" role="alert">{err}</div>}
          {res && <div className="rounded-lg bg-brand-50 p-4"><div className="text-sm text-slate-500">{res.student_name}</div><div className="text-lg font-semibold text-brand-800">{res.label}</div>
            {res.test_date && <div className="text-sm">Admission test: {fmtDate(res.test_date)}</div>}</div>}
        </form>
      </div>
    </PublicShell>
  )
}

// ── Authentication pages ──
function AuthCard({ title, children, footer }: { title: string; children: React.ReactNode; footer?: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-brand-800 to-brand-900 p-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex justify-center"><Link to="/"><Logo light /></Link></div>
        <div className="card p-6 shadow-xl">
          <h1 className="mb-5 text-xl font-semibold text-slate-800">{title}</h1>
          {children}
        </div>
        {footer && <div className="mt-4 text-center text-sm text-brand-100">{footer}</div>}
      </div>
    </div>
  )
}

export function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const [d, setD] = useState({ username: '', password: '', mfa: '' })
  const [keep, setKeep] = useState(false)
  const [needMfa, setNeedMfa] = useState(false)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(''); setBusy(true)
    try {
      const u = await login(d.username.trim(), d.password, needMfa ? d.mfa : undefined, keep)
      nav(params.get('next') || u.home, { replace: true })
    } catch (e: any) {
      if (e.data?.detail?.mfa_required) { setNeedMfa(true); setErr('') } else setErr(e.message)
    } finally { setBusy(false) }
  }
  return (
    <AuthCard title="Sign in to Margadarsi High School" footer={<>New parent? <Link className="font-semibold underline" to="/register/parent">Register</Link> · Staff? <Link className="underline" to="/register/staff">Request access</Link> · <Link className="underline" to="/activate">Activate account</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Username, mobile or email"><input className="input" autoComplete="username" required value={d.username} onChange={e => setD({ ...d, username: e.target.value })} /></Field>
        <Field label="Password"><input className="input" type="password" autoComplete="current-password" required value={d.password} onChange={e => setD({ ...d, password: e.target.value })} /></Field>
        {needMfa && <Field label="Authenticator code"><input className="input" inputMode="numeric" autoFocus required value={d.mfa} onChange={e => setD({ ...d, mfa: e.target.value })} /></Field>}
        <label className="flex items-start gap-2 text-sm text-slate-600"><input type="checkbox" className="mt-0.5" checked={keep} onChange={e => setKeep(e.target.checked)} />
          <span>Keep me signed in on this device <span className="block text-xs text-slate-400">Leave it off on a shared computer. Each browser tab signs in on its own.</span></span></label>
        {err && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{err}</div>}
        <button className="btn-primary w-full py-2.5" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <div className="text-center text-sm"><Link to="/forgot-password" className="text-brand-600">Forgot password?</Link></div>
      </form>
    </AuthCard>
  )
}

export function RegisterParent() {
  const [d, setD] = useState<any>({})
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const set = (k: string) => (e: any) => setD((x: any) => ({ ...x, [k]: e.target.value }))
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr('')
    if (d.password !== d.confirm) return setErr('Passwords do not match')
    try { const r = await api.post('/api/auth/register/parent', { ...d, email: d.email || null, confirm: undefined }); setMsg(r.message) } catch (e: any) { setErr(e.message) }
  }
  return (
    <AuthCard title="Parent registration" footer={<Link className="underline" to="/login">Back to sign in</Link>}>
      {msg ? <div><div className="rounded-lg bg-emerald-50 p-4 text-emerald-800">{msg}</div><Link to="/login" className="btn-primary mt-4 w-full">Sign in</Link></div> : (
        <form onSubmit={submit} className="space-y-3">
          <p className="text-sm text-slate-500">Use the <b>admission number</b> of your child and the <b>guardian code</b> given by the school office. Your mobile number must match the one registered with the school.</p>
          <Field label="Your full name" required><input className="input" required value={d.full_name || ''} onChange={set('full_name')} /></Field>
          <Field label="Mobile number" required><input className="input" required inputMode="numeric" pattern="[6-9][0-9]{9}" value={d.phone || ''} onChange={set('phone')} /></Field>
          <Field label="Email (optional)"><input className="input" type="email" value={d.email || ''} onChange={set('email')} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Admission number" required><input className="input" required value={d.admission_number || ''} onChange={set('admission_number')} /></Field>
            <Field label="Guardian code" required><input className="input uppercase" required value={d.guardian_code || ''} onChange={set('guardian_code')} /></Field>
          </div>
          <Field label="Password" hint="At least 8 characters with a letter and a digit" required><input className="input" type="password" required minLength={8} value={d.password || ''} onChange={set('password')} /></Field>
          <Field label="Confirm password" required><input className="input" type="password" required value={d.confirm || ''} onChange={set('confirm')} /></Field>
          {err && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{err}</div>}
          <button className="btn-primary w-full">Verify & register</button>
        </form>
      )}
    </AuthCard>
  )
}

export function RegisterStaff() {
  const [d, setD] = useState<any>({ requested_role: 'teacher' })
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const set = (k: string) => (e: any) => setD((x: any) => ({ ...x, [k]: e.target.value }))
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr('')
    try { const r = await api.post('/api/auth/register/staff', { ...d, email: d.email || null }); setMsg(r.message) } catch (e: any) { setErr(e.message) }
  }
  return (
    <AuthCard title="Staff / driver access request" footer={<Link className="underline" to="/login">Back to sign in</Link>}>
      {msg ? <div className="rounded-lg bg-emerald-50 p-4 text-emerald-800">{msg}</div> : (
        <form onSubmit={submit} className="space-y-3">
          <p className="text-sm text-slate-500">Your account stays inactive until the school approves it. Administrator accounts cannot be requested here.</p>
          <Field label="I am a"><select className="input" value={d.requested_role} onChange={set('requested_role')}>
            <option value="teacher">Teacher</option><option value="staff">Office / other staff</option><option value="driver">Bus driver</option><option value="attendant">Bus attendant</option></select></Field>
          <Field label="Full name" required><input className="input" required value={d.full_name || ''} onChange={set('full_name')} /></Field>
          <Field label="Mobile number" required><input className="input" required inputMode="numeric" pattern="[6-9][0-9]{9}" value={d.phone || ''} onChange={set('phone')} /></Field>
          <Field label="Email"><input className="input" type="email" value={d.email || ''} onChange={set('email')} /></Field>
          <Field label="Password" hint="At least 8 characters with a letter and a digit" required><input className="input" type="password" required minLength={8} value={d.password || ''} onChange={set('password')} /></Field>
          {err && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{err}</div>}
          <button className="btn-primary w-full">Request access</button>
        </form>
      )}
    </AuthCard>
  )
}

export function Activate() {
  const [d, setD] = useState<any>({ kind: 'student' })
  const [ok, setOk] = useState(false)
  const [err, setErr] = useState('')
  const set = (k: string) => (e: any) => setD((x: any) => ({ ...x, [k]: e.target.value }))
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr('')
    try {
      await api.post('/api/auth/activate', { invite_code: d.invite_code, username: d.username, password: d.password,
        ...(d.kind === 'student' ? { admission_number: d.ident } : { employee_id: d.ident }) })
      setOk(true)
    } catch (e: any) { setErr(e.message) }
  }
  return (
    <AuthCard title="Activate your account" footer={<Link className="underline" to="/login">Back to sign in</Link>}>
      {ok ? <div><div className="rounded-lg bg-emerald-50 p-4 text-emerald-800">Account activated. Sign in with your new username.</div><Link className="btn-primary mt-4 w-full" to="/login">Sign in</Link></div> : (
        <form onSubmit={submit} className="space-y-3">
          <p className="text-sm text-slate-500">Use the one-time activation code issued by the school office.</p>
          <Field label="I am"><select className="input" value={d.kind} onChange={set('kind')}><option value="student">a student</option><option value="staff">staff (teacher, driver…)</option></select></Field>
          <Field label={d.kind === 'student' ? 'Admission number' : 'Employee ID'} required><input className="input" required value={d.ident || ''} onChange={set('ident')} /></Field>
          <Field label="Activation code" required><input className="input" required inputMode="numeric" value={d.invite_code || ''} onChange={set('invite_code')} /></Field>
          <Field label="Choose a username" required><input className="input" required pattern="[A-Za-z0-9._-]{3,60}" value={d.username || ''} onChange={set('username')} /></Field>
          <Field label="Password" required hint="At least 8 characters with a letter and a digit"><input className="input" type="password" required minLength={8} value={d.password || ''} onChange={set('password')} /></Field>
          {err && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">{err}</div>}
          <button className="btn-primary w-full">Activate</button>
        </form>
      )}
    </AuthCard>
  )
}

export function ForgotPassword() {
  const [step, setStep] = useState(1)
  const [d, setD] = useState<any>({})
  const [info, setInfo] = useState('')
  const [err, setErr] = useState('')
  const send = async (e: React.FormEvent) => {
    e.preventDefault(); setErr('')
    try {
      const r = await api.post('/api/auth/forgot-password', { identifier: d.identifier })
      setInfo(r.dev_code ? `${r.message} (${r.dev_note}: ${r.dev_code})` : r.message); setStep(2)
    } catch (e: any) { setErr(e.message) }
  }
  const reset = async (e: React.FormEvent) => {
    e.preventDefault(); setErr('')
    try { await api.post('/api/auth/reset-password', { identifier: d.identifier, code: d.code, new_password: d.password }); setStep(3) } catch (e: any) { setErr(e.message) }
  }
  return (
    <AuthCard title="Reset password" footer={<Link className="underline" to="/login">Back to sign in</Link>}>
      {step === 1 && <form onSubmit={send} className="space-y-3">
        <Field label="Mobile number, email or username"><input className="input" required value={d.identifier || ''} onChange={e => setD({ ...d, identifier: e.target.value })} /></Field>
        {err && <div className="text-sm text-red-600">{err}</div>}<button className="btn-primary w-full">Send reset code</button></form>}
      {step === 2 && <form onSubmit={reset} className="space-y-3">
        <div className="rounded-lg bg-brand-50 p-3 text-sm">{info}</div>
        <Field label="6-digit code"><input className="input" required inputMode="numeric" value={d.code || ''} onChange={e => setD({ ...d, code: e.target.value })} /></Field>
        <Field label="New password" hint="At least 8 characters with a letter and a digit"><input className="input" type="password" required minLength={8} value={d.password || ''} onChange={e => setD({ ...d, password: e.target.value })} /></Field>
        {err && <div className="text-sm text-red-600">{err}</div>}<button className="btn-primary w-full">Set new password</button></form>}
      {step === 3 && <div><div className="rounded-lg bg-emerald-50 p-4 text-emerald-800">Password changed.</div><Link to="/login" className="btn-primary mt-4 w-full">Sign in</Link></div>}
    </AuthCard>
  )
}

function albumsOf(items: any[]) {
  const m = new Map<string, { album: string; date: string | null; photos: any[] }>()
  for (const g of items) {
    const k = g.album || 'School life'
    if (!m.has(k)) m.set(k, { album: k, date: g.event_date || null, photos: [] })
    m.get(k)!.photos.push(g)
  }
  return [...m.values()]
}

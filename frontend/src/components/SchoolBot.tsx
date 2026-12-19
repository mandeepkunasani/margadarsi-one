import ChatWidget, { type KBEntry } from './ChatWidget'
import { api } from '../api'
import { LEADERSHIP, SCHOOL_NAME, SCHOOL_PHONE } from '../schoolContacts'

const lead = LEADERSHIP.map(l => `• ${l.role}: ${l.name}, ${l.phone}`).join('\n')

const KB: KBEntry[] = [
  { k: ['about school', 'about', 'margadarsi', 'school', 'which board', 'board', 'state board'], a: `${SCHOOL_NAME} is an Andhra Pradesh State Board school in Bantumilli, Krishna District, teaching LKG to Class 10, with IIT Foundation for Classes 6 to 10, school buses on 23 village routes with live GPS tracking, and a parent app.`, link: { to: '/#about', label: 'About the school' } },
  { k: ['classes', 'which classes', 'lkg', 'ukg', 'class 10', 'grades offered'], a: 'We teach LKG and UKG (pre-primary), Classes 1 to 5 (primary) and Classes 6 to 10 (high school).', link: { to: '/#academics', label: 'See academics' } },
  { k: ['subjects', 'syllabus', 'curriculum', 'telugu', 'hindi', 'english', 'computers', 'coding'], a: 'Pre-primary: Telugu, English, Numbers, EVS, rhymes, art, PE.\nPrimary: Telugu, English, Hindi, Maths, EVS, Computers, art, PE (Hindi and Computers from Class 3).\nClasses 6 to 10: Telugu, Hindi, English, Maths, Physical Science, Biological Science, Social Studies, Computer Science, Coding Basics, PE.', link: { to: '/#academics', label: 'See academics' } },
  { k: ['iit', 'iit foundation', 'jee', 'neet', 'olympiad', 'foundation'], a: 'IIT Foundation (Classes 6 to 10) builds strong Maths, Physics and Chemistry early for JEE, NEET and Olympiads, with weekly problem practice and regular tests alongside the State syllabus. Class 6 foundation classes are free for everyone, and scholarships are available on the IIT fee.', link: { to: '/#iit', label: 'IIT Foundation details' } },
  { k: ['timings', 'school timing', 'school time', 'start time', 'what time', 'day', 'schedule', 'assembly', 'lunch'], a: 'Monday to Saturday:\n• 8:00 AM morning assembly\n• 8:30 AM classes begin (45-minute periods)\n• 10:00 AM short break\n• 12:00 to 1:00 PM lunch\n• 3:00 PM short break\n• 4:00 PM day ends for LKG to Class 8\n• 5:30 PM day ends for Classes 9 and 10 (extra study)', link: { to: '/#day', label: 'A day at school' } },
  { k: ['bus', 'transport', 'van', 'pickup', 'drop', 'route', 'village'], a: 'School buses cover 23 village routes around Bantumilli, with a morning pickup and an evening drop. Every bus has a driver and an attendant. Evening buses leave at 4:05 PM, and at 5:35 PM for Classes 9 and 10. Tell me your village to see its stop times.', link: { to: '/#transport', label: 'See routes and stops' } },
  { k: ['track bus', 'gps', 'live tracking', 'where is bus', 'bus location'], a: 'Parents can follow their own child’s bus live on the map in the Margadarsi One app, with alerts as it reaches each stop.', link: { to: '/login', label: 'Sign in to track' } },
  { k: ['fees', 'fee', 'fee structure', 'cost', 'tuition', 'how much'], a: 'The fee table on our website shows what one student pays in a year, class by class. Bus transport is separate and depends on the stop.', link: { to: '/#fees', label: 'See fees' } },
  { k: ['admission', 'admissions', 'apply', 'join', 'enroll', 'seat', 'new student'], a: 'You can send an admission enquiry and application online. You get an application number to check its status later.', link: { to: '/apply', label: 'Apply now' } },
  { k: ['application status', 'check status', 'application number'], a: 'Check your application with the application number and the mobile number you gave.', link: { to: '/apply/status', label: 'Check status' } },
  { k: ['exams', 'exam', 'test', 'fa1', 'fa2', 'summative', 'unit test'], a: 'FA1 in August, a unit test every month, FA2 in January, and the Summative exam in the first week of April. Grades follow the State Board A1 to E scale.', link: { to: '/#exams', label: 'See exams' } },
  { k: ['marks', 'result', 'report card', 'grade'], a: 'Marks, grades and report cards are shared with parents in the school app once results are published.', link: { to: '/login', label: 'Portal sign in' } },
  { k: ['holiday', 'holidays', 'leave', 'vacation', 'calendar'], a: 'The holiday list for the school year is on our website. Buses don’t run on holidays, Sundays or second Saturdays.', link: { to: '/#holidays', label: 'See holidays' } },
  { k: ['parent app', 'app', 'portal', 'homework', 'margadarsi one'], a: 'Parents sign in to the Margadarsi One portal to see homework, marks and report cards, fee receipts, live bus tracking, the timetable and holidays, notices, and messages from the school (also on WhatsApp).', link: { to: '/login', label: 'Portal sign in' } },
  { k: ['register parent', 'parent account', 'parent register', 'sign up'], a: 'Parents can register online; the account becomes active once the school approves it.', link: { to: '/register/parent', label: 'Register as a parent' } },
  { k: ['staff', 'teacher job', 'staff register', 'teacher register', 'vacancy'], a: 'Staff can request an account on the staff registration page; the school approves it.', link: { to: '/register/staff', label: 'Staff registration' } },
  { k: ['login', 'sign in', 'log in', 'username'], a: 'Sign in with your username, mobile number or email and your password.', link: { to: '/login', label: 'Portal sign in' } },
  { k: ['forgot password', 'reset password', 'forgot'], a: 'Use Forgot password on the sign-in page to reset it.', link: { to: '/forgot-password', label: 'Reset password' } },
  { k: ['activate', 'activation code'], a: 'Use the one-time activation code from the school office to activate your account.', link: { to: '/activate', label: 'Activate account' } },
  { k: ['contact', 'phone', 'number', 'call', 'address', 'location', 'where'], a: `${SCHOOL_NAME}, Bantumilli, Krishna District, Andhra Pradesh 521324.\nSchool office: ${SCHOOL_PHONE}\n${lead}`, link: { to: '/#contact', label: 'Contact us' } },
  { k: ['chairman', 'founder', 'director', 'headmaster', 'principal', 'leadership', 'administrator'], a: `Our leadership:\n${lead}\n• Headmaster: Rajababu`, link: { to: '/#leadership', label: 'Meet our leaders' } },
  { k: ['gallery', 'photos', 'events', 'news', 'announcement'], a: 'See school events and announcements on the home page.', link: { to: '/#events', label: 'Events and news' } },
  { k: ['facilities', 'lab', 'library', 'playground', 'computer lab'], a: 'Our facilities are listed on the website, and students have Computer Science and Coding classes every week.', link: { to: '/#facilities', label: 'See facilities' } },
  { k: ['safety', 'safe', 'security'], a: 'Every bus has a driver and an attendant, parents can track buses live, and the school sends updates to parents in the app and on WhatsApp.' },
  { k: ['who made', 'developed by', 'developer', 'website made'], a: 'The Margadarsi One website and app were developed by Mandeep Kunasani.' },
  { k: ['hi', 'hello', 'hey', 'namaste', 'namaskaram'], a: `Namaskaram! Ask me about admissions, fees, timings, buses, exams or the parent app at ${SCHOOL_NAME}.` },
  { k: ['thanks', 'thank you', 'ok'], a: 'You’re welcome! Anything else about the school?' },
]

const fmt = (t?: string) => { if (!t) return ''; const [h, m] = t.split(':').map(Number); return `${((h + 11) % 12) + 1}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}` }
let routesCache: any[] | null = null

/** Looks up a village or stop name in the live bus routes. */
async function routeLookup(q: string): Promise<string | null> {
  routesCache ??= await api.get('/api/public/routes').catch(() => [])
  const nq = q.toLowerCase()
  for (const r of routesCache || []) for (const s of r.stops || []) {
    const n = String(s.name || '').toLowerCase()
    if (n.length > 2 && nq.includes(n)) return `${s.name} is on ${r.name}.\nMorning pickup: ${fmt(s.pickup_time) || 'see route'}\nEvening drop: ${fmt(s.drop_time) || 'see route'}`
  }
  return null
}

export default function SchoolBot() {
  return (
    <ChatWidget name="Margadarsi Assistant" tagline="Admissions, fees, buses and more" kb={KB} fallback={routeLookup} fallbackFirst
      welcome={`Namaskaram! I'm the ${SCHOOL_NAME} assistant. Ask me anything about the school.`}
      suggestions={['Admissions', 'School timings', 'Bus routes', 'IIT Foundation', 'Fees', 'Contact']}
      theme={{ header: 'bg-gradient-to-br from-brand-800 to-brand-600', accent: 'bg-brand-700', accentText: 'text-white', soft: 'bg-saffron-50 text-brand-800', ring: 'hover:bg-saffron-50' }}
      credit="Developed by Mandeep Kunasani" />
  )
}

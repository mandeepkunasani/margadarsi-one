// Translation layer. English is complete; Telugu covers navigation and common labels and can be extended key by key.
const te: Record<string, string> = {
  Dashboard: 'డాష్‌బోర్డ్', Students: 'విద్యార్థులు', Attendance: 'హాజరు', Fees: 'ఫీజులు', Homework: 'హోంవర్క్',
  Exams: 'పరీక్షలు', 'Report cards': 'ప్రోగ్రెస్ రిపోర్టులు', Transport: 'రవాణా', 'Live bus': 'బస్ లైవ్ ట్రాకింగ్',
  Notices: 'ప్రకటనలు', Messages: 'సందేశాలు', Notifications: 'నోటిఫికేషన్లు', Timetable: 'టైమ్‌టేబుల్', Library: 'గ్రంథాలయం',
  Leave: 'సెలవు', Profile: 'ప్రొఫైల్', 'Sign out': 'లాగ్ అవుట్', Teachers: 'ఉపాధ్యాయులు', Staff: 'సిబ్బంది', Reports: 'నివేదికలు',
  'Study materials': 'అధ్యయన సామగ్రి', Calendar: 'క్యాలెండర్', 'My children': 'నా పిల్లలు', Present: 'హాజరు', Absent: 'గైర్హాజరు',
}
let lang = (() => { try { return localStorage.getItem('mo.lang') || 'en' } catch { return 'en' } })()
export const getLang = () => lang
export function setLang(l: string) { lang = l; try { localStorage.setItem('mo.lang', l) } catch { /* */ } }
export function t(s: string): string { return lang === 'te' ? te[s] || s : s }

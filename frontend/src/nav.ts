// Each role gets its own navigation. Server-side permissions are still enforced on every request.
export type NavItem = { to: string; label: string; icon: string; section?: string }

const COMMON_END: NavItem[] = [
  { to: '/notices', label: 'Notices', icon: '📢', section: 'Communication' },
  { to: '/messages', label: 'Messages', icon: '💬', section: 'Communication' },
  { to: '/calendar', label: 'Calendar', icon: '📅', section: 'Communication' },
]

export const NAV: Record<string, NavItem[]> = {
  super_admin: [
    { to: '/admin', label: 'Dashboard', icon: '🏠' },
    { to: '/director/finance', label: 'Finance summary', icon: '💰' },
    { to: '/staff-attendance', label: 'Staff attendance', icon: '🕘' },
    { to: '/id-card', label: 'My ID card & photo', icon: '🪪' },
    { to: '/director/live', label: 'Live bus map', icon: '🛰️' },
    { to: '/comms/parents', label: 'Message parents', icon: '📲' },
    { to: '/comms/staff', label: 'Message staff', icon: '👥' },
    { to: '/admin/logins', label: 'Logins for everyone', icon: '🔑', section: 'Administration' },
    { to: '/admin/users', label: 'Users & profiles', icon: '👥', section: 'Administration' },
    { to: '/admin/pending', label: 'Approvals', icon: '✅', section: 'Administration' },
    { to: '/admin/roles', label: 'Roles & permissions', icon: '🔐', section: 'Administration' },
    { to: '/admin/school', label: 'School profile', icon: '🏫', section: 'Administration' },
    { to: '/admin/website', label: 'Photo gallery', icon: '🖼️', section: 'Administration' },
    { to: '/achievements', label: 'Achievements wall', icon: '🏆', section: 'Administration' },
    { to: '/admin/id-cards', label: 'Print ID cards', icon: '🪪', section: 'Administration' },
    { to: '/diary', label: 'Daily diary', icon: '📔', section: 'Administration' },
    { to: '/admin/settings', label: 'System settings', icon: '⚙️', section: 'Administration' },
    { to: '/admin/integrations', label: 'Integrations', icon: '🔌', section: 'Administration' },
    { to: '/admin/audit', label: 'Audit & logins', icon: '🧾', section: 'Administration' },
  ],
  director: [
    { to: '/director', label: 'Dashboard', icon: '🏠' },
    { to: '/staff-attendance', label: 'Staff attendance', icon: '🕘' },
    { to: '/id-card', label: 'My ID card & photo', icon: '🪪' },
    { to: '/director/live', label: 'Live bus map', icon: '🛰️' },
    { to: '/reports', label: 'Reports', icon: '📊' },
    { to: '/director/finance', label: 'Finance summary', icon: '💰' },
    { to: '/students', label: 'Students', icon: '🎒' },
    { to: '/hr/staff', label: 'Staff', icon: '🧑‍🏫' },
    { to: '/transport/alerts', label: 'Transport alerts', icon: '🚨' },
    { to: '/achievements', label: 'Achievements wall', icon: '🏆' },
    { to: '/gallery', label: 'Photo gallery', icon: '🖼️' },
    { to: '/notices/manage', label: 'Announcements', icon: '📢', section: 'Communication' },
    { to: '/comms/parents', label: 'Message parents', icon: '📲', section: 'Communication' },
    { to: '/comms/staff', label: 'Message staff', icon: '👥', section: 'Communication' },
    ...COMMON_END,
  ],
  principal: [
    { to: '/principal', label: 'Dashboard', icon: '🏠' },
    { to: '/staff-attendance', label: 'Staff attendance', icon: '🕘' },
    { to: '/students', label: 'Students', icon: '🎒', section: 'People' },
    { to: '/principal/teachers', label: 'Teacher assignments', icon: '🧑‍🏫', section: 'People' },
    { to: '/principal/workload', label: 'Teacher workload', icon: '⚖️', section: 'People' },
    { to: '/principal/academics', label: 'Classes & subjects', icon: '📚', section: 'Academics' },
    { to: '/principal/timetable', label: 'Timetable', icon: '🗓️', section: 'Academics' },
    { to: '/attendance/overview', label: 'Attendance', icon: '✔️', section: 'Academics' },
    { to: '/exams', label: 'Exams & results', icon: '📝', section: 'Academics' },
    { to: '/teacher/marks', label: 'Marks entry', icon: '✏️', section: 'Academics' },
    { to: '/homework/report', label: 'Homework monitor', icon: '📒', section: 'Academics' },
    { to: '/leave', label: 'Leave approvals', icon: '🏖️', section: 'Academics' },
    { to: '/principal/discipline', label: 'Discipline', icon: '⚠️', section: 'Academics' },
    { to: '/diary', label: 'Daily diary', icon: '📔', section: 'Academics' },
    { to: '/admin/id-cards', label: 'Print ID cards', icon: '🪪', section: 'People' },
    { to: '/gallery/manage', label: 'Photo gallery', icon: '🖼️', section: 'Communication' },
    { to: '/achievements', label: 'Achievements wall', icon: '🏆', section: 'Communication' },
    { to: '/notices/manage', label: 'Notices & circulars', icon: '📢', section: 'Communication' },
    { to: '/comms/parents', label: 'Message parents', icon: '📲', section: 'Communication' },
    { to: '/comms/staff', label: 'Message staff', icon: '👥', section: 'Communication' },
    { to: '/principal/events', label: 'Events & holidays', icon: '🎉', section: 'Communication' },
    { to: '/reports', label: 'Reports', icon: '📊', section: 'Communication' },
    ...COMMON_END.slice(1),
  ],
  accountant: [
    { to: '/accounts', label: 'Dashboard', icon: '🏠' },
    { to: '/accounts/collect', label: 'Collect fee', icon: '💵', section: 'Fees' },
    { to: '/accounts/invoices', label: 'Invoices', icon: '🧾', section: 'Fees' },
    { to: '/accounts/generate', label: 'Generate invoices', icon: '⚡', section: 'Fees' },
    { to: '/accounts/payments', label: 'Payments & receipts', icon: '💳', section: 'Fees' },
    { to: '/accounts/dues', label: 'Pending dues', icon: '⏳', section: 'Fees' },
    { to: '/accounts/upi', label: 'UPI payments', icon: '📱', section: 'Fees' },
    { to: '/accounts/refunds', label: 'Refunds', icon: '↩️', section: 'Fees' },
    { to: '/accounts/structures', label: 'Fee structures', icon: '🏷️', section: 'Fees' },
    { to: '/accounts/concessions', label: 'Concessions', icon: '🎓', section: 'Fees' },
    { to: '/accounts/expenses', label: 'Expenses', icon: '📤', section: 'Accounts' },
    { to: '/accounts/income', label: 'Other income', icon: '📥', section: 'Accounts' },
    { to: '/accounts/cashbook', label: 'Cashbook', icon: '📒', section: 'Accounts' },
    { to: '/director/finance', label: 'Finance summary', icon: '💰', section: 'Accounts' },
    { to: '/accounts/payroll', label: 'Payroll', icon: '🧮', section: 'Payroll' },
    { to: '/accounts/salary', label: 'Salary structures', icon: '📑', section: 'Payroll' },
    { to: '/reports', label: 'Reports', icon: '📊', section: 'Payroll' },
    ...COMMON_END,
  ],
  admissions: [
    { to: '/admissions', label: 'Dashboard', icon: '🏠' },
    { to: '/admissions/applications', label: 'Applications', icon: '📝' },
    { to: '/students', label: 'Students', icon: '🎒' },
    { to: '/admissions/import', label: 'Import students', icon: '⬆️' },
    { to: '/admissions/guardians', label: 'Parents & guardians', icon: '👪' },
    { to: '/admissions/links', label: 'Parent–child links', icon: '🔗' },
    ...COMMON_END,
  ],
  teacher: [
    { to: '/teacher', label: 'Dashboard', icon: '🏠' },
    { to: '/teacher/attendance', label: 'Attendance', icon: '✔️' },
    { to: '/teacher/timetable', label: 'Timetable', icon: '🗓️' },
    { to: '/teacher/homework', label: 'Homework', icon: '📒' },
    { to: '/teacher/marks', label: 'Marks entry', icon: '📝' },
    { to: '/teacher/materials', label: 'Study materials', icon: '📚' },
    { to: '/teacher/students', label: 'My students', icon: '🎒' },
    { to: '/diary', label: 'Daily diary', icon: '📔' },
    { to: '/gallery/manage', label: 'Photo gallery', icon: '🖼️' },
    { to: '/achievements', label: 'Achievements wall', icon: '🏆' },
    { to: '/id-card', label: 'My ID card', icon: '🪪' },
    { to: '/comms/class-update', label: 'Update class teacher', icon: '🗒️', section: 'Communication' },
    { to: '/comms/parents', label: 'Message my class parents', icon: '📲', section: 'Communication' },
    { to: '/leave', label: 'Leave', icon: '🏖️' },
    { to: '/payslips', label: 'Payslips', icon: '🧾' },
    ...COMMON_END,
  ],
  student: [
    { to: '/student', label: 'Dashboard', icon: '🏠' },
    { to: '/student/profile', label: 'My profile', icon: '🧒' },
    { to: '/diary', label: 'Class diary', icon: '📔' },
    { to: '/student/timetable', label: 'Timetable', icon: '🗓️' },
    { to: '/student/homework', label: 'Homework', icon: '📒' },
    { to: '/student/materials', label: 'Study materials', icon: '📚' },
    { to: '/student/results', label: 'Report cards', icon: '🏅' },
    { to: '/student/attendance', label: 'Attendance', icon: '✔️' },
    { to: '/student/fees', label: 'Fees', icon: '💰' },
    { to: '/student/library', label: 'Library', icon: '📖' },
    { to: '/student/bus', label: 'My bus', icon: '🚌' },
    { to: '/gallery', label: 'Photo gallery', icon: '🖼️' },
    { to: '/achievements', label: 'Achievements', icon: '🏆' },
    { to: '/id-card', label: 'ID card', icon: '🪪' },
    { to: '/notices', label: 'Notices', icon: '📢' },
    { to: '/calendar', label: 'Calendar', icon: '📅' },
  ],
  parent: [
    { to: '/parent', label: 'My children', icon: '🏠' },
    { to: '/parent/profile', label: 'Child profile', icon: '🧒' },
    { to: '/diary', label: 'Class diary', icon: '📔' },
    { to: '/parent/bus', label: 'Live bus', icon: '🛰️' },
    { to: '/parent/attendance', label: 'Attendance', icon: '✔️' },
    { to: '/parent/results', label: 'Report cards', icon: '🏅' },
    { to: '/parent/homework', label: 'Homework', icon: '📒' },
    { to: '/parent/fees', label: 'Fees', icon: '💰' },
    { to: '/parent/timetable', label: 'Timetable', icon: '🗓️' },
    { to: '/parent/library', label: 'Library', icon: '📖' },
    { to: '/gallery', label: 'Photo gallery', icon: '🖼️' },
    { to: '/achievements', label: 'Achievements', icon: '🏆' },
    { to: '/id-card', label: 'ID cards', icon: '🪪' },
    { to: '/leave', label: 'Leave request', icon: '🏖️' },
    ...COMMON_END,
  ],
  transport_manager: [
    { to: '/transport', label: 'Dashboard', icon: '🏠' },
    { to: '/director/live', label: 'Live fleet map', icon: '🛰️' },
    { to: '/transport/trips', label: 'Trips', icon: '🧭', section: 'Operations' },
    { to: '/transport/alerts', label: 'Alerts', icon: '🚨', section: 'Operations' },
    { to: '/transport/assignments', label: 'Student assignments', icon: '🎒', section: 'Operations' },
    { to: '/transport/vehicles', label: 'Vehicles', icon: '🚌', section: 'Fleet' },
    { to: '/transport/devices', label: 'GPS devices', icon: '📡', section: 'Fleet' },
    { to: '/transport/maintenance', label: 'Maintenance', icon: '🔧', section: 'Fleet' },
    { to: '/transport/fuel', label: 'Fuel', icon: '⛽', section: 'Fleet' },
    { to: '/transport/routes', label: 'Routes', icon: '🗺️', section: 'Routes' },
    { to: '/transport/route-stops', label: 'Route stops', icon: '📍', section: 'Routes' },
    { to: '/transport/stops', label: 'Stops', icon: '🚏', section: 'Routes' },
    { to: '/transport/geofences', label: 'Geofences', icon: '⭕', section: 'Routes' },
    { to: '/transport/staff', label: 'Drivers & approvals', icon: '🧑‍✈️', section: 'People' },
    { to: '/transport/reports', label: 'Reports', icon: '📊', section: 'People' },
    ...COMMON_END,
  ],
  driver: [{ to: '/driver', label: 'My trips', icon: '🚌' }, { to: '/payslips', label: 'Payslips', icon: '🧾' }, { to: '/notices', label: 'Notices', icon: '📢' }],
  attendant: [{ to: '/attendant', label: 'My trips', icon: '🚌' }, { to: '/payslips', label: 'Payslips', icon: '🧾' }, { to: '/notices', label: 'Notices', icon: '📢' }],
  librarian: [
    { to: '/library', label: 'Circulation', icon: '📖' }, { to: '/library/books', label: 'Catalogue', icon: '📚' }, ...COMMON_END,
  ],
  hr: [
    { to: '/hr/staff', label: 'Staff directory', icon: '🧑‍🏫' }, { to: '/hr/import', label: 'Import staff', icon: '⬆️' }, { to: '/hr/attendance', label: 'Staff attendance', icon: '✔️' },
    { to: '/hr/attendance-records', label: 'Attendance records', icon: '🗂️' }, { to: '/leave', label: 'Leave', icon: '🏖️' },
    { to: '/accounts/salary', label: 'Salary structures', icon: '📑' }, { to: '/accounts/payroll', label: 'Payroll', icon: '🧮' }, ...COMMON_END,
  ],
  nurse: [{ to: '/nurse', label: 'Student health', icon: '🩺' }, ...COMMON_END],
  receptionist: [{ to: '/admissions/applications', label: 'Enquiries', icon: '📝' }, { to: '/students', label: 'Students', icon: '🎒' }, ...COMMON_END],
  it_admin: [
    { to: '/admin/users', label: 'Users', icon: '👥' }, { to: '/admin/pending', label: 'Approvals', icon: '✅' }, { to: '/admin/settings', label: 'Settings', icon: '⚙️' },
    { to: '/admin/integrations', label: 'Integrations', icon: '🔌' }, { to: '/admin/audit', label: 'Audit & logins', icon: '🧾' },
  ],
  support_staff: [{ to: '/notices', label: 'Notices', icon: '📢' }, { to: '/payslips', label: 'Payslips', icon: '🧾' }, { to: '/profile', label: 'My profile', icon: '👤' }],
  accountant_assistant: [{ to: '/accounts/collect', label: 'Collect fee', icon: '💵' }, { to: '/accounts/invoices', label: 'Invoices', icon: '🧾' }, { to: '/accounts/payments', label: 'Payments', icon: '💳' }],
}

// Chairman sees the same executive view as the Director.
NAV.chairman = NAV.director

// The Super Admin has every module: admin tools first, then each role's pages grouped under that role's name.
const ADMIN_GROUPS: [string, string][] = [['director', 'Executive'], ['principal', 'Headmaster'], ['accountant', 'Accounts'], ['admissions', 'Admissions'],
  ['transport_manager', 'Transport'], ['hr', 'HR'], ['librarian', 'Library'], ['nurse', 'Health']]
NAV.super_admin = [
  ...NAV.super_admin,
  ...ADMIN_GROUPS.flatMap(([role, title]) => NAV[role]
    .filter(i => !['/notices', '/messages', '/calendar', '/director/finance', '/director/live', '/staff-attendance', '/id-card'].includes(i.to))
    .map(i => ({ ...i, label: i.label === 'Dashboard' ? `${title} dashboard` : i.label, section: title }))),
  { to: '/inventory', label: 'Inventory & assets', icon: '📦', section: 'Inventory' },
  ...COMMON_END,
]

export function navFor(roles: string[]): NavItem[] {
  const seen = new Set<string>()
  const out: NavItem[] = []
  for (const r of roles) for (const item of NAV[r] || []) if (!seen.has(item.to)) { seen.add(item.to); out.push(item) }
  // Live staff meetings: every staff role and leader, never parents or students.
  if (roles.some(r => r !== 'parent' && r !== 'student')) out.push({ to: '/meeting', label: 'Staff meeting', icon: '🎥', section: 'Communication' })
  // Staff mark their own attendance by scanning posters; leaders without a staff record don't need it.
  if (roles.some(r => !['parent', 'student', 'chairman', 'director', 'super_admin'].includes(r))) out.push({ to: '/my-attendance', label: 'My attendance', icon: '📍' })
  if (roles.some(r => r !== 'parent' && r !== 'student') && !seen.has('/id-card')) out.push({ to: '/id-card', label: 'My ID card', icon: '🪪' })
  // Every staff member can ask for leave; the headmaster approves it.
  if (roles.some(r => r !== 'parent' && r !== 'student') && !seen.has('/leave')) out.push({ to: '/leave', label: 'Leave request', icon: '🏖️' })
  return out
}

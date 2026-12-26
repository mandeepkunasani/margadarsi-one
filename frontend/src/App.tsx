import SchoolBot from './components/SchoolBot'
import PageFx from './components/PageFx'
import { ReactNode, useEffect } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './components/Layout'
import ResourcePage from './components/ResourcePage'
import { Empty, Spinner } from './components/ui'
import { AttendanceOverview, AttendanceRegister, AdmissionsApplications, ExamControl, HomeworkCompletion, ImportStudents, LeavePage, Materials, MarksEntry, MyStudents,
  StaffAttendanceRegister, StudentsPage, TeacherDashboard, TeacherHomework, TimetableGrid, Workload } from './pages/Academic'
import { LoginsPage } from './pages/Logins'
import { AcademicsSetup, Audit, ImportStaff, Integrations, InventoryPage, LibraryDesk, BookSearchPage, LibraryFinesPage, NursePage, Pending, Profile, Reports, SchoolProfile, StaffPage, Users } from './pages/Admin'
import { AccountsDashboard, AdminDashboard, AdmissionsDashboard, DirectorDashboard, FinanceSummary, FinanceTrend, PrincipalDashboard } from './pages/Dashboards'
import { ProctorWatchPage } from './pages/Proctor'
import { SalaryHikePage } from './pages/SalaryHike'
import { DeskDuesPage, FeeDesksPage, MyAdmittedStudentsPage, ProAdmissionsPage } from './pages/ProAdmissions'
import { Cashbook, CollectPayment, Dues, GenerateInvoices, MyPayslips, Payroll, Refunds, UpiPayments, DiscountRequests } from './pages/Finance'
import { CertificatesPage, MyCertificatesPage, ExamPrintPage, GatePage, SubstitutesPage, VerifyCertificate } from './pages/Office'
import { GateScanner, MyGatePasses } from './pages/Gate'
import IITFoundationPage from './pages/IIT'
import { DisciplinePage, FamilyExamsPage, MeetingRequestsPage, MyClassPage, MySubstitutionsPage, SessionsPage, SubCancelRequestsPage } from './pages/Classroom'
import { CalendarPage, ChildAttendance, ChildBus, ChildFees, ChildHomework, ChildLibrary, ChildProvider, ChildResults, ChildTimetable, Messages, MyNotices, Notifications, ParentHome, StudentHome } from './pages/Portal'
import { Activate, ApplicationStatus, Apply, ForgotPassword, Home, Login, RegisterParent, RegisterStaff } from './pages/Public'
import { Devices, DriverApp, FleetLive, FleetReport, TransportDashboard, TransportStaff, Trips } from './pages/Transport'
import { ClassTeacherUpdate, ParentMessages, StaffMessages } from './pages/Comms'
import { MeetingPage } from './pages/Meeting'
import { CheckinScan, MyStaffAttendance, StaffAttendanceBoard } from './pages/StaffCheckin'
import { AchievementsPage, applyTheme, DiaryPage, GalleryManager, GalleryPage, IdCardsPrint, MyChildProfile, MyIdCards, StaffStudentProfile, VerifyCard } from './pages/Extras'
import { BackupsPage, FeedbackPage, HealthPage, InsightsPage, LessonPlansPage, ParentMeetingPage, StaffMeetingsPage, TestsPage } from './pages/Learning'
import { RESOURCES } from './resources'

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <Spinner label="Opening your dashboard…" />
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />
  return <>{children}</>
}

/** Client-side guard for clarity; the server enforces the same rules on every request. */
function Allow({ roles, perm, children }: { roles?: string[]; perm?: string; children: ReactNode }) {
  const { hasRole, can } = useAuth()
  const ok = hasRole('super_admin') || (roles && hasRole(...roles)) || (perm && can(perm))
  return ok ? <>{children}</> : <div className="card"><Empty title="Not available for your account" hint="This page belongs to a different role. Use the menu on the left." /></div>
}

const R = (key: string) => <ResourcePage key={key} def={RESOURCES[key]} />

const PUBLIC_PATHS = /^\/($|apply|login|register|activate|forgot-password|verify)/
function ThemeByPage() {
  const loc = useLocation()
  // the public website and sign-in pages are designed in the light school colours, so they stay light
  useEffect(() => { if (PUBLIC_PATHS.test(loc.pathname)) document.documentElement.classList.remove('dark'); else applyTheme() }, [loc.pathname])
  return null
}

export default function App() {
  const { user } = useAuth()
  return (<>
    <ThemeByPage />
    <PageFx />
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/apply" element={<Apply />} />
      <Route path="/apply/status" element={<ApplicationStatus />} />
      <Route path="/login" element={user ? <Navigate to={user.home} replace /> : <Login />} />
      <Route path="/register/parent" element={<RegisterParent />} />
      <Route path="/register/staff" element={<RegisterStaff />} />
      <Route path="/activate" element={<Activate />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/verify/:kind/:code/:sig" element={<VerifyCard />} />
      <Route path="/verify-certificate/:a/:b/:c/:sig" element={<VerifyCertificate />} />
      <Route element={<Protected><ChildProvider><Layout /></ChildProvider></Protected>}>
        <Route path="/pending" element={<div className="card"><Empty title="Your account has no role yet" hint="Please wait for the school to approve your registration." /></div>} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/messages" element={<Messages />} />
        <Route path="/comms/parents" element={<ParentMessages />} />
        <Route path="/comms/staff" element={<StaffMessages />} />
        <Route path="/meeting" element={<MeetingPage />} />
        <Route path="/tests" element={<TestsPage />} />
        <Route path="/tests/:id/watch" element={<ProctorWatchPage />} />
        <Route path="/meetings/parents" element={<StaffMeetingsPage />} />
        <Route path="/parent-meeting" element={<ParentMeetingPage />} />
        <Route path="/health" element={<HealthPage />} />
        <Route path="/lesson-plans" element={<LessonPlansPage />} />
        <Route path="/insights" element={<InsightsPage />} />
        <Route path="/feedback" element={<FeedbackPage />} />
        <Route path="/admin/backups" element={<Allow roles={['super_admin']}><BackupsPage /></Allow>} />
        <Route path="/gallery" element={<GalleryPage />} />
        <Route path="/achievements" element={<AchievementsPage />} />
        <Route path="/id-card" element={<MyIdCards />} />
        <Route path="/checkin" element={<CheckinScan />} />
        <Route path="/my-attendance" element={<MyStaffAttendance />} />
        <Route path="/my-substitutions" element={<MySubstitutionsPage />} />
        <Route path="/accounts/desk-dues" element={<Allow perm="fees:read"><DeskDuesPage /></Allow>} />
        <Route path="/accounts/desks" element={<Allow perm="fees:read"><FeeDesksPage /></Allow>} />
        <Route path="/admissions/pro" element={<Allow roles={['super_admin', 'chairman', 'director', 'principal', 'accountant', 'admissions', 'admissions_pro', 'hr']}><ProAdmissionsPage /></Allow>} />
        <Route path="/admissions/my-students" element={<Allow roles={['admissions_pro']}><MyAdmittedStudentsPage /></Allow>} />
        <Route path="/iit-foundation" element={<Allow perm="fees:read"><IITFoundationPage /></Allow>} />
        <Route path="/office/substitute-requests" element={<Allow perm="timetable:write"><SubCancelRequestsPage /></Allow>} />
        <Route path="/my-class" element={<Allow roles={['teacher']}><MyClassPage /></Allow>} />
        <Route path="/exam-seats" element={<Allow roles={['parent', 'student']}><FamilyExamsPage /></Allow>} />
        <Route path="/discipline" element={<DisciplinePage />} />
        <Route path="/meeting-requests" element={<MeetingRequestsPage />} />
        <Route path="/sessions" element={<SessionsPage />} />
        <Route path="/office/substitutes" element={<Allow perm="timetable:read"><SubstitutesPage /></Allow>} />
        <Route path="/my-certificates" element={<Allow roles={['parent', 'student']}><MyCertificatesPage /></Allow>} />
        <Route path="/office/certificates" element={<Allow perm="certificates:read"><CertificatesPage /></Allow>} />
        <Route path="/office/exam-papers" element={<Allow perm="exams:read"><ExamPrintPage /></Allow>} />
        <Route path="/office/gate" element={<Allow perm="gate:read"><GatePage /></Allow>} />
        <Route path="/gate/scan" element={<Allow perm="gate:write" roles={['teacher', 'principal', 'chairman', 'director']}><GateScanner /></Allow>} />
        <Route path="/parent/gate-pass" element={<Allow roles={['parent']}><MyGatePasses /></Allow>} />
        <Route path="/student/gate-pass" element={<Allow roles={['student']}><MyGatePasses /></Allow>} />
        <Route path="/staff-attendance" element={<Allow perm="staff_checkin:approve"><StaffAttendanceBoard /></Allow>} />
        <Route path="/diary" element={<DiaryPage />} />
        <Route path="/admin/id-cards" element={<Allow perm="students:read"><IdCardsPrint /></Allow>} />
        <Route path="/students/:id/profile" element={<Allow perm="students:read"><StaffStudentProfile /></Allow>} />
        <Route path="/parent/profile" element={<Allow roles={['parent']}><MyChildProfile /></Allow>} />
        <Route path="/student/profile" element={<Allow roles={['student']}><MyChildProfile /></Allow>} />
        <Route path="/comms/teachers" element={<StaffMessages />} />
        <Route path="/comms/class-update" element={<ClassTeacherUpdate />} />
        <Route path="/notices" element={<MyNotices />} />
        <Route path="/calendar" element={<CalendarPage />} />
        <Route path="/leave" element={<LeavePage />} />
        <Route path="/payslips" element={<MyPayslips />} />

        {/* Super admin / IT */}
        <Route path="/admin" element={<Allow perm="settings:read"><AdminDashboard /></Allow>} />
        <Route path="/admin/logins" element={<Allow roles={['super_admin']}><LoginsPage /></Allow>} />
        <Route path="/admin/users" element={<Allow perm="users:read"><Users /></Allow>} />
        <Route path="/admin/pending" element={<Allow perm="users:write"><Pending /></Allow>} />
        <Route path="/admin/roles" element={<Allow perm="roles:read">{R('roles')}</Allow>} />
        <Route path="/admin/settings" element={<Allow perm="settings:read">{R('settings')}</Allow>} />
        <Route path="/admin/integrations" element={<Allow perm="settings:read"><Integrations /></Allow>} />
        <Route path="/admin/audit" element={<Allow perm="audit:read"><Audit /></Allow>} />
        <Route path="/admin/school" element={<Allow perm="settings:write"><SchoolProfile /></Allow>} />
        <Route path="/admin/website" element={<Allow perm="website:write"><GalleryManager /></Allow>} />
        <Route path="/gallery/manage" element={<GalleryManager />} />

        {/* Director */}
        <Route path="/director" element={<Allow perm="reports:read"><DirectorDashboard /></Allow>} />
        <Route path="/director/live" element={<Allow perm="gps:read"><FleetLive /></Allow>} />
        <Route path="/director/finance" element={<Allow perm="finance:read"><FinanceSummary /></Allow>} />
        <Route path="/director/finance/trend" element={<Allow perm="finance:read"><FinanceTrend /></Allow>} />
        <Route path="/reports" element={<Allow perm="reports:read"><Reports /></Allow>} />

        {/* Headmaster */}
        <Route path="/principal" element={<Allow perm="academics:read"><PrincipalDashboard /></Allow>} />
        <Route path="/principal/academics" element={<Allow perm="academics:read"><AcademicsSetup /></Allow>} />
        <Route path="/principal/teachers" element={<Allow perm="academics:read">{R('assignments')}</Allow>} />
        <Route path="/principal/workload" element={<Allow perm="academics:read"><Workload /></Allow>} />
        <Route path="/principal/timetable" element={<Allow perm="timetable:read"><TimetableGrid mode="section" /></Allow>} />
        <Route path="/principal/timetable/edit" element={<Allow perm="timetable:read">{R('timetable')}</Allow>} />
        <Route path="/principal/discipline" element={<Allow perm="discipline:read">{R('discipline')}</Allow>} />
        <Route path="/principal/events" element={<Allow perm="events:read">{R('events')}</Allow>} />
        <Route path="/attendance/overview" element={<Allow perm="attendance:read"><AttendanceOverview /></Allow>} />
        <Route path="/exams" element={<Allow perm="exams:read"><ExamControl /></Allow>} />
        <Route path="/homework/report" element={<Allow perm="homework:read"><HomeworkCompletion /></Allow>} />
        <Route path="/notices/manage" element={<Allow perm="notices:write">{R('notices')}</Allow>} />
        <Route path="/students" element={<Allow perm="students:read"><StudentsPage /></Allow>} />

        {/* Accounts */}
        <Route path="/accounts" element={<Allow perm="fees:read"><AccountsDashboard /></Allow>} />
        <Route path="/accounts/collect" element={<Allow perm="fees:write"><CollectPayment /></Allow>} />
        <Route path="/accounts/invoices" element={<Allow perm="fees:read">{R('invoices')}</Allow>} />
        <Route path="/accounts/generate" element={<Allow perm="fees:write"><GenerateInvoices /></Allow>} />
        <Route path="/accounts/payments" element={<Allow perm="fees:read">{R('payments')}</Allow>} />
        <Route path="/accounts/dues" element={<Allow perm="fees:read"><Dues /></Allow>} />
        <Route path="/accounts/upi" element={<Allow perm="fees:read"><UpiPayments /></Allow>} />
        <Route path="/accounts/refunds" element={<Allow perm="fees:read"><Refunds /></Allow>} />
        <Route path="/accounts/structures" element={<Allow perm="fees:read"><div className="space-y-8">{R('feeStructures')}{R('feeCategories')}</div></Allow>} />
        <Route path="/accounts/discount-requests" element={<Allow perm="discounts:write"><DiscountRequests /></Allow>} />
        <Route path="/accounts/concessions" element={<Allow perm="fees:read">{R('concessions')}</Allow>} />
        <Route path="/accounts/expenses" element={<Allow perm="finance:read">{R('expenses')}</Allow>} />
        <Route path="/accounts/income" element={<Allow perm="finance:read">{R('income')}</Allow>} />
        <Route path="/accounts/cashbook" element={<Allow perm="finance:read"><Cashbook /></Allow>} />
        <Route path="/accounts/payroll" element={<Allow perm="payroll:read"><Payroll /></Allow>} />
        <Route path="/hr/salary-hike" element={<Allow roles={['super_admin', 'chairman', 'director', 'principal', 'hr', 'accountant']}><SalaryHikePage /></Allow>} />
        <Route path="/accounts/salary" element={<Allow perm="payroll:read">{R('salary')}</Allow>} />

        {/* Admissions */}
        <Route path="/admissions" element={<Allow perm="admissions:read"><AdmissionsDashboard /></Allow>} />
        <Route path="/admissions/applications" element={<Allow perm="admissions:read"><AdmissionsApplications /></Allow>} />
        <Route path="/admissions/import" element={<Allow perm="students:write"><ImportStudents /></Allow>} />
        <Route path="/admissions/guardians" element={<Allow perm="guardians:read">{R('guardians')}</Allow>} />
        <Route path="/admissions/links" element={<Allow perm="guardians:read">{R('links')}</Allow>} />

        {/* Teacher */}
        <Route path="/teacher" element={<Allow roles={['teacher']}><TeacherDashboard /></Allow>} />
        <Route path="/teacher/attendance" element={<Allow roles={['teacher']} perm="attendance:write"><AttendanceRegister /></Allow>} />
        <Route path="/teacher/timetable" element={<Allow roles={['teacher']}><TimetableGrid mode="mine" /></Allow>} />
        <Route path="/teacher/homework" element={<Allow roles={['teacher']}><TeacherHomework /></Allow>} />
        <Route path="/teacher/marks" element={<Allow roles={['teacher']} perm="exams:write"><MarksEntry /></Allow>} />
        <Route path="/teacher/materials" element={<Allow roles={['teacher']} perm="homework:write"><Materials /></Allow>} />
        <Route path="/teacher/students" element={<Allow roles={['teacher']}><MyStudents /></Allow>} />

        {/* Student */}
        <Route path="/student" element={<Allow roles={['student']}><StudentHome /></Allow>} />
        <Route path="/student/timetable" element={<Allow roles={['student']}><ChildTimetable /></Allow>} />
        <Route path="/student/homework" element={<Allow roles={['student']}><ChildHomework /></Allow>} />
        <Route path="/student/materials" element={<Allow roles={['student']}><Materials readOnly /></Allow>} />
        <Route path="/student/results" element={<Allow roles={['student']}><ChildResults /></Allow>} />
        <Route path="/student/attendance" element={<Allow roles={['student']}><ChildAttendance /></Allow>} />
        <Route path="/student/fees" element={<Allow roles={['student']}><ChildFees /></Allow>} />
        <Route path="/student/library" element={<Allow roles={['student']}><ChildLibrary /></Allow>} />
        <Route path="/student/bus" element={<Allow roles={['student']}><ChildBus /></Allow>} />

        {/* Parent */}
        <Route path="/parent" element={<Allow roles={['parent']}><ParentHome /></Allow>} />
        <Route path="/parent/bus" element={<Allow roles={['parent']}><ChildBus /></Allow>} />
        <Route path="/parent/attendance" element={<Allow roles={['parent']}><ChildAttendance /></Allow>} />
        <Route path="/parent/results" element={<Allow roles={['parent']}><ChildResults /></Allow>} />
        <Route path="/parent/homework" element={<Allow roles={['parent']}><ChildHomework /></Allow>} />
        <Route path="/parent/fees" element={<Allow roles={['parent']}><ChildFees /></Allow>} />
        <Route path="/parent/timetable" element={<Allow roles={['parent']}><ChildTimetable /></Allow>} />
        <Route path="/parent/library" element={<Allow roles={['parent']}><ChildLibrary /></Allow>} />

        {/* Transport */}
        <Route path="/transport" element={<Allow perm="transport:read"><TransportDashboard /></Allow>} />
        <Route path="/transport/trips" element={<Allow perm="transport:read"><Trips /></Allow>} />
        <Route path="/transport/devices" element={<Allow perm="gps:read"><Devices /></Allow>} />
        <Route path="/transport/reports" element={<Allow perm="transport:read"><FleetReport /></Allow>} />
        <Route path="/transport/staff" element={<Allow perm="transport:write"><TransportStaff /></Allow>} />
        {(['vehicles', 'routes', 'stops', 'maintenance', 'fuel', 'geofences', 'alerts'] as const).map(k => <Route key={k} path={`/transport/${k}`} element={<Allow perm="transport:read">{R(k)}</Allow>} />)}
        <Route path="/transport/route-stops" element={<Allow perm="transport:read">{R('routeStops')}</Allow>} />
        <Route path="/transport/assignments" element={<Allow perm="transport:read">{R('transportAssign')}</Allow>} />
        <Route path="/driver" element={<Allow roles={['driver']}><DriverApp /></Allow>} />
        <Route path="/attendant" element={<Allow roles={['attendant']}><DriverApp attendant /></Allow>} />

        {/* Library, HR, inventory, nurse */}
        <Route path="/library" element={<Allow perm="library:read"><LibraryDesk /></Allow>} />
        <Route path="/library/books" element={<Allow perm="library:read">{R('books')}</Allow>} />
        <Route path="/library/search" element={<BookSearchPage />} />
        <Route path="/library/fines" element={<LibraryFinesPage />} />
        <Route path="/hr/staff" element={<Allow perm="staff:read"><StaffPage /></Allow>} />
        <Route path="/hr/import" element={<Allow perm="staff:write"><ImportStaff /></Allow>} />
        <Route path="/hr/attendance" element={<Allow perm="staff_attendance:write"><StaffAttendanceRegister /></Allow>} />
        <Route path="/hr/attendance-records" element={<Allow perm="staff_attendance:read">{R('staffAttendance')}</Allow>} />
        <Route path="/inventory" element={<Allow perm="inventory:read"><InventoryPage /></Allow>} />
        <Route path="/nurse" element={<Allow perm="medical:read"><NursePage /></Allow>} />
        <Route path="*" element={<div className="card"><Empty title="Page not found" /></div>} />
      </Route>
    </Routes>
    <SchoolBot />
  </>
  )
}

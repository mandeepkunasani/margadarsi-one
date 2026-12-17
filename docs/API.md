# Margadarsi One — API reference

530 operations across 384 paths. Interactive documentation with request/response schemas and a “Try it out” button is served by the running app at **/docs** (Swagger UI) and **/redoc**; the machine-readable schema is in `openapi.json`.

## Conventions

- **Auth:** `Authorization: Bearer <access_token>` from `POST /api/auth/login`. Access tokens last 30 minutes; rotate with `POST /api/auth/refresh`.
- **GPS devices** authenticate with `X-Device-Id` and `X-Device-Key` headers instead of a token.
- **Permissions** are checked on the server for every call (role permission + object-level checks: parent↔child, teacher↔class/subject, driver↔trip).
- **Lists** accept `q` (search), `page`, `page_size` (≤2000), `sort` (`-field` for descending), `include_archived`, and `field=value` / `field__gte` / `field__lte` filters, and return `{items,total,page,page_size}`.
- **Delete** archives (soft delete) and can be undone with `POST …/{id}/restore`; every create/update/archive is in `GET …/{id}/history`.
- **Exports:** `GET …/export?fmt=csv|xlsx|pdf` on every list resource; report endpoints accept `fmt=` too.
- **Dates** are ISO `YYYY-MM-DD` in the API and shown as DD-MM-YYYY in the app; times are Asia/Kolkata; money is INR.
- **Errors:** `{"detail": "message"}` with 400/401/403/404/409/422/429 status codes.
- **WebSocket:** `GET /ws?token=<access_token>` streams `location`, `trip`, `alert` and personal `notification` events, filtered per user (parents only receive their child’s route).

## academics

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/academics/calendar` | School calendar for any signed-in user |
| GET | `/api/academics/current` | Current academic year, grades and sections (any signed-in user) |
| GET | `/api/academics/grades` | List grades |
| POST | `/api/academics/grades` | Create grades |
| GET | `/api/academics/grades/export` | Export grades as CSV or Excel |
| DELETE | `/api/academics/grades/{item_id}` | Archive grades (soft delete, kept for records) |
| GET | `/api/academics/grades/{item_id}` | Get one grades |
| PATCH | `/api/academics/grades/{item_id}` | Update grades |
| GET | `/api/academics/grades/{item_id}/history` | Change history of a grades record |
| POST | `/api/academics/grades/{item_id}/restore` | Restore archived grades |
| GET | `/api/academics/sections` | List sections |
| POST | `/api/academics/sections` | Create sections |
| GET | `/api/academics/sections/export` | Export sections as CSV or Excel |
| DELETE | `/api/academics/sections/{item_id}` | Archive sections (soft delete, kept for records) |
| GET | `/api/academics/sections/{item_id}` | Get one sections |
| PATCH | `/api/academics/sections/{item_id}` | Update sections |
| GET | `/api/academics/sections/{item_id}/history` | Change history of a sections record |
| POST | `/api/academics/sections/{item_id}/restore` | Restore archived sections |
| GET | `/api/academics/subjects` | List subjects |
| POST | `/api/academics/subjects` | Create subjects |
| GET | `/api/academics/subjects/export` | Export subjects as CSV or Excel |
| DELETE | `/api/academics/subjects/{item_id}` | Archive subjects (soft delete, kept for records) |
| GET | `/api/academics/subjects/{item_id}` | Get one subjects |
| PATCH | `/api/academics/subjects/{item_id}` | Update subjects |
| GET | `/api/academics/subjects/{item_id}/history` | Change history of a subjects record |
| POST | `/api/academics/subjects/{item_id}/restore` | Restore archived subjects |
| GET | `/api/academics/teacher-assignments` | List teacher_assignments |
| POST | `/api/academics/teacher-assignments` | Create teacher_assignments |
| GET | `/api/academics/teacher-assignments/export` | Export teacher_assignments as CSV or Excel |
| DELETE | `/api/academics/teacher-assignments/{item_id}` | Archive teacher_assignments (soft delete, kept for records) |
| GET | `/api/academics/teacher-assignments/{item_id}` | Get one teacher_assignments |
| PATCH | `/api/academics/teacher-assignments/{item_id}` | Update teacher_assignments |
| GET | `/api/academics/teacher-assignments/{item_id}/history` | Change history of a teacher_assignments record |
| POST | `/api/academics/teacher-assignments/{item_id}/restore` | Restore archived teacher_assignments |
| GET | `/api/academics/timetable-grid` | Weekly timetable for a section or a teacher |
| POST | `/api/academics/timetable/check` | Check a proposed timetable slot for conflicts |
| GET | `/api/academics/workload` | Teacher workload: periods per week and classes |
| GET | `/api/academics/years` | List academic_years |
| POST | `/api/academics/years` | Create academic_years |
| GET | `/api/academics/years/export` | Export academic_years as CSV or Excel |
| DELETE | `/api/academics/years/{item_id}` | Archive academic_years (soft delete, kept for records) |
| GET | `/api/academics/years/{item_id}` | Get one academic_years |
| PATCH | `/api/academics/years/{item_id}` | Update academic_years |
| GET | `/api/academics/years/{item_id}/history` | Change history of a academic_years record |
| POST | `/api/academics/years/{item_id}/restore` | Restore archived academic_years |
| POST | `/api/academics/years/{year_id}/close` | Close an academic year (locks it; promote students first) |

## admin

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/admin/audit-logs` | Audit trail |
| GET | `/api/admin/integrations` | Status of every external integration (never faked) |
| POST | `/api/admin/invitations` | Issue a one-time activation code for a student or staff member |
| GET | `/api/admin/login-history` | Login History |
| GET | `/api/admin/pending` | Self-registered accounts waiting for approval |
| GET | `/api/admin/roles` | List roles |
| POST | `/api/admin/roles` | Create roles |
| GET | `/api/admin/roles/export` | Export roles as CSV or Excel |
| DELETE | `/api/admin/roles/{item_id}` | Archive roles (soft delete, kept for records) |
| GET | `/api/admin/roles/{item_id}` | Get one roles |
| PATCH | `/api/admin/roles/{item_id}` | Update roles |
| GET | `/api/admin/roles/{item_id}/history` | Change history of a roles record |
| POST | `/api/admin/roles/{item_id}/restore` | Restore archived roles |
| GET | `/api/admin/school-profile` | Get Profile |
| PUT | `/api/admin/school-profile` | Put Profile |
| GET | `/api/admin/settings` | List system_settings |
| POST | `/api/admin/settings` | Create system_settings |
| GET | `/api/admin/settings/export` | Export system_settings as CSV or Excel |
| DELETE | `/api/admin/settings/{item_id}` | Archive system_settings (soft delete, kept for records) |
| GET | `/api/admin/settings/{item_id}` | Get one system_settings |
| PATCH | `/api/admin/settings/{item_id}` | Update system_settings |
| GET | `/api/admin/settings/{item_id}/history` | Change history of a system_settings record |
| POST | `/api/admin/settings/{item_id}/restore` | Restore archived system_settings |
| GET | `/api/admin/users` | List users with search, role and status filters |
| POST | `/api/admin/users` | Create an account directly (admin-provisioned, active immediately) |
| PATCH | `/api/admin/users/{user_id}` | Update User |
| POST | `/api/admin/users/{user_id}/activate` | Reactivate |
| POST | `/api/admin/users/{user_id}/approve` | Approve a pending registration and assign its role |
| POST | `/api/admin/users/{user_id}/deactivate` | Deactivate account and revoke every session |
| POST | `/api/admin/users/{user_id}/reject` | Reject |
| POST | `/api/admin/users/{user_id}/reset-password` | Admin Reset Password |
| POST | `/api/admin/users/{user_id}/revoke-sessions` | Revoke Sessions |

## admissions

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/admissions/applications` | List admission_applications |
| POST | `/api/admissions/applications` | Create admission_applications |
| GET | `/api/admissions/applications/export` | Export admission_applications as CSV or Excel |
| POST | `/api/admissions/applications/{app_id}/admit` | Convert an approved application into a student + guardian |
| DELETE | `/api/admissions/applications/{item_id}` | Archive admission_applications (soft delete, kept for records) |
| GET | `/api/admissions/applications/{item_id}` | Get one admission_applications |
| PATCH | `/api/admissions/applications/{item_id}` | Update admission_applications |
| GET | `/api/admissions/applications/{item_id}/history` | Change history of a admission_applications record |
| POST | `/api/admissions/applications/{item_id}/restore` | Restore archived admission_applications |

## attendance

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/attendance/daily-overview` | School-wide attendance for a day, by section |
| POST | `/api/attendance/mark` | Mark (or correct) attendance in bulk; corrections require a reason and are audited |
| GET | `/api/attendance/register` | Attendance register for a section on a date (teachers: assigned sections only) |
| POST | `/api/attendance/staff/mark` | Mark daily staff attendance in bulk |
| GET | `/api/attendance/staff/register` | Staff Register |
| GET | `/api/attendance/student/{student_id}` | Attendance history + summary for one student |
| GET | `/api/attendance/summary` | Monthly summary per section or grade (from actual records) |

## auth

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/activate` | Activate a student or staff account using a school-issued invitation code |
| POST | `/api/auth/change-password` | Change Password |
| POST | `/api/auth/forgot-password` | Send a reset code by email or SMS |
| POST | `/api/auth/login` | Log in with username / email / phone and password |
| POST | `/api/auth/logout` | Revoke a refresh token |
| POST | `/api/auth/logout-all` | Sign out of every device |
| GET | `/api/auth/me` | Current user, roles, permissions and home dashboard |
| PATCH | `/api/auth/me` | Update own profile details and preferences |
| POST | `/api/auth/mfa/disable` | Mfa Disable |
| POST | `/api/auth/mfa/enable` | Mfa Enable |
| POST | `/api/auth/mfa/setup` | Generate a TOTP secret for an authenticator app |
| POST | `/api/auth/refresh` | Exchange a refresh token for new tokens (rotation) |
| POST | `/api/auth/register/parent` | Parent self-registration verified with admission number + guardian code |
| POST | `/api/auth/register/staff` | Teacher/staff/driver/attendant sign-up — stays pending until approved |
| POST | `/api/auth/reset-password` | Reset |

## communication

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/comms/contacts` | People the signed-in user may message |
| GET | `/api/comms/delivery-log` | Delivery status of notifications across channels |
| GET | `/api/comms/my-notices` | Notices addressed to the signed-in user |
| POST | `/api/comms/notices/{nid}/attachment` | Notice Attachment |
| POST | `/api/comms/notices/{nid}/read` | Read receipt |
| POST | `/api/comms/notices/{nid}/send` | Push a notice to its audience as notifications (emergency notices also go by SMS/WhatsApp) |
| GET | `/api/comms/notifications` | My Notifications |
| POST | `/api/comms/notifications/read-all` | Read All |
| POST | `/api/comms/notifications/{nid}/read` | Read One |
| GET | `/api/comms/threads` | Threads |
| POST | `/api/comms/threads` | Start a parent–teacher conversation |
| GET | `/api/comms/threads/{mid}` | Thread |
| POST | `/api/comms/threads/{mid}/reply` | Reply |

## dashboards

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/dashboard/accounts` | Accounts dashboard |
| GET | `/api/dashboard/admin` | Super Administrator dashboard |
| GET | `/api/dashboard/admissions` | Admissions Dash |
| GET | `/api/dashboard/child/{student_id}` | One child's overview (parent of that child, the student, or staff) |
| GET | `/api/dashboard/director` | Founder / Director executive dashboard |
| GET | `/api/dashboard/parent` | Parent dashboard: verified children only |
| GET | `/api/dashboard/principal` | Headmaster dashboard |
| GET | `/api/dashboard/student` | Student dashboard (own records only) |
| GET | `/api/dashboard/teacher` | Teacher dashboard: own classes, today's periods, pending work |
| GET | `/api/dashboard/teacher/students` | Students in the teacher's assigned sections |
| GET | `/api/dashboard/transport` | Transport manager dashboard |

## discipline

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/discipline` | List discipline_records |
| POST | `/api/discipline` | Create discipline_records |
| GET | `/api/discipline/export` | Export discipline_records as CSV or Excel |
| DELETE | `/api/discipline/{item_id}` | Archive discipline_records (soft delete, kept for records) |
| GET | `/api/discipline/{item_id}` | Get one discipline_records |
| PATCH | `/api/discipline/{item_id}` | Update discipline_records |
| GET | `/api/discipline/{item_id}/history` | Change history of a discipline_records record |
| POST | `/api/discipline/{item_id}/restore` | Restore archived discipline_records |

## events

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/academics/events` | List events |
| POST | `/api/academics/events` | Create events |
| GET | `/api/academics/events/export` | Export events as CSV or Excel |
| DELETE | `/api/academics/events/{item_id}` | Archive events (soft delete, kept for records) |
| GET | `/api/academics/events/{item_id}` | Get one events |
| PATCH | `/api/academics/events/{item_id}` | Update events |
| GET | `/api/academics/events/{item_id}/history` | Change history of a events record |
| POST | `/api/academics/events/{item_id}/restore` | Restore archived events |

## exams

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/exams/analysis` | Subject-wise and class-wise performance for an exam |
| GET | `/api/exams/assessments` | List assessments |
| POST | `/api/exams/assessments` | Create assessments |
| GET | `/api/exams/assessments/export` | Export assessments as CSV or Excel |
| POST | `/api/exams/assessments/{aid}/approve-marks` | Headmaster approves and locks all marks for an exam |
| POST | `/api/exams/assessments/{aid}/generate` | Compute report cards from saved marks |
| POST | `/api/exams/assessments/{aid}/publish` | Publish report cards to students and parents (marks must be approved) |
| POST | `/api/exams/assessments/{aid}/unpublish` | Unpublish |
| DELETE | `/api/exams/assessments/{item_id}` | Archive assessments (soft delete, kept for records) |
| GET | `/api/exams/assessments/{item_id}` | Get one assessments |
| PATCH | `/api/exams/assessments/{item_id}` | Update assessments |
| GET | `/api/exams/assessments/{item_id}/history` | Change history of a assessments record |
| POST | `/api/exams/assessments/{item_id}/restore` | Restore archived assessments |
| GET | `/api/exams/corrections` | List Corrections |
| POST | `/api/exams/corrections` | Request a correction to locked marks |
| POST | `/api/exams/corrections/{cid}/decide` | Headmaster approves/rejects a marks correction (report cards recompute) |
| GET | `/api/exams/grade-scales` | List grade_scales |
| POST | `/api/exams/grade-scales` | Create grade_scales |
| GET | `/api/exams/grade-scales/export` | Export grade_scales as CSV or Excel |
| DELETE | `/api/exams/grade-scales/{item_id}` | Archive grade_scales (soft delete, kept for records) |
| GET | `/api/exams/grade-scales/{item_id}` | Get one grade_scales |
| PATCH | `/api/exams/grade-scales/{item_id}` | Update grade_scales |
| GET | `/api/exams/grade-scales/{item_id}/history` | Change history of a grade_scales record |
| POST | `/api/exams/grade-scales/{item_id}/restore` | Restore archived grade_scales |
| POST | `/api/exams/marks` | Save marks for a class & subject (teachers: only assigned subjects) |
| GET | `/api/exams/marks-sheet` | Marks entry sheet for one exam, class and subject |
| POST | `/api/exams/marks/import` | Bulk import marks from CSV: admission_number, marks_obtained, is_absent, remarks |
| GET | `/api/exams/report-cards` | Report cards for staff (all) or for a student (published only for parents/students) |
| GET | `/api/exams/report-cards/{rid}/pdf` | Card Pdf |
| PATCH | `/api/exams/report-cards/{rid}/remarks` | Remarks |
| GET | `/api/exams/schedules` | List exam_schedules |
| POST | `/api/exams/schedules` | Create exam_schedules |
| GET | `/api/exams/schedules/export` | Export exam_schedules as CSV or Excel |
| DELETE | `/api/exams/schedules/{item_id}` | Archive exam_schedules (soft delete, kept for records) |
| GET | `/api/exams/schedules/{item_id}` | Get one exam_schedules |
| PATCH | `/api/exams/schedules/{item_id}` | Update exam_schedules |
| GET | `/api/exams/schedules/{item_id}/history` | Change history of a exam_schedules record |
| POST | `/api/exams/schedules/{item_id}/restore` | Restore archived exam_schedules |

## fees

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/fees/cashbook` | Cashbook: receipts, other income, expenses, refunds with running balance |
| GET | `/api/fees/categories` | List fee_categories |
| POST | `/api/fees/categories` | Create fee_categories |
| GET | `/api/fees/categories/export` | Export fee_categories as CSV or Excel |
| DELETE | `/api/fees/categories/{item_id}` | Archive fee_categories (soft delete, kept for records) |
| GET | `/api/fees/categories/{item_id}` | Get one fee_categories |
| PATCH | `/api/fees/categories/{item_id}` | Update fee_categories |
| GET | `/api/fees/categories/{item_id}/history` | Change history of a fee_categories record |
| POST | `/api/fees/categories/{item_id}/restore` | Restore archived fee_categories |
| GET | `/api/fees/collections` | Collections by day or month with method split (successful payments only) |
| GET | `/api/fees/concessions` | List concessions |
| POST | `/api/fees/concessions` | Create concessions |
| GET | `/api/fees/concessions/export` | Export concessions as CSV or Excel |
| DELETE | `/api/fees/concessions/{item_id}` | Archive concessions (soft delete, kept for records) |
| GET | `/api/fees/concessions/{item_id}` | Get one concessions |
| PATCH | `/api/fees/concessions/{item_id}` | Update concessions |
| GET | `/api/fees/concessions/{item_id}/history` | Change history of a concessions record |
| POST | `/api/fees/concessions/{item_id}/restore` | Restore archived concessions |
| GET | `/api/fees/dues` | Outstanding dues per student |
| GET | `/api/fees/income-expenditure` | Monthly income vs expenditure |
| GET | `/api/fees/invoices` | List fee_invoices |
| POST | `/api/fees/invoices` | Create fee_invoices |
| GET | `/api/fees/invoices/export` | Export fee_invoices as CSV or Excel |
| POST | `/api/fees/invoices/generate` | Generate invoices from fee structures (applies concessions; skips duplicates) |
| POST | `/api/fees/invoices/manual` | Create a one-off invoice for a student |
| POST | `/api/fees/invoices/{iid}/cancel` | Cancel Invoice |
| DELETE | `/api/fees/invoices/{item_id}` | Archive fee_invoices (soft delete, kept for records) |
| GET | `/api/fees/invoices/{item_id}` | Get one fee_invoices |
| PATCH | `/api/fees/invoices/{item_id}` | Update fee_invoices |
| GET | `/api/fees/invoices/{item_id}/history` | Change history of a fee_invoices record |
| POST | `/api/fees/invoices/{item_id}/restore` | Restore archived fee_invoices |
| POST | `/api/fees/late-fees/apply` | Apply the late-fee rule to overdue invoices |
| POST | `/api/fees/online/order` | Create a gateway order (parent or staff). Payment stays pending until the webhook verifies it. |
| GET | `/api/fees/online/status` | Whether online payment is available |
| POST | `/api/fees/online/webhook` | Razorpay webhook (HMAC-SHA256 verified). The only path that marks online payments successful. |
| GET | `/api/fees/payments` | List payments |
| POST | `/api/fees/payments` | Create payments |
| GET | `/api/fees/payments/export` | Export payments as CSV or Excel |
| POST | `/api/fees/payments/record` | Record a counter payment (cash/UPI/bank/card/cheque) → allocation + receipt |
| DELETE | `/api/fees/payments/{item_id}` | Archive payments (soft delete, kept for records) |
| GET | `/api/fees/payments/{item_id}` | Get one payments |
| PATCH | `/api/fees/payments/{item_id}` | Update payments |
| GET | `/api/fees/payments/{item_id}/history` | Change history of a payments record |
| POST | `/api/fees/payments/{item_id}/restore` | Restore archived payments |
| POST | `/api/fees/payments/{pid}/reconcile` | Mark a payment as matched with the bank statement |
| GET | `/api/fees/plans` | List fee_plans |
| POST | `/api/fees/plans` | Create fee_plans |
| GET | `/api/fees/plans/export` | Export fee_plans as CSV or Excel |
| DELETE | `/api/fees/plans/{item_id}` | Archive fee_plans (soft delete, kept for records) |
| GET | `/api/fees/plans/{item_id}` | Get one fee_plans |
| PATCH | `/api/fees/plans/{item_id}` | Update fee_plans |
| GET | `/api/fees/plans/{item_id}/history` | Change history of a fee_plans record |
| POST | `/api/fees/plans/{item_id}/restore` | Restore archived fee_plans |
| GET | `/api/fees/receipts/{rid}/pdf` | Receipt |
| GET | `/api/fees/refunds` | List Refunds |
| POST | `/api/fees/refunds` | Request a refund |
| POST | `/api/fees/refunds/{rid}/decide` | Approve & mark paid (reverses allocations) or reject a refund |
| POST | `/api/fees/reminders` | Send due reminders to parents of students with outstanding fees |
| GET | `/api/fees/structures` | List fee_structures |
| POST | `/api/fees/structures` | Create fee_structures |
| GET | `/api/fees/structures/export` | Export fee_structures as CSV or Excel |
| DELETE | `/api/fees/structures/{item_id}` | Archive fee_structures (soft delete, kept for records) |
| GET | `/api/fees/structures/{item_id}` | Get one fee_structures |
| PATCH | `/api/fees/structures/{item_id}` | Update fee_structures |
| GET | `/api/fees/structures/{item_id}/history` | Change history of a fee_structures record |
| POST | `/api/fees/structures/{item_id}/restore` | Restore archived fee_structures |
| GET | `/api/fees/student/{student_id}` | Fee account of one student (parents: own children only) |

## files

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/files/download` | Download a stored file through a short-lived signed URL |

## finance

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/finance/expenses` | List expenses |
| POST | `/api/finance/expenses` | Create expenses |
| GET | `/api/finance/expenses/export` | Export expenses as CSV or Excel |
| DELETE | `/api/finance/expenses/{item_id}` | Archive expenses (soft delete, kept for records) |
| GET | `/api/finance/expenses/{item_id}` | Get one expenses |
| PATCH | `/api/finance/expenses/{item_id}` | Update expenses |
| GET | `/api/finance/expenses/{item_id}/history` | Change history of a expenses record |
| POST | `/api/finance/expenses/{item_id}/restore` | Restore archived expenses |
| GET | `/api/finance/income` | List other_income |
| POST | `/api/finance/income` | Create other_income |
| GET | `/api/finance/income/export` | Export other_income as CSV or Excel |
| DELETE | `/api/finance/income/{item_id}` | Archive other_income (soft delete, kept for records) |
| GET | `/api/finance/income/{item_id}` | Get one other_income |
| PATCH | `/api/finance/income/{item_id}` | Update other_income |
| GET | `/api/finance/income/{item_id}/history` | Change history of a other_income record |
| POST | `/api/finance/income/{item_id}/restore` | Restore archived other_income |

## guardians

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/students/guardians` | List guardians |
| POST | `/api/students/guardians` | Create guardians |
| GET | `/api/students/guardians/export` | Export guardians as CSV or Excel |
| DELETE | `/api/students/guardians/{item_id}` | Archive guardians (soft delete, kept for records) |
| GET | `/api/students/guardians/{item_id}` | Get one guardians |
| PATCH | `/api/students/guardians/{item_id}` | Update guardians |
| GET | `/api/students/guardians/{item_id}/history` | Change history of a guardians record |
| POST | `/api/students/guardians/{item_id}/restore` | Restore archived guardians |
| GET | `/api/students/links` | List student_guardian_relationships |
| POST | `/api/students/links` | Create student_guardian_relationships |
| GET | `/api/students/links/export` | Export student_guardian_relationships as CSV or Excel |
| DELETE | `/api/students/links/{item_id}` | Archive student_guardian_relationships (soft delete, kept for records) |
| GET | `/api/students/links/{item_id}` | Get one student_guardian_relationships |
| PATCH | `/api/students/links/{item_id}` | Update student_guardian_relationships |
| GET | `/api/students/links/{item_id}/history` | Change history of a student_guardian_relationships record |
| POST | `/api/students/links/{item_id}/restore` | Restore archived student_guardian_relationships |

## homework

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/homework` | Homework visible to you (teacher: own classes; student: own class; parent: children's classes) |
| POST | `/api/homework` | Create homework (teachers: only for assigned class+subject) |
| GET | `/api/homework/materials` | List Materials |
| POST | `/api/homework/materials` | Upload study material (file and/or link) |
| DELETE | `/api/homework/materials/{mid}` | Del Material |
| GET | `/api/homework/report/completion` | Homework completion by section |
| POST | `/api/homework/submissions/{sid}/review` | Teacher reviews a submission (marks + feedback, or return for resubmission) |
| POST | `/api/homework/{hid}/attachments` | Add Attachment |
| GET | `/api/homework/{hid}/submissions` | Submissions |
| POST | `/api/homework/{hid}/submit` | Student submits (or resubmits) homework with text and/or a file |

## hr

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/hr/my-payslips` | Payslips of the signed-in staff member |
| GET | `/api/hr/payroll/items/{iid}/payslip.pdf` | Payslip |
| GET | `/api/hr/payroll/runs` | List Runs |
| POST | `/api/hr/payroll/runs` | Generate (or regenerate a draft) payroll run from salary structures + staff attendance |
| GET | `/api/hr/payroll/runs/{rid}` | Get Run |
| POST | `/api/hr/payroll/runs/{rid}/approve` | Approve Run |
| POST | `/api/hr/payroll/runs/{rid}/mark-paid` | Record salary disbursement |
| GET | `/api/hr/salary-history/{sid}` | Salary History |
| GET | `/api/hr/salary-structures` | List salary_structures |
| POST | `/api/hr/salary-structures` | Create salary_structures |
| GET | `/api/hr/salary-structures/export` | Export salary_structures as CSV or Excel |
| DELETE | `/api/hr/salary-structures/{item_id}` | Archive salary_structures (soft delete, kept for records) |
| GET | `/api/hr/salary-structures/{item_id}` | Get one salary_structures |
| PATCH | `/api/hr/salary-structures/{item_id}` | Update salary_structures |
| GET | `/api/hr/salary-structures/{item_id}/history` | Change history of a salary_structures record |
| POST | `/api/hr/salary-structures/{item_id}/restore` | Restore archived salary_structures |
| GET | `/api/hr/staff` | List staff |
| POST | `/api/hr/staff` | Create staff |
| GET | `/api/hr/staff/export` | Export staff as CSV or Excel |
| DELETE | `/api/hr/staff/{item_id}` | Archive staff (soft delete, kept for records) |
| GET | `/api/hr/staff/{item_id}` | Get one staff |
| PATCH | `/api/hr/staff/{item_id}` | Update staff |
| GET | `/api/hr/staff/{item_id}/history` | Change history of a staff record |
| POST | `/api/hr/staff/{item_id}/restore` | Restore archived staff |
| GET | `/api/hr/staff/{sid}/documents` | Staff Docs |
| POST | `/api/hr/staff/{sid}/documents/upload` | Staff Doc Upload |

## inventory

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/inventory/asset-maintenance` | List asset_maintenance |
| POST | `/api/inventory/asset-maintenance` | Create asset_maintenance |
| GET | `/api/inventory/asset-maintenance/export` | Export asset_maintenance as CSV or Excel |
| DELETE | `/api/inventory/asset-maintenance/{item_id}` | Archive asset_maintenance (soft delete, kept for records) |
| GET | `/api/inventory/asset-maintenance/{item_id}` | Get one asset_maintenance |
| PATCH | `/api/inventory/asset-maintenance/{item_id}` | Update asset_maintenance |
| GET | `/api/inventory/asset-maintenance/{item_id}/history` | Change history of a asset_maintenance record |
| POST | `/api/inventory/asset-maintenance/{item_id}/restore` | Restore archived asset_maintenance |
| GET | `/api/inventory/items` | List inventory_items |
| POST | `/api/inventory/items` | Create inventory_items |
| GET | `/api/inventory/items/export` | Export inventory_items as CSV or Excel |
| DELETE | `/api/inventory/items/{item_id}` | Archive inventory_items (soft delete, kept for records) |
| GET | `/api/inventory/items/{item_id}` | Get one inventory_items |
| PATCH | `/api/inventory/items/{item_id}` | Update inventory_items |
| GET | `/api/inventory/items/{item_id}/history` | Change history of a inventory_items record |
| POST | `/api/inventory/items/{item_id}/restore` | Restore archived inventory_items |
| GET | `/api/inventory/low-stock` | Low Stock |
| GET | `/api/inventory/movements` | Movements |
| POST | `/api/inventory/movements` | Stock in / out / adjustment (keeps item quantity in step) |
| GET | `/api/inventory/suppliers` | List suppliers |
| POST | `/api/inventory/suppliers` | Create suppliers |
| GET | `/api/inventory/suppliers/export` | Export suppliers as CSV or Excel |
| DELETE | `/api/inventory/suppliers/{item_id}` | Archive suppliers (soft delete, kept for records) |
| GET | `/api/inventory/suppliers/{item_id}` | Get one suppliers |
| PATCH | `/api/inventory/suppliers/{item_id}` | Update suppliers |
| GET | `/api/inventory/suppliers/{item_id}/history` | Change history of a suppliers record |
| POST | `/api/inventory/suppliers/{item_id}/restore` | Restore archived suppliers |

## leave

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/leave` | Leave requests visible to you |
| POST | `/api/leave` | Apply for leave: parents for their child, staff for themselves |
| POST | `/api/leave/{leave_id}/decide` | Approve or reject leave (headmaster/HR; class teacher for own students) |

## library

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/library/books` | List books |
| POST | `/api/library/books` | Create books |
| GET | `/api/library/books/export` | Export books as CSV or Excel |
| DELETE | `/api/library/books/{item_id}` | Archive books (soft delete, kept for records) |
| GET | `/api/library/books/{item_id}` | Get one books |
| PATCH | `/api/library/books/{item_id}` | Update books |
| GET | `/api/library/books/{item_id}/history` | Change history of a books record |
| POST | `/api/library/books/{item_id}/restore` | Restore archived books |
| POST | `/api/library/issue` | Issue |
| GET | `/api/library/loans` | Loans |
| POST | `/api/library/loans/{lid}/fine-paid` | Fine Paid |
| POST | `/api/library/loans/{lid}/renew` | Renew |
| POST | `/api/library/loans/{lid}/return` | Return Book |
| GET | `/api/library/summary` | Lib Summary |

## notices

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/comms/notices` | List school_notices |
| POST | `/api/comms/notices` | Create school_notices |
| GET | `/api/comms/notices/export` | Export school_notices as CSV or Excel |
| DELETE | `/api/comms/notices/{item_id}` | Archive school_notices (soft delete, kept for records) |
| GET | `/api/comms/notices/{item_id}` | Get one school_notices |
| PATCH | `/api/comms/notices/{item_id}` | Update school_notices |
| GET | `/api/comms/notices/{item_id}/history` | Change history of a school_notices record |
| POST | `/api/comms/notices/{item_id}/restore` | Restore archived school_notices |

## public website

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/public/admissions` | Online admission enquiry / application |
| POST | `/api/public/admissions/status` | Check application status (application number + registered phone) |
| GET | `/api/public/site` | Site |

## reports

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/reports/attendance` | Attendance report by section over a date range |
| GET | `/api/reports/exam-results` | Exam results by student |
| GET | `/api/reports/payroll` | Payroll summary by month |
| GET | `/api/reports/strength` | Student strength by grade/section and gender |
| GET | `/api/reports/teacher-workload` | Teacher Workload |

## staff_attendance

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/attendance/staff` | List staff_attendance |
| POST | `/api/attendance/staff` | Create staff_attendance |
| GET | `/api/attendance/staff/export` | Export staff_attendance as CSV or Excel |
| DELETE | `/api/attendance/staff/{item_id}` | Archive staff_attendance (soft delete, kept for records) |
| GET | `/api/attendance/staff/{item_id}` | Get one staff_attendance |
| PATCH | `/api/attendance/staff/{item_id}` | Update staff_attendance |
| GET | `/api/attendance/staff/{item_id}/history` | Change history of a staff_attendance record |
| POST | `/api/attendance/staff/{item_id}/restore` | Restore archived staff_attendance |

## students

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/students/documents/{doc_id}/verify` | Verify Doc |
| GET | `/api/students/id-cards.pdf` | ID cards for a section or chosen students |
| POST | `/api/students/import` | Bulk import students + guardians from CSV or Excel (all-or-nothing, with row errors) |
| GET | `/api/students/import/template` | CSV template for bulk student import |
| POST | `/api/students/lifecycle` | Promote, transfer, withdraw or move students (bulk); every change goes to history |
| GET | `/api/students/records` | List students |
| POST | `/api/students/records` | Create students |
| GET | `/api/students/records/export` | Export students as CSV or Excel |
| DELETE | `/api/students/records/{item_id}` | Archive students (soft delete, kept for records) |
| GET | `/api/students/records/{item_id}` | Get one students |
| PATCH | `/api/students/records/{item_id}` | Update students |
| GET | `/api/students/records/{item_id}/history` | Change history of a students record |
| POST | `/api/students/records/{item_id}/restore` | Restore archived students |
| POST | `/api/students/{section_id}/assign-rolls` | Assign roll numbers alphabetically within a section |
| GET | `/api/students/{student_id}/admission-form.pdf` | Admission Form |
| GET | `/api/students/{student_id}/documents` | List Docs |
| POST | `/api/students/{student_id}/documents` | Upload a student document |
| POST | `/api/students/{student_id}/guardians` | Link a guardian to a student (verified when created by school staff) |
| GET | `/api/students/{student_id}/history` | Student lifecycle history |
| GET | `/api/students/{student_id}/medical` | Restricted medical / emergency notes (access is logged) |
| PUT | `/api/students/{student_id}/medical` | Set Medical |
| GET | `/api/students/{student_id}/profile` | Full student profile (any authorised viewer: staff, own parent, self, own teacher) |

## system

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health |

## timetable

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/academics/periods` | List periods |
| POST | `/api/academics/periods` | Create periods |
| GET | `/api/academics/periods/export` | Export periods as CSV or Excel |
| DELETE | `/api/academics/periods/{item_id}` | Archive periods (soft delete, kept for records) |
| GET | `/api/academics/periods/{item_id}` | Get one periods |
| PATCH | `/api/academics/periods/{item_id}` | Update periods |
| GET | `/api/academics/periods/{item_id}/history` | Change history of a periods record |
| POST | `/api/academics/periods/{item_id}/restore` | Restore archived periods |
| GET | `/api/academics/timetable` | List timetables |
| POST | `/api/academics/timetable` | Create timetables |
| GET | `/api/academics/timetable/export` | Export timetables as CSV or Excel |
| DELETE | `/api/academics/timetable/{item_id}` | Archive timetables (soft delete, kept for records) |
| GET | `/api/academics/timetable/{item_id}` | Get one timetables |
| PATCH | `/api/academics/timetable/{item_id}` | Update timetables |
| GET | `/api/academics/timetable/{item_id}/history` | Change history of a timetables record |
| POST | `/api/academics/timetable/{item_id}/restore` | Restore archived timetables |

## transport

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/transport/alerts` | List transport_alerts |
| POST | `/api/transport/alerts` | Create transport_alerts |
| GET | `/api/transport/alerts/export` | Export transport_alerts as CSV or Excel |
| POST | `/api/transport/alerts/{aid}/status` | Alert Status |
| DELETE | `/api/transport/alerts/{item_id}` | Archive transport_alerts (soft delete, kept for records) |
| GET | `/api/transport/alerts/{item_id}` | Get one transport_alerts |
| PATCH | `/api/transport/alerts/{item_id}` | Update transport_alerts |
| GET | `/api/transport/alerts/{item_id}/history` | Change history of a transport_alerts record |
| POST | `/api/transport/alerts/{item_id}/restore` | Restore archived transport_alerts |
| GET | `/api/transport/assignments` | List student_transport_assignments |
| POST | `/api/transport/assignments` | Create student_transport_assignments |
| GET | `/api/transport/assignments/export` | Export student_transport_assignments as CSV or Excel |
| DELETE | `/api/transport/assignments/{item_id}` | Archive student_transport_assignments (soft delete, kept for records) |
| GET | `/api/transport/assignments/{item_id}` | Get one student_transport_assignments |
| PATCH | `/api/transport/assignments/{item_id}` | Update student_transport_assignments |
| GET | `/api/transport/assignments/{item_id}/history` | Change history of a student_transport_assignments record |
| POST | `/api/transport/assignments/{item_id}/restore` | Restore archived student_transport_assignments |
| GET | `/api/transport/compliance` | Vehicle documents and driver licences expiring within N days |
| GET | `/api/transport/devices` | List Devices |
| POST | `/api/transport/devices` | Register a GPS tracker; the API key is shown ONCE — configure it in the device |
| PATCH | `/api/transport/devices/{did}` | Update Device |
| POST | `/api/transport/devices/{did}/rotate-key` | Rotate |
| GET | `/api/transport/driver/today` | Driver / attendant: today's assigned trips |
| GET | `/api/transport/fuel` | List fuel_records |
| POST | `/api/transport/fuel` | Create fuel_records |
| GET | `/api/transport/fuel/export` | Export fuel_records as CSV or Excel |
| DELETE | `/api/transport/fuel/{item_id}` | Archive fuel_records (soft delete, kept for records) |
| GET | `/api/transport/fuel/{item_id}` | Get one fuel_records |
| PATCH | `/api/transport/fuel/{item_id}` | Update fuel_records |
| GET | `/api/transport/fuel/{item_id}/history` | Change history of a fuel_records record |
| POST | `/api/transport/fuel/{item_id}/restore` | Restore archived fuel_records |
| GET | `/api/transport/geofences` | List geofences |
| POST | `/api/transport/geofences` | Create geofences |
| GET | `/api/transport/geofences/export` | Export geofences as CSV or Excel |
| DELETE | `/api/transport/geofences/{item_id}` | Archive geofences (soft delete, kept for records) |
| GET | `/api/transport/geofences/{item_id}` | Get one geofences |
| PATCH | `/api/transport/geofences/{item_id}` | Update geofences |
| GET | `/api/transport/geofences/{item_id}/history` | Change history of a geofences record |
| POST | `/api/transport/geofences/{item_id}/restore` | Restore archived geofences |
| POST | `/api/transport/gps/ingest` | Ingest GPS points from a registered tracker (X-Device-Id/X-Device-Key) or the driver's app (Bearer token + trip_id) |
| GET | `/api/transport/live` | Live fleet (all active buses) — super admin, director, transport manager |
| GET | `/api/transport/maintenance` | List vehicle_maintenance |
| POST | `/api/transport/maintenance` | Create vehicle_maintenance |
| GET | `/api/transport/maintenance/export` | Export vehicle_maintenance as CSV or Excel |
| DELETE | `/api/transport/maintenance/{item_id}` | Archive vehicle_maintenance (soft delete, kept for records) |
| GET | `/api/transport/maintenance/{item_id}` | Get one vehicle_maintenance |
| PATCH | `/api/transport/maintenance/{item_id}` | Update vehicle_maintenance |
| GET | `/api/transport/maintenance/{item_id}/history` | Change history of a vehicle_maintenance record |
| POST | `/api/transport/maintenance/{item_id}/restore` | Restore archived vehicle_maintenance |
| GET | `/api/transport/my-bus` | Parent/student: ONLY the bus assigned to their child; live position only while that trip is active |
| GET | `/api/transport/reports/fleet` | Fleet utilisation, trips, distance and GPS availability (from recorded data) |
| GET | `/api/transport/route-stops` | List route_stops |
| POST | `/api/transport/route-stops` | Create route_stops |
| GET | `/api/transport/route-stops/export` | Export route_stops as CSV or Excel |
| DELETE | `/api/transport/route-stops/{item_id}` | Archive route_stops (soft delete, kept for records) |
| GET | `/api/transport/route-stops/{item_id}` | Get one route_stops |
| PATCH | `/api/transport/route-stops/{item_id}` | Update route_stops |
| GET | `/api/transport/route-stops/{item_id}/history` | Change history of a route_stops record |
| POST | `/api/transport/route-stops/{item_id}/restore` | Restore archived route_stops |
| GET | `/api/transport/routes` | List transport_routes |
| POST | `/api/transport/routes` | Create transport_routes |
| GET | `/api/transport/routes/export` | Export transport_routes as CSV or Excel |
| DELETE | `/api/transport/routes/{item_id}` | Archive transport_routes (soft delete, kept for records) |
| GET | `/api/transport/routes/{item_id}` | Get one transport_routes |
| PATCH | `/api/transport/routes/{item_id}` | Update transport_routes |
| GET | `/api/transport/routes/{item_id}/history` | Change history of a transport_routes record |
| POST | `/api/transport/routes/{item_id}/restore` | Restore archived transport_routes |
| GET | `/api/transport/stops` | List transport_stops |
| POST | `/api/transport/stops` | Create transport_stops |
| GET | `/api/transport/stops/export` | Export transport_stops as CSV or Excel |
| DELETE | `/api/transport/stops/{item_id}` | Archive transport_stops (soft delete, kept for records) |
| GET | `/api/transport/stops/{item_id}` | Get one transport_stops |
| PATCH | `/api/transport/stops/{item_id}` | Update transport_stops |
| GET | `/api/transport/stops/{item_id}/history` | Change history of a transport_stops record |
| POST | `/api/transport/stops/{item_id}/restore` | Restore archived transport_stops |
| GET | `/api/transport/trips` | List Trips |
| POST | `/api/transport/trips/schedule` | Create the day's planned pickup & drop trips for every active route |
| POST | `/api/transport/trips/{trip_id}/alerts` | Driver/attendant raises SOS, breakdown, delay or incident |
| POST | `/api/transport/trips/{trip_id}/cancel` | Cancel Trip |
| POST | `/api/transport/trips/{trip_id}/end` | End Trip |
| POST | `/api/transport/trips/{trip_id}/events` | Confirm pickup / drop / absent for a passenger (notifies parents) |
| GET | `/api/transport/trips/{trip_id}/manifest` | Passenger list (driver: names + stops only; attendant: + emergency contact, logged) |
| POST | `/api/transport/trips/{trip_id}/start` | Driver starts the trip — location sharing is allowed only while a trip is started |
| GET | `/api/transport/trips/{trip_id}/track` | Recorded GPS track of a trip |
| GET | `/api/transport/vehicles` | List vehicles |
| POST | `/api/transport/vehicles` | Create vehicles |
| GET | `/api/transport/vehicles/export` | Export vehicles as CSV or Excel |
| DELETE | `/api/transport/vehicles/{item_id}` | Archive vehicles (soft delete, kept for records) |
| GET | `/api/transport/vehicles/{item_id}` | Get one vehicles |
| PATCH | `/api/transport/vehicles/{item_id}` | Update vehicles |
| GET | `/api/transport/vehicles/{item_id}/history` | Change history of a vehicles record |
| POST | `/api/transport/vehicles/{item_id}/restore` | Restore archived vehicles |

## website

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/website/gallery` | List gallery_items |
| POST | `/api/website/gallery` | Create gallery_items |
| GET | `/api/website/gallery/export` | Export gallery_items as CSV or Excel |
| DELETE | `/api/website/gallery/{item_id}` | Archive gallery_items (soft delete, kept for records) |
| GET | `/api/website/gallery/{item_id}` | Get one gallery_items |
| PATCH | `/api/website/gallery/{item_id}` | Update gallery_items |
| GET | `/api/website/gallery/{item_id}/history` | Change history of a gallery_items record |
| POST | `/api/website/gallery/{item_id}/restore` | Restore archived gallery_items |

# Margadarsi One — Verification report

Date: 14-12-2026 · Python 3.13, PostgreSQL 16, Redis 8, Chrome (headless).
Backend about 7,500 lines of Python; frontend about 4,000 lines of TypeScript/React. 79 tables, 530 API operations.

## Delivered state

- **Clean installation.** The first start creates an empty database. It contains only reference data (classes LKG–Class 10, fee categories, the grading scale, the school profile, the roles) and five starting accounts:
  - `admin@margadarsi.com` (Super Admin)
  - `chairman@margadarsi.com`
  - `director@margadarsi.com`
  - `headmaster@margadarsi.com`
  - `transport@margadarsi.com`

  Every account starts with the password `Margadarsi@2026`. These accounts are created only when the database has no users, so they are never re-created later.
- **No sample or test records**, and no sample-data command.
- **Super Admin has every permission.** The menu covers all modules (69 pages): administration, executive, headmaster, accounts, admissions, transport, HR, library, health and inventory.
- **New Chairman role.** It gets the executive dashboard, the live bus map, reports and announcements, and is read-only on records. Only a Super Admin can create Chairman or Director accounts.
- **Every user can edit their own name, email and mobile, and change their password.** The Admin can edit any account, reset passwords, change roles and deactivate accounts.

## Results

| Check | Result |
|---|---|
| Backend automated tests (pytest) | **55 / 55 passed** on SQLite and **55 / 55 passed** on PostgreSQL 16 |
| Frontend automated tests (vitest) | **10 / 10 passed** |
| TypeScript strict check + production build | Passed |
| Fresh install with `python start.py` on a clean copy | Passed. `.env` with a new secret key, empty database and the 5 accounts were created, and the server is healthy |
| Browser: sign in to each of the 5 accounts and open every page in its menu (Admin 69, Chairman 11, Director 11, Headmaster 16, Transport 18) on the empty database | Passed. **0 console errors, 0 failed API calls**, no blank or blocked pages |
| Browser, as Admin: add a bus, create a Director profile with role tick-boxes, edit own profile | Passed |
| End-to-end workflow test (22 steps: year → classes → teacher → admission → parent verification → transport → invoice → payment → attendance → exam → publish → parent view → driver trip → GPS → live map → access isolation) | Passed |
| Access isolation (parent↔child, teacher↔class/subject, driver↔trip, read-only executives) | Passed |
| Live GPS: device auth, trip-only storage, geofence arrivals, parent sees only their bus, WebSocket per-user filtering, offline alerts | Passed |

## Fixed in this version

1. Saving an edit form with empty optional fields failed ("constraint violated"). Fixed on the server and in the form, with a regression test.
2. The Admin menu lacked the transport, exams, attendance and leave pages. The Admin menu now has every module.
3. Roles are chosen with tick-boxes instead of typing a list.

## Needs the school's own accounts or hardware (not testable here)

- **GPS trackers:** the HTTP ingestion API is tested. Ask the vendor for HTTP push, or use drivers' phones on an **HTTPS** deployment.
- **Razorpay:** live order creation needs the school's keys. Webhook verification is tested.
- **SMS:** needs DLT registration and template IDs. **WhatsApp** and **email** need provider credentials. Until then they show *not configured*.
- **Mobile push:** waits for the future Android/iOS apps.
- **Docker image build:** not run here. The compose file validates.
- **Map tiles:** OpenStreetMap tiles were blocked in the test environment; they load on a normal internet connection.

## Known limitations

- Arrival times are straight-line estimates, not road routing.
- Attendance screens are daily (the API supports period-wise attendance).
- Timetables are entered by hand, with clash detection.
- Telugu covers navigation and common labels.
- No load test beyond small datasets.
- Uploads are not virus-scanned (add ClamAV before public uploads).
- Change the starting passwords immediately after installation.

# Margadarsi One

School ERP, parent/student/teacher portals and live GPS bus tracking for **Margadarsi High School, Bantumilli, Krishna District, Andhra Pradesh – 521324**.

One web application (works on phones, tablets and computers) with a separate login, menu and dashboard for each of the school's roles: Super Admin, Director, Headmaster, Accounts, Admissions, Teacher, Student, Parent, Transport Manager, Driver and Attendant, plus Chairman. It also has optional Librarian, HR, Receptionist, Nurse and IT Admin roles.

Stack: **FastAPI + SQLAlchemy + PostgreSQL (or SQLite to try it out) + Redis** on the server, **React + TypeScript + Vite + Tailwind** in the browser, and **Leaflet/OpenStreetMap** for maps. The backend is a modular monolith with 79 tables and 530 documented API operations.

---

## 1. Run it (PyCharm on Mac or Windows)

**You need:** Python 3.11–3.13 from python.org. Node.js is **not** needed, because the website is already built inside the ZIP.

1. Unzip `margadarsi-one.zip` and open the `margadarsi-one` folder in PyCharm (**File → Open**).
2. **Settings → Project → Python Interpreter → Add Interpreter → Virtualenv**, location `margadarsi-one/backend/.venv`.
3. In PyCharm's **Terminal**:
   ```bash
   cd backend
   pip install -r requirements.txt
   cd ..
   python start.py
   ```
   On a Mac, use `python3` if `python` is not found.
4. Open **http://127.0.0.1:8000** and click **Portal sign in**.

The first start creates `backend/.env` (with a fresh secret key) and an **empty** database (`backend/margadarsi.db`). It holds only the classes LKG–Class 10, fee categories, the grading scale, and these starting accounts:

| Role | Sign in with (email or username) | First password |
|---|---|---|
| Super Admin (full control) | `admin@margadarsi.com` (or `admin`) | `Margadarsi@2026` |
| Chairman | `chairman@margadarsi.com` (or `chairman`) | `Margadarsi@2026` |
| Director | `director@margadarsi.com` (or `director`) | `Margadarsi@2026` |
| Headmaster | `headmaster@margadarsi.com` (or `headmaster`) | `Margadarsi@2026` |
| Transport Manager | `transport@margadarsi.com` (or `transport`) | `Margadarsi@2026` |

**Change these passwords after the first sign-in:** *Profile → Change password*. *Profile → Edit my details* changes the name, email and mobile. The Admin can also edit anyone's details, reset passwords and deactivate accounts under *Users & profiles*.

After that, `python start.py` starts the app with your data. Stop it with **Ctrl + C**. Your data is in `backend/margadarsi.db`; back it up by copying that file while the app is stopped.

**On a phone on the same Wi-Fi:** find the computer's IP (Mac: *System Settings → Wi-Fi → Details*; Windows: `ipconfig`) and open `http://<that-IP>:8000`.

> ⚠️ **Phone GPS needs HTTPS.** Browsers share a phone's location only with `https://` sites. For buses to be tracked from drivers' phones, deploy on a server with a domain (section 4).

## 2. First-time setup order (as Admin)

The Admin menu holds every module, grouped by role: Executive, Headmaster, Accounts, Admissions, Transport, HR, Library, Health and Inventory.

1. **School profile:** address, phone, the Headmaster's and Director's messages for the website, and the exact school gate location.
2. **Users & profiles:** create accounts for further Directors, the Accountant, Admissions staff, HR and others. Tick the roles; each person gets their own dashboard.
3. **Headmaster → Classes & subjects:** academic year (tick *Current*), sections (A, B…), subjects, periods, teacher assignments, holidays.
4. **HR → Staff directory:** teachers, drivers and attendants. Use **Login code** to give each one their own account.
5. **Admissions → Import students** (CSV/Excel template) or add them one by one. Each guardian gets a **guardian code** for parent registration.
6. **Accounts → Fee structures**, then **Generate invoices**. Record payments under **Collect fee**.
7. **Transport:** buses (Vehicles), Stops (with map coordinates), Routes, Route stops, Student transport, GPS devices, then Trips.

## 3. How accounts are created (security rules)

- **Super Administrator:** the starting `admin` account, plus any others created from the server with `python -m app.cli create-superadmin`. Never by public sign-up. Only a Super Admin can create Chairman, Director, Headmaster, Accountant, HR or IT Admin accounts.
- **Parents** self-register with their child's **admission number + guardian code** (shown in *Parents & guardians* and printed when a child is admitted). The mobile number must match the school's record. A parent only ever sees children linked to their verified account.
- **Students** activate with their admission number + a **one-time activation code** issued by the office (*Students → Open → Issue student login code*).
- **Teachers / staff** either get an activation code (*Staff → Login code*) or sign up at `/register/staff` and wait for the admin to approve. **Drivers / attendants** are approved by the Transport Manager.
- Self-registration never grants admin rights. Only a Super Administrator can grant privileged roles.
- Passwords are stored as bcrypt hashes. Logins have lockout and rate limits. Optional authenticator-app MFA is under *Profile*. Deactivating a user signs them out everywhere. Every change is recorded in the audit trail, and viewing medical notes or emergency contacts is logged.

## 4. Going live at the school

1. **Server:** a small cloud VM (2 vCPU / 4 GB is plenty for 1,000 students) or a school PC that stays on, with a domain name, e.g. `erp.margadarsischool.in`.
2. **Install Docker**, copy the project, `cp backend/.env.example backend/.env`, and set:
   `ENV=production`, a long random `SECRET_KEY`, `DB_PASSWORD`, `CORS_ORIGINS=https://your-domain`, and the exact `SCHOOL_LAT/SCHOOL_LNG` of the gate.
3. `docker compose up -d --build`. This starts PostgreSQL 16 (PostGIS image), Redis, the app and nightly database backups to `./backups`.
4. The five starting accounts are created automatically on the empty database (see section 1).
5. **HTTPS** with Caddy in front (automatic Let's Encrypt certificates). Caddyfile:
   ```
   erp.margadarsischool.in {
       reverse_proxy 127.0.0.1:8000
   }
   ```
6. Sign in as `admin@margadarsi.com` with `Margadarsi@2026`, **change the password straight away**, and follow the setup order in section 2.

Without Docker (PyCharm on a server): install PostgreSQL, set `DATABASE_URL=postgresql+psycopg://…`, then run `alembic upgrade head` and `python start.py`.

## 5. Integrations that need the school's own accounts or hardware

Nothing is faked. Until these are configured, the app shows their status as *not configured*, and parents pay at the office.

| Integration | What to do |
|---|---|
| **GPS trackers in buses** | Register each tracker under *Transport → GPS devices* (the key is shown once). The tracker must **HTTP POST JSON** to `https://your-domain/api/transport/gps/ingest` with headers `X-Device-Id` / `X-Device-Key` (format in `docs/API.md`). Many Indian AIS-140 trackers only talk their own TCP protocol to the vendor's server. Ask the vendor for an *HTTP push / webhook* option, or add a small protocol adapter. **Alternative with no hardware:** the driver's phone with the driver app open (HTTPS) sends GPS during the trip. Locations are stored only while a trip is *started*, and kept 90 days. |
| **Razorpay** (online fees) | Set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, and in Razorpay add the webhook `https://your-domain/api/fees/online/webhook` (events `payment.captured`, `payment.failed`). A payment counts as paid **only** after the signed webhook arrives. |
| **SMS** | Indian SMS needs DLT registration (entity, sender ID, approved templates). The SMS adapter in `backend/app/services/notify.py` must be finished with your provider's template IDs. Until then SMS shows `not_configured` / `failed`. |
| **WhatsApp** | WhatsApp Business Cloud API token + phone number ID. Messages outside a 24-hour customer window need approved templates. |
| **Email** | Any SMTP account (`SMTP_*`). Used for password-reset codes and notices. |
| **Mobile push** | Arrives with the future Android/iOS apps (FCM/APNs). In-app and WebSocket notifications work now. |
| **Malware scanning** | Uploads are checked for type, size and file signature. Add ClamAV before accepting files from the public. |

## 6. Project layout

```
backend/
  app/
    main.py            app, middleware (rate limit, security headers, JSON logs), background GPS jobs
    config.py          all settings (.env)
    models/            79 tables: core (users/roles/audit), academics, operations (fees, HR, transport, library, inventory, comms)
    routers/           auth, admin, academics, students+admissions, attendance+leave, exams+homework,
                       finance+payroll, transport+GPS+WebSocket, misc (library, inventory, comms, files, public), dashboards+reports
    services/          gps.py (geofence/ETA/offline), fees.py (invoices/allocation/payroll), notify.py, pdf.py, infra.py
    crud.py            audited CRUD factory: search, filters, pagination, archive/restore, history, CSV/Excel/PDF export
    deps.py            authentication, RBAC, object-level scopes (parent↔child, teacher↔class, driver↔trip)
    cli.py             init (+ starting accounts on an empty database) · create-superadmin
  alembic/             migrations (PostgreSQL)
  tests/               55 pytest tests incl. the 22-step end-to-end workflow
frontend/src/
  pages/               Public, Dashboards, Academic, Finance, Transport, Portal, Admin
  components/          Layout (role menus, notifications), ResourcePage (generic CRUD), LiveMap, ui
  resources.tsx        definitions of ~45 managed record types
tools/gps_test_client.py
docs/                  API.md, openapi.json, VERIFICATION_REPORT.md
tools/gps_test_client.py   drives a bus along one of your routes through the real GPS API, to test tracking before trackers are fitted
```

Telugu: the language switch in the top bar is wired up. Navigation and common labels are translated in `frontend/src/i18n.ts`. Add more keys there.

## 7. Tests

```bash
python start.py --test                       # backend (pytest) + frontend (vitest)
cd backend && pytest -q                      # 55 tests, SQLite
DATABASE_URL=postgresql+psycopg://… pytest   # same suite on PostgreSQL
cd frontend && npm test                      # 10 component/logic tests
```

See `docs/VERIFICATION_REPORT.md` for what was run and the results.

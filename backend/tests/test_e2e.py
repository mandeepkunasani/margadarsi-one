"""The 22-step end-to-end workflow from the specification, driven entirely through the public API."""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from app.models import Grade
from tests.conftest import PW, login, make_user


def test_full_school_workflow(client, db):
    make_user(db, "root", "super_admin")
    make_user(db, "director", "director")
    A = login(client, "root")
    ok = lambda r, code=(200, 201): (r.status_code in (code if isinstance(code, tuple) else (code,))) or (_ for _ in ()).throw(AssertionError(r.text))  # noqa

    # 1. academic year
    r = client.post("/api/academics/years", headers=A, json={"name": "2026-27", "start_date": "2026-06-12", "end_date": "2027-04-23", "is_current": True})
    ok(r)
    year = r.json()
    # 2. grades & sections
    g10 = db.scalar(select(Grade).where(Grade.name == "Class 10"))
    sec = client.post("/api/academics/sections", headers=A, json={"grade_id": g10.id, "academic_year_id": year["id"], "name": "A"})
    ok(sec)
    sec = sec.json()
    math = client.post("/api/academics/subjects", headers=A, json={"name": "Mathematics", "code": "MAT", "grade_ids": [g10.id]}).json()
    # 3. teacher accounts (staff record + account + role)
    st = client.post("/api/hr/staff", headers=A, json={"first_name": "Lakshmi", "last_name": "P", "staff_type": "teaching", "phone": "9000011111"}).json()
    ok(client.post("/api/admin/users", headers=A, json={"full_name": "Lakshmi P", "username": "lakshmi", "password": "Teach123",
                                                        "roles": ["teacher"], "staff_id": st["id"]}))
    # 4. assign teacher to subject + class (and as class teacher)
    ok(client.post("/api/academics/teacher-assignments", headers=A, json={"staff_id": st["id"], "section_id": sec["id"], "subject_id": math["id"]}))
    ok(client.post("/api/academics/teacher-assignments", headers=A, json={"staff_id": st["id"], "section_id": sec["id"], "is_class_teacher": True}))
    # 5. register a student (via admission application → admit)
    app_ = client.post("/api/public/admissions", json={"student_name": "Arjun Reddy", "guardian_name": "Venkata Rao",
                                                       "guardian_phone": "9876543210", "grade_applied_id": g10.id, "dob": "2011-03-04"}).json()
    st_status = client.post("/api/public/admissions/status", json={"application_no": app_["application_no"], "guardian_phone": "9876543210"}).json()
    assert st_status["status"] == "submitted"
    apps = client.get("/api/admissions/applications", headers=A).json()["items"]
    client.patch(f"/api/admissions/applications/{apps[0]['id']}", headers=A, json={"status": "approved", "documents_verified": True})
    adm = client.post(f"/api/admissions/applications/{apps[0]['id']}/admit", headers=A, json={"section_id": sec["id"]}).json()
    student_id, guardian_code, adm_no = adm["student_id"], adm["guardian_code"], adm["admission_number"]
    # 6. parent registers and is verified with admission number + guardian code
    ok(client.post("/api/auth/register/parent", json={"full_name": "Venkata Rao", "phone": "9876543210", "password": "Parent123",
                                                      "admission_number": adm_no, "guardian_code": guardian_code}))
    P = login(client, "9876543210", "Parent123")
    # 7. parent ↔ student link is verified
    assert [k["id"] for k in client.get("/api/dashboard/parent", headers=P).json()["children"]] == [student_id]
    # 8. student is in the class
    assert client.get(f"/api/students/records/{student_id}", headers=A).json()["section_label"] == "Class 10-A"
    # 9. transport: bus, driver, stop, route, assignment, device
    drv = client.post("/api/hr/staff", headers=A, json={"first_name": "Suresh", "staff_type": "driver", "phone": "9000022222"}).json()
    ok(client.post("/api/admin/users", headers=A, json={"full_name": "Suresh", "username": "suresh", "password": "Drive123", "roles": ["driver"], "staff_id": drv["id"]}))
    bus = client.post("/api/transport/vehicles", headers=A, json={"bus_code": "BUS-01", "registration_number": "AP16AB1234", "capacity": 40,
                                                                  "driver_staff_id": drv["id"]}).json()
    stop = client.post("/api/transport/stops", headers=A, json={"name": "Temple Junction", "latitude": 16.43, "longitude": 81.27}).json()
    route = client.post("/api/transport/routes", headers=A, json={"route_number": "R1", "name": "North", "vehicle_id": bus["id"]}).json()
    ok(client.post("/api/transport/route-stops", headers=A, json={"route_id": route["id"], "stop_id": stop["id"], "sequence": 1, "pickup_time": "07:50:00"}))
    ok(client.post("/api/transport/assignments", headers=A, json={"student_id": student_id, "route_id": route["id"], "pickup_stop_id": stop["id"],
                                                                 "drop_stop_id": stop["id"], "academic_year_id": year["id"]}))
    # public website lists the route and its stops, with no bus, crew or student details
    pub = client.get("/api/public/routes").json()
    assert isinstance(client.get("/api/public/site").json()["holidays"], list)
    assert pub == [{"route_number": "R1", "name": "North", "start_location": "", "morning_start": None, "evening_start": None,
                    "stops": [{"name": "Temple Junction", "pickup_time": "07:50", "drop_time": None}]}]
    dev = client.post("/api/transport/devices", headers=A, json={"device_uid": "TEST-GPS-1", "vehicle_id": bus["id"]}).json()
    # 10. fee invoice
    cats = client.get("/api/fees/categories", headers=A).json()["items"]
    tuition = next(c for c in cats if c["code"] == "TUITION")
    ok(client.post("/api/fees/structures", headers=A, json={"academic_year_id": year["id"], "grade_id": g10.id, "category_id": tuition["id"], "amount": 12000}))
    gen = client.post("/api/fees/invoices/generate", headers=A, json={"academic_year_id": year["id"], "title": "Term 1", "grade_id": g10.id,
                                                                      "due_date": str(date.today() + timedelta(days=10))}).json()
    assert gen["created"] == 1
    # 11. record a payment
    pay = client.post("/api/fees/payments/record", headers=A, json={"student_id": student_id, "amount": 5000, "method": "cash"}).json()
    assert pay["outstanding"] == 7000
    # 12. mark attendance (as the teacher)
    T = login(client, "lakshmi", "Teach123")
    ok(client.post("/api/attendance/mark", headers=T, json={"section_id": sec["id"], "date": str(date.today()),
                                                            "records": [{"student_id": student_id, "status": "present"}]}))
    # 13. create an exam
    ex = client.post("/api/exams/assessments", headers=A, json={"name": "FA1", "academic_year_id": year["id"], "grade_ids": [g10.id]}).json()
    ok(client.post("/api/exams/schedules", headers=A, json={"assessment_id": ex["id"], "grade_id": g10.id, "subject_id": math["id"],
                                                            "exam_date": str(date.today()), "max_marks": 50, "pass_marks": 18}))
    # 14. enter marks (teacher)
    ok(client.post("/api/exams/marks", headers=T, json={"assessment_id": ex["id"], "section_id": sec["id"], "subject_id": math["id"],
                                                        "entries": [{"student_id": student_id, "marks_obtained": 41}]}))
    # 15. approve + publish report card
    ok(client.post(f"/api/exams/assessments/{ex['id']}/approve-marks", headers=A))
    assert client.post(f"/api/exams/assessments/{ex['id']}/publish", headers=A).json()["published"] == 1
    # 16. parent verifies child information
    ov = client.get(f"/api/dashboard/child/{student_id}", headers=P).json()
    assert ov["attendance"]["today"] == "present" and ov["results"][0]["percentage"] == 82.0 and ov["fees"]["outstanding"] == 7000
    # 17. driver starts the bus trip
    D = login(client, "suresh", "Drive123")
    trip = next(t for t in client.get("/api/transport/driver/today", headers=D).json()["trips"] if t["direction"] == "pickup")
    ok(client.post(f"/api/transport/trips/{trip['id']}/start", headers=D))
    # 18–19. a test GPS device sends locations; live map state updates
    hdr = {"X-Device-Id": "TEST-GPS-1", "X-Device-Key": dev["api_key"]}
    now = datetime.now(timezone.utc)
    for i, lat in enumerate([16.46, 16.445, 16.4305]):
        r = client.post("/api/transport/gps/ingest", headers=hdr, json={"source": "test_client", "points": [
            {"lat": lat, "lng": 81.27, "speed": 32, "heading": 180, "accuracy": 6, "timestamp": (now - timedelta(seconds=30 - i * 10)).isoformat()}]})
        ok(r)
    live = client.get("/api/transport/live", headers=A).json()["active"][0]
    assert live["position"]["lat"] == 16.4305 and live["gps_online"] and live["progress"][str(stop["id"])]["arrive"]
    # 20. parent sees only their bus
    mb = client.get("/api/transport/my-bus", headers=P).json()
    assert mb["vehicle"]["bus_code"] == "BUS-01" and mb["live"]["position"]["lat"] == 16.4305
    assert client.get("/api/transport/live", headers=P).status_code == 403
    # 21. director sees every active bus
    Dir = login(client, "director", PW)
    assert [b["bus_code"] for b in client.get("/api/transport/live", headers=Dir).json()["active"]] == ["BUS-01"]
    # 22. driver cannot reach unrelated student or finance data
    for url in ["/api/students/records", f"/api/dashboard/child/{student_id}", "/api/fees/dues", f"/api/fees/student/{student_id}",
                "/api/hr/staff", "/api/exams/assessments"]:
        assert client.get(url, headers=D).status_code == 403, url
    # parent received the real notifications along the way (in-app delivered; external channels honestly 'not_configured')
    titles = {n["title"] for n in client.get("/api/comms/notifications", headers=P).json()["items"]}
    assert {"Bus started", "Bus approaching Temple Junction", "Bus reached Temple Junction"} <= titles
    assert any(t.startswith("Results published") for t in titles)

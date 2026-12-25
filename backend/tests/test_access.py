"""Server-side RBAC and object-level isolation — never relying on the frontend."""
from datetime import date

from tests.conftest import login


def test_parent_sees_only_own_children(client, school):
    h = login(client, "9000000201")
    kids = {k["name"] for k in client.get("/api/dashboard/parent", headers=h).json()["children"]}
    assert kids == {"Arjun", "Bhavya"}
    assert client.get(f"/api/dashboard/child/{school['st1'].id}", headers=h).status_code == 200
    assert client.get(f"/api/dashboard/child/{school['st3'].id}", headers=h).status_code == 403
    assert client.get(f"/api/students/{school['st3'].id}/profile", headers=h).status_code == 403
    assert client.get(f"/api/attendance/student/{school['st3'].id}", headers=h).status_code == 403
    assert client.get(f"/api/fees/student/{school['st3'].id}", headers=h).status_code == 403
    assert client.get("/api/students/records", headers=h).status_code == 403


def test_unverified_guardian_link_gives_no_access(client, school, db):
    from app.models import StudentGuardian
    rel = db.query(StudentGuardian).filter_by(student_id=school["st2"].id, guardian_id=school["g1"].id).one()
    rel.verified = False
    db.commit()
    h = login(client, "9000000201")
    assert client.get(f"/api/dashboard/child/{school['st2'].id}", headers=h).status_code == 403


def test_student_sees_only_self(client, school):
    h = login(client, "student1")
    me = client.get("/api/dashboard/student", headers=h).json()
    assert me["student"]["first_name"] == "Arjun"
    assert client.get(f"/api/dashboard/child/{school['st3'].id}", headers=h).status_code == 403
    assert client.get("/api/fees/invoices", headers=h).status_code == 403


def test_teacher_limited_to_assigned_classes_and_subjects(client, school):
    h = login(client, "teacher")
    assert client.get(f"/api/attendance/register?section_id={school['s10'].id}&on={date.today()}", headers=h).status_code == 200
    assert client.get(f"/api/attendance/register?section_id={school['s9'].id}&on={date.today()}", headers=h).status_code == 403
    r = client.post("/api/attendance/mark", headers=h, json={"section_id": school["s9"].id, "date": str(date.today()),
                                                             "records": [{"student_id": school["st2"].id, "status": "present"}]})
    assert r.status_code == 403
    # can see own class students, not others
    assert client.get(f"/api/dashboard/teacher/students?section_id={school['s9'].id}", headers=h).status_code == 403
    # science is not assigned to this teacher in 10-A
    hw = client.post("/api/homework", headers=h, json={"section_id": school["s10"].id, "subject_id": school["sci"].id, "title": "x1",
                                                       "due_date": str(date.today())})
    assert hw.status_code == 403
    # teachers cannot read finance
    assert client.get("/api/fees/invoices", headers=h).status_code == 403
    assert client.get(f"/api/fees/student/{school['st1'].id}", headers=h).status_code == 403


def test_driver_cannot_reach_student_or_finance_data(client, school):
    h = login(client, "driver")
    for url in ["/api/students/records", "/api/fees/invoices", "/api/fees/dues", f"/api/dashboard/child/{school['st1'].id}",
                f"/api/attendance/student/{school['st1'].id}", f"/api/exams/report-cards?student_id={school['st1'].id}",
                "/api/hr/staff", "/api/transport/live", "/api/transport/vehicles", f"/api/students/{school['st1'].id}/medical"]:
        r = client.get(url, headers=h)
        assert r.status_code == 403, (url, r.status_code)
    # the driver's own trip manifest shows names and stops only — no emergency contacts
    t = client.get("/api/transport/driver/today", headers=h).json()["trips"][0]
    m = client.get(f"/api/transport/trips/{t['id']}/manifest", headers=h).json()
    assert m["passengers"] and "emergency_contact" not in m["passengers"][0]
    # attendant on the same bus sees the restricted emergency contact
    ha = login(client, "attendant")
    m2 = client.get(f"/api/transport/trips/{t['id']}/manifest", headers=ha).json()
    assert "emergency_contact" in m2["passengers"][0]
    # another driver can't open this trip
    h2 = login(client, "driver2")
    assert client.get(f"/api/transport/trips/{t['id']}/manifest", headers=h2).status_code == 403


def test_role_endpoints_closed_to_wrong_roles(client, school):
    matrix = {
        "accounts": {"/api/fees/dues": 200, "/api/admin/users": 403, "/api/transport/live": 403},
        "principal": {"/api/academics/years": 200, "/api/fees/dues": 403, "/api/admin/audit-logs": 403},
        "transport": {"/api/transport/live": 200, "/api/fees/dues": 403, "/api/exams/assessments": 403},
        "director": {"/api/transport/live": 200, "/api/fees/dues": 200, "/api/dashboard/director": 200, "/api/admin/users": 200},
        "librarian": {"/api/library/books": 200, "/api/fees/dues": 403},
        "admissions": {"/api/admissions/applications": 200, "/api/fees/dues": 403},
    }
    for user, urls in matrix.items():
        h = login(client, user)
        for url, code in urls.items():
            assert client.get(url, headers=h).status_code == code, (user, url)
    # director can read but not write
    h = login(client, "director")
    assert client.post("/api/hr/staff", headers=h, json={"first_name": "X"}).status_code == 403


def test_medical_notes_hidden_and_access_logged(client, school):
    h = login(client, "principal")
    rec = client.get(f"/api/students/records/{school['st1'].id}", headers=h).json()
    assert "medical_notes" not in rec
    assert client.put(f"/api/students/{school['st1'].id}/medical", headers=h, json={"medical_notes": "Asthma inhaler"}).status_code == 200
    assert client.get(f"/api/students/{school['st1'].id}/medical", headers=h).json()["medical_notes"] == "Asthma inhaler"
    ha = login(client, "admin")
    logs = client.get("/api/admin/audit-logs?action=view_sensitive", headers=ha).json()["items"]
    assert logs and logs[0]["entity"] == "students.medical"


def test_background_login_batches(client, school, db):
    from app.models import Guardian, SystemSetting
    from app.routers.admin import make_missing_logins
    db.add(Guardian(full_name="Batch Parent", phone="7612345678", alt_phone="", email="", occupation="", address="", guardian_code="G-BATCH1"))
    db.add(SystemSetting(key="create_missing_logins", value={"requested_by": "admin"}, description=""))
    db.commit()
    made, left = make_missing_logins(db, 500)
    db.commit()
    assert made >= 1 and left == 0
    g = db.query(Guardian).filter_by(guardian_code="G-BATCH1").one()
    assert g.user_id

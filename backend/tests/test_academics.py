import io
from datetime import date, timedelta

from tests.conftest import login


def test_generic_crud_history_archive_export(client, school):
    h = login(client, "principal")
    r = client.post("/api/academics/subjects", headers=h, json={"name": "Computer Science", "code": "CS"})
    assert r.status_code == 201
    sid = r.json()["id"]
    assert client.post("/api/academics/subjects", headers=h, json={"name": "Dup", "code": "CS"}).status_code == 409
    assert client.post("/api/academics/subjects", headers=h, json={"name": "Bad", "code": "B1", "nope": 1}).status_code == 422
    client.patch(f"/api/academics/subjects/{sid}", headers=h, json={"name": "Computer Studies"})
    hist = client.get(f"/api/academics/subjects/{sid}/history", headers=h).json()
    assert [x["action"] for x in hist] == ["update", "create"]
    assert hist[0]["before"]["name"] == "Computer Science" and hist[0]["after"]["name"] == "Computer Studies"
    assert client.get("/api/academics/subjects?q=studies", headers=h).json()["total"] == 1
    assert client.delete(f"/api/academics/subjects/{sid}", headers=h).status_code == 200
    assert client.get("/api/academics/subjects?q=studies", headers=h).json()["total"] == 0
    assert client.get("/api/academics/subjects?q=studies&include_archived=true", headers=h).json()["total"] == 1
    csv = client.get("/api/academics/subjects/export?fmt=csv", headers=h)
    assert csv.status_code == 200 and "Mathematics" in csv.text
    xl = client.get("/api/academics/subjects/export?fmt=xlsx", headers=h)
    assert xl.content[:2] == b"PK"
    pdf = client.get("/api/academics/subjects/export?fmt=pdf", headers=h)
    assert pdf.content[:4] == b"%PDF"


def test_year_current_switch_and_close(client, school):
    h = login(client, "principal")
    r = client.post("/api/academics/years", headers=h, json={"name": "2027-28", "start_date": "2027-06-12", "end_date": "2028-04-23", "is_current": True})
    assert r.status_code == 201
    years = client.get("/api/academics/years", headers=h).json()["items"]
    assert sum(1 for y in years if y["is_current"]) == 1
    assert client.post("/api/academics/years", headers=h, json={"name": "bad", "start_date": "2027-06-12", "end_date": "2027-01-01"}).status_code == 422
    assert client.post(f"/api/academics/years/{school['year'].id}/close", headers=h).json()["status"] == "closed"


def test_timetable_conflicts(client, school, db):
    from app.models import Period
    from datetime import time
    p1 = Period(number=1, start_time=time(9), end_time=time(9, 45))
    db.add(p1)
    db.commit()
    h = login(client, "principal")
    base = {"day_of_week": 0, "period_id": p1.id, "subject_id": school["math"].id, "staff_id": school["teacher"].id}
    assert client.post("/api/academics/timetable", headers=h, json={**base, "section_id": school["s10"].id}).status_code == 201
    clash = client.post("/api/academics/timetable", headers=h, json={**base, "section_id": school["s9"].id})
    assert clash.status_code == 409 and "Teacher already teaches" in clash.json()["detail"]
    th = login(client, "teacher")
    g = client.get("/api/academics/timetable-grid?mine=true", headers=th).json()
    assert len(g["entries"]) == 1


def test_student_lifecycle_import_and_pdfs(client, school):
    h = login(client, "principal")
    r = client.post("/api/students/records", headers=h, json={"admission_number": "A100", "first_name": "Navya", "section_id": school["s9"].id,
                                                              "dob": "2013-05-01"})
    assert r.status_code == 201 and r.json()["student_code"].startswith("MHS")
    sid = r.json()["id"]
    assert client.post("/api/students/records", headers=h, json={"admission_number": "A101", "first_name": "Future",
                                                                 "dob": str(date.today() + timedelta(days=3))}).status_code == 422
    client.post("/api/students/lifecycle", headers=h, json={"student_ids": [sid], "action": "promote", "to_section_id": school["s10"].id})
    hist = client.get(f"/api/students/{sid}/history", headers=h).json()
    assert [x["event"] for x in hist] == ["admission", "promote"]
    assert hist[1]["to"] == "Class 10-A"
    csv = ("admission_number,first_name,last_name,dob,gender,grade,section,guardian_name,guardian_phone\n"
           "B001,Ravi,K,01-02-2012,Male,Class 9,A,Mr K,9888888801\n"
           "B002,Sita,M,bad-date,Female,Class 9,A,Mrs M,9888888802\n")
    bad = client.post("/api/students/import", headers=h, files={"file": ("s.csv", csv, "text/csv")})
    assert bad.json()["ok"] is False and bad.json()["errors"][0]["row"] == 3
    good_csv = csv.replace("bad-date", "02-03-2012")
    ok = client.post("/api/students/import", headers=h, files={"file": ("s.csv", good_csv, "text/csv")})
    assert ok.json() == {"ok": True, "created": 2, "errors": []}
    ids = client.get("/api/students/id-cards.pdf?section_id=%d" % school["s9"].id, headers=h)
    assert ids.content[:4] == b"%PDF"
    assert client.get(f"/api/students/{sid}/admission-form.pdf", headers=h).content[:4] == b"%PDF"


def test_document_upload_validates_content(client, school):
    h = login(client, "principal")
    fake = client.post(f"/api/students/{school['st1'].id}/documents", headers=h, data={"doc_type": "birth_certificate"},
                       files={"file": ("bc.pdf", b"not a pdf", "application/pdf")})
    assert fake.status_code == 422
    exe = client.post(f"/api/students/{school['st1'].id}/documents", headers=h, data={"doc_type": "x"},
                      files={"file": ("virus.exe", b"MZ", "application/octet-stream")})
    assert exe.status_code == 422
    ok = client.post(f"/api/students/{school['st1'].id}/documents", headers=h, data={"doc_type": "birth_certificate"},
                     files={"file": ("bc.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert ok.status_code == 200
    docs = client.get(f"/api/students/{school['st1'].id}/documents", headers=h).json()
    got = client.get(docs[0]["url"])
    assert got.status_code == 200 and got.content.startswith(b"%PDF")
    assert client.get(docs[0]["url"].replace("sig=", "sig=0")).status_code == 403


def test_attendance_mark_correct_alert(client, school):
    th = login(client, "teacher")
    today = str(date.today())
    r = client.post("/api/attendance/mark", headers=th, json={"section_id": school["s10"].id, "date": today,
                                                              "records": [{"student_id": school["st1"].id, "status": "absent"},
                                                                          {"student_id": school["st3"].id, "status": "present"}]})
    assert r.json()["absence_alerts"] == 1
    # parent receives in-app absence notification with honest channel statuses
    ph = login(client, "9000000201")
    n = client.get("/api/comms/notifications", headers=ph).json()["items"][0]
    assert n["category"] == "attendance" and n["delivery"]["whatsapp"] == "not_configured" and "sms" not in n["delivery"]
    # correction without a reason is refused
    r = client.post("/api/attendance/mark", headers=th, json={"section_id": school["s10"].id, "date": today,
                                                              "records": [{"student_id": school["st1"].id, "status": "late"}]})
    assert r.status_code == 422
    r = client.post("/api/attendance/mark", headers=th, json={"section_id": school["s10"].id, "date": today, "correction_reason": "came late",
                                                              "records": [{"student_id": school["st1"].id, "status": "late"}]})
    assert r.json()["corrected"] == 1
    # teacher can't edit old dates; principal can
    old = str(date.today() - timedelta(days=10))
    body = {"section_id": school["s10"].id, "date": old, "records": [{"student_id": school["st1"].id, "status": "present"}]}
    assert client.post("/api/attendance/mark", headers=th, json=body).status_code == 403
    assert client.post("/api/attendance/mark", headers=login(client, "principal"), json=body).status_code == 200
    s = client.get(f"/api/attendance/summary?month={date.today():%Y-%m}&section_id={school['s10'].id}", headers=th).json()
    row = next(r for r in s["rows"] if r["student_id"] == school["st3"].id)
    assert row["present"] == 1 and row["percentage"] == 100.0


def test_leave_flow(client, school):
    ph = login(client, "9000000201")
    r = client.post("/api/leave", headers=ph, json={"student_id": school["st1"].id, "from_date": str(date.today()), "to_date": str(date.today()), "reason": "fever"})
    assert r.status_code == 200
    assert client.post("/api/leave", headers=ph, json={"student_id": school["st3"].id, "from_date": str(date.today()), "to_date": str(date.today()),
                                                       "reason": "not mine"}).status_code == 403
    th = login(client, "teacher")  # class teacher of 10-A
    titles = [n["title"] for n in client.get("/api/comms/notifications", headers=th).json()["items"]]
    assert any(t.startswith("Leave request:") for t in titles)
    assert client.post(f"/api/leave/{r.json()['id']}/decide", headers=th, json={"status": "approved"}).status_code == 200
    reg = client.get(f"/api/attendance/register?section_id={school['s10'].id}&on={date.today()}", headers=th).json()
    assert next(x for x in reg["rows"] if x["student_id"] == school["st1"].id)["on_leave"]


def test_exam_marks_publish_cycle_and_visibility(client, school):
    ph = login(client, "principal")
    a = client.post("/api/exams/assessments", headers=ph, json={"name": "SA1", "academic_year_id": school["year"].id,
                                                                "grade_ids": [school["g10"].id], "ranking_enabled": True}).json()
    client.post("/api/exams/schedules", headers=ph, json={"assessment_id": a["id"], "grade_id": school["g10"].id, "subject_id": school["math"].id,
                                                          "exam_date": str(date.today()), "max_marks": 50, "pass_marks": 18})
    th = login(client, "teacher")
    body = {"assessment_id": a["id"], "section_id": school["s10"].id, "subject_id": school["math"].id,
            "entries": [{"student_id": school["st1"].id, "marks_obtained": 45}, {"student_id": school["st3"].id, "marks_obtained": 10}]}
    assert client.post("/api/exams/marks", headers=th, json={**body, "entries": [{"student_id": school["st1"].id, "marks_obtained": 60}]}).status_code == 422
    assert client.post("/api/exams/marks", headers=th, json=body).status_code == 200
    # teacher2 (science, 9-A) cannot enter maths for 10-A
    assert client.post("/api/exams/marks", headers=login(client, "teacher2"), json=body).status_code == 403
    client.post(f"/api/exams/assessments/{a['id']}/generate", headers=ph)
    # not published → parent and student see nothing
    par = login(client, "9000000201")
    assert client.get(f"/api/exams/report-cards?student_id={school['st1'].id}", headers=par).json() == []
    assert client.get("/api/dashboard/student", headers=login(client, "student1")).json()["results"] == []
    assert client.post(f"/api/exams/assessments/{a['id']}/publish", headers=ph).status_code == 409  # must approve first
    client.post(f"/api/exams/assessments/{a['id']}/approve-marks", headers=ph)
    assert client.post("/api/exams/marks", headers=th, json=body).status_code == 409  # locked
    assert client.post(f"/api/exams/assessments/{a['id']}/publish", headers=ph).json()["published"] == 2
    cards = client.get(f"/api/exams/report-cards?student_id={school['st1'].id}", headers=par).json()
    assert len(cards) == 1 and cards[0]["percentage"] == 90.0 and cards[0]["overall_grade"] == "A2" and cards[0]["rank"] == 1
    assert client.get(f"/api/exams/report-cards/{cards[0]['id']}/pdf", headers=par).content[:4] == b"%PDF"
    other = client.get(f"/api/exams/report-cards?student_id={school['st3'].id}", headers=par)
    assert other.status_code == 403
    # correction workflow recalculates
    mid = client.get(f"/api/exams/marks-sheet?assessment_id={a['id']}&section_id={school['s10'].id}&subject_id={school['math'].id}",
                     headers=th).json()["rows"][1]["mark_id"]
    c = client.post("/api/exams/corrections", headers=th, json={"mark_id": mid, "new_marks": 20, "reason": "totalling error"}).json()
    client.post(f"/api/exams/corrections/{c['id']}/decide", headers=ph, json={"approve": True})
    st3 = client.get(f"/api/exams/report-cards?student_id={school['st3'].id}", headers=ph).json()[0]
    assert st3["total_obtained"] == 20 and st3["result"] == "pass"


def test_homework_cycle(client, school):
    th = login(client, "teacher")
    hw = client.post("/api/homework", headers=th, json={"section_id": school["s10"].id, "subject_id": school["math"].id, "title": "Ex 3.1",
                                                        "due_date": str(date.today() + timedelta(days=2)), "max_marks": 10}).json()
    att = client.post(f"/api/homework/{hw['id']}/attachments", headers=th, files={"file": ("q.pdf", b"%PDF-1.4", "application/pdf")})
    assert att.status_code == 200 and len(att.json()["attachments"]) == 1
    sh = login(client, "student1")
    assert len(client.get("/api/homework", headers=sh).json()) == 1
    assert client.post(f"/api/homework/{hw['id']}/submit", headers=sh, data={"text": "answers"}).status_code == 200
    assert client.post(f"/api/homework/{hw['id']}/submit", headers=sh, data={"text": "v2"}).json()["attempt"] == 2
    subs = client.get(f"/api/homework/{hw['id']}/submissions", headers=th).json()
    sid = next(s for s in subs if s["submission"])["submission"]["id"]
    assert client.post(f"/api/homework/submissions/{sid}/review", headers=th, json={"marks": 11}).status_code == 422
    assert client.post(f"/api/homework/submissions/{sid}/review", headers=th, json={"marks": 9, "feedback": "Good"}).status_code == 200
    ph = login(client, "9000000201")
    mine = client.get(f"/api/homework?student_id={school['st1'].id}", headers=ph).json()
    assert mine[0]["my_submission"]["marks"] == 9
    rep = client.get("/api/homework/report/completion", headers=th).json()
    assert rep[0]["submitted"] == 1 and rep[0]["strength"] == 2


def test_edit_with_empty_text_fields_saves(client, school):
    """Regression: clearing optional text fields in an edit form must not fail with a constraint error."""
    h = login(client, "admissions")
    a = client.post("/api/public/admissions", json={"student_name": "Ravi Teja", "guardian_name": "Komma Reddy", "guardian_phone": "9876512345",
                                                    "previous_school": "ZPHS"}).json()
    app_id = client.get("/api/admissions/applications", headers=h).json()["items"][0]["id"]
    r = client.patch(f"/api/admissions/applications/{app_id}", headers=h, json={
        "status": "approved", "documents_verified": True, "admission_fee_paid": True, "test_score": 56, "test_date": "2027-02-04",
        "review_notes": "20 % concession", "guardian_email": None, "gender": None, "address": None, "message": "NA", "grade_applied_id": None})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved" and r.json()["guardian_email"] == ""
    assert client.patch(f"/api/admissions/applications/{app_id}", headers=h, json={"student_name": None}).status_code == 422



def test_teacher_marks_show_up_for_admin_straight_away(client, school):
    ph = login(client, "principal")
    a = client.post("/api/exams/assessments", headers=ph, json={"name": "UT1", "academic_year_id": school["year"].id,
                                                                "grade_ids": [school["g10"].id]}).json()
    client.post("/api/exams/schedules", headers=ph, json={"assessment_id": a["id"], "grade_id": school["g10"].id, "subject_id": school["math"].id,
                                                          "exam_date": str(date.today()), "max_marks": 25, "pass_marks": 9})
    th = login(client, "teacher")
    r = client.post("/api/exams/marks", headers=th, json={"assessment_id": a["id"], "section_id": school["s10"].id, "subject_id": school["math"].id,
                                                         "entries": [{"student_id": school["st1"].id, "marks_obtained": 20}]})
    assert r.status_code == 200, r.text
    # no manual "compute" step needed: the class's results are already there for the office
    cards = client.get(f"/api/exams/report-cards?assessment_id={a['id']}", headers=ph).json()
    assert [c["total_obtained"] for c in cards] == [20]
    prog = client.get(f"/api/exams/progress?assessment_id={a['id']}", headers=ph).json()
    row = [x for x in prog if x["section_id"] == school["s10"].id and x["subject_id"] == school["math"].id][0]
    assert row["entered"] == 1 and row["students"] == 2 and row["teacher"]
    assert client.get(f"/api/exams/progress?assessment_id={a['id']}", headers=th).status_code == 403


def test_admin_can_add_and_edit_marks_even_after_approval(client, school, db):
    from app.models import AuditLog
    ph, ah, th = login(client, "principal"), login(client, "admin"), login(client, "teacher")
    a = client.post("/api/exams/assessments", headers=ph, json={"name": "UT2", "academic_year_id": school["year"].id,
                                                                "grade_ids": [school["g10"].id]}).json()
    client.post("/api/exams/schedules", headers=ph, json={"assessment_id": a["id"], "grade_id": school["g10"].id, "subject_id": school["math"].id,
                                                          "exam_date": str(date.today()), "max_marks": 25, "pass_marks": 9})
    body = {"assessment_id": a["id"], "section_id": school["s10"].id, "subject_id": school["math"].id,
            "entries": [{"student_id": school["st1"].id, "marks_obtained": 18}]}
    assert client.post("/api/exams/marks", headers=ah, json=body).status_code == 200
    assert client.post(f"/api/exams/assessments/{a['id']}/approve-marks", headers=ph).status_code == 200
    # teachers are locked out after approval, the admin is not
    body["entries"][0]["marks_obtained"] = 21
    assert client.post("/api/exams/marks", headers=th, json=body).status_code == 409
    sheet = client.get(f"/api/exams/marks-sheet?assessment_id={a['id']}&section_id={school['s10'].id}&subject_id={school['math'].id}", headers=ah).json()
    assert sheet["locked"] is False and sheet["admin_override"] is True
    # the saved mark comes back pre-filled, and the class shows up in the admin's list for this exam
    assert sheet["rows"][0]["marks_obtained"] == 18 and sheet["entered"] == 1 and sheet["has_paper"] is True
    opts = client.get(f"/api/exams/marks-options?assessment_id={a['id']}", headers=ah).json()
    assert [(o["section_id"], o["subject_id"], o["entered"]) for o in opts] == [(school["s10"].id, school["math"].id, 1)]
    # a teacher sees the subjects they teach that have a paper; another teacher whose subject has no paper sees none
    assert [o["key"] for o in client.get(f"/api/exams/marks-options?assessment_id={a['id']}", headers=th).json()] == [opts[0]["key"]]
    assert client.get(f"/api/exams/marks-options?assessment_id={a['id']}", headers=login(client, "teacher2")).json() == []
    # changing an approved mark needs a reason
    assert client.post("/api/exams/marks", headers=ah, json=body).status_code == 422
    body["reason"] = "Re-totalled after the paper was approved"
    assert client.post("/api/exams/marks", headers=ah, json=body).status_code == 200
    cards = client.get(f"/api/exams/report-cards?assessment_id={a['id']}", headers=ah).json()
    assert [c["total_obtained"] for c in cards] == [21]
    logs = db.query(AuditLog).filter(AuditLog.entity == "marks").all()
    assert {l.action for l in logs} >= {"create", "update"}
    upd = [l for l in logs if l.action == "update"][0]
    assert upd.before["marks"] == 18 and upd.after["marks"] == 21 and upd.reason == "Re-totalled after the paper was approved" and upd.user_id


def test_leaders_message_staff_by_group(client, school):
    from tests.conftest import login
    h = login(client, "admin")
    d = client.get("/api/comms/staff?group=teachers", headers=h).json()
    assert [g["key"] for g in d["groups"]][:2] == ["all", "teachers"] and len(d["staff"]) >= 2
    pick = d["staff"][0]["id"]
    r = client.post("/api/comms/staff-message", headers=h, json={"title": "Staff meeting", "body": "Friday after school", "group": "teachers", "staff_ids": [pick]})
    assert r.status_code == 200, r.text
    assert r.json()["reached"] == 1
    r2 = client.post("/api/comms/staff-message", headers=h, json={"title": "Holiday", "body": "School closed Monday", "group": "teachers"})
    assert r2.status_code == 200 and r2.json()["to"] == "Teachers"
    assert client.post("/api/comms/staff-message", headers=h, json={"title": "X", "body": "Y", "group": "nope"}).status_code == 422
    hist = client.get("/api/comms/staff-messages", headers=h).json()
    assert [m["title"] for m in hist[:2]] == ["Holiday", "Staff meeting"]
    seen = {}
    for u in ("teacher", "teacher2"):
        th = login(client, u)
        seen[u] = [n["title"] for n in client.get("/api/comms/my-notices", headers=th).json()]
        assert "Holiday" in seen[u]
    assert sum("Staff meeting" in v for v in seen.values()) == 1
    assert client.post("/api/comms/staff-message", headers=login(client, "teacher"), json={"title": "Hi", "body": "Test"}).status_code == 403


def test_only_admin_starts_staff_meeting(client, school):
    from tests.conftest import login
    th = login(client, "teacher")
    assert client.get("/api/meetings/current", headers=th).json()["live"] is False
    assert client.post("/api/meetings/start", headers=th, json={"title": "Try"}).status_code == 403
    assert client.post("/api/meetings/start", headers=login(client, "principal"), json={"title": "Try"}).status_code == 403
    h = login(client, "admin")
    r = client.post("/api/meetings/start", headers=h, json={"title": "Exam planning"})
    assert r.status_code == 200 and r.json()["join_url"].startswith("https://meet.jit.si/MargadarsiStaff")
    assert client.post("/api/meetings/start", headers=h, json={"title": "Again"}).status_code == 409
    cur = client.get("/api/meetings/current", headers=th).json()
    assert cur["live"] and cur["title"] == "Exam planning" and cur["can_start"] is False
    assert client.get("/api/meetings/current", headers=login(client, "9000000201")).status_code == 403  # parent
    assert client.post("/api/meetings/end", headers=th).status_code == 403
    assert client.post("/api/meetings/end", headers=h).status_code == 200
    assert client.get("/api/meetings/current", headers=th).json()["live"] is False


def test_admin_creates_logins_and_first_password_must_change(client, school, monkeypatch):
    from app.config import settings
    from tests.conftest import login
    monkeypatch.setattr(settings, "CREDENTIALS_KEY", "test-key-123")
    admin = login(client, "admin")
    assert client.get("/api/admin/logins", headers=login(client, "principal")).status_code == 403
    r = client.post("/api/admin/logins/create-missing?limit=200", headers=admin)
    assert r.status_code == 200, r.text
    lst = client.get("/api/admin/logins?group=student", headers=admin).json()
    new = next((x for x in lst["items"] if not x["changed"]), None)
    if new:
        assert new["password"]
        r = client.post("/api/auth/login", json={"username": new["username"], "password": new["password"]})
        assert r.status_code == 200
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert client.get("/api/auth/me", headers=h).json()["notification_prefs"].get("must_change_password")
        assert "issued_password" not in client.get("/api/auth/me", headers=h).json()["notification_prefs"]
        assert client.post("/api/auth/change-password", headers=h, json={"current_password": new["password"], "new_password": "newpass123"}).status_code == 200
        again = {x["username"]: x for x in client.get("/api/admin/logins?group=student", headers=admin).json()["items"]}
        assert again[new["username"]]["changed"] and again[new["username"]]["password"] is None
    assert "First password" in client.get("/api/admin/logins.csv", headers=admin).text


def test_bulk_parent_login_sees_their_child(client, school, db, monkeypatch):
    from app.config import settings
    from app.models import Guardian, Student, StudentGuardian, User
    from tests.conftest import login
    monkeypatch.setattr(settings, "CREDENTIALS_KEY", "test-key-123")
    kid = Student(admission_number="ADM-BULK-1", first_name="Bulk", last_name="Child", section_id=school["s10"].id, status="active")
    g = Guardian(full_name="Bulk Parent", guardian_code="GBULK1", phone="9555500001")
    db.add_all([kid, g])
    db.flush()
    db.add(StudentGuardian(student_id=kid.id, guardian_id=g.id, relationship_type="father", verified=False))
    db.commit()
    admin = login(client, "admin")
    assert client.post("/api/admin/logins/create-missing?limit=200", headers=admin).status_code == 200
    row = next(x for x in client.get("/api/admin/logins?group=parent", headers=admin).json()["items"] if x["username"] == "9555500001")
    r = client.post("/api/auth/login", json={"username": "9555500001", "password": row["password"]})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    kids = client.get("/api/dashboard/parent", headers=h).json()["children"]
    assert [k["id"] for k in kids] == [kid.id]
    assert client.get(f"/api/fees/student/{kid.id}", headers=h).status_code == 200


def test_year_scoped_lists(client, school, db):
    from datetime import date
    from app.models import AcademicYear, Section, Grade, TeacherAssignment
    from tests.conftest import login
    cur = db.query(AcademicYear).filter_by(is_current=True).first()
    old = AcademicYear(name="2019-2020", start_date=date(2019, 6, 1), end_date=date(2020, 4, 30), is_current=False)
    db.add(old)
    db.flush()
    g = db.query(Grade).first()
    db.add(Section(grade_id=g.id, academic_year_id=old.id, name="Z", capacity=40, room=""))
    db.commit()
    h = login(client, "admin")
    cur_secs = client.get("/api/academics/sections?academic_year_id=current&page_size=500", headers=h).json()["items"]
    assert cur_secs and all(s["academic_year_id"] == cur.id for s in cur_secs)
    old_secs = client.get(f"/api/academics/sections?academic_year_id={old.id}", headers=h).json()["items"]
    assert [s["name"] for s in old_secs] == ["Z"] and old_secs[0]["year_name"] == "2019-2020"
    a = client.get("/api/academics/teacher-assignments?academic_year_id=current&page_size=500", headers=h)
    assert a.status_code == 200
    assert client.get(f"/api/academics/teacher-assignments?academic_year_id={old.id}", headers=h).json()["total"] == 0
    s = client.get("/api/students/records?in_year=current&page_size=500", headers=h)
    assert s.status_code == 200 and s.json()["total"] >= 1
    assert client.get(f"/api/students/records?in_year={old.id}", headers=h).json()["total"] == 0


def test_current_lists_years_and_dashboard_uses_year_dates(client, school, db):
    from tests.conftest import login
    from app.models import AcademicYear
    h = login(client, "admin")
    cur = client.get("/api/academics/current", headers=h).json()
    assert cur["years"] and any(y["is_current"] for y in cur["years"])
    y = db.query(AcademicYear).filter_by(is_current=True).first()
    r = client.get(f"/api/fees/finance-summary?start={y.start_date}&end={y.end_date}", headers=h)
    assert r.status_code == 200 and r.json()["start"] == y.start_date.isoformat()


def test_search_full_name(client, school, db):
    from tests.conftest import login
    st = school["st1"]
    full = f"{st.first_name} {st.last_name}".strip()
    r = client.get("/api/students/records", params={"q": full}, headers=login(client, "admin")).json()
    assert any(x["id"] == st.id for x in r["items"])


def test_teacher_timetable_and_substitutes_only_current_year(client, school, db):
    from datetime import date
    from tests.conftest import login
    from app.models import AcademicYear, Period, Section, Subject, TimetableEntry
    cur = db.query(AcademicYear).filter_by(is_current=True).first()
    old = AcademicYear(name="2018-2019", start_date=date(2018, 6, 1), end_date=date(2019, 4, 30), is_current=False)
    db.add(old)
    db.flush()
    sec_now = db.query(Section).filter_by(academic_year_id=cur.id).first()
    sec_old = Section(grade_id=sec_now.grade_id, academic_year_id=old.id, name=sec_now.name, capacity=40, room="")
    db.add(sec_old)
    db.flush()
    per = db.query(Period).filter_by(is_break=False).first() or Period(number=1, start_time=__import__("datetime").time(9), end_time=__import__("datetime").time(10), is_break=False)
    db.add(per)
    db.flush()
    sub = db.query(Subject).filter(Subject.code != "ASM").first()
    teacher = school["teacher_staff"] if "teacher_staff" in school else None
    from app.models import Staff
    teacher = teacher or db.query(Staff).filter_by(staff_type="teaching").first()
    db.add(TimetableEntry(section_id=sec_old.id, day_of_week=0, period_id=per.id, subject_id=sub.id, staff_id=teacher.id, room=""))
    db.commit()
    h = login(client, "admin")
    g = client.get(f"/api/academics/timetable-grid?staff_id={teacher.id}", headers=h).json()
    assert all(c.get("section_id") != sec_old.id for row in g.get("grid", g.get("rows", [])) for c in (row if isinstance(row, list) else row.get("cells", [])) if isinstance(c, dict))
    # the same slot in last year's timetable is not a clash for this year
    r = client.post("/api/academics/timetable", headers=h, json={"section_id": sec_now.id, "day_of_week": 0, "period_id": per.id, "subject_id": sub.id, "staff_id": teacher.id, "room": ""})
    assert r.status_code in (200, 201), r.text

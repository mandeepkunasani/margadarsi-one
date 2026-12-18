"""Substitute teachers, certificates, hall tickets and seating, gate passes, visitors, library look-up, fee reminders."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import FeeInvoice, Notification, Period, TimetableEntry, Assessment, ExamSchedule
from app.routers import checkins, schoolops
from tests.conftest import login

MON = datetime(2026, 12, 14, 8, 0, tzinfo=checkins.TZ)


@pytest.fixture
def day(db, school, monkeypatch):
    monkeypatch.setattr(schoolops, "now_local", lambda: MON)
    p1 = Period(number=1, start_time=time(8, 30), end_time=time(9, 15))
    p2 = Period(number=2, start_time=time(9, 15), end_time=time(10, 0))
    db.add_all([p1, p2])
    db.flush()
    t, t2 = school["teacher"], school["teacher2"]
    db.add_all([TimetableEntry(section_id=school["s10"].id, day_of_week=0, period_id=p1.id, subject_id=school["math"].id, staff_id=t.id),
                TimetableEntry(section_id=school["s9"].id, day_of_week=0, period_id=p2.id, subject_id=school["sci"].id, staff_id=t.id),
                TimetableEntry(section_id=school["s9"].id, day_of_week=0, period_id=p1.id, subject_id=school["sci"].id, staff_id=t2.id)])
    db.commit()
    return {"p1": p1, "p2": p2}


def test_substitute_flow(client, school, day, db):
    head, t2 = login(client, "principal"), login(client, "teacher2")
    d = MON.date().isoformat()
    assert client.post("/api/office/substitutes/absent", headers=t2, json={"staff_id": school["teacher"].id, "on_date": d}).status_code == 403
    assert client.post("/api/office/substitutes/absent", headers=head, json={"staff_id": school["teacher"].id, "on_date": d}).status_code == 200
    r = client.get("/api/office/substitutes", headers=head, params={"on_date": d}).json()
    a = r["absent"][0]
    assert a["name"].startswith("Lakshmi") and len(a["periods"]) == 2 and r["uncovered"] == 2
    p1, p2 = a["periods"]
    assert p1["free"] == []  # Ravi teaches in period 1
    assert [f["name"] for f in p2["free"]] == ["Ravi"]
    bad = client.post("/api/office/substitutes", headers=head, json={"on_date": d, "period_id": day["p1"].id, "section_id": school["s10"].id,
                                                                     "substitute_staff_id": school["teacher2"].id})
    assert bad.status_code == 409
    ok = client.post("/api/office/substitutes", headers=head, json={"on_date": d, "period_id": day["p2"].id, "section_id": school["s9"].id,
                                                                    "substitute_staff_id": school["teacher2"].id, "note": "Revise chapter 3"})
    assert ok.status_code == 200
    mine = client.get("/api/office/substitutes/mine", headers=t2).json()
    assert mine[0]["section"] == school["s9"].label and mine[0]["for"].startswith("Lakshmi")
    n = db.scalar(select(Notification).where(Notification.title == "Substitute class"))
    assert n is not None
    assert client.get("/api/office/substitutes", headers=head, params={"on_date": d}).json()["covered"] == 1


def _sig_png() -> str:
    import base64, io
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (400, 140), "white")
    ImageDraw.Draw(im).line([(20, 100), (120, 30), (220, 110), (380, 40)], fill="black", width=6)
    b = io.BytesIO()
    im.save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def _set_sig(client):
    r = client.put("/api/office/signature", headers=login(client, "admin"), json={"image": _sig_png()})
    assert r.status_code == 200, r.text


def test_certificate_issue_print_verify_revoke(client, school, db):
    office, t = login(client, "admissions"), login(client, "teacher")
    assert client.post("/api/office/certificates", headers=t, json={"kind": "bonafide", "student_id": school["st1"].id}).status_code == 403
    r = client.post("/api/office/certificates", headers=office, json={"kind": "bonafide", "student_id": school["st1"].id})
    assert r.status_code == 409 and "Signature pending" in r.json()["detail"]
    _set_sig(client)
    c = client.post("/api/office/certificates", headers=office, json={"kind": "bonafide", "student_id": school["st1"].id,
                                                                      "purpose": "bank account"}).json()
    assert c["serial_no"].startswith("BC/") and c["serial_no"].endswith("/0001")
    c2 = client.post("/api/office/certificates", headers=office, json={"kind": "bonafide", "student_id": school["st3"].id}).json()
    assert c2["serial_no"].endswith("/0002")
    pdf = client.get(f"/api/office/certificates/{c['id']}/pdf", headers=office)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    path = c["verify_url"].split("/verify-certificate/", 1)[1]
    v = client.get(f"/api/public/certificates/{path}").json()
    assert v["valid"] and v["name"].startswith("Arjun") and set(v) == {"school", "serial", "valid", "kind", "name", "issued_on"}
    serial, sig = path.rsplit("/", 1)
    assert not client.get(f"/api/public/certificates/{serial}/000000000000").json()["valid"]
    assert client.post(f"/api/office/certificates/{c['id']}/revoke", headers=office, json={"reason": "issued by mistake"}).status_code == 200
    assert not client.get(f"/api/public/certificates/{path}").json()["valid"]
    admin = login(client, "admin")
    tp = client.get("/api/office/certificate-templates", headers=admin).json()
    assert "{name}" in tp["templates"]["study"]
    assert client.put("/api/office/certificate-templates", headers=office, json={"templates": {"study": "x {name}"}}).status_code == 403
    assert client.put("/api/office/certificate-templates", headers=admin, json={"templates": {"study": "Certified that {name} studies here."}}).status_code == 200
    s = client.post("/api/office/certificates", headers=office, json={"kind": "study", "student_id": school["st1"].id}).json()
    assert client.get(f"/api/office/certificates/{s['id']}/pdf", headers=office).status_code == 200
    tc = client.post("/api/office/certificates", headers=office, json={"kind": "transfer", "student_id": school["st1"].id,
                                                                       "reason": "family moving", "promotion": "Yes"}).json()
    assert tc["fields"]["signed_by"] and client.get(f"/api/office/certificates/{tc['id']}/pdf", headers=office).content.startswith(b"%PDF")


def test_signature_who_can_set(client, school, db):
    assert client.put("/api/office/signature", headers=login(client, "teacher"), json={"image": _sig_png()}).status_code == 403
    assert client.put("/api/office/signature", headers=login(client, "admissions"), json={"image": _sig_png()}).status_code == 403
    assert client.put("/api/office/signature", headers=login(client, "principal"), json={"image": _sig_png()}).status_code == 200
    blank = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC"
    assert client.put("/api/office/signature", headers=login(client, "admin"), json={"image": blank}).status_code == 422
    g = client.get("/api/office/signature", headers=login(client, "admissions")).json()
    assert g["set"] and "image" not in g
    g = client.get("/api/office/signature", headers=login(client, "admin")).json()
    assert g["image"].startswith("data:image/png") and g["set_by"]
    assert client.delete("/api/office/signature", headers=login(client, "admin")).status_code == 200
    assert not client.get("/api/office/signature", headers=login(client, "admin")).json()["set"]


def test_certificate_requests_online(client, school, db):
    _set_sig(client)
    par, other, stu = login(client, "9000000201"), login(client, "9000000202"), login(client, "student1")
    st1 = school["st1"].id
    assert client.post("/api/office/certificate-requests", headers=other, json={"student_id": st1, "kind": "bonafide"}).status_code == 403
    assert client.post("/api/office/certificate-requests", headers=par, json={"student_id": st1, "kind": "transfer"}).status_code == 422
    r = client.post("/api/office/certificate-requests", headers=par, json={"student_id": st1, "kind": "bonafide", "purpose": "scholarship"})
    assert r.status_code == 200 and r.json()["status"] == "requested"
    assert client.post("/api/office/certificate-requests", headers=stu, json={"student_id": st1, "kind": "bonafide"}).status_code == 409
    rid = r.json()["id"]
    hm = login(client, "principal")
    lst = client.get("/api/office/certificate-requests?status=open", headers=hm).json()
    assert [x["id"] for x in lst] == [rid]
    assert client.post(f"/api/office/certificate-requests/{rid}/issue", headers=par, json={}).status_code == 403
    assert client.post(f"/api/office/certificate-requests/{rid}/start", headers=hm).json()["status"] == "in_progress"
    done = client.post(f"/api/office/certificate-requests/{rid}/issue", headers=login(client, "director"), json={"note": "Collect the stamped copy if needed"}).json()
    assert done["status"] == "ready" and done["serial_no"].startswith("BC/")
    mine = client.get("/api/office/my-certificates", headers=stu).json()
    assert mine["requests"][0]["status_label"] == "Ready" and len(mine["certificates"]) == 1
    cid = mine["certificates"][0]["id"]
    assert client.get(f"/api/office/my-certificates/{cid}/pdf", headers=par).content.startswith(b"%PDF")
    assert client.get(f"/api/office/my-certificates/{cid}/pdf", headers=other).status_code == 404
    assert client.get("/api/office/my-certificates", headers=other).json()["certificates"] == []
    r2 = client.post("/api/office/certificate-requests", headers=par, json={"student_id": st1, "kind": "study"}).json()
    assert client.post(f"/api/office/certificate-requests/{r2['id']}/reject", headers=hm, json={"note": "Please visit the office"}).json()["status"] == "rejected"
    assert client.post(f"/api/office/certificate-requests/{r2['id']}/issue", headers=hm, json={}).status_code == 409
    from app.models import Notification, User
    uid = db.scalar(select(User.id).where(User.username == "9000000201"))
    titles = [n.title for n in db.scalars(select(Notification).where(Notification.user_id == uid))]
    assert any("ready" in t for t in titles) and any("not issued" in t for t in titles)


def test_seating_and_hall_tickets(client, school, db):
    a = Assessment(name="SA1", academic_year_id=school["year"].id, grade_ids=[school["g9"].id, school["g10"].id])
    db.add(a)
    db.flush()
    db.add_all([ExamSchedule(assessment_id=a.id, grade_id=school["g10"].id, subject_id=school["math"].id, exam_date=date(2027, 3, 1),
                             start_time=time(10, 0), end_time=time(12, 0)),
                ExamSchedule(assessment_id=a.id, grade_id=school["g9"].id, subject_id=school["sci"].id, exam_date=date(2027, 3, 1),
                             start_time=time(10, 0), end_time=time(12, 0))])
    db.commit()
    head = login(client, "principal")
    assert client.put("/api/office/exam-rooms", headers=head, json=[{"name": "Hall 1", "capacity": 2}, {"name": "Hall 2", "capacity": 5}]).status_code == 200
    plan = client.get(f"/api/office/exams/{a.id}/seating", headers=head).json()
    assert plan["students"] == 3 and plan["unseated"] == 0
    hall1 = plan["rooms"][0]["seats"]
    assert hall1[0]["section"] != hall1[1]["section"]  # neighbours from different classes
    assert client.get(f"/api/office/exams/{a.id}/seating", headers=head, params={"fmt": "pdf"}).content.startswith(b"%PDF")
    r = client.get(f"/api/office/exams/{a.id}/hall-tickets", headers=head, params={"section_id": school["s10"].id})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_gate_pass_tells_parents_in_portal(client, school, db, monkeypatch):
    monkeypatch.setattr(schoolops, "now_local", lambda: MON)
    head, t = login(client, "principal"), login(client, "teacher")
    assert client.post("/api/office/gate-passes", headers=t, json={"student_id": school["st1"].id, "collected_by": "Venkata"}).status_code == 403
    r = client.post("/api/office/gate-passes", headers=head, json={"student_id": school["st1"].id, "collected_by": "Venkata",
                                                                   "relation": "Father", "reason": "Doctor visit"})
    assert r.status_code == 200 and r.json()["parents_told"] == 1
    assert client.get("/api/office/gate-passes", headers=head, params={"on_date": MON.date().isoformat()}).json()[0]["student"].startswith("Arjun")
    n = db.scalar(select(Notification).where(Notification.title == "Early pickup"))
    assert "Venkata (Father)" in n.body
    v = client.post("/api/office/visitors", headers=head, json={"name": "Inspector", "purpose": "Visit", "to_meet": "Headmaster"}).json()
    assert v["in_time"] and v["on_date"]
    assert client.post(f"/api/office/visitors/{v['id']}/out", headers=head).json()["out_time"]


def test_library_lookup_from_card(client, school):
    lib = login(client, "librarian")
    r = client.get("/api/office/library-lookup", headers=lib, params={"code": "https://x.test/verify/s/S1/abcdef123456"}).json()
    assert r["name"].startswith("Arjun") and r["loans"] == []
    assert client.get("/api/office/library-lookup", headers=lib, params={"code": "A003"}).json()["name"].startswith("Charan")
    assert client.get("/api/office/library-lookup", headers=lib, params={"code": "nope"}).status_code == 404
    assert client.get("/api/office/library-lookup", headers=login(client, "teacher"), params={"code": "S1"}).status_code == 403


def test_fee_reminder_before_due_date_portal_only(client, school, db):
    db.add(FeeInvoice(invoice_no="INV-T1", student_id=school["st1"].id, academic_year_id=school["year"].id, title="Term 2",
                      issue_date=date.today(), due_date=date.today() + timedelta(days=3), net_amount=Decimal("1000"), status="unpaid"))
    db.commit()
    acc = login(client, "accounts")
    r = client.post("/api/fees/reminders", headers=acc, params={"due_within_days": 7}).json()
    assert r["families_notified"] == 1
    n = db.scalar(select(Notification).where(Notification.title == "Fee reminder"))
    assert "by " in n.body

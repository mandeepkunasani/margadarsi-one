"""Teacher portal classroom tools: substitutions, hall tickets, discipline, meeting requests, live sessions and class fees."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.models import (Assessment, ClassSession, ExamSchedule, FeeInvoice, Notification, Period, SubstituteAssignment,
                        TimetableEntry)
from tests.conftest import login

IST = timezone(timedelta(hours=5, minutes=30))


def _next_school_day(d: date) -> date:
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def test_substitution_cancel_flow(client, school, db):
    p = Period(number=3, start_time=time(10, 15), end_time=time(11, 0))
    db.add(p)
    db.flush()
    d = _next_school_day(date.today())
    a = SubstituteAssignment(on_date=d, period_id=p.id, section_id=school["s10"].id, subject_id=school["math"].id,
                             absent_staff_id=school["teacher"].id, substitute_staff_id=school["teacher2"].id)
    db.add(a)
    db.commit()
    t, t2, hm = login(client, "teacher"), login(client, "teacher2"), login(client, "principal")
    mine = client.get("/api/class/substitutions", headers=t).json()
    assert len(mine["covered"]) == 1 and mine["covering"] == []
    assert len(client.get("/api/class/substitutions", headers=t2).json()["covering"]) == 1
    assert client.post(f"/api/class/substitutions/{a.id}/cancel-request", headers=t, json={"reason": "family emergency"}).status_code == 403
    r = client.post(f"/api/class/substitutions/{a.id}/cancel-request", headers=t2, json={"reason": "family emergency"})
    assert r.status_code == 200 and r.json()["cancel_status"] == "requested"
    assert client.post(f"/api/class/substitutions/{a.id}/cancel-decision", headers=t2, json={"accept": True}).status_code == 403
    assert len(client.get("/api/class/substitutions/cancel-requests", headers=hm).json()) == 1
    r = client.post(f"/api/class/substitutions/{a.id}/cancel-decision", headers=hm, json={"accept": False, "note": "Please take it"})
    assert r.json()["cancel_status"] == "rejected"
    client.post(f"/api/class/substitutions/{a.id}/cancel-request", headers=t2, json={"reason": "fever since morning"})
    r = client.post(f"/api/class/substitutions/{a.id}/cancel-decision", headers=hm, json={"accept": True})
    assert r.json()["cancel_status"] == "accepted"
    db.refresh(a)
    assert a.is_archived
    assert client.get("/api/class/substitutions", headers=t).json()["covered"] == []


def test_discipline_and_parents_see_it(client, school, db):
    t, t2, parent, other, admin = (login(client, u) for u in ("teacher", "teacher2", "9000000201", "9000000202", "admin"))
    body = {"student_id": school["st1"].id, "category": "Homework", "description": "Did not bring homework three days in a row"}
    assert client.post("/api/class/discipline", headers=t2, json=body).status_code == 403
    r = client.post("/api/class/discipline", headers=t, json=body)
    assert r.status_code == 200, r.text
    assert [x["category"] for x in client.get("/api/class/discipline", headers=parent).json()] == ["Homework"]
    assert client.get("/api/class/discipline", headers=other).json() == []
    assert len(client.get("/api/class/discipline", headers=admin).json()) == 1
    assert client.get("/api/class/discipline", headers=t2).json() == []
    assert db.scalar(select(Notification).where(Notification.title.like("Note from school%"))) is not None
    assert client.delete(f"/api/class/discipline/{r.json()['id']}", headers=t2).status_code == 403
    assert client.delete(f"/api/class/discipline/{r.json()['id']}", headers=t).status_code == 200


def test_meeting_requests_both_ways(client, school):
    t, parent, other = login(client, "teacher"), login(client, "9000000201"), login(client, "9000000202")
    at = (datetime.now(IST) + timedelta(days=2)).replace(hour=15, minute=30, second=0, microsecond=0)
    tl = client.get("/api/class/meeting-requests/teachers", headers=parent).json()
    assert any(x["student_id"] == school["st1"].id and x["teachers"] for x in tl)
    r = client.post("/api/class/meeting-requests", headers=parent,
                    json={"student_id": school["st1"].id, "reason": "Talk about maths marks", "proposed_at": at.isoformat(), "mode": "video"})
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    assert client.post(f"/api/class/meeting-requests/{mid}/answer", headers=parent, json={"action": "accept"}).status_code == 409
    assert client.post(f"/api/class/meeting-requests/{mid}/answer", headers=other, json={"action": "accept"}).status_code == 403
    r = client.post(f"/api/class/meeting-requests/{mid}/answer", headers=t, json={"action": "accept"})
    assert r.json()["status"] == "accepted" and r.json()["join_url"].startswith("https://meet.jit.si/")
    # teacher asks a parent; the parent suggests another time, the teacher accepts
    r = client.post("/api/class/meeting-requests", headers=t, json={"student_id": school["st3"].id, "reason": "Behaviour in class"})
    mid2 = r.json()["id"]
    assert r.json()["from"] == "teacher"
    assert any(x["to_answer"] for x in client.get("/api/class/meeting-requests", headers=other).json())
    r = client.post(f"/api/class/meeting-requests/{mid2}/answer", headers=other, json={"action": "suggest", "at": at.isoformat()})
    assert r.status_code == 200 and r.json()["from"] == "parent"
    assert client.post(f"/api/class/meeting-requests/{mid2}/answer", headers=t, json={"action": "accept"}).json()["status"] == "accepted"


def test_class_meeting_and_doubt_sessions(client, school, db):
    t, t2, parent, kid, other, hm = (login(client, u) for u in ("teacher", "teacher2", "9000000201", "student1", "9000000202", "principal"))
    assert client.post("/api/class/sessions/class", headers=t2, json={}).status_code == 403
    r = client.post("/api/class/sessions/class", headers=t, json={"title": "Term 2 plan"})
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    assert client.post("/api/class/sessions/class", headers=t, json={}).status_code == 409
    j = client.post(f"/api/class/sessions/{sid}/join", headers=parent)
    assert j.status_code == 200 and j.json()["join_url"].startswith("https://meet.jit.si/MargadarsiClass")
    assert client.post(f"/api/class/sessions/{sid}/join", headers=kid).status_code == 403  # class meetings are for parents
    client.post(f"/api/class/sessions/{sid}/end", headers=t)
    # doubt session: student asks, teacher schedules in a free period, parent can see and join
    r = client.post("/api/class/sessions/doubt", headers=kid, json={"subject_id": school["math"].id, "doubt": "How do I factorise x^2 - 5x + 6?"})
    assert r.status_code == 200, r.text
    did = r.json()["id"]
    assert any(s["id"] == did for s in client.get("/api/class/sessions", headers=parent).json()["sessions"])
    assert not any(s["id"] == did for s in client.get("/api/class/sessions", headers=other).json()["sessions"])
    # a timetable period clashes; a free time works
    p = Period(number=5, start_time=time(14, 0), end_time=time(14, 45))
    db.add(p)
    db.flush()
    d = _next_school_day(date.today())
    db.add(TimetableEntry(section_id=school["s10"].id, period_id=p.id, day_of_week=d.weekday(), subject_id=school["math"].id,
                          staff_id=school["teacher"].id))
    db.commit()
    busy = datetime.combine(d, time(14, 10), IST)
    free = datetime.combine(d, time(16, 30), IST)
    assert client.post(f"/api/class/sessions/{did}/schedule", headers=t, json={"at": busy.isoformat()}).status_code == 422
    r = client.post(f"/api/class/sessions/{did}/schedule", headers=t, json={"at": free.isoformat(), "open_to_section": True})
    assert r.status_code == 200, r.text
    assert any(s["id"] == did for s in client.get("/api/class/sessions", headers=other).json()["sessions"])  # st3 is in 10-A
    assert client.post(f"/api/class/sessions/{did}/join", headers=kid).status_code == 409  # not started yet
    s = db.get(ClassSession, did)
    s.status = "live"
    db.commit()
    assert client.post(f"/api/class/sessions/{did}/join", headers=kid).status_code == 200
    log = [x for x in client.get("/api/class/sessions", headers=hm).json()["sessions"] if x["id"] == did][0]["log"]
    assert [x["role"] for x in log] == ["student"]


def test_class_fees_and_reminder(client, school, db):
    t, t2, parent, hm = login(client, "teacher"), login(client, "teacher2"), login(client, "9000000201"), login(client, "principal")
    db.add(FeeInvoice(invoice_no="INV-T1", student_id=school["st1"].id, academic_year_id=school["year"].id,
                      issue_date=date.today(), due_date=date.today() + timedelta(days=10), title="Term 1", gross_amount=Decimal("10000"),
                      net_amount=Decimal("10000"), paid_amount=Decimal("4000"), status="partial"))
    db.add(FeeInvoice(invoice_no="INV-T2", student_id=school["st3"].id, academic_year_id=school["year"].id,
                      issue_date=date.today(), due_date=date.today(), title="Term 1", gross_amount=Decimal("10000"),
                      net_amount=Decimal("10000"), paid_amount=Decimal("10000"), status="paid"))
    db.commit()
    f = client.get("/api/class/fees", headers=t).json()
    assert f["section"] and f["totals"]["due"] == 6000 and f["paid_count"] == 1 and f["owing_count"] == 1
    assert client.get("/api/class/fees", headers=t2, params={"section_id": school["s10"].id}).status_code == 403
    assert client.get("/api/class/fees", headers=parent, params={"section_id": school["s10"].id}).status_code == 403
    assert client.get("/api/class/fees", headers=hm, params={"section_id": school["s10"].id}).status_code == 403
    assert client.post("/api/class/fees/remind", headers=t, json={}).json()["families_notified"] == 1
    assert db.scalar(select(Notification).where(Notification.title.like("Fee reminder from the class teacher%"))) is not None
    assert client.get("/api/class/timetable", headers=t).status_code == 200


def test_family_hall_ticket(client, school, db):
    a = Assessment(name="FA 3", academic_year_id=school["year"].id, start_date=date.today() + timedelta(days=5),
                   end_date=date.today() + timedelta(days=8))
    db.add(a)
    db.flush()
    db.add(ExamSchedule(assessment_id=a.id, grade_id=school["s10"].grade_id, subject_id=school["math"].id,
                        exam_date=date.today() + timedelta(days=5), start_time=time(10, 0), end_time=time(12, 0)))
    db.commit()
    parent, other, t = login(client, "9000000201"), login(client, "9000000202"), login(client, "teacher")
    v = client.get("/api/class/exams", headers=parent).json()
    assert v["role"] == "family" and [x["student"] for x in v["exams"]] == ["Arjun"]
    r = client.get(f"/api/class/exams/{a.id}/hall-ticket", headers=parent, params={"student_id": school["st1"].id})
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    assert client.get(f"/api/class/exams/{a.id}/hall-ticket", headers=other, params={"student_id": school["st1"].id}).status_code == 403
    assert client.get("/api/class/exams", headers=t).json()["exams"][0]["section"]
    assert client.get(f"/api/class/exams/{a.id}/hall-ticket", headers=t, params={"section_id": school["s10"].id}).status_code == 200


def test_my_students_scoped(client, school):
    r = client.get("/api/class/discipline/students", headers=login(client, "teacher"))
    assert r.status_code == 200
    secs = {x["section"] for x in r.json()}
    assert secs  # teacher sees their own classes only
    r2 = client.get("/api/class/discipline/students", headers=login(client, "9000000201"))
    assert r2.status_code == 200 and r2.json() == []

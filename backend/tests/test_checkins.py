"""Staff attendance by QR scan or manual entry, accepted by school leaders, with a location check."""
from datetime import datetime, time
from urllib.parse import parse_qs, urlparse

import pytest

from app.models import Period, StaffAttendance, StaffCheckin, TimetableEntry
from app.routers import checkins
from tests.conftest import login

MON = datetime(2026, 12, 14, 9, 5, tzinfo=checkins.TZ)  # a Monday, not a holiday


@pytest.fixture
def day(db, school, monkeypatch):
    monkeypatch.setattr(checkins, "now_local", lambda: MON)
    p1 = Period(number=1, start_time=time(8, 30), end_time=time(9, 15))
    p2 = Period(number=2, start_time=time(9, 15), end_time=time(10, 0))
    db.add_all([p1, p2])
    db.flush()
    t = school["teacher"]
    db.add_all([TimetableEntry(section_id=school["s10"].id, day_of_week=0, period_id=p1.id, subject_id=school["math"].id, staff_id=t.id),
                TimetableEntry(section_id=school["s9"].id, day_of_week=0, period_id=p2.id, subject_id=school["sci"].id, staff_id=t.id)])
    db.commit()
    return {"p1": p1, "p2": p2}


def _token(client, h, which):
    posters = client.get("/api/staff-checkins/posters", headers=h).json()["posters"]
    code = next(x["code"] for x in posters if x["code"] == which)
    r = client.get("/api/staff-checkins/posters.pdf", headers=h, params={"which": code})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        return checkins.poster_token(db, code)
    finally:
        db.close()


def test_scan_waits_for_approval_then_counts(client, school, day, db):
    admin, teacher, driver = login(client, "admin"), login(client, "teacher"), login(client, "driver")
    tok = _token(client, admin, f"c{school['s10'].id}")
    assert client.get("/api/staff-checkins/place", headers=teacher, params={"token": tok}).json()["label"] == school["s10"].label
    r = client.post("/api/staff-checkins/scan", headers=teacher, json={"token": tok})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["status"] == "pending" and c["period"] == 1 and c["where"] == school["s10"].label
    # scanning again is not a second entry
    assert client.post("/api/staff-checkins/scan", headers=teacher, json={"token": tok}).json()["already"] is True
    # wrong class for this period, and staff with no period there
    tok9 = _token(client, admin, f"c{school['s9'].id}")
    bad = client.post("/api/staff-checkins/scan", headers=teacher, json={"token": tok9})
    assert bad.status_code == 400 and "next one is period 2" in bad.json()["detail"]
    assert client.post("/api/staff-checkins/scan", headers=driver, json={"token": tok}).status_code == 400
    # nothing in staff attendance until accepted
    assert db.query(StaffAttendance).count() == 0
    # only approvers see and decide
    assert client.get("/api/staff-checkins", headers=teacher).status_code == 403
    for who in ("principal", "director"):
        assert client.get("/api/staff-checkins", headers=login(client, who)).status_code == 200
    ok = client.post(f"/api/staff-checkins/{c['id']}/decide", headers=login(client, "principal"), json={"decision": "approve"})
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    db.expire_all()
    row = db.query(StaffAttendance).one()
    assert row.status == "present" and row.staff_id == school["teacher"].id
    grid = client.get("/api/staff-checkins/grid", headers=admin).json()
    t = next(x for x in grid["teachers"] if x["staff_id"] == school["teacher"].id)
    assert [p["state"] for p in t["periods"]] == ["approved", "upcoming"] and t["attended"] == 1
    # turning it down removes the day's present mark again
    client.post(f"/api/staff-checkins/{c['id']}/decide", headers=admin, json={"decision": "reject", "note": "not in class"})
    db.expire_all()
    assert db.query(StaffAttendance).count() == 0


def test_office_scan_manual_entry_and_month(client, school, day, db):
    admin, driver, teacher = login(client, "admin"), login(client, "driver"), login(client, "teacher")
    tok = _token(client, admin, "o")
    assert client.post("/api/staff-checkins/scan", headers=driver, json={"token": tok}).json()["place"] == "office"
    m = client.post("/api/staff-checkins/manual", headers=teacher, json={"period_id": day["p2"].id, "reason": "Phone battery was dead"})
    assert m.status_code == 200, m.text and m.json()["method"] == "manual"
    assert client.post("/api/staff-checkins/manual", headers=teacher, json={"period_id": 999, "reason": "x x x"}).status_code == 400
    assert client.get("/api/staff-checkins/pending-count", headers=admin).json()["pending"] == 2
    assert client.post("/api/staff-checkins/approve-all", headers=admin, json={"on": "2026-12-14"}).json()["approved"] == 2
    mine = client.get("/api/staff-checkins/mine", headers=teacher).json()
    assert [p["state"] for p in mine["day"]["periods"]] == ["now", "approved"]
    month = client.get("/api/staff-checkins/month", headers=admin, params={"year": 2026, "month": 12}).json()
    drv = next(r for r in month["rows"] if r["staff_id"] == school["driver"].id)
    assert drv["unit"] == "days" and drv["attended"] == 1
    # an old poster stops working once replaced
    client.post("/api/staff-checkins/posters/rotate", headers=admin, json={"which": "o"})
    r = client.post("/api/staff-checkins/scan", headers=login(client, "attendant"), json={"token": tok})
    assert r.status_code == 400 and "replaced" in r.json()["detail"]
    assert client.post("/api/staff-checkins/scan", headers=driver, json={"token": "o.1.forged"}).status_code == 400


def test_location_check(client, school, day, db):
    admin, teacher = login(client, "admin"), login(client, "teacher")
    assert client.put("/api/staff-checkins/settings", headers=teacher, json={"lat": 16.4, "lng": 81.3}).status_code == 403
    s = client.put("/api/staff-checkins/settings", headers=admin, json={"lat": 16.40000, "lng": 81.30000, "radius_m": 50})
    assert s.json()["set"] is True
    tok = _token(client, admin, f"c{school['s10'].id}")
    no = client.post("/api/staff-checkins/scan", headers=teacher, json={"token": tok})
    assert no.status_code == 400 and "allow location" in no.json()["detail"]
    far = client.post("/api/staff-checkins/scan", headers=teacher, json={"token": tok, "lat": 16.4010, "lng": 81.3, "accuracy": 10})
    assert far.status_code == 400 and "within 50 m" in far.json()["detail"]
    near = client.post("/api/staff-checkins/scan", headers=teacher, json={"token": tok, "lat": 16.40020, "lng": 81.3, "accuracy": 10})
    assert near.status_code == 200 and near.json()["distance_m"] == 22 and near.json()["location"] == "ok" and near.json()["status"] == "approved"
    db.expire_all()
    assert db.query(StaffAttendance).one().status == "present"  # counted with no approval
    assert db.query(StaffCheckin).count() == 1
    # without location the manual request still goes in, flagged for the approver
    m = client.post("/api/staff-checkins/manual", headers=teacher, json={"period_id": day["p2"].id, "reason": "Location would not turn on"})
    assert m.status_code == 200 and m.json()["location"] == "unavailable"


def test_leaders_set_their_own_id_photo(client, school):
    from tests.test_extras import _upload
    admin, director, teacher = login(client, "admin"), login(client, "director"), login(client, "teacher")
    url = _upload(client, admin, "staff_photo").json()["url"]
    assert client.put("/api/profiles/me/photo", headers=teacher, json={"url": url}).status_code == 200  # once
    assert client.put("/api/profiles/me/photo", headers=teacher, json={"url": url}).status_code == 403  # then only the office
    assert client.put("/api/profiles/me/photo", headers=director, json={"url": url}).status_code == 200
    card = client.get("/api/id-cards/me", headers=director).json()[0]
    assert card["photo"]
    cards = client.get("/api/id-cards/staff", headers=admin).json()["cards"]
    adm = next(c for c in cards if c["role"] == "Administrator")
    assert client.put(f"/api/profiles/users/{adm['user_id']}/photo", headers=admin, json={"url": url}).status_code == 200
    assert client.get("/api/id-cards/students", headers=admin, params={"section_id": school["s10"].id}).status_code == 200


def test_approvers_mark_directly_and_register_shows(client, school, day, db):
    admin, teacher = login(client, "admin"), login(client, "teacher")
    t, drv = school["teacher"], school["driver"]
    # teachers can't mark others
    assert client.post("/api/staff-checkins/mark", headers=teacher, json={"staff_id": t.id, "status": "present", "reason": "came"}).status_code == 403
    # one period present, no request needed
    r = client.post("/api/staff-checkins/mark", headers=admin, json={"staff_id": t.id, "status": "present", "period_id": day["p1"].id, "reason": "Saw in class"})
    assert r.status_code == 200 and r.json()["updated"] == 1, r.text
    g = client.get("/api/staff-checkins/grid", headers=admin).json()
    row = next(x for x in g["teachers"] if x["staff_id"] == t.id)
    assert [p["state"] for p in row["periods"]] == ["approved", "upcoming"] and row["periods"][0]["method"] == "admin"
    assert db.query(StaffAttendance).filter_by(staff_id=t.id).one().status == "present"
    # whole day on leave covers every period and the payroll register
    r = client.post("/api/staff-checkins/mark", headers=admin, json={"staff_id": t.id, "status": "leave", "reason": "Family function"})
    assert r.status_code == 200
    row = next(x for x in client.get("/api/staff-checkins/grid", headers=admin).json()["teachers"] if x["staff_id"] == t.id)
    assert [p["state"] for p in row["periods"]] == ["leave", "leave"]
    db.expire_all()
    assert db.query(StaffAttendance).filter_by(staff_id=t.id).one().status == "leave"
    # a future day and a too-short reason are refused
    assert client.post("/api/staff-checkins/mark", headers=admin, json={"staff_id": t.id, "status": "present", "on_date": "2026-12-20", "reason": "x"}).status_code == 422
    assert client.post("/api/staff-checkins/mark", headers=admin, json={"staff_id": t.id, "status": "present", "on_date": "2026-12-15", "reason": "early"}).status_code == 400
    # the HR day register now shows on the new board too
    assert client.post("/api/attendance/staff/mark", headers=admin, json={"date": "2026-12-14", "records": [{"staff_id": drv.id, "status": "present"}]}).status_code == 200
    other = next(x for x in client.get("/api/staff-checkins/grid", headers=admin).json()["others"] if x["staff_id"] == drv.id)
    assert other["office"]["state"] == "approved" and other["office"]["method"] == "register"
    m = next(x for x in client.get("/api/staff-checkins/month", headers=admin, params={"year": 2026, "month": 12}).json()["rows"] if x["staff_id"] == drv.id)
    assert m["attended"] >= 1

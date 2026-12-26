"""QR gate passes: parent pass, student pass for someone else (photo needed), visitor pass, watchman scan."""
from tests.conftest import login, make_user


def _png():
    import base64
    return base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def test_parent_pass_scanned_by_watchman(client, school, db):
    make_user(db, "watch1", "watchman")
    db.commit()
    w0 = login(client, "watch1")
    par = login(client, "9000000201")
    # parents and students can't make passes any more; the office or the class teacher does
    assert client.post("/api/gate/passes", headers=par, json={"student_id": school["st1"].id, "guardian_id": school["g1"].id}).status_code == 403
    assert client.post("/api/gate/passes", headers=login(client, "student1"), json={"student_id": school["st1"].id,
                       "guardian_id": school["g1"].id}).status_code == 403
    assert client.post("/api/gate/passes", headers=w0, json={"student_id": school["st1"].id, "guardian_id": school["g1"].id}).status_code == 403
    r = client.post("/api/gate/passes", headers=login(client, "admin"), json={"student_id": school["st1"].id, "guardian_id": school["g1"].id, "reason": "Doctor"})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["registered"] and t["collector_name"] == "Venkata" and t["qr_text"].startswith("MOGATE:") and "<svg" in t["qr_svg"]
    # the parent sees it (with the QR) in their portal, but can't cancel it
    assert any(x["id"] == t["id"] and x["qr_svg"] for x in client.get("/api/gate/passes/mine", headers=par).json()["passes"])
    assert client.post(f"/api/gate/passes/{t['id']}/cancel", headers=par).status_code == 404
    w = login(client, "watch1")
    s = client.get("/api/gate/scan", headers=w, params={"code": t["qr_text"]}).json()
    assert s["ok"] and not s["needs_photo"] and s["student"]
    a = client.post("/api/gate/scan/admit", headers=w, json={"code": t["qr_text"]})
    assert a.status_code == 200 and a.json()["parents_told"] >= 1
    # used once only
    assert client.post("/api/gate/scan/admit", headers=w, json={"code": t["qr_text"]}).status_code == 409
    assert not client.get("/api/gate/scan", headers=w, params={"code": t["qr_text"]}).json()["ok"]
    # it appears in the office's early pickups
    rows = client.get("/api/office/gate-passes", headers=login(client, "admin")).json()
    assert any(x["by_qr"] for x in rows)
    # an unknown code is refused
    assert client.get("/api/gate/scan", headers=w, params={"code": "MOGATE:nope"}).status_code == 404
    # parents can't scan
    assert client.get("/api/gate/scan", headers=par, params={"code": t["qr_text"]}).status_code == 403


def test_student_pass_for_someone_else_needs_photo(client, school, db):
    make_user(db, "watch2", "watchman")
    db.commit()
    stu = login(client, "teacher")  # class teacher of st1
    assert client.post("/api/gate/passes", headers=stu, json={"student_id": school["st1"].id, "collector_name": "Raju"}).status_code == 422
    assert client.get("/api/gate/students", headers=stu).json()
    assert client.post("/api/gate/passes", headers=login(client, "teacher2"), json={"student_id": school["st1"].id,
                       "guardian_id": school["g1"].id}).status_code == 403
    t = client.post("/api/gate/passes", headers=stu, json={"student_id": school["st1"].id, "collector_name": "Raju Kumar",
                                                          "collector_relation": "Uncle", "collector_phone": "9876543210"}).json()
    assert not t["registered"] and t["needs_photo"]
    w = login(client, "watch2")
    assert client.post("/api/gate/scan/admit", headers=w, json={"code": t["qr_text"]}).status_code == 422  # no photo yet
    up = client.post("/api/media", headers=w, files={"file": ("p.png", _png(), "image/png")}, data={"purpose": "gate_photo"})
    assert up.status_code == 200, up.text
    a = client.post("/api/gate/scan/admit", headers=w, json={"code": t["qr_text"], "photo_url": up.json()["url"]})
    assert a.status_code == 200, a.text
    rows = client.get("/api/office/gate-passes", headers=login(client, "admin")).json()
    assert any(x["photo_view"] for x in rows)
    # a student can also pick a registered parent: no photo needed
    t2 = client.post("/api/gate/passes", headers=stu, json={"student_id": school["st1"].id, "guardian_id": school["g1"].id}).json()
    assert t2["registered"] and not t2["needs_photo"]


def test_visitor_pass_writes_visitor_log(client, school, db):
    make_user(db, "watch3", "watchman")
    db.commit()
    par = login(client, "9000000201")
    t = client.post("/api/gate/passes", headers=login(client, "admin"), json={"student_id": school["st1"].id, "guardian_id": school["g1"].id, "kind": "visit", "to_meet": "Class teacher",
                                                          "reason": "Meet about marks"}).json()
    w = login(client, "watch3")
    assert client.post("/api/gate/scan/admit", headers=w, json={"code": t["qr_text"]}).status_code == 200
    vis = client.get("/api/office/visitors", headers=login(client, "admin")).json()["items"]
    assert any(v["name"] == "Venkata" and v["to_meet"] == "Class teacher" for v in vis)
    mine = client.get("/api/gate/passes/mine", headers=par).json()
    assert mine["passes"] and mine["students"]


def test_class_teacher_and_current_period_teacher_can_scan(client, school, db):
    from datetime import datetime, timedelta
    from app.models import Period, TimetableEntry
    from app.routers.checkins import now_local
    par = login(client, "admin")
    t = client.post("/api/gate/passes", headers=par, json={"student_id": school["st1"].id, "guardian_id": school["g1"].id}).json()
    other = login(client, "teacher2")   # teaches another class, not now
    assert client.get("/api/gate/scan", headers=other, params={"code": t["qr_text"]}).status_code == 403
    assert client.post("/api/gate/scan/admit", headers=other, json={"code": t["qr_text"]}).status_code == 403
    now = now_local()
    if now.weekday() <= 5:  # teacher2 takes st1's class this period: now allowed
        st, en = (datetime.combine(now.date(), now.time()) - timedelta(minutes=20)).time(), (datetime.combine(now.date(), now.time()) + timedelta(minutes=20)).time()
        if st < en:
            per = Period(number=91, start_time=st, end_time=en, is_break=False)
            db.add(per)
            db.flush()
            db.add(TimetableEntry(section_id=school["st1"].section_id, day_of_week=now.weekday(), period_id=per.id,
                                  subject_id=school["sci"].id, staff_id=school["teacher2"].id, room=""))
            db.commit()
            assert client.get("/api/gate/scan", headers=other, params={"code": t["qr_text"]}).status_code == 200
    ct = login(client, "teacher")       # class teacher of st1's class
    assert client.get("/api/gate/scan", headers=ct, params={"code": t["qr_text"]}).json()["ok"]
    assert client.post("/api/gate/scan/admit", headers=ct, json={"code": t["qr_text"]}).status_code == 200
    assert client.get("/api/gate/today", headers=ct).status_code == 200
    # visitor passes stay with the gate
    v = client.post("/api/gate/passes", headers=par, json={"student_id": school["st1"].id, "kind": "visit", "guardian_id": school["g1"].id}).json()
    assert client.get("/api/gate/scan", headers=ct, params={"code": v["qr_text"]}).status_code == 403

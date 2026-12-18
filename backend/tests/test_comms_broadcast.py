from tests.conftest import login


def test_leader_broadcast_and_class_update(client, school):
    h = login(client, "admin")
    pv = client.get("/api/comms/broadcast/preview", headers=h)
    assert pv.status_code == 200, pv.text
    assert pv.json()["whatsapp"] == "not_configured"
    r = client.post("/api/comms/broadcast", headers=h, json={"title": "PTM on Saturday", "body": "Please come at 10 AM.", "section_ids": []})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["whatsapp"] == "not set up yet" and d["share_link"].startswith("https://wa.me/?text=")
    assert any(m["title"] == "PTM on Saturday" for m in client.get("/api/comms/broadcasts", headers=h).json())
    assert client.get("/api/comms/my-classes", headers=h).status_code == 200


def test_parent_cannot_broadcast(client, school):
    h = login(client, "9000000201")
    assert client.post("/api/comms/broadcast", headers=h, json={"title": "Hello", "body": "Hello all"}).status_code == 403


def test_class_teacher_scope_and_updates(client, school, db):
    from app.models import TeacherAssignment
    h = login(client, "teacher")  # class teacher of Class 10 A
    s9, s10 = school["s9"].id, school["s10"].id
    assert client.post("/api/comms/broadcast", headers=h, json={"title": "Class 10 note", "body": "Bring the record book", "section_ids": [s10]}).status_code == 200
    assert client.post("/api/comms/broadcast", headers=h, json={"title": "Other class", "body": "Not mine", "section_ids": [s9]}).status_code == 403
    # a subject teacher of Class 10 A writes to its class teacher
    db.add(TeacherAssignment(staff_id=school["teacher2"].id, section_id=s10, subject_id=school["sci"].id))
    db.commit()
    h2 = login(client, "teacher2")
    r = client.post("/api/comms/class-update", headers=h2, json={"section_id": s10, "student_id": school["st1"].id,
                                                                  "subject": "Science record", "body": "Record not submitted"})
    assert r.status_code == 200, r.text
    assert r.json()["class_teacher"].startswith("Lakshmi")
    threads = client.get("/api/comms/threads", headers=h).json()
    assert any("Class update" in t["subject"] for t in threads)
    # no class teacher on Class 9 A
    assert client.post("/api/comms/class-update", headers=h2, json={"section_id": s9, "subject": "Note", "body": "Hello"}).status_code == 422

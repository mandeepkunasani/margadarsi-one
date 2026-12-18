"""Undoing a transfer puts the student back in their own seat, even when the section is at its limit."""
from app.models import Section, Student
from tests.conftest import login


def test_undo_transfer_into_full_section(client, school, db):
    admin = login(client, "admin")
    st = school["st1"]
    sec = db.get(Section, st.section_id)
    r = client.post("/api/students/lifecycle", headers=admin, json={"student_ids": [st.id], "action": "transfer", "notes": "by mistake"})
    assert r.status_code == 200
    # the section fills up while they are away
    sec.capacity = db.query(Student).filter_by(section_id=sec.id, status="active").count()
    db.commit()
    # editing the record without changing the section is not blocked
    assert client.patch(f"/api/students/records/{st.id}", headers=admin, json={"section_id": sec.id, "status": "active"}).status_code == 200
    client.post("/api/students/lifecycle", headers=admin, json={"student_ids": [st.id], "action": "transfer"})
    r = client.post(f"/api/students/{st.id}/undo-exit", headers=admin, json={})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(Student, st.id).status == "active" and db.get(Student, st.id).section_id == sec.id
    assert client.post(f"/api/students/{st.id}/undo-exit", headers=admin, json={}).status_code == 400
    assert client.post(f"/api/students/{st.id}/undo-exit", headers=login(client, "teacher"), json={}).status_code == 403
    hist = client.get(f"/api/students/{st.id}/history", headers=admin).json()
    assert any(h["event"] == "transferred_undone" for h in hist)

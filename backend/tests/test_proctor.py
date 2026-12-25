from tests.conftest import login, make_user

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 200


def _quiz(client, school, proctored=True):
    from app.models import Section
    h = login(client, "admin")
    q = client.post("/api/learn/quizzes", headers=h, json={"title": "Watched test", "section_id": school["s10"].id, "subject_id": school["math"].id,
                                                          "status": "open", "proctored": proctored,
                                                          "questions": [{"text": "2+2?", "options": ["3", "4"], "answer": 1}]})
    assert q.status_code == 200, q.text
    return q.json()


def test_proctored_test_needs_camera_and_screen_and_is_watched(client, school, db):
    q = _quiz(client, school)
    stu = login(client, "student1")
    qid = q["id"]
    item = client.get(f"/api/learn/quizzes/{qid}", headers=stu).json()["items"][0]
    # cannot hand in without sharing
    assert client.post(f"/api/learn/quizzes/{qid}/attempt", headers=stu, json={"answers": {str(item["id"]): 1}}).status_code == 409
    assert client.post(f"/api/learn/quizzes/{qid}/proctor/start", headers=stu, json={"camera": True, "screen": False}).status_code == 422
    sid = client.post(f"/api/learn/quizzes/{qid}/proctor/start", headers=stu, json={"camera": True, "screen": True}).json()["session_id"]
    assert client.post(f"/api/learn/proctor/{sid}/frame?kind=camera", headers={**stu, "Content-Type": "image/jpeg"}, content=JPEG).status_code == 200
    assert client.post(f"/api/learn/proctor/{sid}/frame?kind=screen", headers={**stu, "Content-Type": "image/jpeg"}, content=JPEG).status_code == 200
    client.post(f"/api/learn/proctor/{sid}/event", headers=stu, json={"kind": "tab_hidden"})
    # the class teacher watches
    t = login(client, "teacher")
    w = client.get(f"/api/learn/quizzes/{qid}/proctor", headers=t).json()
    me = next(r for r in w["students"] if r["session_id"] == sid)
    assert me["online"] and me["warnings"] == 1 and me["camera_at"]
    img = client.get(f"/api/learn/proctor/{sid}/frame/camera", headers=t)
    assert img.status_code == 200 and img.content == JPEG
    # a parent can't watch
    assert client.get(f"/api/learn/quizzes/{qid}/proctor", headers=login(client, "9000000202")).status_code == 403
    r = client.post(f"/api/learn/quizzes/{qid}/attempt", headers=stu, json={"answers": {str(item["id"]): 1}})
    assert r.status_code == 200 and r.json()["attempt"]["score"] == 1


def test_teacher_can_stop_a_cheating_student(client, school, db):
    q = _quiz(client, school)
    stu = login(client, "student1")
    sid = client.post(f"/api/learn/quizzes/{q['id']}/proctor/start", headers=stu, json={"camera": True, "screen": True}).json()["session_id"]
    assert client.post(f"/api/learn/proctor/{sid}/stop", headers=login(client, "teacher"), json={"reason": "Phone in hand"}).status_code == 200
    assert client.get(f"/api/learn/proctor/{sid}/status", headers=stu).json()["status"] == "stopped"
    item = client.get(f"/api/learn/quizzes/{q['id']}", headers=stu).json()["items"][0]
    assert client.post(f"/api/learn/quizzes/{q['id']}/attempt", headers=stu, json={"answers": {str(item["id"]): 1}}).status_code == 409


def test_cancel_reconduct_and_allow_again(client, school, db):
    q = _quiz(client, school, proctored=False)
    stu = login(client, "student1")
    item = client.get(f"/api/learn/quizzes/{q['id']}", headers=stu).json()["items"][0]
    assert client.post(f"/api/learn/quizzes/{q['id']}/attempt", headers=stu, json={"answers": {str(item["id"]): 1}}).status_code == 200
    t = login(client, "teacher")
    assert client.post(f"/api/learn/quizzes/{q['id']}/cancel", headers=t, json={"reason": "Paper leaked"}).json()["attempts_set_aside"] == 1
    assert client.post(f"/api/learn/quizzes/{q['id']}/reconduct", headers=t, json={}).json()["status"] == "open"
    item = client.get(f"/api/learn/quizzes/{q['id']}", headers=stu).json()["items"][0]
    assert client.post(f"/api/learn/quizzes/{q['id']}/attempt", headers=stu, json={"answers": {str(item["id"]): 0}}).status_code == 200
    # a stopped student allowed again
    q2 = _quiz(client, school)
    sid = client.post(f"/api/learn/quizzes/{q2['id']}/proctor/start", headers=stu, json={"camera": True, "screen": True}).json()["session_id"]
    client.post(f"/api/learn/proctor/{sid}/stop", headers=t, json={"reason": "Phone"})
    assert client.post(f"/api/learn/quizzes/{q2['id']}/proctor/start", headers=stu, json={"camera": True, "screen": True}).status_code == 409
    assert client.post(f"/api/learn/proctor/{sid}/allow-again", headers=t).status_code == 200
    assert client.post(f"/api/learn/quizzes/{q2['id']}/proctor/start", headers=stu, json={"camera": True, "screen": True}).status_code == 200


def test_leaders_watch_and_cancel_any_test(client, school, db):
    q = _quiz(client, school)
    for who in ("director", "admin"):
        h = login(client, who)
        assert any(x["id"] == q["id"] for x in client.get("/api/learn/quizzes", headers=h).json())
        assert client.get(f"/api/learn/quizzes/{q['id']}/proctor", headers=h).status_code == 200
    assert client.post(f"/api/learn/quizzes/{q['id']}/cancel", headers=login(client, "director"), json={"reason": "Re-test"}).status_code == 200


def test_one_test_for_all_sections_teacher_sees_only_own(client, school, db):
    from app.models import Section, Student
    s10 = school["s10"]
    b = Section(grade_id=s10.grade_id, academic_year_id=s10.academic_year_id, name="B")
    db.add(b); db.flush()
    other = Student(admission_number="B-1", first_name="Bala", last_name="B", section_id=b.id, academic_year_id=s10.academic_year_id, status="active")
    db.add(other); db.commit()
    h = login(client, "admin")
    q = client.post("/api/learn/quizzes", headers=h, json={"title": "Class test", "section_id": s10.id, "all_sections": True, "subject_id": school["math"].id,
                                                          "status": "open", "proctored": True, "questions": [{"text": "1+1?", "options": ["2", "3"], "answer": 0}]}).json()
    assert q["sections"] == 2
    admin_rows = {r["student_id"] for r in client.get(f"/api/learn/quizzes/{q['id']}/proctor", headers=h).json()["students"]}
    assert other.id in admin_rows and school["st1"].id in admin_rows
    t_rows = {r["student_id"] for r in client.get(f"/api/learn/quizzes/{q['id']}/proctor", headers=login(client, "teacher")).json()["students"]}
    assert school["st1"].id in t_rows and other.id not in t_rows
    assert len([x for x in client.get("/api/learn/quizzes", headers=h).json() if x["id"] == q["id"]]) == 1


def test_classwise_setup_merges_copies_and_makes_iit_tests(client, school, db):
    from app.models import Grade, Quiz, Section, Subject, Staff
    from app.services import setup_20261225c as sc
    y = school["year"]; y.is_current = True
    s10 = school["s10"]
    b = Section(grade_id=s10.grade_id, academic_year_id=s10.academic_year_id, name="B")
    db.add(b); db.flush()
    for sec in (s10, b):
        db.add(Quiz(title="Same test", section_id=sec.id, subject_id=school["math"].id, status="draft"))
    db.commit()
    sc.run(db)
    live = db.query(Quiz).filter(Quiz.title == "Same test", Quiz.is_archived.is_(False)).all()
    assert len(live) == 1 and set(live[0].section_ids) == {s10.id, b.id}

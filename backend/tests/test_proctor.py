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

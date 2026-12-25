"""Online tests, parent meetings, health records, lesson plans, results insights, feedback and low-stock alerts."""
from datetime import date, timedelta

from sqlalchemy import select

from app.models import Assessment, Feedback, InventoryItem, Mark, Notification
from tests.conftest import login

TODAY = date.today()


def _quiz(school, status="open"):
    return {"title": "Fractions check", "section_id": school["s10"].id, "subject_id": school["math"].id, "status": status, "proctored": False,
            "due_on": (TODAY + timedelta(days=3)).isoformat(),
            "questions": [{"text": "1/2 + 1/4 = ?", "options": ["3/4", "2/6", "1/8"], "answer": 0, "topic": "Fractions"},
                          {"text": "0.5 as a fraction", "options": ["1/5", "1/2"], "answer": 1, "topic": "Decimals"},
                          {"text": "3/6 simplified", "options": ["1/2", "1/3"], "answer": 0, "topic": "Fractions"}]}


def test_quiz_flow(client, school, db):
    t, t2, parent, kid, other = (login(client, u) for u in ("teacher", "teacher2", "9000000201", "student1", "9000000202"))
    assert client.post("/api/learn/quizzes", headers=t2, json=_quiz(school)).status_code == 403
    r = client.post("/api/learn/quizzes", headers=t, json=_quiz(school))
    assert r.status_code == 200, r.text
    qid = r.json()["id"]
    assert r.json()["questions"] == 3
    # students and parents see it without the answers
    q = client.get(f"/api/learn/quizzes/{qid}", headers=kid).json()
    assert all("answer" not in i for i in q["items"])
    ids = [i["id"] for i in q["items"]]
    r = client.post(f"/api/learn/quizzes/{qid}/attempt", headers=parent,
                    json={"student_id": school["st1"].id, "answers": {str(ids[0]): 0, str(ids[1]): 0, str(ids[2]): 1}})
    assert r.status_code == 200, r.text
    assert r.json()["attempt"]["score"] == 1 and "answer" in r.json()["items"][0]
    assert client.post(f"/api/learn/quizzes/{qid}/attempt", headers=kid, json={"answers": {}}).status_code == 409
    # a parent of a child in another class can't take or see it
    assert client.get(f"/api/learn/quizzes/{qid}", headers=other).status_code == 200  # st3 is in 10-A too
    assert client.post(f"/api/learn/quizzes/{qid}/attempt", headers=parent, json={"student_id": school["st2"].id, "answers": {}}).status_code == 403
    res = client.get(f"/api/learn/quizzes/{qid}/results", headers=t).json()
    assert [s["score"] for s in res["students"]] == [1, None]
    assert res["topics"][0]["topic"] == "Decimals" and res["topics"][0]["percent"] == 0
    assert client.get(f"/api/learn/quizzes/{qid}/results", headers=parent).status_code == 403
    w = client.get("/api/learn/weak-topics", headers=parent, params={"student_id": school["st1"].id}).json()
    assert {x["topic"] for x in w["weak"]} == {"Decimals", "Fractions"}
    assert client.get("/api/learn/weak-topics", headers=other, params={"student_id": school["st1"].id}).status_code == 403
    # once answered, correct answers can't be changed
    body = _quiz(school)
    body["questions"][0]["answer"] = 1
    assert client.put(f"/api/learn/quizzes/{qid}", headers=t, json=body).status_code == 409
    assert db.scalar(select(Notification).where(Notification.title.like("New online test%"))) is not None


def test_ptm_booking(client, school):
    t, parent, other = login(client, "teacher"), login(client, "9000000201"), login(client, "9000000202")
    d = (TODAY + timedelta(days=2)).isoformat()
    r = client.post("/api/learn/ptm/slots", headers=t, json={"on_date": d, "start_time": "15:30", "end_time": "16:00"})
    assert r.json()["made"] == 3
    v = client.get("/api/learn/ptm", headers=parent).json()
    assert v["role"] == "family" and len(v["slots"]) == 3
    sid = v["slots"][0]["id"]
    assert client.post(f"/api/learn/ptm/{sid}/book", headers=parent, json={"student_id": school["st2"].id}).status_code == 403
    assert client.post(f"/api/learn/ptm/{sid}/book", headers=parent, json={"student_id": school["st1"].id, "topic": "Maths"}).status_code == 200
    assert client.post(f"/api/learn/ptm/{sid}/book", headers=other, json={"student_id": school["st3"].id}).status_code == 409
    assert len(client.get("/api/learn/ptm", headers=other).json()["slots"]) == 2
    staff = client.get("/api/learn/ptm", headers=t).json()
    assert staff["slots"][0]["student"] == "Arjun" and staff["slots"][0]["topic"] == "Maths"
    assert client.post(f"/api/learn/ptm/{sid}/cancel", headers=parent).status_code == 200
    assert len(client.get("/api/learn/ptm", headers=other).json()["slots"]) == 3


def test_health_privacy(client, school):
    t, t2, head, parent, other, admin = (login(client, u) for u in ("teacher", "teacher2", "principal", "9000000201", "9000000202", "admin"))
    sid = school["st1"].id
    r = client.post(f"/api/learn/health/student/{sid}", headers=t, json={"height_cm": 150, "weight_kg": 45, "blood_group": "o+", "allergies": "Peanuts"})
    assert r.status_code == 200 and r.json()["bmi"] == 20.0
    assert client.get(f"/api/learn/health/student/{sid}", headers=parent).json()["records"][0]["allergies"] == "Peanuts"
    assert client.get(f"/api/learn/health/student/{sid}", headers=parent).json()["can_edit"] is False
    for h in (t2, other, login(client, "director")):
        assert client.get(f"/api/learn/health/student/{sid}", headers=h).status_code == 403
    assert client.get(f"/api/learn/health/section/{school['s10'].id}", headers=head).json()[0]["blood_group"] == "O+"
    assert client.post(f"/api/learn/health/student/{sid}", headers=parent, json={}).status_code == 403
    assert client.get("/api/learn/health/sections", headers=admin).status_code == 200


def test_lesson_plans(client, school):
    t, head, t2 = login(client, "teacher"), login(client, "principal"), login(client, "teacher2")
    g10 = school["s10"].grade_id
    units = client.post("/api/learn/syllabus", headers=t, json={"grade_id": g10, "subject_id": school["math"].id,
                                                                "titles": ["Real numbers", "Polynomials"]}).json()
    assert len(units) == 2
    body = {"section_id": school["s10"].id, "subject_id": school["math"].id, "week_start": TODAY.isoformat(),
            "unit_ids": [units[0]["id"]], "topics": "Euclid's lemma", "submit": True}
    assert client.post("/api/learn/lesson-plans", headers=t2, json=body).status_code == 403
    lp = client.post("/api/learn/lesson-plans", headers=t, json=body).json()
    assert lp["status"] == "submitted"
    assert client.post(f"/api/learn/lesson-plans/{lp['id']}/review", headers=t, json={"action": "approve"}).status_code == 403
    assert client.post(f"/api/learn/lesson-plans/{lp['id']}/review", headers=head, json={"action": "return"}).status_code == 422
    assert client.post(f"/api/learn/lesson-plans/{lp['id']}/review", headers=head, json={"action": "approve"}).json()["status"] == "approved"
    pr = client.get("/api/learn/syllabus-progress", headers=t, params={"section_id": school["s10"].id}).json()
    m = next(x for x in pr["subjects"] if x["subject"] == "Mathematics")
    assert m["covered"] == 1 and m["percent"] == 50


def test_insights_and_feedback(client, school, db):
    y = school["year"]
    a1 = Assessment(name="FA1", academic_year_id=y.id, start_date=date(2026, 8, 1), status="published")
    a2 = Assessment(name="FA2", academic_year_id=y.id, start_date=date(2026, 10, 1), status="published")
    db.add_all([a1, a2])
    db.flush()
    for a, s1, s3 in ((a1, 80, 70), (a2, 55, 30)):
        db.add_all([Mark(assessment_id=a.id, student_id=school["st1"].id, subject_id=school["math"].id, marks_obtained=s1, max_marks=100),
                    Mark(assessment_id=a.id, student_id=school["st3"].id, subject_id=school["math"].id, marks_obtained=s3, max_marks=100)])
    db.commit()
    head, parent = login(client, "principal"), login(client, "9000000201")
    r = client.get("/api/learn/insights", headers=head).json()
    assert r["exam"]["name"] == "FA2" and r["exam"]["previous"] == "FA1"
    assert {b["name"]: b["reason"] for b in r["behind"]} == {"Charan": "Below 40%", "Arjun": "Down 25 points"}
    assert client.get("/api/learn/insights", headers=parent).status_code == 403
    # the class teacher of 10 sees their section; a science teacher of another section sees none of it
    t1, t2 = login(client, "teacher"), login(client, "teacher2")
    assert len(client.get("/api/learn/insights", headers=t1).json()["behind"]) == 2
    r2 = client.get("/api/learn/insights", headers=t2).json()
    assert r2["behind"] == [] and r2["sections"] == []
    # feedback box
    assert client.post("/api/learn/feedback", headers=parent, json={"subject": "Bus is late", "body": "Most days by 10 minutes",
                                                                       "kind": "complaint", "anonymous": True}).status_code == 200
    f = db.scalar(select(Feedback))
    assert f.user_id is None and f.from_role == "Parent"
    fid = client.post("/api/learn/feedback", headers=parent, json={"subject": "Thanks", "body": "Great sports day"}).json()["id"]
    assert len(client.get("/api/learn/feedback/mine", headers=parent).json()) == 1
    assert client.get("/api/learn/feedback", headers=parent).status_code == 403
    admin = login(client, "admin")
    assert client.post("/api/learn/feedback", headers=admin, json={"subject": "Test", "body": "Leaders don't raise"}).status_code == 403
    assert client.patch(f"/api/learn/feedback/{fid}", headers=admin, json={"status": "closed", "response": ""}).status_code == 422
    items = client.get("/api/learn/feedback", headers=admin).json()["items"]
    assert {i["from_name"] for i in items} >= {"Anonymous"}
    assert client.post(f"/api/learn/feedback/{fid}/close", headers=admin, json={"reason": ""}).status_code == 422  # a reason is needed
    r = client.post(f"/api/learn/feedback/{fid}/close", headers=admin, json={"reason": "Thank you, shared with the PE teacher"}).json()
    assert r["status"] == "closed" and r["closed_by_name"] and r["closed_at"]
    mine = client.get("/api/learn/feedback/mine", headers=parent).json()[0]
    assert mine["close_reason"].startswith("Thank you") and mine["closed_by_name"]
    assert client.post(f"/api/learn/feedback/{fid}/close", headers=admin, json={"reason": "again"}).status_code == 409
    assert client.post(f"/api/learn/feedback/{fid}/reopen", headers=admin).json()["status"] == "open"


def test_low_stock_alert(client, school, db):
    it = InventoryItem(name="Chalk boxes", sku="CHK-1", unit="box", quantity=12, reorder_level=10)
    db.add(it)
    db.commit()
    admin = login(client, "admin")
    r = client.post("/api/inventory/movements", headers=admin, json={"item_id": it.id, "kind": "out", "quantity": 3})
    assert r.status_code == 200, r.text
    assert db.scalar(select(Notification).where(Notification.title == "Low stock: Chalk boxes")) is not None


def test_database_copies(client, school, db):
    admin, head = login(client, "admin"), login(client, "principal")
    assert client.get("/api/backups", headers=head).status_code == 403
    r = client.post("/api/backups", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["rows"] > 10 and r.json()["kind"] == "manual"
    d = client.get(f"/api/backups/{r.json()['id']}/download", headers=admin)
    import gzip, json
    lines = gzip.decompress(d.content).decode().splitlines()
    assert json.loads(lines[0])["$format"] == "margadarsi-one-backup"
    assert any('"$table": "students"' in l for l in lines)
    from app.services.backup import nightly_due
    assert isinstance(nightly_due(db), bool)

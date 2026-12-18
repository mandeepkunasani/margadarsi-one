from datetime import date

from tests.conftest import login


def test_iit_setup_results_and_website(client, school, db):
    from app.models import AcademicYear, Concession, FeeStructure, Grade, Section
    db.add(AcademicYear(name="2027-2028", start_date=date(2027, 6, 15), end_date=date(2028, 4, 22), is_current=False))
    if not db.query(Grade).filter(Grade.name == "Class 7").first():
        db.add(Grade(name="Class 7", order=9))
    db.commit()
    h = login(client, "admin")
    cfg = client.get("/api/iit", headers=h).json()
    assert cfg["exam"]["total"] == 300 and cfg["bands"][0] == {"min_percent": 90, "off_percent": 80}
    # admin can change the bands
    cfg["bands"].append({"min_percent": 75, "off_percent": 20})
    assert client.put("/api/iit", headers=h, json=cfg).status_code == 200
    r = client.post("/api/iit/setup", headers=h).json()
    assert r["fee_rows"] >= 2
    y2 = db.query(AcademicYear).filter_by(name="2027-2028").one()
    g7 = db.query(Grade).filter(Grade.name == "Class 7").one()
    assert db.query(Section).filter_by(academic_year_id=y2.id, grade_id=g7.id, name="IIT").count() == 1
    assert {float(f.amount) for f in db.query(FeeStructure).filter_by(academic_year_id=y2.id, grade_id=g7.id)} == {15000.0, 4500.0}
    assert client.post("/api/iit/setup", headers=h).json()["sections_added"] == 0  # safe to run twice
    # 262/300 = 87.33% -> 60% off the IIT fee
    res = client.post("/api/iit/results", headers=h, json={"student_id": school["st1"].id, "maths": 90, "physics": 88, "chemistry": 84}).json()
    assert res["scholarship_percent"] == 60 and res["concession_id"]
    assert db.get(Concession, res["concession_id"]).percent == 60
    new = client.post("/api/iit/results", headers=h, json={"candidate_name": "New Joiner", "maths": 50, "physics": 50, "chemistry": 50}).json()
    assert new["scholarship_percent"] == 0 and new["candidate_type"] == "new"
    assert client.post("/api/iit/results", headers=h, json={"candidate_name": "X", "maths": 101, "physics": 0, "chemistry": 0}).status_code == 422
    site = client.get("/api/public/site").json()
    assert site["iit"]["classes"][1]["fee"] == 15000 and "faculty" in site["iit"]
    # a parent can't read the programme settings
    assert client.get("/api/iit", headers=login(client, "9000000201")).status_code == 403

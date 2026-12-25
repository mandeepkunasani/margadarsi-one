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


def test_iit_fee_only_for_iit_sections_and_collections(client, school, db):
    from app.models import AcademicYear, Grade, Section, Student
    from app.services.fees import invoice_items_for
    db.add(AcademicYear(name="2027-2028", start_date=date(2027, 6, 15), end_date=date(2028, 4, 22), is_current=False))
    if not db.query(Grade).filter(Grade.name == "Class 7").first():
        db.add(Grade(name="Class 7", order=9))
    db.commit()
    h = login(client, "admin")
    client.post("/api/iit/setup", headers=h)
    y2 = db.query(AcademicYear).filter_by(name="2027-2028").one()
    g7 = db.query(Grade).filter(Grade.name == "Class 7").one()
    iit = db.query(Section).filter_by(academic_year_id=y2.id, grade_id=g7.id, name="IIT").one()
    iit.name = "IIT-A"  # renamed sections still count as IIT, and setup doesn't add a second one
    reg = Section(grade_id=g7.id, academic_year_id=y2.id, name="A", capacity=40, room="")
    db.add(reg)
    db.commit()
    assert db.query(Section).filter(Section.academic_year_id == y2.id, Section.grade_id == g7.id, Section.name.like("IIT%")).count() == 1
    client.post("/api/iit/setup", headers=h)
    assert db.query(Section).filter(Section.academic_year_id == y2.id, Section.grade_id == g7.id, Section.name.like("IIT%")).count() == 1
    st = db.get(Student, school["st1"].id)
    from decimal import Decimal
    st.section_id = reg.id
    db.commit()
    assert not any("IIT" in i["name"] for i in invoice_items_for(db, st, y2.id, None, Decimal(1)))
    st.section_id = iit.id
    db.commit()
    names = [i["name"] for i in invoice_items_for(db, st, y2.id, None, Decimal(1))]
    assert "IIT Foundation Fee" in names and "IIT Books Fee" in names
    r = client.get(f"/api/iit/collections?year_id={y2.id}", headers=h)
    assert r.status_code == 200 and r.json()["sections"][0]["section"] == "IIT-A" and r.json()["totals"]["students"] >= 1


def test_expenses_filter_by_academic_year(client, school, db):
    from app.models import AcademicYear, Expense
    y = db.query(AcademicYear).filter_by(is_current=True).first()
    db.add(Expense(date=y.start_date, category="Fuel", description="in year", amount=100, payment_mode="cash"))
    db.add(Expense(date=date(1999, 1, 1), category="Fuel", description="old", amount=50, payment_mode="cash"))
    db.commit()
    h = login(client, "admin")
    got = client.get("/api/finance/expenses?academic_year_id=current&page_size=200", headers=h).json()["items"]
    assert "in year" in {e["description"] for e in got} and "old" not in {e["description"] for e in got}
    got = client.get(f"/api/finance/expenses?academic_year_id={y.id}&page_size=200", headers=h).json()["items"]
    assert "old" not in {e["description"] for e in got}


def test_final_scholarship_edit_only_iit_fee(client, school, db):
    from app.models import AcademicYear, Concession, FeeInvoice, Grade, Section, Student
    db.add(AcademicYear(name="2027-2028", start_date=date(2027, 6, 15), end_date=date(2028, 4, 22), is_current=False))
    if not db.query(Grade).filter(Grade.name == "Class 7").first():
        db.add(Grade(name="Class 7", order=9))
    db.commit()
    h = login(client, "admin")
    client.post("/api/iit/setup", headers=h)
    y2 = db.query(AcademicYear).filter_by(name="2027-2028").one()
    g7 = db.query(Grade).filter(Grade.name == "Class 7").one()
    iit = db.query(Section).filter_by(academic_year_id=y2.id, grade_id=g7.id, name="IIT").one()
    st = db.get(Student, school["st1"].id)
    st.section_id = iit.id
    db.commit()
    res = client.post("/api/iit/results", headers=h, json={"student_id": st.id, "maths": 95, "physics": 95, "chemistry": 95}).json()
    assert res["scholarship_percent"] > 0 and res["concession_id"]
    r = client.post("/api/fees/invoices/generate", headers=h, json={"academic_year_id": y2.id, "title": "Term 1 2027-28", "due_date": "2027-06-30",
                                                                      "student_ids": [st.id], "percent_of_annual": 50}).json()
    inv_id = r["invoice_ids"][0]
    # a teacher or parent can't change it
    assert client.patch(f"/api/iit/results/{res['id']}/scholarship", headers=login(client, "9000000201"), json={"scholarship_percent": 90, "reason": "test"}).status_code == 403
    out = client.patch(f"/api/iit/results/{res['id']}/scholarship", headers=h, json={"scholarship_percent": 90, "reason": "Olympiad state rank"})
    assert out.status_code == 200 and out.json()["scholarship_percent"] == 90 and out.json()["final"]
    db.expire_all()
    c = db.get(Concession, res["concession_id"])
    assert c.percent == 90 and c.reason.startswith("Final")
    items = {i["name"]: i for i in db.get(FeeInvoice, inv_id).items}
    assert items["IIT Foundation Fee"]["discount"] == items["IIT Foundation Fee"]["amount"] * 0.9
    assert items["IIT Books Fee"]["discount"] == 0


def test_iit_tests_only_for_iit_sections(client, school, db):
    from app.models import AcademicYear, Assessment, ExamSchedule, Grade, Section, Student, Subject
    from app.routers.schoolops import seating
    h = login(client, "admin")
    y = db.query(AcademicYear).filter_by(is_current=True).first()
    st1 = db.get(Student, school["st1"].id)
    reg = db.get(Section, st1.section_id)
    iit = Section(grade_id=reg.grade_id, academic_year_id=y.id, name="IIT-A", capacity=40, room="")
    db.add(iit)
    db.flush()
    st3 = db.get(Student, school["st3"].id)
    st3.section_id = iit.id
    subj = db.query(Subject).filter_by(code="IITM").first() or Subject(name="IIT Mathematics", code="IITM", grade_ids=[reg.grade_id], is_optional=True)
    db.add(subj)
    db.flush()
    a = Assessment(name="IIT Foundation Test 1", category="iit", academic_year_id=y.id, grade_ids=[reg.grade_id], status="scheduled")
    db.add(a)
    db.flush()
    db.add(ExamSchedule(assessment_id=a.id, grade_id=reg.grade_id, subject_id=subj.id, exam_date=date(2030, 7, 27), max_marks=50, pass_marks=18, room=""))
    db.commit()
    seated = {s["student_id"] for s in seating(db, a)[0]}
    assert st3.id in seated and st1.id not in seated
    assert client.get(f"/api/office/exams/{a.id}/hall-tickets?section_id={reg.id}", headers=h).status_code == 409
    assert client.get(f"/api/office/exams/{a.id}/hall-tickets?section_id={iit.id}", headers=h).status_code == 200

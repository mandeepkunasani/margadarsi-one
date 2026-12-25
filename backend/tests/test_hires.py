from datetime import date

from tests.conftest import login


def test_hires_pros_admission_fee_and_incentive(client, school, db):
    from app.models import FeeInvoice, Payment, PayrollRun, Staff, Student, User
    from app.services import hires_2027
    from app.services.fees import compute_payslip
    y = school["year"]
    y.is_current = True
    st1 = db.get(Student, school["st1"].id)
    st1.admission_date = y.start_date
    db.add(PayrollRun(year=y.start_date.year, month=y.start_date.month, status="paid", working_days=26, total_gross=0, total_net=0))
    db.commit()
    assert hires_2027.run(db)
    assert hires_2027.run(db) is None  # once only
    pros = db.query(Staff).filter(Staff.designation == "Admissions PRO").all()
    head = db.query(Staff).filter(Staff.designation == "Accounts Head").one()
    assert len(pros) == 5 and head.first_name == "Revathi"
    assert db.query(Staff).filter(Staff.designation == "Watchman", Staff.first_name == "Ramesh").one().user_id
    for desig, code in (("School Nurse", "nurse"), ("Receptionist", "receptionist"), ("HR Manager", "hr"), ("IIT Foundation Admin", "iit_admin"), ("Library Assistant", "librarian"), ("Watchman", "watchman")):
        stf = db.query(Staff).filter(Staff.designation == desig).order_by(Staff.id.desc()).first()
        assert code in {r.role.code for r in db.get(User, stf.user_id).roles}, desig
    roles = {r.role.code for r in db.get(User, head.user_id).roles}
    assert "accountant" in roles
    db.refresh(st1)
    assert st1.admitted_by_staff_id in {p.id for p in pros}
    inv = db.query(FeeInvoice).filter(FeeInvoice.student_id == st1.id, FeeInvoice.title.like("Admission fee%")).one()
    assert inv.status == "paid" and float(inv.net_amount) == 2000
    assert db.query(Payment).filter(Payment.invoice_ids.isnot(None), Payment.collected_by == head.user_id).count() >= 1
    pro = db.get(Staff, st1.admitted_by_staff_id)
    from app.models import SalaryStructure
    for ss in db.query(SalaryStructure).filter(SalaryStructure.staff_id == pro.id):
        ss.effective_from = date(2000, 1, 1)
    db.commit()
    slip = compute_payslip(db, pro, y.start_date.year, y.start_date.month, 26)
    assert any("Admission incentive" in a["name"] and a["amount"] == 1000 for a in slip["allowances"])
    # PRO sees own numbers; admin sees all five
    pro_user = db.get(User, pro.user_id)
    from app.security import hash_password
    from tests.conftest import PW
    pro_user.password_hash = hash_password(PW)
    pro_user.notification_prefs = {}
    db.commit()
    r = client.get("/api/admissions/pro-summary", headers=login(client, pro_user.username))
    assert r.status_code == 200 and len(r.json()) == 1 and r.json()[0]["admissions"] >= 1 and r.json()[0]["fee_collected"] == 2000
    assert len(client.get("/api/admissions/pro-summary", headers=login(client, "admin")).json()) == 5
    assert "admissions_pro" in {r.role.code for r in pro_user.roles}
    mine = client.get("/api/admissions/my-students", headers=login(client, pro_user.username)).json()
    assert [m["id"] for m in mine] == [st1.id] and mine[0]["parents"]
    assert client.get("/api/admissions/my-students", headers=login(client, "admin")).status_code == 403


def test_fee_desks_split_classes(client, school, db):
    from app.models import Section, Staff, Student, SystemSetting
    from tests.conftest import make_user
    st1, st2 = db.get(Student, school["st1"].id), db.get(Student, school["st2"].id)
    g1, g2 = db.get(Section, st1.section_id).grade_id, db.get(Section, st2.section_id).grade_id
    assert g1 != g2
    ua, ub = make_user(db, "asst_a", "accountant_assistant"), make_user(db, "asst_b", "accountant_assistant")
    sa = Staff(employee_id="EMPA1", first_name="Asst", last_name="A", designation="Accounts Assistant", staff_type="non_teaching", user_id=ua.id)
    sb = Staff(employee_id="EMPA2", first_name="Asst", last_name="B", designation="Accounts Assistant", staff_type="non_teaching", user_id=ub.id)
    db.add_all([sa, sb]); db.flush()
    db.add(SystemSetting(key="fee_desks", value=[{"staff_id": sa.id, "grade_ids": [g1]}, {"staff_id": sb.id, "grade_ids": [g2]}], description=""))
    db.commit()
    from datetime import date as _d
    from app.models import FeeInvoice
    for i, stu in enumerate((st1, st2)):
        db.add(FeeInvoice(invoice_no=f"TINV{i}", student_id=stu.id, academic_year_id=school["year"].id, title="T1", issue_date=_d(2030, 6, 1),
                          due_date=_d(2030, 6, 30), items=[], gross_amount=1000, discount_amount=0, net_amount=1000, paid_amount=0, status="unpaid"))
    db.commit()
    a = login(client, "asst_a")
    assert client.get(f"/api/fees/student/{st1.id}", headers=a).status_code == 200
    assert client.get(f"/api/fees/student/{st2.id}", headers=a).status_code == 403
    invs = client.get("/api/fees/invoices", headers=a).json()["items"]
    assert invs and all(i["student_id"] == st1.id for i in invs)
    # admin collects for st2: it counts under assistant B's desk
    inv2 = client.get(f"/api/fees/student/{st2.id}", headers=login(client, "admin")).json()["invoices"][0]
    r = client.post("/api/fees/payments/record", headers=login(client, "admin"), json={"student_id": st2.id, "amount": 100, "method": "cash", "invoice_ids": [inv2["id"]]})
    assert r.status_code in (200, 201), r.text
    from app.models import Payment
    assert db.query(Payment).filter(Payment.student_id == st2.id).order_by(Payment.id.desc()).first().collected_by == ub.id
    d = client.get("/api/fees/desks", headers=a).json()
    assert len(d["desks"]) == 1 and d["desks"][0]["name"] == "Asst A"
    assert len(client.get("/api/fees/desks", headers=login(client, "admin")).json()["desks"]) == 2


def test_desk_dues_and_reminders(client, school, db):
    from datetime import date as _d
    from app.models import FeeInvoice, Notification, Student
    st1 = db.get(Student, school["st1"].id)
    db.add(FeeInvoice(invoice_no="TOD1", student_id=st1.id, academic_year_id=school["year"].id, title="Term 1", issue_date=_d(2020, 1, 1),
                      due_date=_d(2020, 2, 1), items=[], gross_amount=500, discount_amount=0, net_amount=500, paid_amount=0, status="unpaid"))
    db.commit()
    h = login(client, "admin")
    d = client.get("/api/fees/desk-dues", headers=h).json()
    row = next(r for r in d["students"] if r["student_id"] == st1.id)
    assert row["overdue"] == 500 and row["parents"]
    before = db.query(Notification).count()
    r = client.post("/api/fees/desk-remind", headers=h, json={"student_ids": [st1.id], "to": "both"}).json()
    assert r["parents_reminded"] == 1 and db.query(Notification).count() > before


def test_pro_collects_admission_fee_and_student_list_works(client, school, db):
    from app.models import Payment, Staff, Student, User
    from app.services import hires_2027
    from app.security import hash_password
    from tests.conftest import PW
    y = school["year"]; y.is_current = True
    st1 = db.get(Student, school["st1"].id); st1.admission_date = y.start_date
    db.commit()
    hires_2027.run(db)
    db.refresh(st1)
    # admin student list with PRO-admitted students loads (and shows who admitted)
    lst = client.get("/api/students/records?page_size=50", headers=login(client, "admin"))
    assert lst.status_code == 200 and any(r["admitted_by_name"] for r in lst.json()["items"])
    # undo the seeded payment so the PRO can collect it
    from app.models import FeeInvoice
    inv = db.query(FeeInvoice).filter(FeeInvoice.student_id == st1.id, FeeInvoice.title.like("Admission fee%")).one()
    inv.paid_amount = 0; inv.status = "unpaid"
    pro = db.get(Staff, st1.admitted_by_staff_id); u = db.get(User, pro.user_id); u.password_hash = hash_password(PW); u.notification_prefs = {}
    db.commit()
    h = login(client, u.username)
    r = client.post(f"/api/admissions/admission-fee/{st1.id}/collect", headers=h, json={"method": "cash"})
    assert r.status_code == 200, r.text
    assert db.query(Payment).filter(Payment.student_id == st1.id).order_by(Payment.id.desc()).first().collected_by == u.id
    assert client.get(f"/api/fees/receipts/{r.json()['receipt_id']}/pdf", headers=h).status_code == 200
    mine = client.get("/api/admissions/my-students", headers=h).json()
    assert mine[0]["admission_fee"]["balance"] == 0


def test_salary_hike_by_role_and_permissions(client, school, db):
    from datetime import date as _d
    from app.models import SalaryStructure
    from app.services.fees import compute_payslip
    t = school["teacher"]
    db.add(SalaryStructure(staff_id=t.id, effective_from=_d(2020, 1, 1), basic=20000, allowances=[], deductions=[], is_active=True))
    db.commit()
    h = login(client, "admin")
    lst = client.get("/api/hr/salary-by-role", headers=h).json()
    me = next(r for r in lst["staff"] if r["staff_id"] == t.id)
    assert lst["can_hike"] and me["role"] == "Teacher" and me["basic"] == 20000
    assert client.post("/api/hr/salary-hike", headers=login(client, "accounts"), json={"staff_ids": [t.id], "percent": 10}).status_code == 403
    r = client.post("/api/hr/salary-hike", headers=h, json={"staff_ids": [t.id], "percent": 10, "effective_from": "2031-01-01"}).json()
    assert r["updated"] == 1 and r["rows"][0]["new"] == 22000
    assert float(compute_payslip(db, db.get(type(t), t.id), 2030, 12, 26)["basic"]) == 20000
    assert float(compute_payslip(db, db.get(type(t), t.id), 2031, 1, 26)["basic"]) == 22000
    rows = client.get("/api/hr/salary-structures", headers=h).json()["items"]
    assert any(x["role"] == "Teacher" for x in rows)

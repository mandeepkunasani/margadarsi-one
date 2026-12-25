import hashlib
import hmac
import json
from datetime import date, timedelta
from decimal import Decimal

from app.config import settings
from app.services.fees import late_fee_for, money
from tests.conftest import login


def _gen(client, h, school, **kw):
    body = {"academic_year_id": school["year"].id, "title": "Term 1", "due_date": str(date.today() + timedelta(days=15)),
            "percent_of_annual": 50, **kw}
    return client.post("/api/fees/invoices/generate", headers=h, json=body).json()


def _iit_setup(db, school, sid):
    """Put a student in an IIT section with an IIT Foundation fee of 4000 on their class."""
    from decimal import Decimal
    from app.models import FeeCategory, FeeStructure, Section, Student
    iit = db.query(FeeCategory).filter_by(code="IIT").first() or FeeCategory(name="IIT Foundation Fee", code="IIT")
    db.add(iit)
    db.flush()
    st = db.get(Student, sid)
    sec0 = db.get(Section, st.section_id)
    sec = Section(grade_id=sec0.grade_id, academic_year_id=sec0.academic_year_id, name="IIT-A", capacity=40, room="")
    db.add(sec)
    db.flush()
    st.section_id = sec.id
    if not db.query(FeeStructure).filter_by(academic_year_id=school["year"].id, grade_id=sec0.grade_id, category_id=iit.id).first():
        db.add(FeeStructure(academic_year_id=school["year"].id, grade_id=sec0.grade_id, category_id=iit.id, amount=Decimal("4000")))
    db.commit()
    return iit


def test_invoice_generation_concessions_transport(client, school, db):
    h = login(client, "accounts")
    # administrators may discount any fee; an empty fee means all fees
    client.post("/api/fees/concessions", headers=login(client, "admin"), json={"student_id": school["st1"].id, "academic_year_id": school["year"].id,
                                                          "percent": 10, "reason": "sibling"})
    r = _gen(client, h, school, grade_id=school["g10"].id)
    assert r["created"] == 2
    again = _gen(client, h, school, grade_id=school["g10"].id)
    assert again["created"] == 0 and again["skipped"] == 2  # idempotent
    inv = client.get(f"/api/fees/student/{school['st1'].id}", headers=h).json()["invoices"][0]
    # st1: tuition 5000 + transport 3000 (has bus) − 10% = 7200
    assert inv["gross_amount"] == 8000 and inv["discount_amount"] == 800 and inv["net_amount"] == 7200
    inv3 = client.get(f"/api/fees/student/{school['st3'].id}", headers=h).json()["invoices"][0]
    assert inv3["net_amount"] == 8000


def test_partial_payment_allocation_receipt_and_overpay(client, school):
    h = login(client, "accounts")
    _gen(client, h, school, student_ids=[school["st2"].id])  # st2: no transport → 5000
    _gen(client, h, school, student_ids=[school["st2"].id], title="Term 2")
    assert client.post("/api/fees/payments/record", headers=h, json={"student_id": school["st2"].id, "amount": 99999, "method": "cash"}).status_code == 422
    assert client.post("/api/fees/payments/record", headers=h, json={"student_id": school["st2"].id, "amount": 100, "method": "upi"}).status_code == 422
    r = client.post("/api/fees/payments/record", headers=h, json={"student_id": school["st2"].id, "amount": 6000, "method": "upi", "reference": "UTR123"}).json()
    assert r["outstanding"] == 4000
    acc = client.get(f"/api/fees/student/{school['st2'].id}", headers=h).json()
    assert [i["status"] for i in acc["invoices"]] == ["paid", "partial"]
    pdf = client.get(f"/api/fees/receipts/{r['receipt_id']}/pdf", headers=h)
    assert pdf.content[:4] == b"%PDF"
    # parent of st2 can download; another parent can't
    assert client.get(f"/api/fees/receipts/{r['receipt_id']}/pdf", headers=login(client, "9000000201")).status_code == 200
    assert client.get(f"/api/fees/receipts/{r['receipt_id']}/pdf", headers=login(client, "9000000202")).status_code == 403
    client.post("/api/finance/expenses", headers=h, json={"date": str(date.today()), "category": "Fuel", "amount": 500, "description": "test"})
    fs = client.get(f"/api/fees/finance-summary?start={date.today()}&end={date.today()}", headers=h).json()
    assert fs["total_collected"] == 6000 and fs["surplus"] == fs["total_collected"] - fs["total_spent"]
    assert sum(x["total"] for x in fs["income"]) == 6000
    col = client.get(f"/api/fees/collections?start={date.today()}&end={date.today()}", headers=h).json()
    assert col["total"] == 6000 and col["rows"][0]["upi"] == 6000
    dues = client.get("/api/fees/dues", headers=h).json()
    assert dues["total"] == 4000


def test_refund_reverses_allocation(client, school):
    h = login(client, "accounts")
    _gen(client, h, school, student_ids=[school["st2"].id])
    pay = client.post("/api/fees/payments/record", headers=h, json={"student_id": school["st2"].id, "amount": 5000, "method": "cash"}).json()
    assert client.post("/api/fees/refunds", headers=h, json={"payment_id": pay["payment_id"], "amount": 6000, "reason": "too much"}).status_code == 422
    left = client.get(f"/api/fees/refunds/refundable/{school['st2'].id}", headers=h).json()
    assert left[0]["payment_id"] == pay["payment_id"] and left[0]["refundable"] == 5000
    rf = client.post("/api/fees/refunds", headers=h, json={"payment_id": pay["payment_id"], "amount": 1000, "reason": "excess"}).json()
    assert client.get(f"/api/fees/refunds/refundable/{school['st2'].id}", headers=h).json()[0]["refundable"] == 4000
    lst = client.get("/api/fees/refunds", headers=h).json()
    assert lst[0]["receipt_no"] and lst[0]["admission_number"]
    client.post(f"/api/fees/refunds/{rf['id']}/decide", headers=h, json={"status": "paid"})
    acc = client.get(f"/api/fees/student/{school['st2'].id}", headers=h).json()
    assert acc["outstanding"] == 1000 and acc["invoices"][0]["status"] == "partial"
    cb = client.get(f"/api/fees/cashbook?start={date.today()}&end={date.today()}", headers=h).json()
    assert cb["total_receipts"] == 5000 and cb["total_payments"] == 1000 and cb["closing_balance"] == 4000


def test_late_fee_rule():
    class Inv:
        due_date = date(2026, 7, 1)
        status = "unpaid"
    assert late_fee_for(Inv, date(2026, 7, 3), Decimal(10), Decimal(100), 5) == 0
    assert late_fee_for(Inv, date(2026, 7, 10), Decimal(10), Decimal(100), 5) == money(40)
    assert late_fee_for(Inv, date(2026, 9, 10), Decimal(10), Decimal(100), 5) == money(100)


def test_online_payment_never_faked(client, school, monkeypatch):
    h = login(client, "9000000201")
    acc_h = login(client, "accounts")
    _gen(client, acc_h, school, student_ids=[school["st1"].id])
    inv = client.get(f"/api/fees/student/{school['st1'].id}", headers=h).json()["invoices"][0]
    r = client.post("/api/fees/online/order", headers=h, json={"student_id": school["st1"].id, "invoice_ids": [inv["id"]]})
    assert r.status_code == 503  # not configured → no pretend success
    # simulate a configured gateway: create the pending payment then verify webhook handling
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "whsec")
    from app.db import SessionLocal
    from app.models import Payment
    db = SessionLocal()
    p = Payment(student_id=school["st1"].id, amount=Decimal(inv["net_amount"]), method="online", gateway_order_id="order_X", status="pending",
                invoice_ids=[inv["id"]])
    db.add(p)
    db.commit()
    body = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": "order_X",
                                                                                         "amount": int(Decimal(inv["net_amount"]) * 100)}}}}).encode()
    bad = client.post("/api/fees/online/webhook", content=body, headers={"x-razorpay-signature": "forged"})
    assert bad.status_code == 400
    db.refresh(p)
    assert p.status == "pending"
    sig = hmac.new(b"whsec", body, hashlib.sha256).hexdigest()
    ok = client.post("/api/fees/online/webhook", content=body, headers={"x-razorpay-signature": sig})
    assert ok.status_code == 200
    db.refresh(p)
    assert p.status == "success" and p.reference == "pay_1"
    assert client.get(f"/api/fees/student/{school['st1'].id}", headers=h).json()["outstanding"] == 0
    # replaying the webhook does not double count
    client.post("/api/fees/online/webhook", content=body, headers={"x-razorpay-signature": sig})
    assert client.get(f"/api/fees/collections?start={date.today()}&end={date.today()}", headers=acc_h).json()["total"] == float(inv["net_amount"])
    db.close()


def test_payroll_with_lop_and_configurable_deductions(client, school):
    h = login(client, "accounts")
    hr = login(client, "hr")
    sid = school["teacher"].id
    client.post("/api/hr/salary-structures", headers=h, json={"staff_id": sid, "effective_from": "2026-01-01", "basic": 20000,
                                                              "allowances": [{"name": "HRA", "percent_of_basic": 10}],
                                                              "deductions": [{"name": "PF", "percent_of_basic": 12}, {"name": "PT", "amount": 200}]})
    client.post("/api/attendance/staff/mark", headers=hr, json={"date": "2026-07-06", "records": [{"staff_id": sid, "status": "absent"}]})
    client.post("/api/attendance/staff/mark", headers=hr, json={"date": "2026-07-07", "records": [{"staff_id": sid, "status": "half_day"}]})
    assert client.post("/api/hr/staff", headers=hr, json={"first_name": "Owner", "last_name": "Director", "designation": "Director", "staff_type": "non_teaching"}).status_code in (200, 201)
    run = client.post("/api/hr/payroll/runs", headers=h, json={"year": 2026, "month": 7, "working_days": 25}).json()
    assert run["items"] == 1
    assert "Owner Director" not in run["staff_without_salary_structure"]
    detail = client.get(f"/api/hr/payroll/runs/{run['id']}", headers=h).json()
    it = detail["items"][0]
    # LOP 1.5 of 25 days → factor 0.94
    assert it["lop_days"] == 1.5 and it["basic"] == 18800 and it["gross"] == 20680
    assert it["deductions"] == [{"name": "PF", "amount": 2256.0}, {"name": "PT", "amount": 200.0}] and it["net"] == 18224
    client.post(f"/api/hr/payroll/runs/{run['id']}/approve", headers=h)
    assert client.post("/api/hr/payroll/runs", headers=h, json={"year": 2026, "month": 7}).status_code == 409
    client.post(f"/api/hr/payroll/runs/{run['id']}/mark-paid", headers=h, json={"paid_on": "2026-07-31"})
    th = login(client, "teacher")
    slips = client.get("/api/hr/my-payslips", headers=th).json()
    assert client.get(f"/api/hr/payroll/items/{slips[0]['id']}/payslip.pdf", headers=th).content[:4] == b"%PDF"
    assert client.get(f"/api/hr/payroll/items/{slips[0]['id']}/payslip.pdf", headers=login(client, "teacher2")).status_code == 403


def test_reports_match_records(client, school):
    h = login(client, "director")
    a = login(client, "accounts")
    _gen(client, a, school, student_ids=[school["st2"].id])
    client.post("/api/fees/payments/record", headers=a, json={"student_id": school["st2"].id, "amount": 1234.5, "method": "cash"})
    client.post("/api/finance/expenses", headers=a, json={"date": str(date.today()), "category": "Electricity", "amount": 500})
    d = client.get("/api/dashboard/director", headers=h).json()
    assert d["finance"]["collected_today"] == 1234.5 and d["finance"]["expenses_month"] == 500
    assert d["finance"]["outstanding"] == 5000 - 1234.5
    assert d["finance"]["collected_year"] == 1234.5 and d["finance"]["surplus_year"] == 1234.5 - 500
    s = client.get("/api/reports/strength", headers=h).json()
    assert sum(r["total"] for r in s) == 3
    x = client.get(f"/api/fees/collections?start={date.today()}&end={date.today()}&fmt=xlsx", headers=a)
    assert x.content[:2] == b"PK"


def test_concession_added_later_updates_open_dues(client, school, db):
    h = login(client, "accounts")
    sid = school["st3"].id
    iit = _iit_setup(db, school, sid)
    _gen(client, h, school, student_ids=[sid])
    before = client.get(f"/api/fees/student/{sid}", headers=h).json()
    base = before["outstanding"]
    assert any(i["name"] == "IIT Foundation Fee" and i["amount"] == 2000 for i in before["invoices"][0]["items"])  # half of 4000
    a = login(client, "admin")
    c = client.post("/api/fees/concessions", headers=a, json={"student_id": sid, "academic_year_id": school["year"].id, "category_id": iit.id,
                                                              "percent": 25, "reason": "merit"}).json()
    after = client.get(f"/api/fees/student/{sid}", headers=h).json()
    assert after["outstanding"] == base - 500 and after["invoices"][0]["discount_amount"] == 500  # 25% of the IIT fee only
    client.patch(f"/api/fees/concessions/{c['id']}", headers=a, json={"percent": 0, "fixed_amount": 300})
    assert client.get(f"/api/fees/student/{sid}", headers=h).json()["outstanding"] == base - 300
    client.delete(f"/api/fees/concessions/{c['id']}", headers=a)
    assert client.get(f"/api/fees/student/{sid}", headers=h).json()["outstanding"] == base


def test_fee_head_books():
    from app.routers.finance import _fee_head
    assert _fee_head("Books (textbooks and notebooks)") == "Books fees"
    assert _fee_head("House T-shirt") == "Uniform fees"
    assert _fee_head("Bus fee") == "Transport fees"


def test_fee_heads_exam_application():
    from app.routers.finance import _fee_head
    assert _fee_head("Examination fee (FA, unit tests and Summative)") == "Exam fees"
    assert _fee_head("Application fee") == "Application fees"


def test_class_breakdown_and_grade_filter(client, school):
    admin_headers = login(client, "accounts")
    r = client.get("/api/fees/class-breakdown", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert "heads" in d and "classes" in d and "routes" in d
    r = client.get("/api/fees/invoices?grade_id=1", headers=admin_headers)
    assert r.status_code == 200
    s = client.get("/api/public/site").json()
    assert "fees" in s


def test_parent_pays_by_upi_and_office_confirms(client, school):
    h = login(client, "9000000201")
    acc_h = login(client, "accounts")
    _gen(client, acc_h, school, student_ids=[school["st1"].id])
    inv = client.get(f"/api/fees/student/{school['st1'].id}", headers=h).json()["invoices"][0]
    body = {"student_id": school["st1"].id, "invoice_ids": [inv["id"]], "utr": "432156789012"}
    assert client.post("/api/fees/upi/claim", headers=h, json=body).status_code == 409  # no UPI ID yet
    assert client.put("/api/fees/upi", headers=h, json={"vpa": "x@bank"}).status_code == 403
    assert client.put("/api/fees/upi", headers=acc_h, json={"vpa": "margadarsi@sbi", "payee": "Margadarsi High School"}).json()["enabled"]
    r = client.post("/api/fees/upi/claim", headers=h, json=body)
    assert r.status_code == 200, r.text
    assert client.post("/api/fees/upi/claim", headers=h, json=body).status_code in (409, 422)  # same reference twice
    claims = client.get("/api/fees/upi/claims", headers=acc_h).json()
    assert claims[0]["utr"] == "432156789012"
    assert client.post(f"/api/fees/upi/claims/{claims[0]['id']}/decide", headers=h, json={"approve": True}).status_code == 403
    out = client.post(f"/api/fees/upi/claims/{claims[0]['id']}/decide", headers=acc_h, json={"approve": True}).json()
    assert out["receipt_no"]
    after = client.get(f"/api/fees/student/{school['st1'].id}", headers=h).json()
    assert [i for i in after["invoices"] if i["id"] == inv["id"]][0]["status"] == "paid"


def test_class_report_cards_print(client, school):
    from datetime import date as _d
    from app.db import SessionLocal
    from app.models import Assessment, Attendance, ReportCard
    db = SessionLocal()
    st = school["st1"]
    a = Assessment(name="FA1", academic_year_id=school["year"].id, grade_ids=[], status="published")
    db.add(a); db.flush()
    db.add(ReportCard(assessment_id=a.id, student_id=st.id, subjects=[{"subject": "Maths", "max": 50, "obtained": 40, "grade": "A", "result": "pass"}],
                      total_max=50, total_obtained=40, percentage=80, overall_grade="A", result="pass"))
    db.add(Attendance(student_id=st.id, section_id=st.section_id, date=_d.today(), period_number=0, status="present"))
    db.commit(); aid = a.id; db.close()
    h = login(client, "principal")
    r = client.get(f"/api/exams/assessments/{aid}/report-cards.pdf?section_id={st.section_id}", headers=h)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    assert client.get(f"/api/exams/assessments/{aid}/report-cards.pdf?section_id={st.section_id}", headers=login(client, "9000000201")).status_code == 403


def test_discounts_only_by_admin_chairman_director(client, school, db):
    from tests.conftest import login
    from app.models import AcademicYear, FeeCategory
    y = db.query(AcademicYear).filter_by(is_current=True).first()
    cat = db.query(FeeCategory).filter_by(code="IIT").first() or FeeCategory(name="IIT Foundation Fee", code="IIT")
    db.add(cat)
    db.commit()
    body = {"student_id": school["st1"].id, "academic_year_id": y.id, "category_id": cat.id, "kind": "concession", "percent": 10, "fixed_amount": 0, "reason": "Sibling"}
    assert client.post("/api/fees/concessions", headers=login(client, "accounts"), json=body).status_code == 403
    r = client.post("/api/fees/concessions", headers=login(client, "director"), json=body)
    assert r.status_code in (200, 201) and r.json()["category_name"] == cat.name
    assert client.post("/api/fees/concessions", headers=login(client, "admin"), json={**body, "percent": 5}).status_code in (200, 201)


def test_salaries_counted_in_their_salary_month(client, school, db):
    from datetime import date
    from decimal import Decimal
    from tests.conftest import login
    from app.models import PayrollItem, PayrollRun, Staff
    st = db.query(Staff).first()
    run = PayrollRun(year=2031, month=6, status="paid", working_days=26, total_gross=Decimal("1000"), total_net=Decimal("1000"))
    db.add(run)
    db.flush()
    # June 2031 salary, paid late in December 2030 (the day the button was pressed)
    db.add(PayrollItem(run_id=run.id, staff_id=st.id, days_payable=26, lop_days=0, basic=Decimal("1000"), allowances=[], deductions=[],
                       gross=Decimal("1000"), total_deductions=Decimal("0"), net=Decimal("1000"), payment_status="paid", paid_on=date(2030, 12, 24)))
    db.commit()
    h = login(client, "admin")
    y31 = client.get("/api/fees/finance-summary?start=2031-06-01&end=2032-05-31", headers=h).json()
    assert any(l["head"] == "Salaries" and l["months"]["2031-06"] == 1000 for l in y31["expenses"])
    y30 = client.get("/api/fees/finance-summary?start=2030-06-01&end=2031-05-31", headers=h).json()
    assert not any(l["head"] == "Salaries" for l in y30["expenses"])


def test_concession_shows_amount_and_student_account_lists_it(client, school, db):
    from tests.conftest import login
    h = login(client, "admin")
    y = school["year"]
    sid = school["st1"].id
    iit = _iit_setup(db, school, sid)
    client.post("/api/fees/invoices/generate", headers=h, json={"academic_year_id": y.id, "title": "Year fee", "due_date": "2030-06-30", "student_ids": [sid]})
    c = client.post("/api/fees/concessions", headers=h, json={"student_id": sid, "academic_year_id": y.id, "kind": "merit", "category_id": iit.id,
                                                               "percent": 10, "fixed_amount": 0, "reason": "Topper"}).json()
    assert c["on_bills"] and c["fee_amount"] == 4000 and c["concession_amount"] == 400 and c["category_name"] == "IIT Foundation Fee"
    acc = client.get(f"/api/fees/student/{sid}", headers=h).json()
    assert any(x["id"] == c["id"] for x in acc["concessions"])


def test_staff_child_free_except_paid_heads_and_one_child_only(client, school, db):
    from decimal import Decimal
    from app.models import FeeCategory, FeeStructure, Staff, Student
    a = login(client, "admin")
    y = school["year"]
    s1, s3 = db.get(Student, school["st1"].id), db.get(Student, school["st3"].id)
    from app.models import Section
    g = db.get(Section, s1.section_id).grade_id
    for code, name, amt in [("BOOKS", "Books Fee", "2000"), ("APPLICATION", "Application Fee", "600")]:
        cat = db.query(FeeCategory).filter_by(code=code).first() or FeeCategory(name=name, code=code)
        db.add(cat)
        db.flush()
        if not db.query(FeeStructure).filter_by(academic_year_id=y.id, grade_id=g, category_id=cat.id).first():
            db.add(FeeStructure(academic_year_id=y.id, grade_id=g, category_id=cat.id, amount=Decimal(amt)))
    db.commit()
    _gen(client, a, school, student_ids=[s1.id], percent_of_annual=100, title="Year")
    staff = db.query(Staff).filter(Staff.employment_status == "active").first()
    assert client.post("/api/fees/staff-child", headers=login(client, "accounts"), json={"student_id": s1.id, "staff_id": staff.id}).status_code == 403
    r = client.post("/api/fees/staff-child", headers=a, json={"student_id": s1.id, "staff_id": staff.id})
    assert r.status_code == 200, r.text
    inv = client.get(f"/api/fees/student/{s1.id}", headers=a).json()["invoices"][0]
    for it in inv["items"]:
        if it["name"] in ("Books Fee", "Application Fee", "Transport Fee"):
            assert it["discount"] == 0, it
        else:
            assert it["discount"] == it["amount"], it
    # only one child per staff member
    assert client.post("/api/fees/staff-child", headers=a, json={"student_id": s3.id, "staff_id": staff.id}).status_code == 409
    rec = client.get(f"/api/students/records/{s1.id}", headers=a).json()
    assert rec["staff_child"]
    assert client.delete(f"/api/fees/staff-child/{s1.id}", headers=a).status_code == 200
    inv = client.get(f"/api/fees/student/{s1.id}", headers=a).json()["invoices"][0]
    assert inv["discount_amount"] == 0
    # the plain discount form can't be used for it
    assert client.post("/api/fees/concessions", headers=a, json={"student_id": s1.id, "academic_year_id": y.id, "kind": "staff_child", "percent": 100, "reason": "x"}).status_code == 422



def test_upi_part_payment_and_discount_requests(client, school, db):
    from app.models import FeeCategory, FeeStructure, SystemSetting
    from decimal import Decimal
    y = school["year"]
    sid = school["st1"].id
    a = login(client, "admin")
    db.add(SystemSetting(key="school_upi", value={"vpa": "school@upi", "payee": "School"}, description=""))
    cat = db.query(FeeCategory).filter_by(name="COMPLETE YEAR FEES").first() or FeeCategory(name="COMPLETE YEAR FEES", code="Total amount ")
    db.add(cat)
    db.flush()
    from app.models import Section, Student
    g = db.get(Section, db.get(Student, sid).section_id).grade_id
    db.add(FeeStructure(academic_year_id=y.id, grade_id=g, category_id=cat.id, amount=Decimal("12000")))
    db.commit()
    client.post("/api/fees/invoices/generate", headers=a, json={"academic_year_id": y.id, "title": "Term 1", "due_date": "2030-06-30", "student_ids": [sid]})
    par = login(client, "9000000201")
    inv = client.get(f"/api/fees/student/{sid}", headers=par).json()["invoices"][0]
    # UPI: pay part of the bill
    assert client.post("/api/fees/upi/claim", headers=par, json={"student_id": sid, "invoice_ids": [inv["id"]], "utr": "111122223333", "amount": 10 ** 7}).status_code == 422
    r = client.post("/api/fees/upi/claim", headers=par, json={"student_id": sid, "invoice_ids": [inv["id"]], "utr": "111122223333", "amount": 6000})
    assert r.status_code == 200, r.text
    assert client.post(f"/api/fees/upi/claims/{r.json()['payment_id']}/decide", headers=a, json={"approve": True}).status_code == 200
    after = client.get(f"/api/fees/student/{sid}", headers=par).json()
    inv2 = next(i for i in after["invoices"] if i["id"] == inv["id"])
    assert inv2["status"] == "partial" and inv2["balance"] == inv["balance"] - 6000
    # discount request: term fee, 10%; admin approves at 5%
    dr = client.post("/api/fees/discount-requests", headers=par, json={"student_id": sid, "fee": "term", "percent": 10, "reason": "Two children here"})
    assert dr.status_code == 200, dr.text
    assert client.post("/api/fees/discount-requests", headers=par, json={"student_id": sid, "fee": "term", "percent": 10, "reason": "again again"}).status_code == 409
    assert client.post(f"/api/fees/discount-requests/{dr.json()['id']}/decide", headers=login(client, "accounts"), json={"approve": True}).status_code == 403
    out = client.post(f"/api/fees/discount-requests/{dr.json()['id']}/decide", headers=a, json={"approve": True, "percent": 5, "note": "OK"})
    assert out.status_code == 200 and out.json()["status"] == "approved"
    now = client.get(f"/api/fees/student/{sid}", headers=par).json()
    assert now["outstanding"] < after["outstanding"]
    fs = client.get(f"/api/fees/finance-summary?start={y.start_date}&end={y.end_date}", headers=a).json()
    assert fs["discounts"]["total"] > 0 and fs["discounts"]["students"] >= 1 and fs["discounts"]["by_kind"][0]["kind"] == "Concessions"
    mine = client.get("/api/fees/discount-requests", headers=par).json()
    assert mine and mine[0]["status"] == "approved"
    # IIT fee request for a non-IIT child is refused
    assert client.post("/api/fees/discount-requests", headers=par, json={"student_id": sid, "fee": "iit", "amount": 100, "reason": "please help"}).status_code in (409, 422)


def test_achievements_wall_filters(client, school, db):
    from app.models import Achievement
    db.add(Achievement(title="Class topper", category="topper", student_id=school["st1"].id))
    db.add(Achievement(title="Kabaddi winners", category="sports", name_text="Kabaddi team", class_label="Staff"))
    db.commit()
    h = login(client, "admin")
    st = school["st1"]
    assert [a["title"] for a in client.get(f"/api/wall/achievements?section_id={st.section_id}", headers=h).json()] == ["Class topper"]
    assert [a["title"] for a in client.get("/api/wall/achievements?q=kabaddi", headers=h).json()] == ["Kabaddi winners"]
    assert [a["title"] for a in client.get(f"/api/wall/achievements?q={st.full_name.split()[0]}", headers=h).json()] == ["Class topper"]

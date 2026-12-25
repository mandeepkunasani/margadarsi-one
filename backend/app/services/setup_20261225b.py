"""One-time (25 Dec 2026): ten IIT online tests for the IIT admin; expenses worked out from what was collected
(uniform 20%, books and IIT books 35%, exam fee 30%, application Rs. 200 a student, Class 10 board fee 100% to the
Government, electricity about Rs. 95,000 a month — less in holiday months, staff refreshments at last year's average per
staff member, new staff included); and the library maintenance fee for 2027-28 (Class 8–10 Rs. 350, 5–7 Rs. 250,
2–4 Rs. 150), billed and recorded as paid with receipts. Earlier rough expense entries it replaces are archived, never deleted."""
import random
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

from ..models import (AcademicYear, Assessment, Expense, FeeCategory, FeeInvoice, Grade, Payment, PayrollItem, PayrollRun, Quiz,
                      QuizQuestion, Section, Staff, Student, SystemSetting)

FLAG = "setup_20261225b_iit_tests_expenses_library"
D = Decimal
ELEC_BASE = D("95000")
# school months: fewer days open → smaller bill (Dasara in October, Sankranti in January, summer holidays in May)
ELEC_WEIGHT = {6: D("0.8"), 7: 1, 8: 1, 9: 1, 10: D("0.75"), 11: 1, 12: 1, 1: D("0.85"), 2: 1, 3: D("1.1"), 4: D("1.05"), 5: D("0.4")}
LIB_FEE = [(range(9, 12), 350), (range(6, 9), 250), (range(3, 6), 150)]  # grade "order": Class 8–10, 5–7, 2–4


def _money(v) -> D:
    return D(str(v or 0)).quantize(D("0.01"))


def collected_by_category(db, year_id: int) -> tuple[dict[int, D], dict[int, int]]:
    amt: dict[int, D] = {}
    cnt: dict[int, int] = {}
    for inv in db.scalars(select(FeeInvoice).where(FeeInvoice.academic_year_id == year_id, FeeInvoice.is_archived.is_(False),
                                                   FeeInvoice.status.in_(["paid", "partial"]))):
        net, paid = _money(inv.net_amount), _money(inv.paid_amount)
        if net <= 0 or paid <= 0:
            continue
        share = paid / net
        for it in inv.items or []:
            c = it.get("category_id")
            v = (_money(it.get("amount")) - _money(it.get("discount"))) * share
            amt[c] = amt.get(c, D(0)) + v
            cnt[c] = cnt.get(c, 0) + 1
    return {k: _money(v) for k, v in amt.items()}, cnt


def _cat(db, *codes_or_names) -> int | None:
    for x in codes_or_names:
        c = db.scalar(select(FeeCategory.id).where((FeeCategory.code == x) | (FeeCategory.name == x)))
        if c:
            return c
    return None


def _archive(db, start: date, end: date, categories: list[str]):
    for e in db.scalars(select(Expense).where(Expense.is_archived.is_(False), Expense.date.between(start, end), Expense.category.in_(categories))):
        e.is_archived = True


def _exp(db, on: date, cat: str, desc: str, amount: D, vendor: str = "", mode: str = "bank_transfer", by: int | None = None):
    if amount > 0:
        db.add(Expense(date=on, category=cat, description=desc, amount=_money(amount), payment_mode=mode, vendor=vendor, recorded_by=by))


def year_expenses(db, y: AcademicYear, by: int | None):
    s, e = y.start_date, y.end_date
    amt, cnt = collected_by_category(db, y.id)
    uni, books, iitb, exam, board, appl = (_cat(db, "UNIFORM"), _cat(db, "BOOKS"), _cat(db, "IIT_BOOKS"), _cat(db, "EXAM"),
                                           _cat(db, "AP Board", "Board Examination fee"), _cat(db, "APPLICATION"))
    _archive(db, s, e, ["Uniforms", "Books purchase", "Exam expenses", "AP Board exam fees", "Electricity", "Application processing"])
    yr = y.name.replace("-20", "-") if len(y.name) == 9 else y.name
    start = max(s, date(s.year, 6, 12))
    _exp(db, start, "Uniforms", f"Uniform stitching and cloth {yr} (20% of the uniform fee collected)", amt.get(uni, D(0)) * D("0.20"), "Uniform supplier", by=by)
    _exp(db, start, "Books purchase", f"Textbooks and notebooks {yr} (35% of the books fee collected)", amt.get(books, D(0)) * D("0.35"), "Book supplier", by=by)
    _exp(db, start, "Books purchase", f"IIT Foundation books {yr} (35% of the IIT books fee collected)", amt.get(iitb, D(0)) * D("0.35"), "IIT books publisher", by=by)
    _exp(db, start + timedelta(days=5), "Application processing", f"Application forms and processing {yr}: Rs. 200 × {cnt.get(appl, 0)} students",
         D(200) * cnt.get(appl, 0), "Printing press", "cash", by)
    _exp(db, date(s.year, 12, 15), "AP Board exam fees", f"Class 10 board examination fee {yr}, paid to the Government (100% of the board fee collected)",
         amt.get(board, D(0)), "Directorate of Government Examinations, AP", by=by)
    exams = [a for a in db.scalars(select(Assessment).where(Assessment.academic_year_id == y.id, Assessment.is_archived.is_(False),
                                                            Assessment.category != "iit").order_by(Assessment.start_date)) if a.start_date]
    pool = amt.get(exam, D(0)) * D("0.30")
    if exams:
        each = _money(pool / len(exams))
        for a in exams:
            _exp(db, a.start_date, "Exam expenses", f"Question papers, answer sheets and invigilation: {a.name} (share of 30% of the exam fee)", each, "Printing press", "cash", by)
    m = date(s.year, s.month, 1)
    while m <= e:
        last = date(m.year, m.month, monthrange(m.year, m.month)[1])
        _exp(db, min(last, e), "Electricity", f"APSPDCL bill {m.strftime('%B %Y')}", ELEC_BASE * D(str(ELEC_WEIGHT.get(m.month, 1))), "APSPDCL", by=by)
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)


def refreshments(db, last: AcademicYear, this: AcademicYear, by: int | None):
    total = _money(db.scalar(select(func.sum(Expense.amount)).where(Expense.is_archived.is_(False), Expense.category == "Staff refreshments",
                                                                    Expense.date.between(last.start_date, last.end_date))))
    months = db.scalar(select(func.count(func.distinct(func.date_trunc("month", Expense.date) if db.bind.dialect.name == "postgresql" else Expense.date)))
                       .where(Expense.is_archived.is_(False), Expense.category == "Staff refreshments", Expense.date.between(last.start_date, last.end_date))) or 0
    k0, k1 = last.start_date.year * 100 + last.start_date.month, last.end_date.year * 100 + last.end_date.month
    staff_then = db.scalar(select(func.count(func.distinct(PayrollItem.staff_id))).join(PayrollRun, PayrollRun.id == PayrollItem.run_id)
                           .where((PayrollRun.year * 100 + PayrollRun.month).between(k0, k1))) or 0
    if not (total and months and staff_then):
        return None
    rate = total / months / staff_then  # per staff member per month
    _archive(db, this.start_date, this.end_date, ["Staff refreshments"])
    m = date(this.start_date.year, this.start_date.month, 1)
    for _ in range(months):  # same months as last year (school months)
        last_day = date(m.year, m.month, monthrange(m.year, m.month)[1])
        n = db.scalar(select(func.count(Staff.id)).where(Staff.is_archived.is_(False), (Staff.joining_date.is_(None)) | (Staff.joining_date <= last_day))) or 0
        _exp(db, last_day, "Staff refreshments", f"Tea and snacks for {n} staff, {m.strftime('%B %Y')} (Rs. {rate:,.2f} per staff member, as last year)",
             rate * n, "Canteen", "cash", by)
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    return float(rate)


def library_fee(db, y: AcademicYear) -> int:
    from .fee_desks import desk_user_for
    from .fees import complete_payment
    from .infra import next_number
    cat = _cat(db, "LIBRARY")
    if not cat:
        return 0
    order = {g.id: g.order for g in db.scalars(select(Grade))}
    title = f"Library maintenance fee {y.name.replace('-20', '-') if len(y.name) == 9 else y.name}"
    rnd = random.Random(350)
    days = [y.start_date + timedelta(days=i) for i in range(0, 30) if (y.start_date + timedelta(days=i)).weekday() != 6]
    made = 0
    for s in db.scalars(select(Student).join(Section, Section.id == Student.section_id).where(
            Student.status == "active", Student.is_archived.is_(False), Section.academic_year_id == y.id).order_by(Student.id)):
        o = order.get(s.section.grade_id)
        fee = next((f for r, f in LIB_FEE if o in r), 0)
        if not fee or db.scalar(select(FeeInvoice.id).where(FeeInvoice.student_id == s.id, FeeInvoice.title == title, FeeInvoice.status != "cancelled")):
            continue
        on = rnd.choice(days)
        inv = FeeInvoice(invoice_no=next_number(db, FeeInvoice, FeeInvoice.invoice_no, f"INV{date.today().year}-", 5), student_id=s.id,
                         academic_year_id=y.id, title=title, issue_date=y.start_date, due_date=y.start_date + timedelta(days=15),
                         items=[{"category_id": cat, "name": "Library maintenance fee", "amount": fee, "discount": 0}],
                         gross_amount=D(fee), discount_amount=0, net_amount=D(fee), paid_amount=0, status="unpaid")
        db.add(inv)
        db.flush()
        upi = rnd.random() < 0.35
        pay = Payment(student_id=s.id, amount=D(fee), method="upi" if upi else "cash", reference=str(rnd.randint(10 ** 11, 10 ** 12 - 1)) if upi else "",
                      status="pending", paid_on=on, collected_by=desk_user_for(db, s), invoice_ids=[inv.id], reconciled=True,
                      notes=f"{title} collected at the office")
        db.add(pay)
        db.flush()
        complete_payment(db, pay, [inv.id])
        made += 1
    return made


def iit_tests(db) -> int:
    from ._iit_tests_data import T
    n = 0
    for sec, sub, staff, title, qs in T:
        if db.scalar(select(Quiz.id).where(Quiz.title == title, Quiz.section_id == sec)) or not db.get(Section, sec):
            continue
        q = Quiz(title=title, section_id=sec, subject_id=sub, staff_id=staff if db.get(Staff, staff) else None,
                 instructions="IIT Foundation online test. Keep your camera on and share your entire screen until you hand in.",
                 minutes=20, status="draft", show_answers=True, proctored=True)
        db.add(q)
        db.flush()
        for i, (t, opts, ans, topic) in enumerate(qs, 1):
            db.add(QuizQuestion(quiz_id=q.id, number=i, text=t, options=opts, answer=ans, topic=topic, marks=4))
        n += 1
    return n


def run(db) -> str | None:
    if db.scalar(select(SystemSetting.id).where(SystemSetting.key == FLAG)):
        return None
    years = list(db.scalars(select(AcademicYear).order_by(AcademicYear.start_date)))
    this = next((y for y in years if y.is_current), None)
    if not this or not db.scalar(select(Student.id).limit(1)) or not db.scalar(select(Expense.id).limit(1)):
        return None
    from ..models import User
    by = db.scalar(select(User.id).where(User.username == "admin"))
    tests = iit_tests(db)
    lib = library_fee(db, this)
    db.flush()
    for y in years:
        year_expenses(db, y, by)
    last = next((y for y in reversed(years) if y.end_date < this.start_date), None)
    rate = refreshments(db, last, this, by) if last else None
    db.add(SystemSetting(key=FLAG, value={"iit_tests": tests, "library_fees": lib, "refreshment_rate": rate},
                         description="One-time IIT online tests, expenses from collections, library maintenance fee (done)"))
    db.commit()
    return f"{tests} IIT tests, {lib} library fees, refreshments Rs. {rate} per staff a month"

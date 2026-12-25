"""Admissions PROs: who brought each new admission, the Rs. 2,000 admission fee (Rs. 1,000 to the PRO, Rs. 1,000 to the
management), and the PRO's admission incentive on the payslip."""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AcademicYear, FeeCategory, FeeInvoice, Staff, Student, SystemSetting

ADMISSION_FEE = Decimal("2000")
PRO_SHARE = Decimal("1000")
FEE_TITLE = "Admission fee"


def rates(db: Session) -> tuple[Decimal, Decimal]:
    v = db.scalar(select(SystemSetting.value).where(SystemSetting.key == "admission_pro_fee"))
    if isinstance(v, dict):
        return Decimal(str(v.get("fee", ADMISSION_FEE))), Decimal(str(v.get("pro_share", PRO_SHARE)))
    return ADMISSION_FEE, PRO_SHARE


def is_pro(st: Staff | None) -> bool:
    d = (st.designation or "").lower() if st else ""
    return "admission" in d or d.startswith("pro")


def admission_category(db: Session) -> FeeCategory:
    c = db.scalar(select(FeeCategory).where(FeeCategory.code == "ADMISSION")) or db.scalar(select(FeeCategory).where(FeeCategory.name.ilike("admission%")))
    if not c:
        c = FeeCategory(name="Admission Fee", code="ADMISSION")
        db.add(c)
        db.flush()
    return c


def add_admission_fee(db: Session, s: Student, year_id: int | None = None) -> FeeInvoice | None:
    """One Rs. 2,000 admission fee bill for a new admission brought by a PRO (never twice)."""
    from .infra import next_number
    y = db.get(AcademicYear, year_id) if year_id else db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if not y:
        return None
    title = f"{FEE_TITLE} {y.name.replace('-20', '-')}" if len(y.name) == 9 else f"{FEE_TITLE} {y.name}"
    if db.scalar(select(FeeInvoice.id).where(FeeInvoice.student_id == s.id, FeeInvoice.title == title, FeeInvoice.status != "cancelled")):
        return None
    fee, _ = rates(db)
    cat = admission_category(db)
    on = s.admission_date or date.today()
    inv = FeeInvoice(invoice_no=next_number(db, FeeInvoice, FeeInvoice.invoice_no, f"INV{date.today().year}-", 5), student_id=s.id,
                     academic_year_id=y.id, title=title, issue_date=on, due_date=on,
                     items=[{"category_id": cat.id, "name": "Admission fee", "amount": float(fee), "discount": 0}],
                     gross_amount=fee, discount_amount=0, net_amount=fee, paid_amount=0, status="unpaid",
                     notes="Admission fee: Rs. 1,000 to the admissions PRO, Rs. 1,000 to the management")
    db.add(inv)
    db.flush()
    return inv


def admissions_by(db: Session, staff_id: int, start: date, end: date) -> int:
    return db.scalar(select(func.count(Student.id)).where(Student.admitted_by_staff_id == staff_id, Student.is_archived.is_(False),
                                                         Student.admission_date.between(start, end))) or 0


def summary(db: Session, year_id: int, staff_id: int | None = None) -> list[dict]:
    y = db.get(AcademicYear, year_id)
    fee, share = rates(db)
    stmt = select(Staff).where(Staff.is_archived.is_(False)).order_by(Staff.employee_id)
    if staff_id:
        stmt = stmt.where(Staff.id == staff_id)
    out = []
    for st in db.scalars(stmt):
        if not is_pro(st):
            continue
        studs = db.scalars(select(Student).where(Student.admitted_by_staff_id == st.id, Student.is_archived.is_(False),
                                                 Student.admission_date.between(y.start_date, y.end_date))).all()
        ids = [s.id for s in studs]
        paid = Decimal("0")
        if ids:
            for inv in db.scalars(select(FeeInvoice).where(FeeInvoice.student_id.in_(ids), FeeInvoice.title.like(f"{FEE_TITLE}%"),
                                                           FeeInvoice.academic_year_id == y.id, FeeInvoice.status != "cancelled")):
                paid += Decimal(str(inv.paid_amount or 0))
        n = len(studs)
        out.append({"staff_id": st.id, "employee_id": st.employee_id, "name": st.full_name, "phone": st.phone, "designation": st.designation,
                    "admissions": n, "fee_due": float(fee * n), "fee_collected": float(paid),
                    "pro_share": float(share * n), "management_share": float((fee - share) * n),
                    "by_class": _by_class(studs)})
    return out


def _by_class(studs) -> list[dict]:
    from collections import Counter
    c = Counter((s.section.grade.name if s.section and getattr(s.section, "grade", None) else (s.section.label if s.section else "-")) for s in studs)
    return [{"class": k, "count": v} for k, v in c.items()]

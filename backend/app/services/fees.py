"""Fee calculation, invoice generation, payment allocation, refunds, late fees, payroll computation."""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (Concession, FeeAllocation, FeeCategory, FeeInvoice, FeeStructure, Payment, Receipt, Refund, Section,
                      SalaryStructure, Staff, StaffAttendance, Student, StudentTransportAssignment)
from .infra import next_number

D0 = Decimal("0")


def money(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def recalc(inv: FeeInvoice):
    gross = sum((money(i.get("amount")) for i in inv.items or []), D0)
    disc = sum((money(i.get("discount")) for i in inv.items or []), D0)
    inv.gross_amount, inv.discount_amount = gross, disc
    inv.net_amount = money(gross - disc + money(inv.late_fee))
    paid = money(inv.paid_amount)
    if inv.status != "cancelled":
        inv.status = "paid" if paid >= inv.net_amount and inv.net_amount > 0 else ("partial" if paid > 0 else "unpaid")


def invoice_items_for(db: Session, student: Student, year_id: int, category_ids: list[int] | None, fraction: Decimal) -> list[dict]:
    sec = db.get(Section, student.section_id) if student.section_id else None
    if not sec:
        return []
    stmt = select(FeeStructure).where(FeeStructure.academic_year_id == year_id, FeeStructure.grade_id == sec.grade_id,
                                      FeeStructure.is_archived.is_(False))
    if category_ids:
        stmt = stmt.where(FeeStructure.category_id.in_(category_ids))
    conc = db.scalars(select(Concession).where(Concession.student_id == student.id, Concession.academic_year_id == year_id,
                                               Concession.is_archived.is_(False))).all()
    has_transport = db.scalar(select(StudentTransportAssignment.id).where(
        StudentTransportAssignment.student_id == student.id, StudentTransportAssignment.is_active.is_(True))) is not None
    items = []
    for fs in db.scalars(stmt):
        cat = db.get(FeeCategory, fs.category_id)
        if cat.code.upper() == "TRANSPORT" and not has_transport:
            continue
        if cat.code.upper() in ("IIT", "IIT_BOOKS") and not (sec.name or "").upper().startswith("IIT"):
            continue  # the IIT fee and IIT books are only for students in IIT sections
        if cat.code.upper() == "ADMISSION" and student.admission_date and student.admission_date.year < date.today().year - 1:
            continue
        amt = money(Decimal(fs.amount) * fraction)
        disc = D0
        for c in conc:
            if c.category_id in (None, cat.id):
                disc += money(amt * Decimal(str(c.percent or 0)) / 100)
                if c.category_id == cat.id:
                    disc += money(Decimal(c.fixed_amount or 0) * fraction)
        # overall fixed concessions spread onto the first item
        items.append({"category_id": cat.id, "name": cat.name, "amount": float(amt), "discount": float(min(disc, amt))})
    overall_fixed = sum((money(Decimal(c.fixed_amount or 0) * fraction) for c in conc if c.category_id is None), D0)
    if items and overall_fixed:
        i0 = items[0]
        i0["discount"] = float(min(money(i0["discount"]) + overall_fixed, money(i0["amount"])))
    return items


def reapply_concessions(db: Session, student_id: int, year_id: int) -> int:
    """Re-work the concession discounts on a student's open (unpaid / partly paid) invoices for a year.

    Concessions used to be applied only when invoices were generated, so adding, changing or removing one
    afterwards left the dues on Collect Fees unchanged. Paid and cancelled invoices are never touched.
    Percent concessions apply to each matching line; fixed amounts are used up line by line, oldest due first.
    Returns the number of invoices changed."""
    conc = db.scalars(select(Concession).where(Concession.student_id == student_id, Concession.academic_year_id == year_id,
                                               Concession.is_archived.is_(False))).all()
    invs = db.scalars(select(FeeInvoice).where(FeeInvoice.student_id == student_id, FeeInvoice.academic_year_id == year_id,
                                               FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.is_archived.is_(False))
                      .order_by(FeeInvoice.due_date, FeeInvoice.id)).all()
    if not invs:
        return 0
    new_items = {}
    for inv in invs:
        rows = []
        for it in inv.items or []:
            amt = money(it.get("amount"))
            pct = sum((Decimal(str(c.percent or 0)) for c in conc if c.category_id in (None, it.get("category_id"))), D0)
            rows.append({**it, "discount": money(amt * pct / 100) if pct else D0})
        new_items[inv.id] = rows
    for c in conc:
        left = money(c.fixed_amount or 0)
        for inv in invs:
            for it in new_items[inv.id]:
                if left <= 0:
                    break
                if c.category_id is not None and it.get("category_id") != c.category_id:
                    continue
                room = money(it.get("amount")) - money(it["discount"])
                take = min(room, left)
                if take > 0:
                    it["discount"] = money(it["discount"]) + take
                    left -= take
    changed = 0
    for inv in invs:
        rows = new_items[inv.id]
        for it in rows:
            it["discount"] = min(money(it["discount"]), money(it.get("amount")))
        # never take the total below what has already been paid
        gross = sum((money(it.get("amount")) for it in rows), D0)
        excess = money(inv.paid_amount) - (gross - sum((it["discount"] for it in rows), D0) + money(inv.late_fee or 0))
        for it in reversed(rows):
            if excess <= 0:
                break
            cut = min(it["discount"], excess)
            it["discount"] -= cut
            excess -= cut
        rows = [{**it, "discount": float(it["discount"])} for it in rows]
        if rows != (inv.items or []):
            inv.items = rows
            recalc(inv)
            changed += 1
    db.flush()
    return changed


def create_invoice(db: Session, student: Student, year_id: int, title: str, due: date, items: list[dict]) -> FeeInvoice:
    inv = FeeInvoice(invoice_no=next_number(db, FeeInvoice, FeeInvoice.invoice_no, f"INV{date.today().year}-", 5), student_id=student.id,
                     academic_year_id=year_id, title=title, issue_date=date.today(), due_date=due, items=items, paid_amount=D0, late_fee=D0)
    recalc(inv)
    db.add(inv)
    db.flush()
    return inv


def allocate(db: Session, payment: Payment, invoice_ids: list[int] | None = None) -> list[tuple[str, float]]:
    """Apply a successful payment to invoices: chosen invoices first, then oldest due. Overpayment is rejected."""
    stmt = select(FeeInvoice).where(FeeInvoice.student_id == payment.student_id, FeeInvoice.status.in_(["unpaid", "partial"]),
                                    FeeInvoice.is_archived.is_(False))
    if invoice_ids:
        stmt = stmt.where(FeeInvoice.id.in_(invoice_ids))
    invs = db.scalars(stmt.order_by(FeeInvoice.due_date, FeeInvoice.id)).all()
    remaining = money(payment.amount)
    outstanding = sum((money(i.net_amount) - money(i.paid_amount) for i in invs), D0)
    if remaining > outstanding:
        raise HTTPException(422, f"Amount exceeds outstanding dues (Rs. {outstanding})")
    out = []
    for inv in invs:
        if remaining <= 0:
            break
        bal = money(inv.net_amount) - money(inv.paid_amount)
        take = min(bal, remaining)
        if take <= 0:
            continue
        db.add(FeeAllocation(payment_id=payment.id, invoice_id=inv.id, amount=take))
        inv.paid_amount = money(inv.paid_amount) + take
        recalc(inv)
        remaining -= take
        out.append((f"{inv.invoice_no} — {inv.title}", float(take)))
    payment.invoice_ids = [i.id for i in invs]
    return out


def issue_receipt(db: Session, payment: Payment) -> Receipt:
    r = Receipt(receipt_no=next_number(db, Receipt, Receipt.receipt_no, f"RCPT{date.today().year}-", 5), payment_id=payment.id,
                student_id=payment.student_id, amount=payment.amount, issued_on=payment.paid_on or date.today())
    db.add(r)
    db.flush()
    return r


def complete_payment(db: Session, payment: Payment, invoice_ids: list[int] | None = None) -> Receipt:
    payment.status = "success"
    payment.paid_on = payment.paid_on or date.today()
    allocate(db, payment, invoice_ids)
    return issue_receipt(db, payment)


def apply_refund(db: Session, refund: Refund):
    """Reverse allocations (latest first) for an approved refund."""
    p = db.get(Payment, refund.payment_id)
    left = money(refund.amount)
    allocs = db.scalars(select(FeeAllocation).where(FeeAllocation.payment_id == p.id).order_by(FeeAllocation.id.desc())).all()
    for a in allocs:
        if left <= 0:
            break
        take = min(money(a.amount), left)
        inv = db.get(FeeInvoice, a.invoice_id)
        inv.paid_amount = money(inv.paid_amount) - take
        a.amount = money(a.amount) - take
        recalc(inv)
        left -= take
    refunded = sum((money(r.amount) for r in db.scalars(select(Refund).where(Refund.payment_id == p.id, Refund.status == "paid"))), D0)
    if refunded >= money(p.amount):
        p.status = "refunded"


def late_fee_for(inv: FeeInvoice, on: date, per_day: Decimal, max_amount: Decimal, grace_days: int) -> Decimal:
    overdue = (on - inv.due_date).days - grace_days
    if overdue <= 0 or inv.status in ("paid", "cancelled"):
        return D0
    return min(money(per_day * overdue), money(max_amount)) if max_amount else money(per_day * overdue)


def student_outstanding(db: Session, student_id: int) -> Decimal:
    v = db.scalar(select(func.coalesce(func.sum(FeeInvoice.net_amount - FeeInvoice.paid_amount), 0)).where(
        FeeInvoice.student_id == student_id, FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.is_archived.is_(False)))
    return money(v)


# ── payroll ──
def compute_payslip(db: Session, staff: Staff, year: int, month: int, working_days: int) -> dict | None:
    start = date(year, month, 1)
    end = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
    ss = db.scalar(select(SalaryStructure).where(SalaryStructure.staff_id == staff.id, SalaryStructure.is_active.is_(True),
                                                 SalaryStructure.effective_from <= end).order_by(SalaryStructure.effective_from.desc()))
    if not ss:
        return None
    lop = D0
    for a in db.scalars(select(StaffAttendance).where(StaffAttendance.staff_id == staff.id, StaffAttendance.date.between(start, end))):
        if a.status == "absent":
            lop += 1
        elif a.status == "half_day":
            lop += Decimal("0.5")
    wd = Decimal(working_days or 26)
    lop = min(lop, wd)
    factor = (wd - lop) / wd
    basic_full = money(ss.basic)
    basic = money(basic_full * factor)
    allowances = []
    for a in ss.allowances or []:
        amt = money(basic_full * Decimal(str(a["percent_of_basic"])) / 100) if "percent_of_basic" in a else money(a.get("amount"))
        allowances.append({"name": a["name"], "amount": float(money(amt * factor))})
    from .admission_pro import admissions_by, is_pro, rates
    if is_pro(staff) and (n := admissions_by(db, staff.id, start, end)):
        allowances.append({"name": f"Admission incentive ({n} admissions)", "amount": float(money(rates(db)[1] * n))})
    from .leave_pay import month_effect
    eff = month_effect(db, staff.id, year, month, working_days)
    if eff["substitution_pay"]:
        allowances.append({"name": f"Substitution pay ({eff['substitution_periods']} periods)", "amount": eff["substitution_pay"]})
    gross = money(basic + sum((money(a["amount"]) for a in allowances), D0))
    deductions = []
    if eff["cut"]:
        deductions.append({"name": f"Leave beyond earned leave ({eff['unpaid_days']} days, paid to substitutes)", "amount": eff["cut"]})
    for d in ss.deductions or []:  # configurable — no statutory rate is hardcoded
        if "percent_of_basic" in d:
            amt = money(basic * Decimal(str(d["percent_of_basic"])) / 100)
        elif "percent_of_gross" in d:
            amt = money(gross * Decimal(str(d["percent_of_gross"])) / 100)
        else:
            amt = money(d.get("amount"))
        if d.get("cap") is not None:
            amt = min(amt, money(d["cap"]))
        deductions.append({"name": d["name"], "amount": float(amt)})
    total_ded = sum((money(d["amount"]) for d in deductions), D0)
    return {"days_payable": float(wd - lop), "lop_days": float(lop), "basic": basic, "allowances": allowances,
            "deductions": deductions, "gross": gross, "total_deductions": total_ded, "net": money(gross - total_ded)}


def paid_salaries_by_month(db: Session, start: date, end: date) -> list[tuple[date, float]]:
    """Paid salaries counted under the month they are for (the payroll run's month), not the day they were paid,
    so June's salary paid late is still June's. Covers every salary month from start's month to end's month."""
    from ..models import PayrollItem, PayrollRun
    k0, k1 = start.year * 100 + start.month, end.year * 100 + end.month
    key = PayrollRun.year * 100 + PayrollRun.month
    rows = db.execute(select(PayrollRun.year, PayrollRun.month, func.sum(PayrollItem.net))
                      .join(PayrollRun, PayrollRun.id == PayrollItem.run_id)
                      .where(PayrollItem.payment_status == "paid", PayrollItem.is_archived.is_(False), key >= k0, key <= k1)
                      .group_by(PayrollRun.year, PayrollRun.month)).all()
    return [(date(y, m, 1), float(v or 0)) for y, m, v in rows]

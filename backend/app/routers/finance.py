"""Fees, payments (offline + verified online gateway), receipts, refunds, late fees, dues, expenses, cashbook; HR payroll."""
import base64
import hashlib
import hmac
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..crud import crud_router, export_rows
from ..db import get_db
from ..deps import Principal, assert_student_access, audit, current, parent_student_ids, require, staff_for, student_for, to_dict
from ..models import (AcademicYear, Concession, DiscountRequest, Expense, FeeAllocation, FeeCategory, FeeInvoice, FeePlan, FeeStructure,
                      OtherIncome, Payment, PayrollItem, PayrollRun, Receipt, Refund, SalaryStructure, SchoolProfile, Section,
                      Role, Staff, StaffDocument, Student, UserRoleAssignment)
from ..services.fees import (allocate, apply_refund, complete_payment, create_invoice, invoice_items_for, late_fee_for, money,
                             reapply_concessions, recalc, student_outstanding, compute_payslip)
from ..services.infra import save_upload
from ..services.notify import notify
from ..services.pdf import payslip_pdf, receipt_pdf
from .academics import working_days
from .attendance import guardian_user_ids

router = APIRouter(prefix="/api/fees", tags=["fees"])


def _fs_ser(db, f):
    from ..models import Grade
    c, gr = db.get(FeeCategory, f.category_id), db.get(Grade, f.grade_id)
    return {"category_name": c.name if c else "", "grade_name": gr.name if gr else ""}


def _inv_ser(db, inv: FeeInvoice):
    s = db.get(Student, inv.student_id)
    return {"student_name": s.full_name if s else "", "admission_number": s.admission_number if s else "",
            "section_label": s.section.label if s and s.section else "", "balance": float(inv.balance)}


def _inv_by_grade(stmt, val):
    """Class-wise filter for the invoices list."""
    try:
        gid = int(val)
    except ValueError:
        raise HTTPException(422, "Invalid class")
    return stmt.where(FeeInvoice.student_id.in_(select(Student.id).join(Section, Section.id == Student.section_id).where(Section.grade_id == gid)))


def _inv_save(db, p, inv: FeeInvoice, data, is_new):
    if is_new:
        raise HTTPException(405, "Use /api/fees/invoices/generate or /api/fees/invoices/manual to create invoices")
    if money(inv.paid_amount) > 0 and "items" in data and p and not p.can("fees:approve"):
        raise HTTPException(403, "Editing a partly paid invoice needs fees:approve")
    recalc(inv)
    if money(inv.net_amount) < money(inv.paid_amount):
        raise HTTPException(422, "Invoice total cannot be below the amount already paid")


def _conc_ser(db, c):
    from ..models import User
    s = db.get(Student, c.student_id)
    cat = db.get(FeeCategory, c.category_id) if c.category_id else None
    y = db.get(AcademicYear, c.academic_year_id) if c.academic_year_id else None
    u = db.get(User, c.approved_by) if c.approved_by else None
    # what the discount is worth on this student's bills for that year: the fee it applies to and the money off
    fee_on, off = Decimal("0"), Decimal("0")
    for inv in db.scalars(select(FeeInvoice).where(FeeInvoice.student_id == c.student_id, FeeInvoice.academic_year_id == c.academic_year_id,
                                                   FeeInvoice.status != "cancelled", FeeInvoice.is_archived.is_(False))):
        for it in inv.items or []:
            if c.category_id is None or it.get("category_id") == c.category_id:
                amt = Decimal(str(it.get("amount") or 0))
                fee_on += amt
                off += amt * Decimal(str(c.percent or 0)) / 100
    if fee_on:
        off = min(off + Decimal(str(c.fixed_amount or 0)), fee_on)
    return {"student_name": s.full_name if s else "", "admission_number": s.admission_number if s else "",
            "category_name": cat.name if cat else "All fees", "year_name": y.name if y else "", "approved_by_name": u.full_name if u else "",
            "fee_amount": float(round(fee_on, 2)), "concession_amount": float(round(off, 2)), "payable_after": float(round(fee_on - off, 2)),
            "on_bills": bool(fee_on)}


def _pay_ser(db, x: Payment):
    s = db.get(Student, x.student_id)
    r = db.scalar(select(Receipt).where(Receipt.payment_id == x.id))
    from ..models import User
    u = db.get(User, x.collected_by) if x.collected_by else None
    titles = [t for t in db.scalars(select(FeeInvoice.title).where(FeeInvoice.id.in_([int(i) for i in (x.invoice_ids or [])])))] if x.invoice_ids else []
    return {"student_name": s.full_name if s else "", "receipt_id": r.id if r else None, "receipt_no": r.receipt_no if r else "",
            "collected_by_name": u.full_name if u else ("Online" if x.method in ("online", "card") and not x.collected_by else ""),
            "paid_for": x.notes.removesuffix(" collected at the office") if (x.notes or "").endswith(" collected at the office") else ", ".join(titles)}


categories = crud_router(FeeCategory, "/api/fees/categories", "fees", search=["name", "code"], default_sort="name")
structures = crud_router(FeeStructure, "/api/fees/structures", "fees", serializer=_fs_ser, default_sort="grade_id")
plans = crud_router(FeePlan, "/api/fees/plans", "fees", search=["name"])
def _conc_changed(db, c: Concession):
    reapply_concessions(db, c.student_id, c.academic_year_id)


def _conc_save(db, p, c: Concession, data, is_new):
    """Administrators (discounts:write) give a discount on any fee head, or on all fees when the fee is left empty."""
    if c.kind == "staff_child":
        raise HTTPException(422, "Use “Staff child” on Collect fee to mark a staff member's child (one child per staff member)")
    c.approved_by = p.id  # who gave or changed the discount (administrators may discount any fee head)


# Discounts on any fee head: given, changed or removed only by roles with discounts:write (administrator, chairman, director).
concessions = crud_router(Concession, "/api/fees/concessions", "fees", serializer=_conc_ser, exclude_write={"approved_by"},
                          before_save=_conc_save, after_change=_conc_changed, write_perm="discounts:write")
def _desk_scope(model):
    def scope(db, p, stmt):
        from ..services.fee_desks import my_grades
        g = my_grades(db, p)
        if g is None:
            return stmt
        return stmt.where(model.student_id.in_(select(Student.id).join(Section, Section.id == Student.section_id).where(Section.grade_id.in_(g or {0}))))
    return scope


invoices = crud_router(FeeInvoice, "/api/fees/invoices", "fees", search=["invoice_no", "title"], serializer=_inv_ser, scope=_desk_scope(FeeInvoice),
                       before_save=_inv_save, exclude_write={"paid_amount", "invoice_no", "gross_amount", "discount_amount", "net_amount"},
                       default_sort="-issue_date", extra_filters={"grade_id": _inv_by_grade})
payments = crud_router(Payment, "/api/fees/payments", "fees", search=["reference", "gateway_order_id"], serializer=_pay_ser, scope=_desk_scope(Payment),
                       write_perm="fees:approve", default_sort="-id")
def _by_year(model):
    """Filter by academic year: rows dated inside the year's start and end dates. 'current' means the current year."""
    def f(stmt, val):
        if val == "current":
            cond = AcademicYear.is_current.is_(True)
        elif str(val).isdigit():
            cond = AcademicYear.id == int(val)
        else:
            raise HTTPException(422, "Invalid academic year")
        y0 = select(AcademicYear.start_date).where(cond).limit(1).scalar_subquery()
        y1 = select(AcademicYear.end_date).where(cond).limit(1).scalar_subquery()
        return stmt.where(model.date >= y0, model.date <= y1)
    return f


expenses = crud_router(Expense, "/api/finance/expenses", "finance", search=["category", "description", "vendor"], default_sort="-date", tag="finance",
                       extra_filters={"academic_year_id": _by_year(Expense)})
income = crud_router(OtherIncome, "/api/finance/income", "finance", search=["category", "description"], default_sort="-date", tag="finance",
                     extra_filters={"academic_year_id": _by_year(OtherIncome)})


class GenerateIn(BaseModel):
    academic_year_id: int
    title: str = Field(min_length=3)
    due_date: date
    grade_id: int | None = None
    section_id: int | None = None
    student_ids: list[int] | None = None
    category_ids: list[int] | None = None
    percent_of_annual: float = Field(default=100, gt=0, le=100)


@router.post("/invoices/generate", summary="Generate invoices from fee structures (applies concessions; skips duplicates)")
def generate(body: GenerateIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write"))):
    stmt = select(Student).where(Student.status == "active", Student.is_archived.is_(False))
    if body.student_ids:
        stmt = stmt.where(Student.id.in_(body.student_ids))
    elif body.section_id:
        stmt = stmt.where(Student.section_id == body.section_id)
    elif body.grade_id:
        stmt = stmt.where(Student.section_id.in_(select(Section.id).where(Section.grade_id == body.grade_id)))
    created, skipped = [], 0
    frac = Decimal(str(body.percent_of_annual)) / 100
    for s in db.scalars(stmt):
        if db.scalar(select(FeeInvoice.id).where(FeeInvoice.student_id == s.id, FeeInvoice.title == body.title,
                                                 FeeInvoice.status != "cancelled", FeeInvoice.is_archived.is_(False))):
            skipped += 1
            continue
        items = invoice_items_for(db, s, body.academic_year_id, body.category_ids, frac)
        if not items:
            skipped += 1
            continue
        created.append(create_invoice(db, s, body.academic_year_id, body.title, body.due_date, items).id)
    audit(db, p, "generate", "fee_invoices", None, after={"created": len(created), "title": body.title}, request=request)
    db.commit()
    return {"ok": True, "created": len(created), "skipped": skipped, "invoice_ids": created}


class ManualInvoiceIn(BaseModel):
    student_id: int
    academic_year_id: int
    title: str
    due_date: date
    items: list[dict] = Field(min_length=1)  # [{name, amount, discount?, category_id?}]


@router.post("/invoices/manual", summary="Create a one-off invoice for a student")
def manual_invoice(body: ManualInvoiceIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write"))):
    s = db.get(Student, body.student_id) or _404()
    for i in body.items:
        if money(i.get("amount")) <= 0 or money(i.get("discount")) > money(i.get("amount")) or not i.get("name"):
            raise HTTPException(422, "Each item needs a name, a positive amount and a discount not above the amount")
    inv = create_invoice(db, s, body.academic_year_id, body.title, body.due_date, body.items)
    audit(db, p, "create", "fee_invoices", inv.id, request=request)
    db.commit()
    return to_dict(inv, extra=_inv_ser(db, inv))


@router.post("/invoices/{iid}/cancel")
def cancel_invoice(iid: int, request: Request, reason: str = "", db: Session = Depends(get_db), p: Principal = Depends(require("fees:approve"))):
    inv = db.get(FeeInvoice, iid) or _404()
    if money(inv.paid_amount) > 0:
        raise HTTPException(409, "Refund payments before cancelling a paid invoice")
    inv.status = "cancelled"
    audit(db, p, "cancel", "fee_invoices", iid, reason=reason, request=request)
    db.commit()
    return to_dict(inv)


def _404():
    raise HTTPException(404, "Not found")


class OfflinePaymentIn(BaseModel):
    student_id: int
    amount: Decimal = Field(gt=0)
    method: str = Field(pattern=r"^(cash|upi|bank_transfer|card|cheque)$")
    reference: str = ""
    paid_on: date | None = None
    invoice_ids: list[int] | None = None
    notes: str = ""


def _counted_under(db, p, student_id: int, invoice_ids: list[int] | None = None) -> int:
    from ..services.fee_desks import collector_for
    _desk_check(db, p, student_id)
    s = db.get(Student, student_id)
    if invoice_ids and s and s.admitted_by_staff_id:  # the admission fee is always the admitting PRO's collection
        from ..services.admission_pro import FEE_TITLE
        titles = list(db.scalars(select(FeeInvoice.title).where(FeeInvoice.id.in_(invoice_ids))))
        pro = db.get(Staff, s.admitted_by_staff_id)
        if titles and all(t.startswith(FEE_TITLE) for t in titles) and pro and pro.user_id:
            return pro.user_id
    return collector_for(db, p, s)


@router.post("/payments/record", summary="Record a counter payment (cash/UPI/bank/card/cheque) → allocation + receipt")
def record_payment(body: OfflinePaymentIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write"))):
    s = db.get(Student, body.student_id) or _404()
    if body.method in ("upi", "bank_transfer", "cheque", "card") and not body.reference.strip():
        raise HTTPException(422, "Reference (UTR / cheque no / card slip no) is required for non-cash payments")
    if body.paid_on and body.paid_on > date.today():
        raise HTTPException(422, "Payment date cannot be in the future")
    pay = Payment(student_id=s.id, amount=money(body.amount), method=body.method, reference=body.reference.strip(),
                  paid_on=body.paid_on or date.today(), collected_by=_counted_under(db, p, body.student_id, body.invoice_ids), notes=body.notes,
                  reconciled=body.method == "cash")
    db.add(pay)
    db.flush()
    r = complete_payment(db, pay, body.invoice_ids)
    notify(db, guardian_user_ids(db, s.id), f"Fee payment received: Rs. {pay.amount}",
           f"Receipt {r.receipt_no} for {s.full_name}. Thank you.", "fees", loop=getattr(request.app.state, "loop", None))
    audit(db, p, "create", "payments", pay.id, after={"amount": float(pay.amount), "method": pay.method, "receipt": r.receipt_no}, request=request)
    db.commit()
    return {"ok": True, "payment_id": pay.id, "receipt_id": r.id, "receipt_no": r.receipt_no,
            "outstanding": float(student_outstanding(db, s.id))}


# ── online payments: Razorpay; success only via verified webhook ──
class OrderIn(BaseModel):
    student_id: int
    invoice_ids: list[int] = Field(min_length=1)


@router.post("/online/order", summary="Create a gateway order (parent or staff). Payment stays pending until the webhook verifies it.")
def create_order(body: OrderIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not p.can("fees:write"):
        assert_student_access(db, p, body.student_id)
    if not (settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET and settings.RAZORPAY_WEBHOOK_SECRET):
        raise HTTPException(503, "Online payment is not configured yet. Please pay at the school office (cash/UPI/bank transfer).")
    invs = db.scalars(select(FeeInvoice).where(FeeInvoice.id.in_(body.invoice_ids), FeeInvoice.student_id == body.student_id,
                                               FeeInvoice.status.in_(["unpaid", "partial"]))).all()
    if not invs:
        raise HTTPException(422, "No payable invoices selected")
    amount = sum((money(i.net_amount) - money(i.paid_amount) for i in invs), Decimal("0"))
    try:
        r = httpx.post("https://api.razorpay.com/v1/orders", auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET), timeout=15,
                       json={"amount": int(amount * 100), "currency": "INR", "receipt": f"S{body.student_id}-{date.today():%Y%m%d}",
                             "notes": {"student_id": str(body.student_id), "invoice_ids": ",".join(str(i.id) for i in invs)}})
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Payment gateway error: {e.__class__.__name__}")
    order = r.json()
    pay = Payment(student_id=body.student_id, amount=amount, method="online", gateway_order_id=order["id"], status="pending",
                  invoice_ids=[i.id for i in invs], collected_by=None)
    db.add(pay)
    audit(db, p, "online_order", "payments", None, after={"order": order["id"], "amount": float(amount)}, request=request)
    db.commit()
    return {"order_id": order["id"], "amount": int(amount * 100), "currency": "INR", "key_id": settings.RAZORPAY_KEY_ID, "payment_id": pay.id}


def verify_webhook_signature(raw: bytes, signature: str) -> bool:
    if not settings.RAZORPAY_WEBHOOK_SECRET or not signature:
        return False
    good = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, signature)


@router.post("/online/webhook", summary="Razorpay webhook (HMAC-SHA256 verified). The only path that marks online payments successful.")
async def webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if not verify_webhook_signature(raw, request.headers.get("x-razorpay-signature", "")):
        raise HTTPException(400, "Invalid signature")
    ev = json.loads(raw)
    kind = ev.get("event", "")
    ent = (ev.get("payload", {}).get("payment", {}) or {}).get("entity", {})
    order_id = ent.get("order_id")
    pay = db.scalar(select(Payment).where(Payment.gateway_order_id == order_id)) if order_id else None
    if not pay:
        return {"ok": True, "ignored": "unknown order"}
    if kind in ("payment.captured", "order.paid") and pay.status == "pending":
        if int(ent.get("amount", 0)) != int(money(pay.amount) * 100):
            pay.status, pay.notes = "failed", "amount mismatch in webhook"
        else:
            pay.reference = ent.get("id", "")
            pay.reconciled = True
            r = complete_payment(db, pay, pay.invoice_ids)
            notify(db, guardian_user_ids(db, pay.student_id), f"Online payment successful: Rs. {pay.amount}", f"Receipt {r.receipt_no}", "fees",
                   loop=getattr(request.app.state, "loop", None))
    elif kind == "payment.failed" and pay.status == "pending":
        pay.status = "failed"
    audit(db, None, "webhook", "payments", pay.id, after={"event": kind, "status": pay.status})
    db.commit()
    return {"ok": True}


@router.get("/online/status", summary="Whether online payment is available")
def online_status(p: Principal = Depends(current)):
    return {"enabled": bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET and settings.RAZORPAY_WEBHOOK_SECRET)}


@router.post("/payments/{pid}/reconcile", summary="Mark a payment as matched with the bank statement")
def reconcile(pid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:approve"))):
    pay = db.get(Payment, pid) or _404()
    pay.reconciled = True
    audit(db, p, "reconcile", "payments", pid, request=request)
    db.commit()
    return {"ok": True}


@router.get("/receipts/{rid}/pdf")
def receipt(rid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    r = db.get(Receipt, rid) or _404()
    if not p.can("fees:read"):
        from ..services.admission_pro import is_pro
        me = staff_for(db, p)
        st_ = db.get(Student, r.student_id)
        if not (me and is_pro(me) and st_ and st_.admitted_by_staff_id == me.id):  # a PRO may print receipts of their own admissions
            assert_student_access(db, p, r.student_id)
    pay, s = db.get(Payment, r.payment_id), db.get(Student, r.student_id)
    allocs = [(db.get(FeeInvoice, a.invoice_id).invoice_no + " — " + db.get(FeeInvoice, a.invoice_id).title, float(a.amount))
              for a in db.scalars(select(FeeAllocation).where(FeeAllocation.payment_id == pay.id))]
    from ..models import User
    cu = db.get(User, pay.collected_by) if pay.collected_by else None
    buf = receipt_pdf(db.scalar(select(SchoolProfile)), r, s, pay, allocs, cu.full_name if cu else "")
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{r.receipt_no}.pdf"'})


def _desk_check(db, p, student_id: int):
    from ..services.fee_desks import grade_of, my_grades
    g = my_grades(db, p)
    if g is not None and grade_of(db, db.get(Student, student_id)) not in g:
        raise HTTPException(403, "This student's class is on another accounts assistant's desk")


@router.get("/student/{student_id}", summary="Fee account of one student (parents: own children only)")
def student_fees(student_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not p.can("fees:read"):
        assert_student_access(db, p, student_id)
        if p.has_role("teacher") and not p.has_role("parent"):
            raise HTTPException(403, "Teachers cannot view fee accounts")
    else:
        _desk_check(db, p, student_id)
    invs = db.scalars(select(FeeInvoice).where(FeeInvoice.student_id == student_id, FeeInvoice.is_archived.is_(False)).order_by(FeeInvoice.due_date)).all()
    pays = db.scalars(select(Payment).where(Payment.student_id == student_id).order_by(Payment.id.desc())).all()
    conc = db.scalars(select(Concession).where(Concession.student_id == student_id, Concession.is_archived.is_(False))
                      .order_by(Concession.academic_year_id.desc(), Concession.id)).all()
    return {"invoices": [to_dict(i, extra={"balance": float(i.balance)}) for i in invs],
            "payments": [to_dict(x, extra=_pay_ser(db, x)) for x in pays],
            "concessions": [to_dict(c, extra=_conc_ser(db, c)) for c in conc],
            "outstanding": float(student_outstanding(db, student_id))}


class RefundIn(BaseModel):
    payment_id: int
    amount: Decimal = Field(gt=0)
    reason: str = Field(min_length=3)
    method: str = "bank_transfer"


@router.post("/refunds", summary="Request a refund")
def request_refund(body: RefundIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write"))):
    pay = db.get(Payment, body.payment_id) or _404()
    _desk_check(db, p, pay.student_id)
    if pay.status != "success":
        raise HTTPException(409, "Only successful payments can be refunded")
    already = sum((money(r.amount) for r in db.scalars(select(Refund).where(Refund.payment_id == pay.id, Refund.status.in_(["requested", "approved", "paid"])))), Decimal("0"))
    if money(body.amount) + already > money(pay.amount):
        raise HTTPException(422, f"Refund is more than what is left to refund on this payment (Rs. {money(pay.amount) - already})")
    r = Refund(payment_id=pay.id, amount=money(body.amount), reason=body.reason, method=body.method)
    db.add(r)
    db.flush()
    audit(db, p, "create", "refunds", r.id, request=request)
    db.commit()
    return to_dict(r)


class RefundDecisionIn(BaseModel):
    status: str = Field(pattern=r"^(paid|rejected)$")


@router.post("/refunds/{rid}/decide", summary="Approve & mark paid (reverses allocations) or reject a refund")
def decide_refund(rid: int, body: RefundDecisionIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:approve"))):
    r = db.get(Refund, rid) or _404()
    if r.status != "requested":
        raise HTTPException(409, "Already decided")
    r.status, r.approved_by = body.status, p.id
    if body.status == "paid":
        r.processed_on = date.today()
        db.flush()
        apply_refund(db, r)
    audit(db, p, body.status, "refunds", rid, request=request)
    db.commit()
    return to_dict(r)


@router.get("/refunds")
def list_refunds(db: Session = Depends(get_db), p: Principal = Depends(require("fees:read"))):
    from ..models import User
    from ..services.fee_desks import grade_of, my_grades
    desk = my_grades(db, p)
    out = []
    for r in db.scalars(select(Refund).order_by(Refund.id.desc()).limit(500)):
        pay = db.get(Payment, r.payment_id)
        s = db.get(Student, pay.student_id)
        if desk is not None and grade_of(db, s) not in desk:
            continue
        rc = db.scalar(select(Receipt).where(Receipt.payment_id == pay.id))
        ap = db.get(User, r.approved_by) if r.approved_by else None
        out.append(to_dict(r, extra={"student_name": s.full_name, "admission_number": s.admission_number,
                                     "section": s.section.label if s.section else "", "payment_amount": float(pay.amount),
                                     "paid_on": pay.paid_on.isoformat() if pay.paid_on else "", "receipt_no": rc.receipt_no if rc else "",
                                     "paid_for": _pay_ser(db, pay)["paid_for"], "decided_by_name": ap.full_name if ap else ""}))
    return out


@router.get("/refunds/refundable/{student_id}", summary="A student's payments that can still be refunded, with how much is left")
def refundable(student_id: int, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write"))):
    _desk_check(db, p, student_id)
    out = []
    for pay in db.scalars(select(Payment).where(Payment.student_id == student_id, Payment.status == "success").order_by(Payment.paid_on.desc())):
        used = sum((money(r.amount) for r in db.scalars(select(Refund).where(Refund.payment_id == pay.id, Refund.status.in_(["requested", "approved", "paid"])))), Decimal("0"))
        left = money(pay.amount) - used
        if left > 0:
            rc = db.scalar(select(Receipt).where(Receipt.payment_id == pay.id))
            out.append({"payment_id": pay.id, "paid_on": pay.paid_on.isoformat() if pay.paid_on else "", "amount": float(pay.amount),
                        "refundable": float(left), "method": pay.method, "receipt_no": rc.receipt_no if rc else "",
                        "paid_for": _pay_ser(db, pay)["paid_for"]})
    return out


class LateFeeIn(BaseModel):
    per_day: Decimal = Field(ge=0)
    max_amount: Decimal = Field(ge=0)
    grace_days: int = Field(default=0, ge=0)
    on: date | None = None


@router.post("/late-fees/apply", summary="Apply the late-fee rule to overdue invoices")
def apply_late(body: LateFeeIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:approve"))):
    on, n = body.on or date.today(), 0
    for inv in db.scalars(select(FeeInvoice).where(FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.due_date < on)):
        lf = late_fee_for(inv, on, money(body.per_day), money(body.max_amount), body.grace_days)
        if lf != money(inv.late_fee):
            inv.late_fee = lf
            recalc(inv)
            n += 1
    audit(db, p, "late_fees", "fee_invoices", None, after={"updated": n, **body.model_dump()}, request=request)
    db.commit()
    return {"ok": True, "updated": n}


@router.get("/dues", summary="Outstanding dues per student")
def dues(grade_id: int | None = None, section_id: int | None = None, overdue_only: bool = False, fmt: str | None = None,
         db: Session = Depends(get_db), p: Principal = Depends(require("fees:read"))):
    stmt = select(FeeInvoice.student_id, func.sum(FeeInvoice.net_amount - FeeInvoice.paid_amount), func.min(FeeInvoice.due_date), func.count()).where(
        FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.is_archived.is_(False)).group_by(FeeInvoice.student_id)
    if overdue_only:
        stmt = stmt.where(FeeInvoice.due_date < date.today())
    from ..services.fee_desks import my_grades
    desk = my_grades(db, p)
    rows = []
    for sid, amt, due, n in db.execute(stmt):
        s = db.get(Student, sid)
        if desk is not None and (not s.section or s.section.grade_id not in desk):
            continue
        if section_id and s.section_id != section_id:
            continue
        if grade_id and (not s.section or s.section.grade_id != grade_id):
            continue
        rows.append({"student_id": sid, "name": s.full_name, "admission_number": s.admission_number,
                     "section": s.section.label if s.section else "", "invoices": n, "outstanding": float(money(amt)),
                     "oldest_due": due.isoformat() if due else ""})
    rows.sort(key=lambda r: -r["outstanding"])
    if fmt:
        return export_rows(rows, ["admission_number", "name", "section", "invoices", "outstanding", "oldest_due"], "fee_dues", fmt)
    return {"rows": rows, "total": round(sum(r["outstanding"] for r in rows), 2)}


@router.post("/reminders", summary="Send due reminders to parents of students with outstanding fees")
def reminders(request: Request, overdue_only: bool = True, due_within_days: int | None = None, db: Session = Depends(get_db),
              p: Principal = Depends(require("fees:write"))):
    """Portal reminders only: nothing goes out by SMS, WhatsApp or email. due_within_days reminds parents whose fees fall
    due in the next few days, before the due date."""
    if due_within_days is not None:
        upto = date.today() + timedelta(days=max(0, min(due_within_days, 60)))
        rows = []
        stmt = select(FeeInvoice.student_id, func.sum(FeeInvoice.net_amount - FeeInvoice.paid_amount), func.min(FeeInvoice.due_date)).where(
            FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.is_archived.is_(False),
            FeeInvoice.due_date >= date.today(), FeeInvoice.due_date <= upto).group_by(FeeInvoice.student_id)
        for sid, amt, due in db.execute(stmt):
            s = db.get(Student, sid)
            rows.append({"student_id": sid, "name": s.full_name, "outstanding": float(money(amt)), "due": due})
    else:
        rows = dues(overdue_only=overdue_only, db=db, p=p)["rows"]
    n = 0
    for r in rows:
        uids = guardian_user_ids(db, r["student_id"])
        if uids:
            when = f" by {r['due'].strftime('%d %b')}" if r.get("due") else ""
            notify(db, uids, "Fee reminder", f"Rs. {r['outstanding']:.2f} is due for {r['name']}{when}. You can pay at the office or in the app.",
                   "fees", link="/parent/fees", channels=(), loop=getattr(request.app.state, "loop", None))
            n += 1
    audit(db, p, "reminders", "fee_invoices", None, after={"sent": n}, request=request)
    db.commit()
    return {"ok": True, "families_notified": n}


@router.get("/collections", summary="Collections by day or month with method split (successful payments only)")
def collections(start: date, end: date, group: str = "day", fmt: str | None = None, db: Session = Depends(get_db),
                p: Principal = Depends(require("fees:read", "finance:read"))):
    pays = db.scalars(select(Payment).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(start, end))).all()
    buckets: dict[str, dict] = {}
    for x in pays:
        k = x.paid_on.isoformat() if group == "day" else x.paid_on.strftime("%Y-%m")
        b = buckets.setdefault(k, {"period": k, "total": 0.0, "count": 0})
        b["total"] += float(x.amount)
        b[x.method] = b.get(x.method, 0.0) + float(x.amount)
        b["count"] += 1
    rows = [buckets[k] for k in sorted(buckets)]
    if fmt:
        heads = ["period", "count", "total", "cash", "upi", "bank_transfer", "card", "cheque", "online"]
        return export_rows(rows, heads, "fee_collections", fmt)
    return {"rows": rows, "total": round(sum(r["total"] for r in rows), 2)}


@router.get("/cashbook", summary="Cashbook: receipts, other income, expenses, refunds with running balance", tags=["finance"])
def cashbook(start: date, end: date, opening_balance: float = 0, fmt: str | None = None, db: Session = Depends(get_db),
             p: Principal = Depends(require("finance:read"))):
    entries = []
    for x in db.scalars(select(Payment).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(start, end))):
        s = db.get(Student, x.student_id)
        entries.append({"date": x.paid_on.isoformat(), "particulars": f"Fee — {s.full_name} ({x.method})", "receipt": float(x.amount), "payment": 0.0})
    for x in db.scalars(select(OtherIncome).where(OtherIncome.date.between(start, end), OtherIncome.is_archived.is_(False))):
        entries.append({"date": x.date.isoformat(), "particulars": f"{x.category} — {x.description}", "receipt": float(x.amount), "payment": 0.0})
    for x in db.scalars(select(Expense).where(Expense.date.between(start, end), Expense.is_archived.is_(False))):
        entries.append({"date": x.date.isoformat(), "particulars": f"{x.category} — {x.description}", "receipt": 0.0, "payment": float(x.amount)})
    for r in db.scalars(select(Refund).where(Refund.status == "paid", Refund.processed_on.between(start, end))):
        entries.append({"date": r.processed_on.isoformat(), "particulars": f"Refund — {r.reason}", "receipt": 0.0, "payment": float(r.amount)})
    for it in db.scalars(select(PayrollItem).where(PayrollItem.payment_status == "paid", PayrollItem.paid_on.between(start, end))):
        st = db.get(Staff, it.staff_id)
        entries.append({"date": it.paid_on.isoformat(), "particulars": f"Salary — {st.full_name}", "receipt": 0.0, "payment": float(it.net)})
    entries.sort(key=lambda e: e["date"])
    bal = opening_balance
    for e in entries:
        bal += e["receipt"] - e["payment"]
        e["balance"] = round(bal, 2)
    if fmt:
        return export_rows(entries, ["date", "particulars", "receipt", "payment", "balance"], "cashbook", fmt)
    return {"opening_balance": opening_balance, "entries": entries, "closing_balance": round(bal, 2),
            "total_receipts": round(sum(e["receipt"] for e in entries), 2), "total_payments": round(sum(e["payment"] for e in entries), 2)}


@router.get("/income-expenditure", summary="Monthly income vs expenditure", tags=["finance"])
def income_expenditure(year: int, db: Session = Depends(get_db), p: Principal = Depends(require("finance:read", "reports:read"))):
    out = []
    for m in range(1, 13):
        s, e = date(year, m, 1), date(year + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
        fees_in = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(s, e)))
        other = db.scalar(select(func.coalesce(func.sum(OtherIncome.amount), 0)).where(OtherIncome.date.between(s, e), OtherIncome.is_archived.is_(False)))
        exp = db.scalar(select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.date.between(s, e), Expense.is_archived.is_(False)))
        ref = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.status == "paid", Refund.processed_on.between(s, e)))
        from ..services.fees import paid_salaries_by_month
        pay = sum(v for _, v in paid_salaries_by_month(db, s, e))
        inc, ex = float(fees_in) + float(other), float(exp) + float(ref) + float(pay)
        out.append({"month": f"{year}-{m:02d}", "fee_income": float(fees_in), "other_income": float(other), "expenses": float(exp),
                    "refunds": float(ref), "payroll": float(pay), "income": inc, "expenditure": ex, "surplus": round(inc - ex, 2)})
    return out



def _fee_head(name: str) -> str:
    n = (name or "").lower()
    if "transport" in n or "bus" in n:
        return "Transport fees"
    if "uniform" in n or "t-shirt" in n or "tshirt" in n:
        return "Uniform fees"
    if "book" in n:
        return "Books fees"
    if "board" in n:
        return "Board exam fees (AP Board)"
    if "exam" in n:
        return "Exam fees"
    if "application" in n:
        return "Application fees"
    if "admission" in n:
        return "Admission fees (via PROs)"
    if "library" in n:
        return "Library fees"
    if "iit" in n:
        return "IIT Foundation fees"
    return "School fees (term, tuition and other)"


_BREAKDOWN_HEADS = [("School fee (Term 1 + Term 2)", ("term 1", "term 2", "complete year", "tuition", "term fee")),
                    ("IIT fee", ("iit foundation",)), ("IIT books", ("iit book",)), ("Books", ("book",)), ("Uniform", ("uniform",)),
                    ("Board exam", ("board",)), ("Exam", ("exam",)), ("Lab", ("lab",)), ("Application", ("application",))]


def standard_fees_by_class(db: Session, year_id: int | None) -> tuple[list[str], list[dict]]:
    """Per class: the usual amount one student is charged under each fee head (the most common amount, so a concession
    doesn't skew it), plus students, money charged and collected. Transport is left out."""
    from collections import Counter
    from ..models import Grade
    rows = db.execute(select(Grade.name, Grade.order, FeeInvoice.student_id, FeeInvoice.title, FeeInvoice.net_amount, FeeInvoice.paid_amount,
                             FeeInvoice.items)
                      .join(Student, Student.id == FeeInvoice.student_id).join(Section, Section.id == Student.section_id)
                      .join(Grade, Grade.id == Section.grade_id)
                      .where(FeeInvoice.is_archived.is_(False), FeeInvoice.status != "cancelled",
                             *([FeeInvoice.academic_year_id == year_id] if year_id else []))).all()
    grades: dict[str, dict] = {}
    def head_of(text: str) -> str:
        t = (text or "").lower()
        return next((h for h, keys in _BREAKDOWN_HEADS if any(k in t for k in keys)), "Other")

    for gname, gorder, sid, title, net, paid, items in rows:
        t = (title or "").lower()
        if "transport" in t or "bus" in t:
            continue
        g = grades.setdefault(gname, {"order": gorder, "per": {}, "charged": 0.0, "collected": 0.0})
        # each fee line goes under its own head (a bill can carry books, uniform, exam fee and so on together)
        lines = [(head_of(it.get("name", "")), float(it.get("amount") or 0) - float(it.get("discount") or 0)) for it in (items or [])]
        if not lines or abs(sum(v for _, v in lines) - float(net or 0)) > 1:
            lines = [(head_of(title), float(net or 0))]
        for head, v in lines:
            g["per"].setdefault(head, {})
            g["per"][head][sid] = g["per"][head].get(sid, 0.0) + v
        g["charged"] += float(net or 0)
        g["collected"] += float(paid or 0)
    heads = [h for h, _ in _BREAKDOWN_HEADS if any(h in g["per"] for g in grades.values())]
    if any("Other" in g["per"] for g in grades.values()):
        heads.append("Other")
    classes = []
    for gname, g in sorted(grades.items(), key=lambda kv: kv[1]["order"]):
        students = set().union(*[set(v) for v in g["per"].values()])
        per = {h: (Counter(round(x, 2) for x in g["per"][h].values()).most_common(1)[0][0] if h in g["per"] else 0.0) for h in heads}
        classes.append({"grade": gname, "students": len(students), "per_student": per, "per_student_total": round(sum(per.values()), 2),
                        "charged": round(g["charged"], 2), "collected": round(g["collected"], 2)})
    return heads, classes


@router.get("/class-breakdown", summary="Fees per student by class, and transport by route", tags=["finance"])
def class_breakdown(year_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("finance:read", "reports:read"))):
    """For each class: what one student is charged under each fee head (transport left out), the total per student and the
    money collected from the class. Transport is shown separately for each route, since it depends on the stop."""
    from ..models import StudentTransportAssignment, TransportRoute
    y = db.get(AcademicYear, year_id) if year_id else db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    heads, classes = standard_fees_by_class(db, y.id if y else None)
    # transport, route by route
    tr = db.execute(select(TransportRoute.route_number, TransportRoute.name, func.count(func.distinct(FeeInvoice.student_id)),
                           func.min(FeeInvoice.net_amount), func.max(FeeInvoice.net_amount), func.sum(FeeInvoice.net_amount),
                           func.sum(FeeInvoice.paid_amount))
                    .join(StudentTransportAssignment, StudentTransportAssignment.route_id == TransportRoute.id)
                    .join(FeeInvoice, FeeInvoice.student_id == StudentTransportAssignment.student_id)
                    .where(StudentTransportAssignment.is_active.is_(True), StudentTransportAssignment.is_archived.is_(False),
                           FeeInvoice.is_archived.is_(False), FeeInvoice.title.ilike("Transport%"),
                           *( [FeeInvoice.academic_year_id == y.id] if y else []))
                    .group_by(TransportRoute.id, TransportRoute.route_number, TransportRoute.name)).all()
    def _rkey(r):
        digits = "".join(ch for ch in (r[0] or "") if ch.isdigit())
        return (int(digits) if digits else 9999, r[0] or "")
    routes = [{"route": f"{r[0]} {r[1]}".strip() if r[1] and r[1] != r[0] else r[0], "students": int(r[2]), "min": float(r[3] or 0),
               "max": float(r[4] or 0), "charged": float(r[5] or 0), "collected": float(r[6] or 0)} for r in sorted(tr, key=_rkey)]
    return {"heads": heads, "classes": classes,
            "totals": {"students": sum(c["students"] for c in classes), "charged": round(sum(c["charged"] for c in classes), 2),
                       "collected": round(sum(c["collected"] for c in classes), 2)},
            "routes": routes,
            "transport_totals": {"students": sum(r["students"] for r in routes), "charged": round(sum(r["charged"] for r in routes), 2),
                                 "collected": round(sum(r["collected"] for r in routes), 2)}}


@router.get("/finance-summary", summary="Money collected and spent by head, month by month", tags=["finance"])
def finance_summary(start: date | None = None, end: date | None = None, db: Session = Depends(get_db),
                    p: Principal = Depends(require("finance:read", "reports:read"))):
    """One table of everything collected and spent for a school year (June to May by default)."""
    today = date.today()
    if not start:
        start = date(today.year if today.month >= 6 else today.year - 1, 6, 1)
    if not end:
        end = date(start.year + 1, 5, 31)
    months, m = [], date(start.year, start.month, 1)
    while m <= end:
        months.append(m.strftime("%Y-%m"))
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    inc: dict[str, dict[str, float]] = {}
    exp: dict[str, dict[str, float]] = {}

    def add(book, head, month, amount):
        if month in months and amount:
            book.setdefault(head, {}).setdefault(month, 0.0)
            book[head][month] = round(book[head][month] + float(amount), 2)

    invoices = {}
    rows = db.execute(select(FeeAllocation.amount, FeeAllocation.invoice_id, Payment.paid_on).join(Payment, Payment.id == FeeAllocation.payment_id)
                      .where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(start, end), FeeAllocation.is_archived.is_(False))).all()
    for amount, inv_id, paid_on in rows:
        if inv_id not in invoices:
            inv = db.get(FeeInvoice, inv_id)
            parts: dict[str, float] = {}
            for it in (inv.items if inv else []) or []:
                net = float(it.get("amount") or 0) - float(it.get("discount") or 0)
                head = _fee_head(it.get("name", ""))
                parts[head] = parts.get(head, 0) + max(net, 0)
            invoices[inv_id] = parts or {"School fees (term, tuition and other)": 1.0}
        parts = invoices[inv_id]
        total = sum(parts.values()) or 1.0
        for head, v in parts.items():
            add(inc, head, paid_on.strftime("%Y-%m"), float(amount) * v / total)
    allocated = db.scalar(select(func.coalesce(func.sum(FeeAllocation.amount), 0)).join(Payment, Payment.id == FeeAllocation.payment_id)
                          .where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(start, end), FeeAllocation.is_archived.is_(False)))
    paid_total = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(start, end)))
    if float(paid_total) - float(allocated) > 0.5:  # advance payments not yet matched to an invoice
        for pid, amount, paid_on in db.execute(select(Payment.id, Payment.amount, Payment.paid_on).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(start, end))).all():
            used = db.scalar(select(func.coalesce(func.sum(FeeAllocation.amount), 0)).where(FeeAllocation.payment_id == pid, FeeAllocation.is_archived.is_(False)))
            add(inc, "Advance fees (not yet on an invoice)", paid_on.strftime("%Y-%m"), float(amount) - float(used))
    for cat, d, amount in db.execute(select(OtherIncome.category, OtherIncome.date, OtherIncome.amount).where(OtherIncome.date.between(start, end), OtherIncome.is_archived.is_(False))).all():
        add(inc, f"Other income: {cat or 'General'}", d.strftime("%Y-%m"), amount)
    from ..services.fees import paid_salaries_by_month
    incentives = _pro_incentives_by_month(db, start, end)
    for d, amount in paid_salaries_by_month(db, start, end):  # under the salary month, not the day it was paid
        k = d.strftime("%Y-%m")
        add(exp, "Salaries", k, float(amount) - incentives.get(k, 0))
    for k, v in incentives.items():
        add(exp, "PRO admission incentives (paid with salary)", k, v)
    for cat, d, amount in db.execute(select(Expense.category, Expense.date, Expense.amount).where(Expense.date.between(start, end), Expense.is_archived.is_(False))).all():
        add(exp, cat or "Other", d.strftime("%Y-%m"), amount)
    for d, amount in db.execute(select(Refund.processed_on, Refund.amount).where(Refund.status == "paid", Refund.processed_on.between(start, end))).all():
        add(exp, "Fee refunds", d.strftime("%Y-%m"), amount)

    def lines(book):
        out = [{"head": h, "months": {mm: book[h].get(mm, 0.0) for mm in months}, "total": round(sum(book[h].values()), 2)} for h in book]
        return sorted(out, key=lambda x: -x["total"])

    income, spending = lines(inc), lines(exp)
    month_rows = []
    for mm in months:
        i = round(sum(x["months"][mm] for x in income), 2)
        e = round(sum(x["months"][mm] for x in spending), 2)
        month_rows.append({"month": mm, "collected": i, "spent": e, "surplus": round(i - e, 2)})
    ti, te = round(sum(x["total"] for x in income), 2), round(sum(x["total"] for x in spending), 2)
    return {"start": start.isoformat(), "end": end.isoformat(), "months": months, "income": income, "expenses": spending,
            "by_month": month_rows, "total_collected": ti, "total_spent": te, "surplus": round(ti - te, 2),
            "discounts": _discounts_given(db, start, end), "admission_fee": _admission_fee_split(db, start, end, incentives)}


def _pro_incentives_by_month(db: Session, start: date, end: date) -> dict[str, float]:
    out: dict[str, float] = {}
    k0, k1 = start.year * 100 + start.month, end.year * 100 + end.month
    for y, m, allow in db.execute(select(PayrollRun.year, PayrollRun.month, PayrollItem.allowances).join(PayrollRun, PayrollRun.id == PayrollItem.run_id)
                                  .where(PayrollItem.payment_status == "paid", PayrollItem.is_archived.is_(False),
                                         (PayrollRun.year * 100 + PayrollRun.month).between(k0, k1))):
        v = sum(float(a.get("amount") or 0) for a in (allow or []) if str(a.get("name", "")).startswith("Admission incentive"))
        if v:
            key = f"{y}-{m:02d}"
            out[key] = round(out.get(key, 0) + v, 2)
    return out


def _admission_fee_split(db: Session, start: date, end: date, incentives: dict[str, float]) -> dict:
    """Admission fee brought by the PROs: collected, the PROs' share (paid with salary) and what stays with the school."""
    from ..services.admission_pro import FEE_TITLE, rates
    fee, share = rates(db)
    n, collected = db.execute(select(func.count(FeeInvoice.id), func.coalesce(func.sum(FeeInvoice.paid_amount), 0)).where(
        FeeInvoice.title.like(f"{FEE_TITLE}%"), FeeInvoice.is_archived.is_(False), FeeInvoice.status != "cancelled",
        FeeInvoice.issue_date.between(start, end))).one()
    paid_out = round(sum(incentives.values()), 2)
    due_to_pros = float(share) * int(n or 0)
    return {"admissions": int(n or 0), "collected": float(collected), "pro_share": due_to_pros, "paid_to_pros": paid_out,
            "to_school": round(float(collected) - due_to_pros, 2), "still_to_pay_pros": round(max(due_to_pros - paid_out, 0), 2)}


KIND_LABEL = {"staff_child": "Staff children (free study)", "scholarship": "Scholarships", "concession": "Concessions",
              "merit": "Merit discounts", "sibling": "Sibling discounts"}


def _discounts_given(db: Session, start: date, end: date) -> dict:
    """Fees not charged because of discounts, concessions, scholarships and staff-child waivers, for the school years in the range."""
    years = [y.id for y in db.scalars(select(AcademicYear).where(AcademicYear.start_date.between(start - timedelta(days=31), end)))]
    if not years:
        return {"total": 0, "students": 0, "by_kind": [], "by_head": []}
    conc: dict[tuple[int, int], list[Concession]] = {}
    for c in db.scalars(select(Concession).where(Concession.academic_year_id.in_(years), Concession.is_archived.is_(False))):
        conc.setdefault((c.student_id, c.academic_year_id), []).append(c)
    by_kind: dict[str, list] = {}
    by_head: dict[str, float] = {}
    studs: set[int] = set()
    total = 0.0
    for inv in db.scalars(select(FeeInvoice).where(FeeInvoice.academic_year_id.in_(years), FeeInvoice.is_archived.is_(False),
                                                   FeeInvoice.status != "cancelled", FeeInvoice.discount_amount > 0)):
        for it in inv.items or []:
            d = float(it.get("discount") or 0)
            if d <= 0:
                continue
            cs = [c for c in conc.get((inv.student_id, inv.academic_year_id), []) if c.category_id in (None, it.get("category_id"))]
            kind = "staff_child" if any(c.kind == "staff_child" for c in cs) else (cs[0].kind if cs else "other")
            label = KIND_LABEL.get(kind, "Other discounts")
            row = by_kind.setdefault(label, [0.0, set()])
            row[0] += d
            row[1].add(inv.student_id)
            head = _fee_head(it.get("name", ""))
            by_head[head] = by_head.get(head, 0) + d
            studs.add(inv.student_id)
            total += d
    return {"total": round(total, 2), "students": len(studs),
            "by_kind": sorted([{"kind": k, "amount": round(v[0], 2), "students": len(v[1])} for k, v in by_kind.items()], key=lambda r: -r["amount"]),
            "by_head": sorted([{"head": k, "amount": round(v, 2)} for k, v in by_head.items()], key=lambda r: -r["amount"])}

# ───────────── HR & Payroll ─────────────
hr = APIRouter(prefix="/api/hr", tags=["hr"])


def _staff_ser(db, s: Staff):
    return {"full_name": s.full_name, "has_account": bool(s.user_id)}


def _staff_save(db, p, s: Staff, data, is_new):
    from ..services.iit_scope import is_iit_staff, only_iit
    if only_iit(p) and not is_iit_staff(s):
        raise HTTPException(403, "The IIT admin adds and edits only IIT Foundation staff (designation with “IIT”)")
    if not s.employee_id:
        from ..services.infra import next_number
        s.employee_id = next_number(db, Staff, Staff.employee_id, "EMP", 4)


def _iit_staff_scope(db, p, stmt):
    from ..services.iit_scope import iit_staff_cond, only_iit
    return stmt.where(iit_staff_cond()) if only_iit(p) else stmt


staff_router = crud_router(Staff, "/api/hr/staff", "staff", search=["first_name", "last_name", "employee_id", "phone", "designation"], scope=_iit_staff_scope,
                           exclude_write={"user_id"}, serializer=_staff_ser, before_save=_staff_save, default_sort="first_name", tag="hr")


ROLE_NAMES = {"teacher": "Teacher", "principal": "Headmaster", "accountant": "Accounts Head", "accountant_assistant": "Accounts Assistant",
              "admissions_pro": "Admissions PRO", "admissions": "Admissions", "hr": "HR", "librarian": "Library", "nurse": "Nurse",
              "receptionist": "Receptionist", "watchman": "Watchman", "driver": "Driver", "attendant": "Bus attendant",
              "transport_manager": "Transport Manager", "iit_admin": "IIT Admin", "support_staff": "Support staff"}


def _staff_role(db, st: Staff | None) -> str:
    if not st:
        return ""
    from ..models import Role, UserRoleAssignment
    codes = list(db.scalars(select(Role.code).join(UserRoleAssignment, UserRoleAssignment.role_id == Role.id)
                            .where(UserRoleAssignment.user_id == st.user_id))) if st.user_id else []
    names = [ROLE_NAMES.get(c, c.replace("_", " ").title()) for c in codes if c not in ("parent", "student")]
    if not names:
        names = [{"teaching": "Teacher", "driver": "Driver", "attendant": "Bus attendant"}.get(st.staff_type, "Support staff")]
    return ", ".join(dict.fromkeys(names))


def _ss_ser(db, s):
    st = db.get(Staff, s.staff_id)
    return {"staff_name": st.full_name if st else "", "employee_id": st.employee_id if st else "",
            "designation": st.designation if st else "", "role": _staff_role(db, st)}


salary_router = crud_router(SalaryStructure, "/api/hr/salary-structures", "payroll", serializer=_ss_ser, tag="hr")




@hr.post("/staff/{sid}/documents/upload")
async def staff_doc_upload(sid: int, doc_type: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db),
                           p: Principal = Depends(require("staff:write"))):
    if not db.get(Staff, sid):
        raise HTTPException(404, "Staff not found")
    key, name = await save_upload(file, f"staff/{sid}")
    d = StaffDocument(staff_id=sid, doc_type=doc_type, file_key=key, original_name=name)
    db.add(d)
    db.commit()
    return to_dict(d)


@hr.get("/staff/{sid}/documents")
def staff_docs(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("staff:read"))):
    from ..services.infra import sign_key
    return [to_dict(d, extra={"url": sign_key(d.file_key)}) for d in db.scalars(select(StaffDocument).where(StaffDocument.staff_id == sid))]


class RunIn(BaseModel):
    year: int = Field(ge=2020, le=2100)
    month: int = Field(ge=1, le=12)
    working_days: int | None = Field(default=None, ge=1, le=31)


UNSALARIED_DESIGNATIONS = {"chairman", "chairman & founder", "founder", "director", "founder / director", "correspondent"}


@hr.post("/payroll/runs", summary="Generate (or regenerate a draft) payroll run from salary structures + staff attendance")
def generate_run(body: RunIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("payroll:write"))):
    run = db.scalar(select(PayrollRun).where(PayrollRun.year == body.year, PayrollRun.month == body.month))
    if run and run.status != "draft":
        raise HTTPException(409, "This month's payroll is already approved")
    s = date(body.year, body.month, 1)
    e = date(body.year + (body.month == 12), body.month % 12 + 1, 1) - timedelta(days=1)
    wd = body.working_days or working_days(db, s, e)
    if not run:
        run = PayrollRun(year=body.year, month=body.month)
        db.add(run)
        db.flush()
    for old in db.scalars(select(PayrollItem).where(PayrollItem.run_id == run.id)):
        db.delete(old)
    db.flush()
    run.working_days = wd
    tg, tn, n, missing = Decimal(0), Decimal(0), 0, []
    for st in db.scalars(select(Staff).where(Staff.employment_status.in_(["active", "on_leave"]), Staff.is_archived.is_(False))):
        c = compute_payslip(db, st, body.year, body.month, wd)
        if not c:
            # The school's owners (chairman, founder, directors) don't draw a salary, so they aren't listed as missing one.
            if (st.designation or "").strip().lower() not in UNSALARIED_DESIGNATIONS:
                missing.append(st.full_name)
            continue
        db.add(PayrollItem(run_id=run.id, staff_id=st.id, **c))
        tg += c["gross"]
        tn += c["net"]
        n += 1
    run.total_gross, run.total_net = money(tg), money(tn)
    audit(db, p, "generate", "payroll_runs", run.id, after={"items": n}, request=request)
    db.commit()
    return {**to_dict(run), "items": n, "staff_without_salary_structure": missing}


@hr.get("/payroll/runs")
def list_runs(db: Session = Depends(get_db), p: Principal = Depends(require("payroll:read"))):
    return [to_dict(r) for r in db.scalars(select(PayrollRun).order_by(PayrollRun.year.desc(), PayrollRun.month.desc()))]


@hr.get("/payroll/runs/{rid}")
def get_run(rid: int, db: Session = Depends(get_db), p: Principal = Depends(require("payroll:read"))):
    run = db.get(PayrollRun, rid) or _404()
    items = []
    for it in db.scalars(select(PayrollItem).where(PayrollItem.run_id == rid)):
        st = db.get(Staff, it.staff_id)
        items.append(to_dict(it, extra={"staff_name": st.full_name, "employee_id": st.employee_id, "designation": st.designation}))
    return {**to_dict(run), "items": items}


@hr.post("/payroll/runs/{rid}/approve")
def approve_run(rid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("payroll:approve"))):
    run = db.get(PayrollRun, rid) or _404()
    if run.status != "draft":
        raise HTTPException(409, "Already approved")
    run.status, run.approved_by = "approved", p.id
    audit(db, p, "approve", "payroll_runs", rid, request=request)
    db.commit()
    return to_dict(run)


class PaidIn(BaseModel):
    item_ids: list[int] | None = None
    paid_on: date | None = None
    payment_ref: str = ""


@hr.post("/payroll/runs/{rid}/mark-paid", summary="Record salary disbursement")
def mark_paid(rid: int, body: PaidIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("payroll:approve"))):
    run = db.get(PayrollRun, rid) or _404()
    if run.status == "draft":
        raise HTTPException(409, "Approve the run first")
    stmt = select(PayrollItem).where(PayrollItem.run_id == rid, PayrollItem.payment_status == "pending")
    if body.item_ids:
        stmt = stmt.where(PayrollItem.id.in_(body.item_ids))
    n = 0
    for it in db.scalars(stmt):
        it.payment_status, it.paid_on, it.payment_ref = "paid", body.paid_on or date.today(), body.payment_ref
        n += 1
    if not db.scalar(select(PayrollItem.id).where(PayrollItem.run_id == rid, PayrollItem.payment_status == "pending")):
        run.status = "paid"
    audit(db, p, "mark_paid", "payroll_runs", rid, after={"items": n}, request=request)
    db.commit()
    return {"ok": True, "paid": n}


@hr.get("/payroll/items/{iid}/payslip.pdf")
def payslip(iid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    it = db.get(PayrollItem, iid) or _404()
    st = db.get(Staff, it.staff_id)
    if not p.can("payroll:read") and st.user_id != p.id:
        raise HTTPException(403, "Not allowed")
    run = db.get(PayrollRun, it.run_id)
    if run.status == "draft" and not p.can("payroll:read"):
        raise HTTPException(404, "Not available yet")
    buf = payslip_pdf(db.scalar(select(SchoolProfile)), st, run, it)
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="payslip_{st.employee_id}_{run.year}_{run.month:02d}.pdf"'})


@hr.get("/my-payslips", summary="Payslips of the signed-in staff member")
def my_payslips(db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    if not st:
        return []
    out = []
    for it in db.scalars(select(PayrollItem).where(PayrollItem.staff_id == st.id).order_by(PayrollItem.id.desc())):
        run = db.get(PayrollRun, it.run_id)
        if run.status != "draft":
            out.append(to_dict(it, extra={"year": run.year, "month": run.month}))
    return out


@hr.get("/salary-history/{sid}")
def salary_history(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("payroll:read"))):
    out = []
    for it in db.scalars(select(PayrollItem).where(PayrollItem.staff_id == sid).order_by(PayrollItem.id.desc())):
        run = db.get(PayrollRun, it.run_id)
        out.append(to_dict(it, extra={"year": run.year, "month": run.month, "run_status": run.status}))
    return out


# ───────────── Bulk staff import ─────────────
STAFF_FIELDS = ["employee_id", "first_name", "last_name", "gender", "dob", "phone", "email", "designation", "department", "staff_type",
                "qualification", "joining_date", "employment_status", "license_number", "license_expiry", "address", "basic_salary"]
STAFF_TYPES = {"teaching", "non_teaching", "driver", "attendant"}
LOGIN_ROLE = {"teaching": "teacher", "driver": "driver", "attendant": "attendant"}


@hr.get("/staff/import/template", summary="CSV template for bulk staff import")
def staff_template(p: Principal = Depends(require("staff:write"))):
    sample = ["", "Lakshmi", "Prasanna", "Female", "15-08-1988", "9876500001", "", "School Assistant (Maths)", "Academics", "teaching",
              "M.Sc, B.Ed", "01-06-2020", "active", "", "", "Bantumilli", "25000"]
    return StreamingResponse(iter([",".join(STAFF_FIELDS) + "\n" + ",".join(sample) + "\n"]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="staff_import_template.csv"'})


@hr.post("/staff/import", summary="Bulk import staff from CSV/Excel (all-or-nothing). Optionally creates logins and salary structures.")
def import_staff(request: Request, file: UploadFile = File(...), dry_run: bool = Form(False), create_logins: bool = Form(False),
                       db: Session = Depends(get_db), p: Principal = Depends(require("staff:write"))):
    import csv as _csv
    import io as _io
    import re
    from ..models import Role, User, UserRoleAssignment
    from ..security import hash_password
    from ..services.infra import next_number
    from .students import _parse_date
    if create_logins and not p.can("users:write"):
        raise HTTPException(403, "Only the Admin can create login accounts in bulk")
    raw = file.file.read()
    if (file.filename or "").lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        it = load_workbook(_io.BytesIO(raw), read_only=True).active.iter_rows(values_only=True)
        heads = [str(h or "").strip() for h in next(it)]
        rows = [{heads[i]: ("" if v is None else (v.strftime("%d-%m-%Y") if hasattr(v, "strftime") else
                 (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)))) for i, v in enumerate(r) if i < len(heads)}
                for r in it if any(r)]
    else:
        rows = list(_csv.DictReader(_io.StringIO(raw.decode("utf-8-sig"))))
    errors, created, logins = [], 0, 0
    seen_ids, seen_phones = set(), set()
    pw_hash = hash_password("Margadarsi@2026") if create_logins else None
    for i, r in enumerate(rows, start=2):
        g = lambda k: (r.get(k) or "").strip()  # noqa: E731
        try:
            if not g("first_name"):
                raise ValueError("first_name is required")
            stype = (g("staff_type") or "teaching").lower().replace(" ", "_").replace("-", "_")
            if stype not in STAFF_TYPES:
                raise ValueError("staff_type must be teaching, non_teaching, driver or attendant")
            phone = re.sub(r"\D", "", g("phone"))[-10:]
            if phone and not re.fullmatch(r"[6-9]\d{9}", phone):
                raise ValueError(f"phone '{g('phone')}' is not a 10-digit mobile number")
            if phone and (phone in seen_phones or db.scalar(select(Staff.id).where(Staff.phone == phone))):
                raise ValueError(f"phone {phone} is already used by another staff member")
            emp = g("employee_id")
            if emp and (emp in seen_ids or db.scalar(select(Staff.id).where(Staff.employee_id == emp))):
                raise ValueError(f"employee_id {emp} already exists")
            status = (g("employment_status") or "active").lower()
            if status not in ("active", "on_leave", "resigned", "terminated"):
                raise ValueError("employment_status must be active, on_leave, resigned or terminated")
            basic = None
            if g("basic_salary"):
                try:
                    basic = Decimal(g("basic_salary").replace(",", ""))
                except Exception:
                    raise ValueError("basic_salary must be a number")
            st = Staff(employee_id=emp, first_name=g("first_name"), last_name=g("last_name"), gender=g("gender"), dob=_parse_date(g("dob")),
                       phone=phone, email=g("email").lower(), designation=g("designation") or ("Teacher" if stype == "teaching" else stype.replace("_", " ").title()),
                       department=g("department") or ("Academics" if stype == "teaching" else "Transport" if stype in ("driver", "attendant") else "Administration"),
                       staff_type=stype, qualification=g("qualification"), joining_date=_parse_date(g("joining_date")), employment_status=status,
                       license_number=g("license_number"), license_expiry=_parse_date(g("license_expiry")), address=g("address"))
            db.add(st)
            if not st.employee_id:
                db.flush()
                st.employee_id = next_number(db, Staff, Staff.employee_id, "EMP", 4)
            db.flush()
            seen_ids.add(st.employee_id)
            if phone:
                seen_phones.add(phone)
            if basic is not None:
                db.add(SalaryStructure(staff_id=st.id, effective_from=st.joining_date or date.today(), basic=basic, allowances=[], deductions=[]))
            if create_logins and stype in LOGIN_ROLE and phone:
                if db.scalar(select(User.id).where((User.phone == phone) | (User.username == phone))):
                    raise ValueError(f"a login with mobile {phone} already exists")
                u = User(username=phone, phone=phone, email=st.email or None, full_name=st.full_name, password_hash=pw_hash, status="active")
                if u.email and db.scalar(select(User.id).where(User.email == u.email)):
                    u.email = None
                db.add(u)
                db.flush()
                u.roles.append(UserRoleAssignment(user_id=u.id, role_id=db.scalar(select(Role.id).where(Role.code == LOGIN_ROLE[stype])), assigned_by=p.id))
                st.user_id = u.id
                logins += 1
            created += 1
        except ValueError as e:
            errors.append({"row": i, "error": str(e)})
    if errors or dry_run:
        db.rollback()
        return {"ok": not errors, "created": 0 if errors else created, "would_create": created, "logins": 0 if errors or dry_run else logins,
                "errors": errors, "dry_run": dry_run}
    audit(db, p, "import", "staff", None, after={"count": created, "logins": logins}, request=request)
    db.commit()
    return {"ok": True, "created": created, "logins": logins, "errors": []}


# ── Pay by UPI: parents pay the school's UPI ID from any UPI app and send the reference; the office checks it ──
from ..models import SystemSetting as _SS


def _upi(db: Session) -> dict:
    s = db.scalar(select(_SS).where(_SS.key == "school_upi"))
    v = (s.value if s else None) or {}
    return {"vpa": v.get("vpa", ""), "payee": v.get("payee", "") or "Margadarsi High School", "enabled": bool(v.get("vpa"))}


@router.get("/upi", summary="The school's UPI ID for parents to pay (empty until the admin sets it)")
def upi_get(db: Session = Depends(get_db), p: Principal = Depends(current)):
    return _upi(db)


class UpiIn(BaseModel):
    vpa: str = Field("", max_length=80, pattern=r"^$|^[A-Za-z0-9._-]{2,64}@[A-Za-z0-9.-]{2,40}$")
    payee: str = Field("", max_length=80)


@router.put("/upi", summary="Set the school's UPI ID (admin / accounts)")
def upi_set(body: UpiIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:approve", "finance:write"))):
    s = db.scalar(select(_SS).where(_SS.key == "school_upi"))
    val = {"vpa": body.vpa.strip(), "payee": body.payee.strip()}
    if s:
        s.value = val
    else:
        db.add(_SS(key="school_upi", value=val))
    audit(db, p, "set_upi", "system_settings", None, after=val, request=request)
    db.commit()
    return _upi(db)


class UpiClaimIn(BaseModel):
    student_id: int
    invoice_ids: list[int]
    utr: str = Field(min_length=6, max_length=40)
    amount: Decimal | None = Field(default=None, gt=0)  # pay part of the bill; the rest stays due


@router.post("/upi/claim", summary="Parent reports a UPI payment with its reference number; it waits for the office to check")
def upi_claim(body: UpiClaimIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    assert_student_access(db, p, body.student_id)
    if not _upi(db)["enabled"]:
        raise HTTPException(409, "The school hasn't set up UPI payments yet. Please pay at the office.")
    utr = "".join(c for c in body.utr if c.isalnum()).upper()
    if db.scalar(select(Payment.id).where(Payment.reference == utr, Payment.method == "upi", Payment.status.in_(["pending", "success"]))):
        raise HTTPException(409, "This UPI reference has already been sent")
    invs = db.scalars(select(FeeInvoice).where(FeeInvoice.id.in_(body.invoice_ids), FeeInvoice.student_id == body.student_id,
                                               FeeInvoice.status.in_(["unpaid", "partial"]))).all()
    if not invs:
        raise HTTPException(422, "No unpaid invoices selected")
    due = sum((money(i.net_amount) - money(i.paid_amount) for i in invs), Decimal("0"))
    amount = due
    if body.amount is not None:
        amount = money(body.amount)
        if amount > due:
            raise HTTPException(422, f"That is more than the balance (Rs. {due})")
        if amount < min(Decimal("100"), due):
            raise HTTPException(422, "Pay at least Rs. 100")
    pay = Payment(student_id=body.student_id, amount=amount, method="upi", reference=utr, status="pending",
                  invoice_ids=[i.id for i in invs], notes="Paid by parent through UPI, waiting for the office to check")
    db.add(pay)
    db.flush()
    office = list(db.scalars(select(UserRoleAssignment.user_id).join(Role).where(Role.code.in_(["super_admin", "accountant"]))))
    stu = db.get(Student, body.student_id)
    sec = db.get(Section, stu.section_id) if stu and stu.section_id else None
    who = f"{stu.full_name} ({stu.admission_number}{', ' + sec.label if sec else ''})" if stu else f"student #{body.student_id}"
    notify(db, office, "UPI payment to check", f"Rs. {amount} for {who}, UPI reference {utr}", "fees",
           link="/accounts/upi", channels=())
    audit(db, p, "upi_claim", "payments", pay.id, after={"amount": float(amount), "utr": utr}, request=request)
    db.commit()
    return {"ok": True, "payment_id": pay.id, "amount": float(amount)}


@router.get("/upi/claims", summary="UPI payments sent by parents, newest first")
def upi_claims(status: str = "pending", db: Session = Depends(get_db), p: Principal = Depends(require("fees:read"))):
    # Pending ones are parents' claims waiting for the office. Confirmed and rejected show every UPI payment,
    # including claims the office already confirmed and UPI payments the office recorded itself.
    cond = [Payment.collected_by.is_(None)] if status == "pending" else []
    rows = db.scalars(select(Payment).where(Payment.method == "upi", Payment.status == status, Payment.is_archived.is_(False), *cond)
                      .order_by(Payment.id.desc()).limit(300)).all()
    out = []
    for r in rows:
        s = db.get(Student, r.student_id)
        out.append({"id": r.id, "student": s.full_name if s else "", "admission_number": s.admission_number if s else "",
                    "class": s.section.label if s and s.section else "", "amount": float(r.amount), "utr": r.reference,
                    "sent_on": r.created_at.isoformat() if r.created_at else None, "status": r.status, "notes": r.notes})
    return out


class UpiDecideIn(BaseModel):
    approve: bool
    note: str = ""


@router.post("/upi/claims/{pid}/decide", summary="Office confirms the money reached the school's account (issues the receipt) or rejects it")
def upi_decide(pid: int, body: UpiDecideIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write"))):
    pay = db.get(Payment, pid)
    if not pay or pay.method != "upi" or pay.status != "pending":
        raise HTTPException(404, "No pending UPI payment with that number")
    parents = guardian_user_ids(db, pay.student_id)
    if body.approve:
        from ..services.fee_desks import collector_for
        pay.collected_by = collector_for(db, p, db.get(Student, pay.student_id))  # counts under the class's accounts desk
        pay.reconciled = True
        pay.notes = (body.note or "UPI payment checked by the office")[:255]
        r = complete_payment(db, pay, pay.invoice_ids)
        notify(db, parents, f"Payment received: Rs. {pay.amount}", f"Receipt {r.receipt_no}", "fees", link="/parent/fees", channels=())
        out = {"ok": True, "receipt_no": r.receipt_no}
    else:
        pay.status = "failed"
        pay.notes = (body.note or "The office could not find this payment")[:255]
        notify(db, parents, "UPI payment not confirmed", pay.notes, "fees", link="/parent/fees", channels=())
        out = {"ok": True}
    audit(db, p, "upi_decide", "payments", pid, after={"approve": body.approve}, request=request)
    db.commit()
    return out


# ───────────── Staff child: one child per staff member studies free ─────────────
# Still paid: uniform, books, IIT books, lab, exam and board exam fees, application fee and the bus fee.
STAFF_CHILD_PAID = {"UNIFORM", "BOOKS", "IIT_BOOKS", "LAB", "EXAM", "AP BOARD", "APPLICATION", "TRANSPORT"}


class StaffChildIn(BaseModel):
    student_id: int
    staff_id: int
    academic_year_id: int | None = None


def _staff_child_rows(db: Session, student_id: int, year_id: int) -> list[Concession]:
    return db.scalars(select(Concession).where(Concession.student_id == student_id, Concession.academic_year_id == year_id,
                                               Concession.kind == "staff_child", Concession.is_archived.is_(False))).all()


@router.post("/staff-child", summary="Mark a student as a staff member's child: fees free except uniform, books, lab, exam and application")
def mark_staff_child(body: StaffChildIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("discounts:write"))):
    st = db.get(Student, body.student_id) or _404()
    staff = db.get(Staff, body.staff_id) or _404()
    if staff.employment_status != "active" or staff.is_archived:
        raise HTTPException(409, "That staff member is not working here now")
    y = db.get(AcademicYear, body.academic_year_id) if body.academic_year_id else db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if not y:
        raise HTTPException(404, "Academic year not found")
    tag = f"({staff.employee_id})"
    other = db.scalar(select(Concession).where(Concession.academic_year_id == y.id, Concession.kind == "staff_child", Concession.is_archived.is_(False),
                                               Concession.reason.like(f"%{tag}%"), Concession.student_id != st.id))
    if other:
        o = db.get(Student, other.student_id)
        raise HTTPException(409, f"{staff.full_name} already has a child marked for {y.name}: {o.full_name if o else 'another student'}. "
                                 "Only one child per staff member studies free.")
    for c in _staff_child_rows(db, st.id, y.id):  # marking again (or for another parent) replaces the old mark
        c.is_archived = True
    sec = db.get(Section, st.section_id) if st.section_id else None
    cats = db.scalars(select(FeeCategory).where(FeeCategory.id.in_(
        select(FeeStructure.category_id).where(FeeStructure.academic_year_id == y.id, FeeStructure.is_archived.is_(False),
                                               *( [FeeStructure.grade_id == sec.grade_id] if sec else [])))))
    free = [c for c in cats if (c.code or "").strip().upper() not in STAFF_CHILD_PAID]
    if not free:
        raise HTTPException(409, "No fee in this class's fee structure for that year can be made free")
    for c in free:
        db.add(Concession(student_id=st.id, academic_year_id=y.id, category_id=c.id, kind="staff_child", percent=100, fixed_amount=0,
                          reason=f"Staff child of {staff.full_name} {tag}", approved_by=p.id))
    db.flush()
    changed = reapply_concessions(db, st.id, y.id)
    audit(db, p, "staff_child", "students", st.id, after={"staff": staff.employee_id, "year": y.name, "free": [c.name for c in free],
                                                          "invoices_updated": changed}, request=request)
    db.commit()
    return {"ok": True, "free": [c.name for c in free], "invoices_updated": changed, "outstanding": float(student_outstanding(db, st.id))}


@router.delete("/staff-child/{student_id}", summary="Remove the staff-child mark (fees become payable again on unpaid bills)")
def unmark_staff_child(student_id: int, request: Request, year_id: int | None = None, db: Session = Depends(get_db),
                       p: Principal = Depends(require("discounts:write"))):
    y = db.get(AcademicYear, year_id) if year_id else db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    rows = _staff_child_rows(db, student_id, y.id) if y else []
    if not rows:
        raise HTTPException(404, "This student is not marked as a staff child for that year")
    for c in rows:
        c.is_archived = True
    db.flush()
    changed = reapply_concessions(db, student_id, y.id)
    audit(db, p, "staff_child_removed", "students", student_id, after={"invoices_updated": changed}, request=request)
    db.commit()
    return {"ok": True, "invoices_updated": changed, "outstanding": float(student_outstanding(db, student_id))}


# ───────────── Discount requests from the parent / student portal ─────────────
# A family asks for a discount on the term fee or the IIT fee, by percent or amount, with a reason.
# Only administrators (discounts:write) decide; on approval it becomes a concession and the unpaid bills drop.
class DiscountRequestIn(BaseModel):
    student_id: int
    fee: str = Field(pattern="^(term|iit)$")
    percent: float | None = Field(default=None, gt=0, le=100)
    amount: Decimal | None = Field(default=None, gt=0)
    reason: str = Field(min_length=5, max_length=300)


def _fee_cat(db: Session, fee: str) -> FeeCategory | None:
    if fee == "iit":
        return db.scalar(select(FeeCategory).where(FeeCategory.code == "IIT"))
    return db.scalar(select(FeeCategory).where(FeeCategory.name == "COMPLETE YEAR FEES")) or \
        db.scalar(select(FeeCategory).where(FeeCategory.code.in_(["Total amount ", "TERM", "TUITION"])))


def _fee_on_bills(db: Session, student_id: int, year_id: int, cat_id: int) -> Decimal:
    total = Decimal("0")
    for inv in db.scalars(select(FeeInvoice).where(FeeInvoice.student_id == student_id, FeeInvoice.academic_year_id == year_id,
                                                   FeeInvoice.status != "cancelled", FeeInvoice.is_archived.is_(False))):
        for it in inv.items or []:
            if it.get("category_id") == cat_id:
                total += Decimal(str(it.get("amount") or 0))
    return total


def _dr_view(db: Session, r: DiscountRequest) -> dict:
    from ..models import User
    s = db.get(Student, r.student_id)
    cat = db.get(FeeCategory, r.category_id) if r.category_id else None
    u = db.get(User, r.requested_by) if r.requested_by else None
    d = db.get(User, r.decided_by) if r.decided_by else None
    fee_amt = _fee_on_bills(db, r.student_id, r.academic_year_id, r.category_id) if r.category_id else Decimal("0")
    asked = (fee_amt * Decimal(str(r.percent)) / 100) if r.percent else money(r.amount or 0)
    return {**to_dict(r), "student": s.full_name if s else "", "admission_number": s.admission_number if s else "",
            "section": s.section.label if s and s.section else "", "fee_name": cat.name if cat else "",
            "fee_amount": float(fee_amt), "asked_value": float(min(asked, fee_amt) if fee_amt else asked),
            "requested_by_name": u.full_name if u else "", "decided_by_name": d.full_name if d else ""}


def _admins(db: Session) -> list[int]:
    from ..models import Role, UserRoleAssignment
    out = set()
    for uid, perms, code in db.execute(select(UserRoleAssignment.user_id, Role.permissions, Role.code).join(Role, Role.id == UserRoleAssignment.role_id)):
        if code == "super_admin" or "discounts:write" in (perms or []):
            out.add(uid)
    return sorted(out)


@router.post("/discount-requests", summary="Parent or student asks for a discount on the term fee or the IIT fee")
def ask_discount(body: DiscountRequestIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    assert_student_access(db, p, body.student_id)
    if not (p.has_role("parent") or p.has_role("student")):
        raise HTTPException(403, "Discount requests come from the parent or student portal")
    if (body.percent is None) == (body.amount is None):
        raise HTTPException(422, "Give either a percent or an amount")
    y = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    cat = _fee_cat(db, body.fee)
    if not y or not cat:
        raise HTTPException(409, "Fees for this year are not set up yet")
    fee_amt = _fee_on_bills(db, body.student_id, y.id, cat.id)
    if not fee_amt:
        raise HTTPException(422, f"There is no {cat.name} on this student's bills for {y.name}")
    if body.amount is not None and money(body.amount) > fee_amt:
        raise HTTPException(422, f"That is more than the {cat.name} for the year (Rs. {fee_amt})")
    if db.scalar(select(DiscountRequest.id).where(DiscountRequest.student_id == body.student_id, DiscountRequest.category_id == cat.id,
                                                  DiscountRequest.academic_year_id == y.id, DiscountRequest.status == "requested")):
        raise HTTPException(409, "You already have a request waiting for this fee. Please wait for the school's answer.")
    r = DiscountRequest(student_id=body.student_id, academic_year_id=y.id, category_id=cat.id, percent=body.percent,
                        amount=money(body.amount) if body.amount is not None else None, reason=body.reason.strip(), requested_by=p.id, status="requested")
    db.add(r)
    db.flush()
    s = db.get(Student, body.student_id)
    ask = f"{body.percent:g}%" if body.percent else f"Rs. {money(body.amount)}"
    notify(db, _admins(db), "Discount asked for", f"{s.full_name} ({s.admission_number}): {ask} off the {cat.name}. {r.reason}",
           "fees", link="/accounts/discount-requests", channels=())
    audit(db, p, "create", "discount_requests", r.id, after={"student_id": body.student_id, "fee": cat.name, "ask": ask}, request=request)
    db.commit()
    return _dr_view(db, r)


@router.get("/discount-requests", summary="Discount requests: administrators see all, families their own")
def list_discount_requests(status: str | None = None, student_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(DiscountRequest).where(DiscountRequest.is_archived.is_(False)).order_by(DiscountRequest.id.desc())
    if status:
        stmt = stmt.where(DiscountRequest.status == status)
    if p.can("discounts:write") or p.can("fees:read"):
        if student_id:
            stmt = stmt.where(DiscountRequest.student_id == student_id)
    else:
        mine = set(parent_student_ids(db, p)) if p.has_role("parent") else set()
        if p.has_role("student") and (s := student_for(db, p)):
            mine.add(s.id)
        stmt = stmt.where(DiscountRequest.student_id.in_(mine or {0}))
    return [_dr_view(db, r) for r in db.scalars(stmt.limit(300))]


class DiscountDecideIn(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=300)
    category_id: int | None = None  # administrators may move it to another fee
    percent: float | None = Field(default=None, ge=0, le=100)  # what is given, if different from what was asked
    amount: Decimal | None = Field(default=None, ge=0)


@router.post("/discount-requests/{rid}/decide", summary="Administrator approves (maybe changing it) or rejects a discount request")
def decide_discount(rid: int, body: DiscountDecideIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("discounts:write"))):
    r = db.get(DiscountRequest, rid) or _404()
    if r.status != "requested":
        raise HTTPException(409, "This request was already decided")
    s = db.get(Student, r.student_id)
    parents = list(guardian_user_ids(db, r.student_id))
    kid = [s.user_id] if s and s.user_id else []
    r.decided_by, r.decision_note, r.decided_at = p.id, body.note.strip(), datetime.now(timezone.utc)
    if not body.approve:
        r.status = "rejected"
        for to, link in ((parents, "/parent/fees"), (kid, "/student/fees")):
            notify(db, to, "Discount request not approved", body.note.strip() or "The school could not approve this request.", "fees",
                   link=link, channels=())
        audit(db, p, "reject", "discount_requests", r.id, after={"note": body.note}, request=request)
        db.commit()
        return _dr_view(db, r)
    cat_id = body.category_id or r.category_id
    if not db.get(FeeCategory, cat_id):
        raise HTTPException(422, "Unknown fee")
    pct = body.percent if body.percent is not None else (r.percent if body.amount is None else 0)
    amt = money(body.amount) if body.amount is not None else (money(r.amount) if r.amount is not None and body.percent is None else Decimal("0"))
    if not pct and not amt:
        raise HTTPException(422, "Give a percent or an amount to approve")
    c = Concession(student_id=r.student_id, academic_year_id=r.academic_year_id, category_id=cat_id, kind="concession",
                   percent=pct or 0, fixed_amount=amt, reason=f"Asked from the portal: {r.reason}"[:200], approved_by=p.id)
    db.add(c)
    db.flush()
    changed = reapply_concessions(db, r.student_id, r.academic_year_id)
    r.status, r.concession_id = "approved", c.id
    r.given_percent, r.given_amount, r.category_id = pct or None, amt or None, cat_id
    give = f"{pct:g}%" if pct else f"Rs. {amt}"
    msg = (f"{give} off the {db.get(FeeCategory, cat_id).name} for {s.full_name if s else ''}. "
           f"Dues now: Rs. {student_outstanding(db, r.student_id)}." + (f" {body.note.strip()}" if body.note.strip() else ""))
    for to, link in ((parents, "/parent/fees"), (kid, "/student/fees")):
        notify(db, to, "Discount approved", msg, "fees", link=link, channels=())
    audit(db, p, "approve", "discount_requests", r.id, after={"concession_id": c.id, "give": give, "invoices_updated": changed}, request=request)
    db.commit()
    return _dr_view(db, r)


@router.post("/discount-requests/{rid}/cancel", summary="Family withdraws a request that is still waiting")
def cancel_discount(rid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    r = db.get(DiscountRequest, rid) or _404()
    assert_student_access(db, p, r.student_id)
    if r.status != "requested":
        raise HTTPException(409, "This request was already decided")
    r.status = "cancelled"
    db.commit()
    return {"ok": True}



@router.get("/desks", summary="Collections per accounts desk (each assistant's classes): billed, collected and still due")
def desk_summary(year_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("fees:read"))):
    from ..models import Grade
    from ..services.fee_desks import desks, my_grades
    y = db.get(AcademicYear, year_id) if year_id else db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    mine = my_grades(db, p)
    gname = {g.id: g.name for g in db.scalars(select(Grade))}
    gorder = {g.id: g.order for g in db.scalars(select(Grade))}
    per_grade: dict[int, dict] = {}
    rows = db.execute(select(Section.grade_id, func.count(func.distinct(FeeInvoice.student_id)), func.sum(FeeInvoice.net_amount), func.sum(FeeInvoice.paid_amount))
                      .join(Student, Student.id == FeeInvoice.student_id).join(Section, Section.id == Student.section_id)
                      .where(FeeInvoice.academic_year_id == y.id, FeeInvoice.is_archived.is_(False), FeeInvoice.status != "cancelled")
                      .group_by(Section.grade_id)).all()
    for g, n, net, paid in rows:
        per_grade[g] = {"grade_id": g, "class": gname.get(g, ""), "students": n, "billed": float(money(net)), "collected": float(money(paid)),
                        "due": float(money(net) - money(paid))}
    start, end = y.start_date, y.end_date
    by_user = dict(db.execute(select(Payment.collected_by, func.sum(Payment.amount)).where(
        Payment.status == "success", Payment.paid_on.between(start, end)).group_by(Payment.collected_by)).all())
    from ..models import User
    out = []
    for d in desks(db):
        if mine is not None and d["user_id"] != p.id:
            continue
        cls = sorted((per_grade.get(g) or {"grade_id": g, "class": gname.get(g, ""), "students": 0, "billed": 0, "collected": 0, "due": 0}
                      for g in d["grade_ids"]), key=lambda r: gorder.get(r["grade_id"], 0))
        out.append({"staff_id": d["staff_id"], "user_id": d["user_id"], "name": d["name"], "classes": cls,
                    "students": sum(c["students"] for c in cls), "billed": sum(c["billed"] for c in cls),
                    "collected": sum(c["collected"] for c in cls), "due": sum(c["due"] for c in cls),
                    "received_by_desk": float(money(by_user.get(d["user_id"]) or 0))})
    others = []
    if mine is None:
        desk_users = {d["user_id"] for d in desks(db)}
        for uid, amt in by_user.items():
            if uid not in desk_users:
                u = db.get(User, uid) if uid else None
                others.append({"name": u.full_name if u else "Online / parents", "amount": float(money(amt))})
    return {"year": y.name, "desks": out, "others": others}


@router.get("/desk-dues", summary="Accounts desk: students with dues in my classes, overdue amounts, parents and class teacher")
def desk_dues(section_id: int | None = None, grade_id: int | None = None, overdue_only: bool = False, year_id: int | None = None,
              db: Session = Depends(get_db), p: Principal = Depends(require("fees:read"))):
    from ..models import Guardian, Staff, StudentGuardian
    from ..services.fee_desks import my_grades
    desk = my_grades(db, p)
    today = date.today()
    stmt = select(FeeInvoice).where(FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.is_archived.is_(False))
    if year_id:
        stmt = stmt.where(FeeInvoice.academic_year_id == year_id)
    per: dict[int, dict] = {}
    for inv in db.scalars(stmt):
        bal = money(inv.net_amount) - money(inv.paid_amount)
        if bal <= 0:
            continue
        r = per.setdefault(inv.student_id, {"due": Decimal("0"), "overdue": Decimal("0"), "bills": [], "oldest": None})
        r["due"] += bal
        if inv.due_date and inv.due_date < today:
            r["overdue"] += bal
        r["bills"].append(f"{inv.title}: Rs. {bal}")
        r["oldest"] = min(filter(None, [r["oldest"], inv.due_date])) if inv.due_date else r["oldest"]
    out = []
    for sid, r in per.items():
        s = db.get(Student, sid)
        if not s or not s.section:
            continue
        g = s.section.grade_id
        if (desk is not None and g not in desk) or (section_id and s.section_id != section_id) or (grade_id and g != grade_id):
            continue
        if overdue_only and r["overdue"] <= 0:
            continue
        gs = db.execute(select(Guardian, StudentGuardian.relationship_type).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                        .where(StudentGuardian.student_id == sid, StudentGuardian.is_archived.is_(False))).all()
        ct = db.get(Staff, s.section.class_teacher_id) if s.section.class_teacher_id else None
        out.append({"student_id": sid, "name": s.full_name, "admission_number": s.admission_number, "section": s.section.label,
                    "section_id": s.section_id, "due": float(r["due"]), "overdue": float(r["overdue"]), "bills": r["bills"],
                    "oldest_due": r["oldest"].isoformat() if r["oldest"] else "",
                    "parents": [{"name": gd.full_name, "relation": rel, "phone": gd.phone, "has_login": bool(gd.user_id)} for gd, rel in gs],
                    "class_teacher": ct.full_name if ct else "", "class_teacher_phone": ct.phone if ct else ""})
    out.sort(key=lambda x: (-x["overdue"], -x["due"]))
    paid = db.execute(select(func.sum(FeeInvoice.net_amount), func.sum(FeeInvoice.paid_amount)).join(Student, Student.id == FeeInvoice.student_id)
                      .join(Section, Section.id == Student.section_id)
                      .where(FeeInvoice.is_archived.is_(False), FeeInvoice.status != "cancelled",
                             *([FeeInvoice.academic_year_id == year_id] if year_id else []),
                             *([Section.grade_id.in_(desk or {0})] if desk is not None else []),
                             *([Student.section_id == section_id] if section_id else []),
                             *([Section.grade_id == grade_id] if grade_id else []))).one()
    billed, collected = money(paid[0]), money(paid[1])
    return {"billed": float(billed), "collected": float(collected), "to_collect": float(billed - collected),
            "overdue": float(sum(Decimal(str(x["overdue"])) for x in out)), "students": out}


class DeskRemindIn(BaseModel):
    student_ids: list[int] = Field(min_length=1, max_length=500)
    to: str = Field(default="both", pattern="^(parents|class_teacher|both)$")
    message: str = Field(default="", max_length=500)


@router.post("/desk-remind", summary="Accounts desk: remind parents (and/or the class teacher) about pending and overdue fees")
def desk_remind(body: DeskRemindIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write"))):
    from ..models import Staff
    sent_parents, teacher_lists = 0, {}
    for sid in body.student_ids:
        _desk_check(db, p, sid)
        s = db.get(Student, sid)
        due = student_outstanding(db, sid)
        if not s or due <= 0:
            continue
        overdue = sum((money(i.net_amount) - money(i.paid_amount) for i in db.scalars(select(FeeInvoice).where(
            FeeInvoice.student_id == sid, FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.is_archived.is_(False),
            FeeInvoice.due_date < date.today()))), Decimal("0"))
        note = body.message.strip()
        if body.to in ("parents", "both"):
            msg = (f"Fee reminder for {s.full_name} ({s.section.label if s.section else ''}): Rs. {due} is pending"
                   + (f", of which Rs. {overdue} is overdue" if overdue else "") + ". Please pay at the school office or by UPI in the portal."
                   + (f" {note}" if note else ""))
            notify(db, guardian_user_ids(db, sid), "Fee reminder", msg, "fees", link="/parent/fees")
            sent_parents += 1
        if body.to in ("class_teacher", "both") and s.section and s.section.class_teacher_id:
            teacher_lists.setdefault(s.section.class_teacher_id, []).append(f"{s.full_name}: Rs. {due}" + (f" (overdue Rs. {overdue})" if overdue else ""))
    for tid, lines in teacher_lists.items():
        t = db.get(Staff, tid)
        if t and t.user_id:
            notify(db, [t.user_id], f"Fee dues in your class ({len(lines)} students)",
                   "Please remind these parents: " + "; ".join(lines[:40]) + (f" … and {len(lines) - 40} more" if len(lines) > 40 else "")
                   + (f". {body.message.strip()}" if body.message.strip() else ""), "fees", channels=())
    audit(db, p, "remind", "fees", None, after={"students": len(body.student_ids), "to": body.to}, request=request)
    db.commit()
    return {"parents_reminded": sent_parents, "class_teachers_told": len(teacher_lists)}


@router.get("/my-desk", summary="The classes on my accounts desk (null = every class)")
def my_desk(db: Session = Depends(get_db), p: Principal = Depends(current)):
    from ..services.fee_desks import my_grades
    g = my_grades(db, p)
    return {"grade_ids": sorted(g) if g is not None else None}



HIKE_ROLES = ("super_admin", "chairman", "director", "principal", "hr")


@hr.get("/salary-by-role", summary="Every staff member's current basic salary, with their role and designation")
def salary_by_role(on: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("payroll:read", "staff:read"))):
    on = on or date.today()
    out = []
    for st in db.scalars(select(Staff).where(Staff.is_archived.is_(False), Staff.employment_status.in_(["active", "on_leave"])).order_by(Staff.employee_id)):
        cur = db.scalar(select(SalaryStructure).where(SalaryStructure.staff_id == st.id, SalaryStructure.is_active.is_(True))
                        .order_by(SalaryStructure.effective_from.desc(), SalaryStructure.id.desc()))
        if not cur:
            continue
        nxt = cur if cur.effective_from > on else None
        now_ss = db.scalar(select(SalaryStructure).where(SalaryStructure.staff_id == st.id, SalaryStructure.is_active.is_(True),
                                                         SalaryStructure.effective_from <= on)
                           .order_by(SalaryStructure.effective_from.desc(), SalaryStructure.id.desc())) or cur
        out.append({"staff_id": st.id, "employee_id": st.employee_id, "name": st.full_name, "designation": st.designation,
                    "department": st.department, "role": _staff_role(db, st), "basic": float(now_ss.basic), "since": now_ss.effective_from.isoformat(),
                    "next_basic": float(nxt.basic) if nxt else None, "next_from": nxt.effective_from.isoformat() if nxt else None})
    return {"can_hike": p.has_role(*HIKE_ROLES), "staff": out}


class HikeIn(BaseModel):
    staff_ids: list[int] = Field(min_length=1, max_length=1000)
    percent: float = Field(gt=0, le=100)
    effective_from: date | None = None  # default: the 1st of next month (the next payroll)
    note: str = Field(default="", max_length=200)


@hr.post("/salary-hike", summary="Give a hike / increment in percent; it applies from the next payroll (HR, headmaster and administrators only)")
def salary_hike(body: HikeIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not p.has_role(*HIKE_ROLES):
        raise HTTPException(403, "Only HR, the headmaster, the administrator, the chairman and directors can give a hike")
    t = date.today()
    eff = body.effective_from or date(t.year + (t.month == 12), t.month % 12 + 1, 1)
    done = []
    for sid in dict.fromkeys(body.staff_ids):
        cur = db.scalar(select(SalaryStructure).where(SalaryStructure.staff_id == sid, SalaryStructure.is_active.is_(True),
                                                      SalaryStructure.effective_from <= eff)
                        .order_by(SalaryStructure.effective_from.desc(), SalaryStructure.id.desc()))
        if not cur:
            continue
        for later in db.scalars(select(SalaryStructure).where(SalaryStructure.staff_id == sid, SalaryStructure.is_active.is_(True),
                                                              SalaryStructure.effective_from >= eff)):
            later.is_active = False  # an earlier planned change for the same date is replaced by this one
        new_basic = (money(cur.basic) * (Decimal("1") + Decimal(str(body.percent)) / 100)).quantize(Decimal("1"))
        db.add(SalaryStructure(staff_id=sid, effective_from=eff, basic=new_basic, allowances=cur.allowances or [],
                               deductions=cur.deductions or [], is_active=True))
        done.append({"staff_id": sid, "old": float(cur.basic), "new": float(new_basic)})
    audit(db, p, "salary_hike", "salary_structures", None, after={"percent": body.percent, "from": eff.isoformat(), "staff": len(done), "note": body.note},
          request=request)
    db.commit()
    return {"effective_from": eff.isoformat(), "updated": len(done), "rows": done}

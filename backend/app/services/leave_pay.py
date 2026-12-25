"""Staff leave and pay.
• Every staff member earns 1 paid (earned) leave a month; unused, it lapses at month end.
• Any other approved leave day is unpaid for the periods a substitute covered: one day's pay = monthly basic ÷ working days
  of that month, shared over the teacher's periods that day. That share goes to the substitute who took each period.
  Periods nobody covered, and staff with no periods (non-teaching), are not cut."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import LeaveRequest, SalaryStructure, Staff, StaffAttendance, SubstituteAssignment, TimetableEntry

EARNED = "earned"
D = Decimal


def month_bounds(y: int, m: int) -> tuple[date, date]:
    return date(y, m, 1), date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)


def earned_taken(db: Session, staff_id: int, y: int, m: int, exclude_id: int | None = None) -> int:
    s, e = month_bounds(y, m)
    q = select(LeaveRequest).where(LeaveRequest.staff_id == staff_id, LeaveRequest.leave_type == EARNED,
                                   LeaveRequest.status.in_(["pending", "approved"]), LeaveRequest.is_archived.is_(False),
                                   LeaveRequest.from_date <= e, LeaveRequest.to_date >= s)
    if exclude_id:
        q = q.where(LeaveRequest.id != exclude_id)
    return len(list(db.scalars(q)))


def check_earned(db: Session, staff_id: int, start: date, end: date, exclude_id: int | None = None):
    from fastapi import HTTPException
    if start != end:
        raise HTTPException(422, "Earned leave is one day. Apply the other days as casual leave.")
    if earned_taken(db, staff_id, start.year, start.month, exclude_id):
        raise HTTPException(409, f"The earned leave for {start:%B %Y} is already used. Apply as casual leave (unpaid for periods a substitute takes).")


def _basic(db: Session, staff_id: int, on: date) -> D:
    ss = db.scalar(select(SalaryStructure).where(SalaryStructure.staff_id == staff_id, SalaryStructure.is_active.is_(True),
                                                 SalaryStructure.effective_from <= on)
                   .order_by(SalaryStructure.effective_from.desc(), SalaryStructure.id.desc()))
    if not ss:  # leave dated before their first salary row: use the earliest salary they have
        ss = db.scalar(select(SalaryStructure).where(SalaryStructure.staff_id == staff_id, SalaryStructure.is_active.is_(True))
                       .order_by(SalaryStructure.effective_from, SalaryStructure.id))
    return D(str(ss.basic)) if ss else D(0)


def _periods_that_day(db: Session, staff_id: int, d: date) -> int:
    from .years import tt_in_year
    return db.scalar(select(func.count(func.distinct(TimetableEntry.period_id))).where(
        TimetableEntry.staff_id == staff_id, TimetableEntry.day_of_week == d.weekday(), TimetableEntry.is_archived.is_(False), tt_in_year())) or 0


def _working_days(db: Session, y: int, m: int, wd: int | None = None) -> int:
    if wd:
        return wd
    from ..routers.academics import working_days
    s, e = month_bounds(y, m)
    return working_days(db, s, e) or 26


def unpaid_leave_days(db: Session, staff_id: int, s: date, e: date) -> list[date]:
    days = []
    for lr in db.scalars(select(LeaveRequest).where(LeaveRequest.staff_id == staff_id, LeaveRequest.status == "approved",
                                                    LeaveRequest.is_archived.is_(False), LeaveRequest.leave_type != EARNED,
                                                    LeaveRequest.from_date <= e, LeaveRequest.to_date >= s)):
        d = max(lr.from_date, s)
        while d <= min(lr.to_date, e):
            if d.weekday() < 6:
                days.append(d)
            d += timedelta(days=1)
    return sorted(set(days))


def _covered(db: Session, absent_id: int, d: date) -> list[SubstituteAssignment]:
    return list(db.scalars(select(SubstituteAssignment).where(SubstituteAssignment.absent_staff_id == absent_id, SubstituteAssignment.on_date == d,
                                                              SubstituteAssignment.is_archived.is_(False),
                                                              SubstituteAssignment.cancel_status != "accepted")))


def period_pay(db: Session, absent_id: int, d: date, wd: int | None = None) -> D:
    """What one covered period of this teacher's leave day is worth (goes to the substitute)."""
    p = _periods_that_day(db, absent_id, d)
    if not p:
        return D(0)
    day = _basic(db, absent_id, d) / _working_days(db, d.year, d.month, wd)
    return (day / p).quantize(D("0.01"))


def month_effect(db: Session, staff_id: int, y: int, m: int, wd: int | None = None) -> dict:
    """For one staff member and month: what is cut for leave (given to substitutes) and what they earn as a substitute."""
    s, e = month_bounds(y, m)
    cut_rows, cut = [], D(0)
    for d in unpaid_leave_days(db, staff_id, s, e):
        cov = _covered(db, staff_id, d)
        per = period_pay(db, staff_id, d, wd)
        amt = per * len(cov)
        cut += amt
        cut_rows.append({"date": d.isoformat(), "periods": _periods_that_day(db, staff_id, d), "covered": len(cov),
                         "per_period": float(per), "cut": float(amt),
                         "to": sorted({(db.get(Staff, c.substitute_staff_id).full_name if db.get(Staff, c.substitute_staff_id) else "") for c in cov})})
    earn_rows, earn = [], D(0)
    for a in db.scalars(select(SubstituteAssignment).where(SubstituteAssignment.substitute_staff_id == staff_id, SubstituteAssignment.on_date.between(s, e),
                                                           SubstituteAssignment.is_archived.is_(False), SubstituteAssignment.cancel_status != "accepted")):
        if a.on_date not in unpaid_leave_days(db, a.absent_staff_id, a.on_date, a.on_date):
            continue  # covering an earned (paid) leave or a plain absence carries no transfer
        per = period_pay(db, a.absent_staff_id, a.on_date, wd)
        earn += per
        ab = db.get(Staff, a.absent_staff_id)
        earn_rows.append({"date": a.on_date.isoformat(), "for": ab.full_name if ab else "", "amount": float(per)})
    return {"month": f"{y}-{m:02d}", "earned_leave_used": earned_taken(db, staff_id, y, m) > 0,
            "unpaid_days": len(cut_rows), "cut": float(cut.quantize(D("0.01"))), "cut_days": cut_rows,
            "substitution_periods": len(earn_rows), "substitution_pay": float(earn.quantize(D("0.01"))), "substitution": earn_rows}


def leave_estimate(db: Session, lr) -> dict | None:
    """For one staff leave request: the pay it moves to substitutes now, and the most it can move if every period is covered."""
    if not lr.staff_id or lr.leave_type == EARNED:
        return {"paid_leave": True, "cut_now": 0.0, "cut_max": 0.0, "days": 0} if lr.staff_id else None
    days, now, most = 0, D(0), D(0)
    d = lr.from_date
    while d <= lr.to_date:
        if d.weekday() < 6:
            days += 1
            p = _periods_that_day(db, lr.staff_id, d)
            if p:
                per = period_pay(db, lr.staff_id, d)
                most += per * p
                if lr.status == "approved":
                    now += per * len(_covered(db, lr.staff_id, d))
        d += timedelta(days=1)
    return {"paid_leave": False, "days": days, "cut_now": float(now.quantize(D("0.01"))), "cut_max": float(most.quantize(D("0.01")))}

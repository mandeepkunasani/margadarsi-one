"""Student & staff attendance, corrections, summaries, absence alerts, leave requests, discipline."""
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..crud import crud_router
from ..db import get_db
from ..deps import (Principal, accessible_student_ids, assert_student_access, audit, current, guardian_for,
                    parent_student_ids, require, staff_for, teacher_section_ids, to_dict)
from ..models import (Attendance, DisciplineRecord, Guardian, LeaveRequest, Section, Staff, StaffAttendance, Student,
                      StudentGuardian, TeacherAssignment)
from ..services.notify import notify

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
STATUSES = {"present", "absent", "late", "half_day", "leave"}


def guardian_user_ids(db: Session, student_id: int) -> list[int]:
    return [uid for uid in db.scalars(select(Guardian.user_id).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                                      .where(StudentGuardian.student_id == student_id, StudentGuardian.verified.is_(True))) if uid]


def can_mark_section(db: Session, p: Principal, section_id: int) -> bool:
    return p.can("attendance:write") or section_id in teacher_section_ids(db, p)


@router.get("/register", summary="Attendance register for a section on a date (teachers: assigned sections only)")
def register(section_id: int, on: date, period_number: int = 0, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.can("attendance:read") or section_id in teacher_section_ids(db, p)):
        raise HTTPException(403, "You are not assigned to this class")
    studs = db.scalars(select(Student).where(Student.section_id == section_id, Student.status == "active",
                                             Student.is_archived.is_(False)).order_by(Student.roll_number, Student.first_name)).all()
    from ..deps import my_half
    half = None if (p.can("attendance:read") or period_number) else my_half(db, staff_for(db, p), section_id)
    if half is not None:
        studs = [s for s in studs if s.id in half]  # each class teacher marks their half of the class
    marks = {a.student_id: a for a in db.scalars(select(Attendance).where(Attendance.section_id == section_id, Attendance.date == on,
                                                                           Attendance.period_number == period_number))}
    approved_leave = {lr.student_id for lr in db.scalars(select(LeaveRequest).where(
        LeaveRequest.status == "approved", LeaveRequest.student_id.in_([s.id for s in studs] or [-1]),
        LeaveRequest.from_date <= on, LeaveRequest.to_date >= on))}
    return {"date": on.isoformat(), "section_id": section_id, "already_marked": bool(marks),
            "rows": [{"student_id": s.id, "name": s.full_name, "roll_number": s.roll_number, "admission_number": s.admission_number,
                      "status": marks[s.id].status if s.id in marks else ("leave" if s.id in approved_leave else None),
                      "remarks": marks[s.id].remarks if s.id in marks else "", "on_leave": s.id in approved_leave} for s in studs]}


class Mark(BaseModel):
    student_id: int
    status: str
    remarks: str = ""


class BulkIn(BaseModel):
    section_id: int
    date: date
    period_number: int = 0
    records: list[Mark] = Field(min_length=1)
    correction_reason: str = ""


@router.post("/mark", summary="Mark (or correct) attendance in bulk; corrections require a reason and are audited")
def mark(body: BulkIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not can_mark_section(db, p, body.section_id):
        raise HTTPException(403, "You are not assigned to this class")
    if body.date > date.today():
        raise HTTPException(422, "Cannot mark attendance for a future date")
    is_privileged = p.can("attendance:write")
    if not is_privileged and body.date < date.today() - timedelta(days=2):
        raise HTTPException(403, "Teachers can edit attendance only for the last 2 days; ask the headmaster for older corrections")
    valid_ids = set(db.scalars(select(Student.id).where(Student.section_id == body.section_id)))
    from ..deps import my_half
    half = None if (p.can("attendance:write") or body.period_number) else my_half(db, staff_for(db, p), body.section_id)
    if half is not None:
        valid_ids &= half
    existing = {a.student_id: a for a in db.scalars(select(Attendance).where(
        Attendance.section_id == body.section_id, Attendance.date == body.date, Attendance.period_number == body.period_number))}
    newly_absent, created, corrected = [], 0, 0
    for r in body.records:
        if r.status not in STATUSES:
            raise HTTPException(422, f"Invalid status {r.status}")
        if r.student_id not in valid_ids:
            raise HTTPException(422, f"Student {r.student_id} is not in this section")
        a = existing.get(r.student_id)
        if a:
            if a.status != r.status or a.remarks != r.remarks:
                if not body.correction_reason.strip():
                    raise HTTPException(422, "A correction reason is required to change saved attendance")
                audit(db, p, "correct", "attendance", a.id, before={"status": a.status}, after={"status": r.status},
                      reason=body.correction_reason, request=request)
                if r.status == "absent" and a.status != "absent":
                    newly_absent.append(r.student_id)
                a.status, a.remarks, a.correction_reason, a.marked_by = r.status, r.remarks, body.correction_reason, p.id
                corrected += 1
        else:
            db.add(Attendance(student_id=r.student_id, section_id=body.section_id, date=body.date, period_number=body.period_number,
                              status=r.status, remarks=r.remarks, marked_by=p.id))
            created += 1
            if r.status == "absent":
                newly_absent.append(r.student_id)
    db.flush()
    if body.period_number == 0:
        for sid in newly_absent:
            s = db.get(Student, sid)
            notify(db, guardian_user_ids(db, sid), f"Absence: {s.first_name} on {body.date.strftime('%d-%m-%Y')}",
                   f"{s.full_name} was marked absent today. Please contact the class teacher if this is unexpected.", "attendance",
                   channels=("whatsapp",), loop=getattr(request.app.state, "loop", None))
    audit(db, p, "mark", "attendance", body.section_id, after={"date": body.date.isoformat(), "created": created, "corrected": corrected},
          request=request)
    db.commit()
    return {"ok": True, "created": created, "corrected": corrected, "absence_alerts": len(newly_absent)}


@router.get("/student/{student_id}", summary="Attendance history + summary for one student")
def student_attendance(student_id: int, start: date | None = None, end: date | None = None, db: Session = Depends(get_db),
                       p: Principal = Depends(current)):
    assert_student_access(db, p, student_id)
    end = end or date.today()
    start = start or end - timedelta(days=60)
    rows = db.scalars(select(Attendance).where(Attendance.student_id == student_id, Attendance.period_number == 0,
                                               Attendance.date.between(start, end)).order_by(Attendance.date.desc())).all()
    c = Counter(r.status for r in rows)
    total = len(rows)
    present_eq = c["present"] + c["late"] + 0.5 * c["half_day"]
    return {"summary": {**c, "total": total, "percentage": round(100 * present_eq / total, 1) if total else None},
            "records": [to_dict(r) for r in rows]}


@router.get("/summary", summary="Monthly summary per section or grade (from actual records)")
def summary(month: str, section_id: int | None = None, grade_id: int | None = None, db: Session = Depends(get_db),
            p: Principal = Depends(current)):
    y, m = map(int, month.split("-"))
    start = date(y, m, 1)
    end = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
    secs = None
    if not p.can("attendance:read"):
        secs = teacher_section_ids(db, p)
        if section_id and section_id not in secs:
            raise HTTPException(403, "Not your class")
        if not secs:
            raise HTTPException(403, "Not allowed")
    stmt = select(Attendance.student_id, Attendance.status, func.count()).where(
        Attendance.period_number == 0, Attendance.date.between(start, end)).group_by(Attendance.student_id, Attendance.status)
    if section_id:
        stmt = stmt.where(Attendance.section_id == section_id)
    elif grade_id:
        stmt = stmt.where(Attendance.section_id.in_(select(Section.id).where(Section.grade_id == grade_id)))
    elif secs is not None:
        stmt = stmt.where(Attendance.section_id.in_(secs))
    per: dict[int, Counter] = {}
    for sid, st, n in db.execute(stmt):
        per.setdefault(sid, Counter())[st] += n
    names = {s.id: s for s in db.scalars(select(Student).where(Student.id.in_(list(per) or [-1])))}
    out = []
    for sid, c in per.items():
        tot = sum(c.values())
        pe = c["present"] + c["late"] + 0.5 * c["half_day"]
        s = names.get(sid)
        out.append({"student_id": sid, "name": s.full_name if s else "", "roll_number": s.roll_number if s else None,
                    **{k: c[k] for k in STATUSES}, "days": tot, "percentage": round(100 * pe / tot, 1) if tot else None})
    out.sort(key=lambda r: (r["roll_number"] or 999, r["name"]))
    return {"month": month, "rows": out}


@router.get("/daily-overview", summary="School-wide attendance for a day, by section")
def daily_overview(on: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("attendance:read"))):
    on = on or date.today()
    rows = db.execute(select(Attendance.section_id, Attendance.status, func.count()).where(Attendance.date == on, Attendance.period_number == 0)
                      .group_by(Attendance.section_id, Attendance.status)).all()
    per: dict[int, Counter] = {}
    for sec, st, n in rows:
        per.setdefault(sec, Counter())[st] += n
    out = []
    for sec in db.scalars(select(Section).where(Section.is_archived.is_(False))):
        c = per.get(sec.id, Counter())
        strength = db.scalar(select(func.count()).select_from(Student).where(Student.section_id == sec.id, Student.status == "active"))
        out.append({"section_id": sec.id, "label": sec.label, "strength": strength, "marked": sum(c.values()),
                    "present": c["present"] + c["late"], "absent": c["absent"], "leave": c["leave"], "half_day": c["half_day"]})
    tot_marked = sum(r["marked"] for r in out)
    tot_present = sum(r["present"] for r in out)
    return {"date": on.isoformat(), "sections": out, "marked": tot_marked, "present": tot_present,
            "percentage": round(100 * tot_present / tot_marked, 1) if tot_marked else None}


# ── staff attendance ──
def _sa_ser(db, a: StaffAttendance):
    st = db.get(Staff, a.staff_id)
    return {"staff_name": st.full_name if st else ""}


staff_att = crud_router(StaffAttendance, "/api/attendance/staff", "staff_attendance", serializer=_sa_ser, default_sort="-date")


class StaffBulkIn(BaseModel):
    date: date
    records: list[dict]


@router.post("/staff/mark", summary="Mark daily staff attendance in bulk")
def staff_mark(body: StaffBulkIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("staff_attendance:write"))):
    n = 0
    for r in body.records:
        if r.get("status") not in STATUSES:
            raise HTTPException(422, "Invalid status")
        a = db.scalar(select(StaffAttendance).where(StaffAttendance.staff_id == r["staff_id"], StaffAttendance.date == body.date))
        if not a:
            a = StaffAttendance(staff_id=r["staff_id"], date=body.date, status=r["status"])
            db.add(a)
        a.status = r["status"]
        a.late = bool(r.get("late"))
        a.early_departure = bool(r.get("early_departure"))
        a.remarks = r.get("remarks", "")
        n += 1
    audit(db, p, "mark", "staff_attendance", None, after={"date": body.date.isoformat(), "count": n}, request=request)
    db.commit()
    return {"ok": True, "count": n}


@router.get("/staff/register")
def staff_register(on: date, db: Session = Depends(get_db), p: Principal = Depends(require("staff_attendance:read"))):
    staff = db.scalars(select(Staff).where(Staff.is_archived.is_(False), Staff.employment_status == "active").order_by(Staff.first_name)).all()
    marks = {a.staff_id: a for a in db.scalars(select(StaffAttendance).where(StaffAttendance.date == on))}
    return [{"staff_id": s.id, "name": s.full_name, "designation": s.designation,
             "status": marks[s.id].status if s.id in marks else None, "late": marks[s.id].late if s.id in marks else False,
             "early_departure": marks[s.id].early_departure if s.id in marks else False} for s in staff]


# ── leave ──
leave_router = APIRouter(prefix="/api/leave", tags=["leave"])


class LeaveIn(BaseModel):
    student_id: int | None = None
    leave_type: str = "casual"
    from_date: date
    to_date: date
    reason: str = Field(min_length=3)


@leave_router.post("", summary="Apply for leave: parents for their child, staff for themselves")
def apply_leave(body: LeaveIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if body.to_date < body.from_date:
        raise HTTPException(422, "To date must be on or after from date")
    lr = LeaveRequest(requester_user_id=p.id, leave_type=body.leave_type, from_date=body.from_date, to_date=body.to_date, reason=body.reason)
    if body.leave_type == "earned" and body.student_id:
        raise HTTPException(422, "Earned leave is for staff")
    if body.student_id:
        if body.student_id not in parent_student_ids(db, p) and not p.can("attendance:write"):
            raise HTTPException(403, "You can request leave only for your own child")
        lr.student_id = body.student_id
    else:
        st = staff_for(db, p)
        if not st:
            raise HTTPException(422, "No staff profile linked to your account")
        lr.staff_id = st.id
        if body.leave_type == "earned":
            from ..services.leave_pay import check_earned
            check_earned(db, st.id, body.from_date, body.to_date)
    db.add(lr)
    db.flush()
    # The headmaster decides; a student's class teacher is told too. Portal notifications only.
    from ..services.gps import staff_with_roles
    who = set(staff_with_roles(db, ["principal"]))
    if lr.student_id:
        s = db.get(Student, lr.student_id)
        sec = db.get(Section, s.section_id) if s and s.section_id else None
        from ..deps import class_teacher_for_student
        ctx = class_teacher_for_student(db, s) if s else None
        ct_ids = {ctx.id} if ctx else set()
        if sec and not sec.class_teacher2_id:
            ct_ids |= set(db.scalars(select(TeacherAssignment.staff_id).where(TeacherAssignment.section_id == sec.id,
                                                                            TeacherAssignment.is_class_teacher.is_(True),
                                                                            TeacherAssignment.is_archived.is_(False))))
        who |= {u for u in db.scalars(select(Staff.user_id).where(Staff.id.in_(ct_ids))) if u}
        title = f"Leave request: {s.full_name if s else 'student'} ({sec.label if sec else ''})"
    else:
        st = db.get(Staff, lr.staff_id)
        title = f"Leave request: {st.full_name if st else 'staff'} ({st.designation if st else ''})"
    who.discard(p.id)
    notify(db, who, title, f"{lr.from_date:%d-%m-%Y} to {lr.to_date:%d-%m-%Y}: {lr.reason[:200]}", "leave", link="/leave", channels=())
    audit(db, p, "create", "leave_requests", lr.id, request=request)
    db.commit()
    return to_dict(lr)


def _leave_ser(db, lr):
    who = ""
    if lr.student_id:
        s = db.get(Student, lr.student_id)
        who = f"{s.full_name} ({s.section.label if s.section else ''})" if s else ""
    elif lr.staff_id:
        st = db.get(Staff, lr.staff_id)
        who = st.full_name if st else ""
    from ..services.leave_pay import leave_estimate
    return {"for_name": who, "kind": "student" if lr.student_id else "staff", "pay": leave_estimate(db, lr)}


@leave_router.get("", summary="Leave requests visible to you")
def list_leave(status: str | None = None, kind: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(LeaveRequest).where(LeaveRequest.is_archived.is_(False))
    if not p.can("leave:read"):
        secs = teacher_section_ids(db, p)
        conds = [LeaveRequest.requester_user_id == p.id]
        if secs:  # class teachers see their students' leave requests
            conds.append(LeaveRequest.student_id.in_(select(Student.id).where(Student.section_id.in_(secs))))
        from sqlalchemy import or_
        stmt = stmt.where(or_(*conds))
    if status:
        stmt = stmt.where(LeaveRequest.status == status)
    if kind == "student":
        stmt = stmt.where(LeaveRequest.student_id.is_not(None))
    elif kind == "staff":
        stmt = stmt.where(LeaveRequest.staff_id.is_not(None))
    return [to_dict(lr, extra=_leave_ser(db, lr)) for lr in db.scalars(stmt.order_by(LeaveRequest.id.desc()).limit(300))]


class DecideIn(BaseModel):
    status: str = Field(pattern=r"^(approved|rejected)$")
    note: str = ""


@leave_router.post("/{leave_id}/decide", summary="Approve or reject leave (headmaster/HR; class teacher for own students)")
def decide(leave_id: int, body: DecideIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    lr = db.get(LeaveRequest, leave_id)
    if not lr:
        raise HTTPException(404, "Not found")
    allowed = p.can("leave:approve")
    if not allowed and lr.student_id:
        s = db.get(Student, lr.student_id)
        allowed = bool(s and s.section_id in teacher_section_ids(db, p))
    if not allowed:
        raise HTTPException(403, "Not allowed to decide this leave")
    if lr.status != "pending":
        raise HTTPException(409, "Already decided")
    lr.status, lr.decided_by, lr.decision_note = body.status, p.id, body.note
    if body.status == "approved" and lr.staff_id:
        d = lr.from_date
        while d <= lr.to_date:
            a = db.scalar(select(StaffAttendance).where(StaffAttendance.staff_id == lr.staff_id, StaffAttendance.date == d))
            if not a:
                db.add(StaffAttendance(staff_id=lr.staff_id, date=d, status="leave", remarks=lr.leave_type))
            d += timedelta(days=1)
    notify(db, [lr.requester_user_id], f"Leave {body.status}", f"Your leave request {lr.from_date:%d-%m-%Y} to {lr.to_date:%d-%m-%Y} was {body.status}. {body.note}",
           "leave", link="/leave", channels=("whatsapp",), loop=getattr(request.app.state, "loop", None))
    audit(db, p, body.status, "leave_requests", lr.id, reason=body.note, request=request)
    db.commit()
    return to_dict(lr)


def _disc_ser(db, d):
    s = db.get(Student, d.student_id)
    return {"student_name": s.full_name if s else ""}


discipline = crud_router(DisciplineRecord, "/api/discipline", "discipline", search=["category", "description"], serializer=_disc_ser,
                         default_sort="-date")



@leave_router.get("/my-pay", summary="Staff: this month's earned leave, pay cut for other leave, and substitution pay")
def my_leave_pay(month: str | None = None, staff_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    from ..services.leave_pay import month_effect
    if staff_id and (p.can("leave:approve") or p.can("payroll:read")):
        st = db.get(Staff, staff_id)
    else:
        st = staff_for(db, p)
    if not st:
        raise HTTPException(404, "No staff profile linked to your account")
    t = date.today()
    y, m = (int(month[:4]), int(month[5:7])) if month else (t.year, t.month)
    return {"staff": st.full_name, **month_effect(db, st.id, y, m)}

"""Role dashboards, portals (teacher / student / parent) and reports — every figure is computed from database records."""
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..services.years import tt_in_year
from ..crud import export_rows
from ..db import get_db
from ..deps import (Principal, assert_student_access, current, parent_student_ids, require, staff_for, student_for,
                    teacher_section_ids, to_dict)
from ..models import (AcademicYear, AdmissionApplication, Assessment, Attendance, AuditLog, Expense, FeeInvoice, Guardian, Homework,
                      HomeworkSubmission, LeaveRequest, LibraryLoan, Mark, Notification, Payment, PayrollItem, PayrollRun, ReportCard,
                      Section, Staff, StaffAttendance, Student, StudentGuardian, Subject, TeacherAssignment, TimetableEntry,
                      TransportAlert, TransportTrip, User, Vehicle, OtherIncome, Refund)
from ..services.fees import money, student_outstanding


def _signed(url):
    from .extras import signed
    return signed(url)

router = APIRouter(prefix="/api/dashboard", tags=["dashboards"])


def _sum(db, stmt) -> float:
    return float(db.scalar(stmt) or 0)


def school_counts(db: Session) -> dict:
    return {
        "students": db.scalar(select(func.count()).select_from(Student).where(Student.status == "active", Student.is_archived.is_(False))),
        "staff": db.scalar(select(func.count()).select_from(Staff).where(Staff.employment_status == "active", Staff.is_archived.is_(False))),
        "teachers": db.scalar(select(func.count()).select_from(Staff).where(Staff.staff_type == "teaching", Staff.employment_status == "active", Staff.is_archived.is_(False))),
        "active_teacher_accounts": db.scalar(select(func.count()).select_from(Staff).join(User, User.id == Staff.user_id).where(
            Staff.staff_type == "teaching", User.status == "active")),
        "parents": db.scalar(select(func.count()).select_from(Guardian).where(Guardian.is_archived.is_(False))),
        "parent_accounts": db.scalar(select(func.count()).select_from(Guardian).where(Guardian.user_id.is_not(None))),
    }


def attendance_today(db: Session, on: date) -> dict:
    rows = dict(db.execute(select(Attendance.status, func.count()).where(Attendance.date == on, Attendance.period_number == 0).group_by(Attendance.status)).all())
    marked = sum(rows.values())
    present = rows.get("present", 0) + rows.get("late", 0) + 0.5 * rows.get("half_day", 0)
    staff_rows = dict(db.execute(select(StaffAttendance.status, func.count()).where(StaffAttendance.date == on).group_by(StaffAttendance.status)).all())
    return {"marked": marked, "present": rows.get("present", 0) + rows.get("late", 0), "absent": rows.get("absent", 0),
            "leave": rows.get("leave", 0), "percentage": round(100 * present / marked, 1) if marked else None,
            "staff_present": staff_rows.get("present", 0) + staff_rows.get("late", 0), "staff_absent": staff_rows.get("absent", 0)}


def finance_snapshot(db: Session, on: date) -> dict:
    m0 = on.replace(day=1)
    return {
        "collected_today": _sum(db, select(func.sum(Payment.amount)).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on == on)),
        "collected_month": _sum(db, select(func.sum(Payment.amount)).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on >= m0)),
        "outstanding": _sum(db, select(func.sum(FeeInvoice.net_amount - FeeInvoice.paid_amount)).where(FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.is_archived.is_(False))),
        "overdue": _sum(db, select(func.sum(FeeInvoice.net_amount - FeeInvoice.paid_amount)).where(FeeInvoice.status.in_(["unpaid", "partial"]), FeeInvoice.due_date < on, FeeInvoice.is_archived.is_(False))),
        "expenses_month": _sum(db, select(func.sum(Expense.amount)).where(Expense.date >= m0, Expense.is_archived.is_(False))),
        "payroll_month": _sum(db, select(func.sum(PayrollRun.total_net)).where(PayrollRun.year == on.year, PayrollRun.month == on.month)),
        "pending_online": db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "pending")),
        **_year_totals(db, on),
    }


def _year_totals(db: Session, on: date) -> dict:
    """Current academic year's collected, spent and surplus, matching the finance summary. Uses the year's own dates
    (Academic years page); without one, June to May around today."""
    from ..models import AcademicYear
    cur = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if cur and cur.start_date and cur.end_date:
        y0, on = cur.start_date, cur.end_date
    else:
        y0 = date(on.year if on.month >= 6 else on.year - 1, 6, 1)
    collected = _sum(db, select(func.sum(Payment.amount)).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(y0, on)))
    other = _sum(db, select(func.sum(OtherIncome.amount)).where(OtherIncome.date.between(y0, on), OtherIncome.is_archived.is_(False)))
    from ..services.fees import paid_salaries_by_month
    salaries = round(sum(v for _, v in paid_salaries_by_month(db, y0, on)), 2)
    expenses = _sum(db, select(func.sum(Expense.amount)).where(Expense.date.between(y0, on), Expense.is_archived.is_(False)))
    refunds = _sum(db, select(func.sum(Refund.amount)).where(Refund.status == "paid", Refund.processed_on.between(y0, on)))
    spent = round(salaries + expenses + refunds, 2)
    return {"year_start": y0.isoformat(), "collected_year": round(collected + other, 2), "spent_year": spent,
            "salaries_year": salaries, "surplus_year": round(collected + other - spent, 2)}


def monthly_series(db: Session, months: int = 6) -> list[dict]:
    from ..services.fees import paid_salaries_by_month
    out, today = [], date.today()
    y, m = today.year, today.month
    for _ in range(months):
        s = date(y, m, 1)
        e = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
        out.append({"month": s.strftime("%b %Y"),
                    "revenue": _sum(db, select(func.sum(Payment.amount)).where(Payment.status.in_(["success", "refunded"]), Payment.paid_on.between(s, e))),
                    "expenses": _sum(db, select(func.sum(Expense.amount)).where(Expense.date.between(s, e), Expense.is_archived.is_(False))),
                    "payroll": round(sum(v for _, v in paid_salaries_by_month(db, s, e)), 2)})
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def enrolment_by_grade(db: Session) -> list[dict]:
    rows = db.execute(select(Section.grade_id, func.count(Student.id)).join(Student, Student.section_id == Section.id)
                      .where(Student.status == "active").group_by(Section.grade_id)).all()
    from ..models import Grade
    gs = {g.id: g for g in db.scalars(select(Grade))}
    return [{"grade": gs[g].name, "order": gs[g].order, "students": n} for g, n in sorted(rows, key=lambda r: gs[r[0]].order)]


def transport_snapshot(db: Session) -> dict:
    return {"vehicles": db.scalar(select(func.count()).select_from(Vehicle).where(Vehicle.is_archived.is_(False))),
            "active_trips": db.scalar(select(func.count()).select_from(TransportTrip).where(TransportTrip.status == "started")),
            "in_maintenance": db.scalar(select(func.count()).select_from(Vehicle).where(Vehicle.status == "maintenance")),
            "open_alerts": db.scalar(select(func.count()).select_from(TransportAlert).where(TransportAlert.status == "open")),
            "critical_alerts": [to_dict(a) for a in db.scalars(select(TransportAlert).where(TransportAlert.status == "open",
                                                                                            TransportAlert.severity.in_(["critical", "high"])).order_by(TransportAlert.id.desc()).limit(5))]}


def latest_exam_performance(db: Session) -> dict | None:
    a = db.scalar(select(Assessment).where(Assessment.status == "published").order_by(Assessment.id.desc()))
    if not a:
        return None
    cards = db.scalars(select(ReportCard).where(ReportCard.assessment_id == a.id)).all()
    if not cards:
        return None
    return {"exam": a.name, "students": len(cards), "average_percent": round(sum(c.percentage for c in cards) / len(cards), 1),
            "pass_percent": round(100 * sum(1 for c in cards if c.result == "pass") / len(cards), 1)}


@router.get("/admin", summary="Super Administrator dashboard")
def admin_dash(db: Session = Depends(get_db), p: Principal = Depends(require("users:read", "settings:read"))):
    today = date.today()
    return {"counts": school_counts(db), "attendance": attendance_today(db, today), "finance": finance_snapshot(db, today),
            "transport": transport_snapshot(db),
            "admissions": dict(db.execute(select(AdmissionApplication.status, func.count()).group_by(AdmissionApplication.status)).all()),
            "pending_approvals": db.scalar(select(func.count()).select_from(User).where(User.status == "pending")),
            "recent_activity": [to_dict(a) for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(12))],
            "users_by_status": dict(db.execute(select(User.status, func.count()).group_by(User.status)).all())}


@router.get("/director", summary="Founder / Director executive dashboard")
def director_dash(db: Session = Depends(get_db), p: Principal = Depends(require("reports:read"))):
    today = date.today()
    y = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    new_adm = db.scalar(select(func.count()).select_from(Student).where(Student.admission_date >= (y.start_date if y else today.replace(month=6, day=1))))
    # teacher indicators: attendance-marking coverage and homework set in the last 30 days
    teachers = []
    since = today - timedelta(days=30)
    for st in db.scalars(select(Staff).where(Staff.staff_type == "teaching", Staff.employment_status == "active")):
        hw = db.scalar(select(func.count()).select_from(Homework).where(Homework.staff_id == st.id, Homework.assigned_date >= since))
        periods = db.scalar(select(func.count()).select_from(TimetableEntry).where(TimetableEntry.staff_id == st.id, TimetableEntry.is_archived.is_(False), tt_in_year()))
        absent = db.scalar(select(func.count()).select_from(StaffAttendance).where(StaffAttendance.staff_id == st.id, StaffAttendance.date >= since,
                                                                                    StaffAttendance.status == "absent"))
        teachers.append({"name": st.full_name, "homework_30d": hw, "periods_per_week": periods, "absent_days_30d": absent})
    from ..models import SchoolNotice
    return {"counts": school_counts(db), "new_admissions": new_adm, "enrolment": enrolment_by_grade(db),
            "attendance": attendance_today(db, today), "finance": finance_snapshot(db, today), "monthly": monthly_series(db, 6),
            "academics": latest_exam_performance(db), "teachers": teachers, "transport": transport_snapshot(db),
            "announcements": [to_dict(n, exclude={"read_by"}) for n in db.scalars(select(SchoolNotice).where(SchoolNotice.is_archived.is_(False)).order_by(SchoolNotice.id.desc()).limit(5))],
            "alerts": _critical_alerts(db, today)}


def _critical_alerts(db: Session, today: date) -> list[str]:
    out = []
    a = attendance_today(db, today)
    if a["percentage"] is not None and a["percentage"] < 80:
        out.append(f"Low attendance today: {a['percentage']}%")
    sections = db.scalar(select(func.count()).select_from(Section).where(Section.is_archived.is_(False)))
    marked = db.scalar(select(func.count(func.distinct(Attendance.section_id))).where(Attendance.date == today))
    if today.weekday() < 6 and sections and marked < sections:
        out.append(f"Attendance not yet marked for {sections - marked} section(s) today")
    for t in db.scalars(select(TransportAlert).where(TransportAlert.status == "open", TransportAlert.severity.in_(["critical", "high"])).limit(5)):
        out.append(f"Transport {t.kind}: {t.message}")
    from ..routers.transport import compliance
    try:
        for c in compliance(15, db=db, p=None):  # type: ignore[arg-type]
            if c["overdue"]:
                out.append(f"{c['item']} expired for {c['bus_code']} ({c['date']})")
    except Exception:
        pass
    pending = db.scalar(select(func.count()).select_from(LeaveRequest).where(LeaveRequest.status == "pending"))
    if pending:
        out.append(f"{pending} leave request(s) awaiting decision")
    return out


@router.get("/principal", summary="Headmaster dashboard")
def principal_dash(db: Session = Depends(get_db), p: Principal = Depends(require("academics:read"))):
    today = date.today()
    from ..routers.attendance import daily_overview
    from ..models import DisciplineRecord, MarkCorrectionRequest
    return {"counts": school_counts(db), "attendance": daily_overview(on=today, db=db, p=p), "academics": latest_exam_performance(db),
            "exams_pending_approval": [to_dict(a) for a in db.scalars(select(Assessment).where(Assessment.status == "marks_entry"))],
            "corrections_pending": db.scalar(select(func.count()).select_from(MarkCorrectionRequest).where(MarkCorrectionRequest.status == "pending")),
            "leave_pending": db.scalar(select(func.count()).select_from(LeaveRequest).where(LeaveRequest.status == "pending")),
            "homework_last_7d": db.scalar(select(func.count()).select_from(Homework).where(Homework.assigned_date >= today - timedelta(days=7))),
            "discipline_30d": db.scalar(select(func.count()).select_from(DisciplineRecord).where(DisciplineRecord.date >= today - timedelta(days=30))),
            "alerts": _critical_alerts(db, today)}


@router.get("/accounts", summary="Accounts dashboard")
def accounts_dash(db: Session = Depends(get_db), p: Principal = Depends(require("fees:read"))):
    today = date.today()
    recent = db.scalars(select(Payment).where(Payment.status == "success").order_by(Payment.id.desc()).limit(10)).all()
    names = {s.id: s.full_name for s in db.scalars(select(Student).where(Student.id.in_({x.student_id for x in recent} or {-1})))}
    by_method = dict(db.execute(select(Payment.method, func.sum(Payment.amount)).where(Payment.status.in_(["success", "refunded"]),
                                                                                       Payment.paid_on >= today.replace(day=1)).group_by(Payment.method)).all())
    return {"finance": finance_snapshot(db, today), "monthly": monthly_series(db, 6),
            "by_method_month": {k: float(v) for k, v in by_method.items()},
            "invoice_status": dict(db.execute(select(FeeInvoice.status, func.count()).where(FeeInvoice.is_archived.is_(False)).group_by(FeeInvoice.status)).all()),
            "recent_payments": [to_dict(x, extra={"student_name": names.get(x.student_id, "")}) for x in recent],
            "unreconciled": db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "success", Payment.reconciled.is_(False)))}


@router.get("/transport", summary="Transport manager dashboard")
def transport_dash(db: Session = Depends(get_db), p: Principal = Depends(require("transport:read"))):
    from ..routers.transport import compliance
    today = date.today()
    trips = dict(db.execute(select(TransportTrip.status, func.count()).where(TransportTrip.trip_date == today).group_by(TransportTrip.status)).all())
    return {"snapshot": transport_snapshot(db), "trips_today": trips, "compliance": compliance(30, db=db, p=p)}


@router.get("/admissions")
def admissions_dash(db: Session = Depends(get_db), p: Principal = Depends(require("admissions:read"))):
    return {"by_status": dict(db.execute(select(AdmissionApplication.status, func.count()).group_by(AdmissionApplication.status)).all()),
            "recent": [to_dict(a) for a in db.scalars(select(AdmissionApplication).order_by(AdmissionApplication.id.desc()).limit(10))],
            "enrolment": enrolment_by_grade(db)}


# ───────────── Teacher portal ─────────────
@router.get("/teacher", summary="Teacher dashboard: own classes, today's periods, pending work")
def teacher_dash(db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    if not st:
        raise HTTPException(404, "No staff profile is linked to this account. Ask the office to link it.")
    today = date.today()
    assigns = db.scalars(select(TeacherAssignment).where(TeacherAssignment.staff_id == st.id, TeacherAssignment.is_archived.is_(False))).all()
    classes = []
    for a in assigns:
        sec, sub = db.get(Section, a.section_id), db.get(Subject, a.subject_id) if a.subject_id else None
        strength = db.scalar(select(func.count()).select_from(Student).where(Student.section_id == sec.id, Student.status == "active"))
        marked = db.scalar(select(func.count()).select_from(Attendance).where(Attendance.section_id == sec.id, Attendance.date == today, Attendance.period_number == 0))
        classes.append({"assignment_id": a.id, "section_id": sec.id, "section": sec.label, "subject_id": a.subject_id,
                        "subject": sub.name if sub else "Class teacher", "is_class_teacher": a.is_class_teacher, "strength": strength,
                        "attendance_marked_today": marked > 0})
    from ..routers.academics import _tt_ser
    todays = [to_dict(e, extra=_tt_ser(db, e)) for e in db.scalars(select(TimetableEntry).where(
        TimetableEntry.staff_id == st.id, TimetableEntry.day_of_week == today.weekday(), TimetableEntry.is_archived.is_(False), tt_in_year()))]
    todays.sort(key=lambda e: e["period_number"] or 0)
    hw = db.scalars(select(Homework).where(Homework.staff_id == st.id).order_by(Homework.id.desc()).limit(10)).all()
    to_review = db.scalar(select(func.count()).select_from(HomeworkSubmission).join(Homework, Homework.id == HomeworkSubmission.homework_id)
                          .where(Homework.staff_id == st.id, HomeworkSubmission.status == "submitted"))
    return {"staff": to_dict(st, exclude={"bank_account_masked"}, extra={"full_name": st.full_name}), "classes": classes, "today": todays,
            "periods_per_week": db.scalar(select(func.count()).select_from(TimetableEntry).where(TimetableEntry.staff_id == st.id, TimetableEntry.is_archived.is_(False), tt_in_year())),
            "recent_homework": [to_dict(h) for h in hw], "submissions_to_review": to_review,
            "exams_open": [to_dict(a) for a in db.scalars(select(Assessment).where(Assessment.status.in_(["scheduled", "marks_entry", "draft"])))],
            "my_leave": [to_dict(l) for l in db.scalars(select(LeaveRequest).where(LeaveRequest.staff_id == st.id).order_by(LeaveRequest.id.desc()).limit(5))]}


@router.get("/teacher/students", summary="Students in the teacher's assigned sections")
def teacher_students(section_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.can("students:read") or section_id in teacher_section_ids(db, p)):
        raise HTTPException(403, "Not your class")
    from ..deps import my_half
    half = None if p.can("students:read") else my_half(db, staff_for(db, p), section_id)
    out = []
    for s in db.scalars(select(Student).where(Student.section_id == section_id, Student.status == "active").order_by(Student.roll_number, Student.first_name)):
        if half is not None and s.id not in half:
            continue  # two class teachers: each sees their half of the class
        att = Counter(db.scalars(select(Attendance.status).where(Attendance.student_id == s.id, Attendance.period_number == 0)))
        tot = sum(att.values())
        last = db.scalar(select(ReportCard).where(ReportCard.student_id == s.id).order_by(ReportCard.id.desc()))
        out.append({"id": s.id, "name": s.full_name, "roll_number": s.roll_number, "admission_number": s.admission_number, "gender": s.gender,
                    "attendance_percent": round(100 * (att["present"] + att["late"] + 0.5 * att["half_day"]) / tot, 1) if tot else None,
                    "last_exam_percent": last.percentage if last else None})
    return out


# ───────────── Student & parent portals ─────────────
def child_overview(db: Session, s: Student, viewer: Principal) -> dict:
    today = date.today()
    att = Counter(db.scalars(select(Attendance.status).where(Attendance.student_id == s.id, Attendance.period_number == 0,
                                                             Attendance.date >= today - timedelta(days=90))))
    tot = sum(att.values())
    today_att = db.scalar(select(Attendance.status).where(Attendance.student_id == s.id, Attendance.date == today, Attendance.period_number == 0))
    cards = db.scalars(select(ReportCard).where(ReportCard.student_id == s.id, ReportCard.is_published.is_(True)).order_by(ReportCard.id)).all()
    exams = {a.id: a.name for a in db.scalars(select(Assessment).where(Assessment.id.in_([c.assessment_id for c in cards] or [-1])))}
    hw_due = db.scalars(select(Homework).where(Homework.section_id == s.section_id, Homework.due_date >= today).order_by(Homework.due_date).limit(5)).all() if s.section_id else []
    subs = {x.homework_id for x in db.scalars(select(HomeworkSubmission).where(HomeworkSubmission.student_id == s.id))}
    loans = db.scalars(select(LibraryLoan).where(LibraryLoan.student_id == s.id, LibraryLoan.status == "issued")).all()
    show_fees = viewer.has_role("parent") or viewer.has_role("student") or viewer.can("fees:read")
    from ..models import Book
    return {
        "student": to_dict(s, exclude={"medical_notes"}, extra={"full_name": s.full_name, "section_label": s.section.label if s.section else "",
                                                                       "photo_url": _signed(s.photo_url)}),
        "attendance": {"last_90_days": dict(att), "days": tot, "today": today_att,
                       "percentage": round(100 * (att["present"] + att["late"] + 0.5 * att["half_day"]) / tot, 1) if tot else None},
        "results": [{"id": c.id, "exam": exams.get(c.assessment_id, ""), "percentage": c.percentage, "grade": c.overall_grade,
                     "result": c.result, "rank": c.rank} for c in cards],
        "homework_due": [{"id": h.id, "title": h.title, "due_date": h.due_date.isoformat(), "submitted": h.id in subs} for h in hw_due],
        "fees": {"outstanding": float(student_outstanding(db, s.id))} if show_fees else None,
        "library": [{"title": db.get(Book, l.book_id).title, "due_date": l.due_date.isoformat(), "overdue": l.due_date < today} for l in loans],
    }


@router.get("/student", summary="Student dashboard (own records only)")
def student_dash(db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = student_for(db, p)
    if not s:
        raise HTTPException(404, "No student profile linked")
    return child_overview(db, s, p)


@router.get("/parent", summary="Parent dashboard: verified children only")
def parent_dash(db: Session = Depends(get_db), p: Principal = Depends(current)):
    ids = parent_student_ids(db, p)
    kids = db.scalars(select(Student).where(Student.id.in_(ids or [-1])).order_by(Student.first_name)).all()
    return {"children": [{"id": k.id, "name": k.full_name, "section_label": k.section.label if k.section else "", "photo_url": _signed(k.photo_url)} for k in kids]}


@router.get("/child/{student_id}", summary="One child's overview (parent of that child, the student, or staff)")
def child(student_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    assert_student_access(db, p, student_id)
    s = db.get(Student, student_id)
    if not s:
        raise HTTPException(404, "Not found")
    return child_overview(db, s, p)


# ───────────── Reports ─────────────
reports = APIRouter(prefix="/api/reports", tags=["reports"])


@reports.get("/strength", summary="Student strength by grade/section and gender")
def strength(academic_year_id: int | None = None, fmt: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("reports:read", "students:read"))):
    stmt = select(Section)
    if academic_year_id:
        stmt = stmt.where(Section.academic_year_id == academic_year_id)
    rows = []
    for sec in db.scalars(stmt):
        g = Counter(db.scalars(select(Student.gender).where(Student.section_id == sec.id, Student.status == "active")))
        rows.append({"section": sec.label, "order": sec.grade.order, "boys": g.get("Male", 0) + g.get("M", 0), "girls": g.get("Female", 0) + g.get("F", 0),
                     "total": sum(g.values()), "capacity": sec.capacity})
    rows.sort(key=lambda r: (r["order"], r["section"]))
    for r in rows:
        r.pop("order")
    if fmt:
        return export_rows(rows, ["section", "boys", "girls", "total", "capacity"], "student_strength", fmt)
    return rows


@reports.get("/attendance", summary="Attendance report by section over a date range")
def attendance_report(start: date, end: date, section_id: int | None = None, fmt: str | None = None, db: Session = Depends(get_db),
                      p: Principal = Depends(require("reports:read", "attendance:read"))):
    stmt = select(Attendance.student_id, Attendance.status, func.count()).where(Attendance.date.between(start, end), Attendance.period_number == 0)
    if section_id:
        stmt = stmt.where(Attendance.section_id == section_id)
    per: dict[int, Counter] = {}
    for sid, st, n in db.execute(stmt.group_by(Attendance.student_id, Attendance.status)):
        per.setdefault(sid, Counter())[st] += n
    rows = []
    for sid, c in per.items():
        s = db.get(Student, sid)
        tot = sum(c.values())
        rows.append({"admission_number": s.admission_number, "name": s.full_name, "section": s.section.label if s.section else "",
                     "present": c["present"], "late": c["late"], "half_day": c["half_day"], "absent": c["absent"], "leave": c["leave"],
                     "days": tot, "percentage": round(100 * (c["present"] + c["late"] + 0.5 * c["half_day"]) / tot, 1) if tot else 0})
    rows.sort(key=lambda r: (r["section"], r["name"]))
    if fmt:
        return export_rows(rows, list(rows[0].keys()) if rows else ["name"], "attendance_report", fmt)
    return rows


@reports.get("/exam-results", summary="Exam results by student")
def exam_results(assessment_id: int, section_id: int | None = None, fmt: str | None = None, db: Session = Depends(get_db),
                 p: Principal = Depends(require("reports:read", "exams:read"))):
    stmt = select(ReportCard).where(ReportCard.assessment_id == assessment_id)
    if section_id:
        stmt = stmt.where(ReportCard.student_id.in_(select(Student.id).where(Student.section_id == section_id)))
    rows = []
    for rc in db.scalars(stmt):
        s = db.get(Student, rc.student_id)
        r = {"admission_number": s.admission_number, "name": s.full_name, "section": s.section.label if s.section else ""}
        for sub in rc.subjects:
            r[sub["subject"]] = "AB" if sub.get("absent") else sub["obtained"]
        r.update({"total": rc.total_obtained, "max": rc.total_max, "percentage": rc.percentage, "grade": rc.overall_grade, "result": rc.result, "rank": rc.rank})
        rows.append(r)
    rows.sort(key=lambda r: (r["section"], -r["percentage"]))
    if fmt:
        heads = list(dict.fromkeys(k for r in rows for k in r)) or ["name"]
        return export_rows(rows, heads, "exam_results", fmt)
    return rows


@reports.get("/teacher-workload")
def teacher_workload(fmt: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("reports:read"))):
    from ..routers.academics import workload
    rows = workload(db=db, p=p)
    if fmt:
        return export_rows(rows, ["name", "periods_per_week", "sections", "subjects"], "teacher_workload", fmt)
    return rows


@reports.get("/payroll", summary="Payroll summary by month")
def payroll_report(year: int, fmt: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("payroll:read", "reports:read"))):
    rows = [{"month": f"{r.year}-{r.month:02d}", "status": r.status, "gross": float(r.total_gross), "net": float(r.total_net),
             "staff": db.scalar(select(func.count()).select_from(PayrollItem).where(PayrollItem.run_id == r.id))}
            for r in db.scalars(select(PayrollRun).where(PayrollRun.year == year).order_by(PayrollRun.month))]
    if fmt:
        return export_rows(rows, ["month", "status", "staff", "gross", "net"], "payroll_summary", fmt)
    return rows

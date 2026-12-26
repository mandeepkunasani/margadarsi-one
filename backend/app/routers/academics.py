"""Academic years, grades, sections, subjects, assignments, periods, timetable (with conflict detection), calendar."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from ..services.years import tt_in_year, tt_same_year_as
from ..crud import crud_router
from ..db import get_db
from ..deps import Principal, audit, current, require, staff_for, to_dict
from ..models import (AcademicYear, CalendarEvent, Grade, Period, Section, Staff, Subject, TeacherAssignment,
                      TimetableEntry)

router = APIRouter(prefix="/api/academics", tags=["academics"])


def _year_save(db, p, obj, data, is_new):
    if obj.end_date and obj.start_date and obj.end_date <= obj.start_date:
        raise HTTPException(422, "End date must be after start date")
    if data.get("is_current"):
        for y in db.scalars(select(AcademicYear).where(AcademicYear.is_current.is_(True))):
            if y is not obj:
                y.is_current = False


def _section_ser(db, s: Section):
    t = db.get(Staff, s.class_teacher_id) if s.class_teacher_id else None
    y = db.get(AcademicYear, s.academic_year_id) if s.academic_year_id else None
    t2 = db.get(Staff, s.class_teacher2_id) if s.class_teacher2_id else None
    return {"label": s.label, "grade_name": s.grade.name if s.grade else "", "class_teacher_name": t.full_name if t else "",
            "class_teacher2_name": t2.full_name if t2 else "", "year_name": y.name if y else ""}


def _assign_ser(db, a: TeacherAssignment):
    st, sec, sub = db.get(Staff, a.staff_id), db.get(Section, a.section_id), db.get(Subject, a.subject_id) if a.subject_id else None
    return {"staff_name": st.full_name if st else "", "section_label": sec.label if sec else "", "subject_name": sub.name if sub else "Class teacher"}


def _assign_save(db, p, obj: TeacherAssignment, data, is_new):
    if obj.is_class_teacher:
        sec = db.get(Section, obj.section_id)
        if sec:
            sec.class_teacher_id = obj.staff_id


def conflicts_for(db: Session, e: TimetableEntry) -> list[str]:
    out = []
    same_slot = and_(TimetableEntry.day_of_week == e.day_of_week, TimetableEntry.period_id == e.period_id,
                     TimetableEntry.is_archived.is_(False), TimetableEntry.id != (e.id or 0), tt_same_year_as(e.section_id))
    t = db.scalar(select(TimetableEntry).where(same_slot, TimetableEntry.staff_id == e.staff_id))
    # Assembly is one common period for the whole school, so the same teacher
    # (the headmaster) may hold it for every section at once.
    subj = db.get(Subject, e.subject_id) if e.subject_id else None
    if t and subj is not None and subj.code == "ASM" and t.subject_id == e.subject_id:
        t = None
    if t:
        sec = db.get(Section, t.section_id)
        out.append(f"Teacher already teaches {sec.label if sec else 'another class'} in this period")
    if e.room:
        r = db.scalar(select(TimetableEntry).where(same_slot, TimetableEntry.room == e.room))
        if r:
            out.append(f"Room {e.room} already in use in this period")
    s = db.scalar(select(TimetableEntry).where(same_slot, TimetableEntry.section_id == e.section_id))
    if s:
        out.append("This class already has a subject in this period")
    return out


def _tt_save(db, p, obj: TimetableEntry, data, is_new):
    from ..services.iit_scope import is_iit_section, only_iit
    if only_iit(p) and not is_iit_section(db, obj.section_id):
        raise HTTPException(403, "The IIT admin edits only IIT sections' timetables")
    if not 0 <= obj.day_of_week <= 5:
        raise HTTPException(422, "day_of_week must be 0 (Mon) to 5 (Sat)")
    probs = conflicts_for(db, obj)
    if probs:
        raise HTTPException(409, "; ".join(probs))


def _tt_ser(db, e: TimetableEntry):
    sub, st, per, sec = db.get(Subject, e.subject_id), db.get(Staff, e.staff_id), db.get(Period, e.period_id), db.get(Section, e.section_id)
    return {"subject_name": sub.name if sub else "", "staff_name": st.full_name if st else "", "section_label": sec.label if sec else "",
            "period_number": per.number if per else None,
            "time": f"{per.start_time.strftime('%H:%M')}-{per.end_time.strftime('%H:%M')}" if per else ""}


def _iit_tt_scope(db, p, stmt):
    from ..services.iit_scope import iit_section_ids_q, only_iit
    return stmt.where(TimetableEntry.section_id.in_(iit_section_ids_q())) if only_iit(p) else stmt


def _iit_sec_scope(db, p, stmt):
    from ..services.iit_scope import iit_section_ids_q, only_iit
    return stmt.where(Section.id.in_(iit_section_ids_q())) if only_iit(p) else stmt


years = crud_router(AcademicYear, "/api/academics/years", "academics", search=["name"], before_save=_year_save, default_sort="-start_date")
grades = crud_router(Grade, "/api/academics/grades", "academics", search=["name"], default_sort="order")
sections = crud_router(Section, "/api/academics/sections", "academics", search=["name", "room"], serializer=_section_ser, scope=_iit_sec_scope, default_sort="grade_id")
subjects = crud_router(Subject, "/api/academics/subjects", "academics", search=["name", "code"], default_sort="name")
def year_of_section(model):
    """Filter rows by the academic year of their section ('current' = the current year)."""
    def f(stmt, val):
        if val == "current":
            yid = select(AcademicYear.id).where(AcademicYear.is_current.is_(True)).limit(1).scalar_subquery()
        elif str(val).isdigit():
            yid = int(val)
        else:
            raise HTTPException(422, "Invalid academic year")
        return stmt.where(model.section_id.in_(select(Section.id).where(Section.academic_year_id == yid)))
    return f


assignments = crud_router(TeacherAssignment, "/api/academics/teacher-assignments", "academics", serializer=_assign_ser, before_save=_assign_save,
                          extra_filters={"academic_year_id": year_of_section(TeacherAssignment)})
periods = crud_router(Period, "/api/academics/periods", "timetable", default_sort="number")
timetable = crud_router(TimetableEntry, "/api/academics/timetable", "timetable", serializer=_tt_ser, before_save=_tt_save, scope=_iit_tt_scope,
                        default_sort="day_of_week", extra_filters={"academic_year_id": year_of_section(TimetableEntry)})
events = crud_router(CalendarEvent, "/api/academics/events", "events", search=["title"], default_sort="start_date")


@router.post("/years/{year_id}/close", summary="Close an academic year (locks it; promote students first)")
def close_year(year_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("academics:write"))):
    y = db.get(AcademicYear, year_id)
    if not y:
        raise HTTPException(404, "Not found")
    y.status, y.is_current = "closed", False
    audit(db, p, "close", "academic_years", y.id, request=request)
    db.commit()
    return to_dict(y)


@router.get("/current", summary="Current academic year, grades and sections (any signed-in user)")
def current_structure(db: Session = Depends(get_db), p: Principal = Depends(current)):
    y = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    gs = db.scalars(select(Grade).where(Grade.is_archived.is_(False)).order_by(Grade.order)).all()
    secs = db.scalars(select(Section).where(Section.academic_year_id == (y.id if y else -1), Section.is_archived.is_(False))).all()
    subs = db.scalars(select(Subject).where(Subject.is_archived.is_(False)).order_by(Subject.name)).all()
    years = db.scalars(select(AcademicYear).where(AcademicYear.is_archived.is_(False)).order_by(AcademicYear.start_date.desc())).all()
    return {"year": to_dict(y) if y else None,
            "years": [{"id": x.id, "name": x.name, "start_date": x.start_date.isoformat() if x.start_date else None,
                       "end_date": x.end_date.isoformat() if x.end_date else None, "is_current": x.is_current, "status": x.status} for x in years],
            "grades": [to_dict(g) for g in gs],
            "sections": [to_dict(s, extra={"label": s.label}) for s in sorted(secs, key=lambda s: (s.grade.order, s.name))],
            "subjects": [to_dict(s) for s in subs]}


@router.get("/timetable-grid", summary="Weekly timetable for a section or a teacher")
def grid(section_id: int | None = None, staff_id: int | None = None, mine: bool = False, year_id: int | None = None,
         week_of: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if mine:
        st = staff_for(db, p)
        if not st:
            raise HTTPException(404, "No staff profile linked to your account")
        staff_id = st.id
    elif not (p.can("timetable:read") or p.has_role("teacher", "student", "parent")):
        raise HTTPException(403, "Not allowed")
    from ..services.iit_scope import is_iit_section, is_iit_staff, only_iit
    if only_iit(p) and not mine and ((section_id and not is_iit_section(db, section_id)) or (staff_id and not is_iit_staff(db.get(Staff, staff_id)))):
        raise HTTPException(403, "The IIT admin sees only IIT sections and IIT faculty")
    stmt = select(TimetableEntry).where(TimetableEntry.is_archived.is_(False))
    if section_id:
        stmt = stmt.where(TimetableEntry.section_id == section_id)
    elif staff_id:
        stmt = stmt.where(TimetableEntry.staff_id == staff_id, tt_in_year(year_id))  # a teacher's week in one academic year
    else:
        raise HTTPException(422, "section_id, staff_id or mine is required")
    periods_ = db.scalars(select(Period).where(Period.is_archived.is_(False)).order_by(Period.number)).all()
    out = {"periods": [to_dict(x) for x in periods_],
           "entries": [to_dict(e, extra=_tt_ser(db, e)) for e in db.scalars(stmt)]}
    if week_of:
        out.update(_week_subs(db, week_of, section_id=section_id, staff_id=staff_id))
    return out


def _week_subs(db: Session, on: date, section_id: int | None = None, staff_id: int | None = None) -> dict:
    """Substitutions in the week (Mon–Sat) of a date: periods a teacher takes for someone away, and their own periods someone else takes."""
    from ..models import SubstituteAssignment
    mon = on - timedelta(days=on.weekday())
    dates = [mon + timedelta(days=i) for i in range(6)]
    stmt = select(SubstituteAssignment).where(SubstituteAssignment.on_date.between(dates[0], dates[-1]), SubstituteAssignment.is_archived.is_(False),
                                              SubstituteAssignment.cancel_status != "accepted")
    rows = []
    def nm(sid):
        st = db.get(Staff, sid) if sid else None
        return st.full_name if st else ""
    def lab(secid):
        sec = db.get(Section, secid) if secid else None
        return sec.label if sec else ""
    def sub(sid):
        x = db.get(Subject, sid) if sid else None
        return x.name if x else ""
    if staff_id:
        for a in db.scalars(stmt.where(SubstituteAssignment.substitute_staff_id == staff_id)):
            rows.append({"date": a.on_date.isoformat(), "day_of_week": a.on_date.weekday(), "period_id": a.period_id, "kind": "taking",
                         "section_label": lab(a.section_id), "subject_name": sub(a.subject_id), "other": nm(a.absent_staff_id)})
        for a in db.scalars(stmt.where(SubstituteAssignment.absent_staff_id == staff_id)):
            rows.append({"date": a.on_date.isoformat(), "day_of_week": a.on_date.weekday(), "period_id": a.period_id, "kind": "covered",
                         "section_label": lab(a.section_id), "subject_name": sub(a.subject_id), "other": nm(a.substitute_staff_id)})
    elif section_id:
        for a in db.scalars(stmt.where(SubstituteAssignment.section_id == section_id)):
            rows.append({"date": a.on_date.isoformat(), "day_of_week": a.on_date.weekday(), "period_id": a.period_id, "kind": "covered",
                         "section_label": lab(a.section_id), "subject_name": sub(a.subject_id), "other": nm(a.substitute_staff_id),
                         "absent": nm(a.absent_staff_id)})
    return {"week": [d.isoformat() for d in dates], "subs": rows}


class CheckIn(BaseModel):
    section_id: int
    day_of_week: int
    period_id: int
    staff_id: int
    subject_id: int
    room: str = ""


@router.post("/timetable/check", summary="Check a proposed timetable slot for conflicts")
def check(body: CheckIn, db: Session = Depends(get_db), p: Principal = Depends(require("timetable:read"))):
    e = TimetableEntry(**body.model_dump())
    return {"conflicts": conflicts_for(db, e)}


@router.get("/workload", summary="Teacher workload: periods per week and classes")
def workload(db: Session = Depends(get_db), p: Principal = Depends(require("academics:read", "staff:read"))):
    out = []
    for st in db.scalars(select(Staff).where(Staff.staff_type == "teaching", Staff.is_archived.is_(False))):
        periods_ = db.scalars(select(TimetableEntry).where(TimetableEntry.staff_id == st.id, TimetableEntry.is_archived.is_(False), tt_in_year())).all()
        assigns = db.scalars(select(TeacherAssignment).where(TeacherAssignment.staff_id == st.id, TeacherAssignment.is_archived.is_(False))).all()
        out.append({"staff_id": st.id, "name": st.full_name, "periods_per_week": len(periods_),
                    "sections": len({a.section_id for a in assigns}), "subjects": len({a.subject_id for a in assigns if a.subject_id})})
    return sorted(out, key=lambda r: -r["periods_per_week"])


@router.get("/calendar", summary="School calendar for any signed-in user: holidays, events, PTMs and exams")
def calendar(start: date | None = None, end: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    from ..models import Assessment
    stmt = select(CalendarEvent).where(CalendarEvent.is_archived.is_(False))
    if start:
        stmt = stmt.where(CalendarEvent.end_date >= start)
    if end:
        stmt = stmt.where(CalendarEvent.start_date <= end)
    out = [to_dict(e) for e in db.scalars(stmt.order_by(CalendarEvent.start_date))]
    grades = {g.id: g.name for g in db.scalars(select(Grade))}
    ast = select(Assessment).where(Assessment.is_archived.is_(False), Assessment.start_date.is_not(None))
    if start:
        ast = ast.where(func.coalesce(Assessment.end_date, Assessment.start_date) >= start)
    if end:
        ast = ast.where(Assessment.start_date <= end)
    for a in db.scalars(ast):
        names = [grades.get(g, "") for g in (a.grade_ids or [])]
        who = "All classes" if not names or len(names) >= len(grades) else ", ".join(n for n in names if n)
        out.append({"id": f"exam-{a.id}", "title": a.name, "description": who, "start_date": a.start_date.isoformat(),
                    "end_date": (a.end_date or a.start_date).isoformat(), "kind": "exam", "is_public": True, "from_exams": True})
    out.sort(key=lambda r: (r["start_date"], r["kind"] != "holiday"))
    return out


def working_days(db: Session, start: date, end: date) -> int:
    """Mon–Sat minus holidays in range."""
    from datetime import timedelta
    hol = set()
    for h in db.scalars(select(CalendarEvent).where(CalendarEvent.kind == "holiday", CalendarEvent.is_archived.is_(False),
                                                    CalendarEvent.end_date >= start, CalendarEvent.start_date <= end)):
        d = h.start_date
        while d <= h.end_date:
            hol.add(d)
            d += timedelta(days=1)
    n, d = 0, start
    while d <= end:
        if d.weekday() < 6 and d not in hol:
            n += 1
        d += timedelta(days=1)
    return n

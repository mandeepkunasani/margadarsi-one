"""Teacher portal classroom tools and their family side: substitution notices and cancel requests, hall tickets and
exam seats, discipline notes, parent-teacher meeting requests, live class meetings with parents, doubt-clearing video
sessions, the class timetable and the class's fee status. Every message goes to the portal only."""
import secrets
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..services.years import exam_takes_section
from ..services.years import tt_in_year
from ..db import get_db
from ..deps import Principal, audit, class_teacher_section_ids, current, parent_student_ids, staff_for, student_for, to_dict
from ..models import (Assessment, ClassSession, DisciplineRecord, ExamSchedule, FeeInvoice, Guardian, MeetingRequest, Period,
                      Section, Staff, Student, StudentGuardian, Subject, SubstituteAssignment, TeacherAssignment, TimetableEntry, User)
from ..services.gps import staff_with_roles
from ..services.notify import notify
from .attendance import guardian_user_ids
from .checkins import is_holiday, now_local
from .schoolops import DAYS, hall_ticket_pdf, seating

router = APIRouter(prefix="/api/class", tags=["classroom"])
LEADERS = ("super_admin", "chairman", "director", "principal", "receptionist")  # the front office arranges parent-teacher meetings
APPROVERS = ["super_admin", "principal", "chairman", "director"]
IST = timezone(timedelta(hours=5, minutes=30))


def _404(what="Not found"):
    raise HTTPException(404, what)


def _403(what="This is not available for your account"):
    raise HTTPException(403, what)


def _leader(p: Principal) -> bool:
    return p.has_role(*LEADERS)


def _loop(request: Request):
    return getattr(request.app.state, "loop", None)


def _name(st: Staff | None) -> str:
    return f"{st.first_name} {st.last_name}".strip() if st else ""


def _label(db: Session, sid: int | None) -> str:
    s = db.get(Section, sid) if sid else None
    return s.label if s else ""


def _hm(t) -> str:
    return t.strftime("%H:%M") if t else ""


def _taught(db: Session, st: Staff | None) -> set[tuple[int, int | None]]:
    if not st:
        return set()
    return {(t.section_id, t.subject_id) for t in db.scalars(select(TeacherAssignment).where(
        TeacherAssignment.staff_id == st.id, TeacherAssignment.is_archived.is_(False)))}


def _my_sections(db: Session, p: Principal, st: Staff | None) -> set[int]:
    """Sections this teacher teaches in or is class teacher of."""
    return {s for s, _ in _taught(db, st)} | class_teacher_section_ids(db, p, st)


def _family(db: Session, p: Principal) -> list[Student]:
    ids = set(parent_student_ids(db, p)) if p.has_role("parent") else set()
    me = student_for(db, p) if p.has_role("student") else None
    if me:
        ids.add(me.id)
    return list(db.scalars(select(Student).where(Student.id.in_(ids or {0}), Student.status == "active")))


def _class_teacher(db: Session, section_id: int | None) -> Staff | None:
    sec = db.get(Section, section_id) if section_id else None
    if sec and sec.class_teacher_id:
        return db.get(Staff, sec.class_teacher_id)
    ta = db.scalar(select(TeacherAssignment).where(TeacherAssignment.section_id == section_id,
                                                   TeacherAssignment.is_class_teacher.is_(True), TeacherAssignment.is_archived.is_(False)))
    return db.get(Staff, ta.staff_id) if ta else None


def _family_users(db: Session, sid: int) -> set[int]:
    out = set(guardian_user_ids(db, sid))
    s = db.get(Student, sid)
    if s and s.user_id:
        out.add(s.user_id)
    return out


def _room() -> str:
    return "MargadarsiClass" + secrets.token_hex(10)


def _jitsi(room: str) -> str:
    return f"https://meet.jit.si/{room}"


def _iso(dt: datetime | None) -> str | None:
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).isoformat()


def _local(dt: datetime) -> datetime:
    return (dt if dt.tzinfo else dt.replace(tzinfo=IST)).astimezone(IST)


# ═════════════ Substitutions ═════════════
def _sub_row(db: Session, a: SubstituteAssignment) -> dict:
    per, subj = db.get(Period, a.period_id), db.get(Subject, a.subject_id) if a.subject_id else None
    from ..services.leave_pay import period_pay, unpaid_leave_days
    pay = float(period_pay(db, a.absent_staff_id, a.on_date)) if unpaid_leave_days(db, a.absent_staff_id, a.on_date, a.on_date) else 0.0
    return {"id": a.id, "pay": pay, "date": a.on_date.isoformat(), "day": DAYS[a.on_date.weekday()], "period": per.number if per else None,
            "start": _hm(per.start_time) if per else "", "end": _hm(per.end_time) if per else "",
            "section": _label(db, a.section_id), "subject": subj.name if subj else "",
            "absent_teacher": _name(db.get(Staff, a.absent_staff_id)), "substitute": _name(db.get(Staff, a.substitute_staff_id)),
            "note": a.note, "cancel_status": a.cancel_status or "", "cancel_reason": a.cancel_reason or "", "cancel_note": a.cancel_note or ""}


@router.get("/substitutions", summary="Classes I'm covering and my classes someone else is covering")
def my_substitutions(db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    if not st:
        return {"covering": [], "covered": []}
    since = now_local().date() - timedelta(days=7)
    base = select(SubstituteAssignment).where(SubstituteAssignment.on_date >= since).order_by(SubstituteAssignment.on_date)
    cov = [a for a in db.scalars(base.where(SubstituteAssignment.substitute_staff_id == st.id))
           if not a.is_archived or a.cancel_status == "accepted"]
    mine = db.scalars(base.where(SubstituteAssignment.absent_staff_id == st.id, SubstituteAssignment.is_archived.is_(False)))
    return {"covering": [_sub_row(db, a) for a in cov], "covered": [_sub_row(db, a) for a in mine]}


class CancelIn(BaseModel):
    reason: str = Field(min_length=5, max_length=300)


@router.post("/substitutions/{aid}/cancel-request", summary="Substitute: ask to be let off this class in a serious situation")
def sub_cancel_request(aid: int, body: CancelIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    a = db.get(SubstituteAssignment, aid) or _404()
    st = staff_for(db, p)
    if not st or st.id != a.substitute_staff_id or a.is_archived:
        _403("Only the substitute teacher can ask for this")
    if a.on_date < now_local().date():
        raise HTTPException(422, "This class has already happened")
    if a.cancel_status == "requested":
        raise HTTPException(409, "You have already asked. The headmaster will reply.")
    a.cancel_status, a.cancel_reason, a.cancel_note = "requested", body.reason.strip(), ""
    notify(db, staff_with_roles(db, APPROVERS), f"Substitute asks to be let off: {st.full_name}",
           f"{_label(db, a.section_id)} on {a.on_date.strftime('%d %b')}. Reason: {a.cancel_reason}. The substitution stands until you accept.",
           "timetable", link="/office/substitutes", channels=(), loop=_loop(request))
    audit(db, p, "sub_cancel_request", "substitute_assignments", a.id, after={"reason": a.cancel_reason}, request=request)
    db.commit()
    return _sub_row(db, a)


@router.get("/substitutions/cancel-requests", summary="Headmaster or admin: substitutes asking to be let off")
def sub_cancel_list(db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (_leader(p) or p.can("timetable:write")):
        _403()
    rows = db.scalars(select(SubstituteAssignment).where(SubstituteAssignment.cancel_status != "")
                      .order_by(SubstituteAssignment.on_date.desc()).limit(100))
    return [_sub_row(db, a) for a in rows]


class DecisionIn(BaseModel):
    accept: bool
    note: str = Field(default="", max_length=300)


@router.post("/substitutions/{aid}/cancel-decision", summary="Headmaster or admin: accept or reject a substitute's cancel request")
def sub_cancel_decide(aid: int, body: DecisionIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (_leader(p) or p.can("timetable:write")):
        _403("Only the headmaster or the administrators can decide this")
    a = db.get(SubstituteAssignment, aid) or _404()
    if a.cancel_status != "requested":
        raise HTTPException(409, "There is no request waiting on this substitution")
    a.cancel_status, a.cancel_note, a.cancel_handled_by = ("accepted" if body.accept else "rejected"), body.note.strip(), p.id
    sub, ab = db.get(Staff, a.substitute_staff_id), db.get(Staff, a.absent_staff_id)
    when = f"{_label(db, a.section_id)} on {a.on_date.strftime('%d %b')}"
    if body.accept:
        a.is_archived = True
        if sub and sub.user_id:
            notify(db, [sub.user_id], "You are let off the substitute class", when + (f". {a.cancel_note}" if a.cancel_note else ""),
                   "timetable", link="/my-substitutions", channels=(), loop=_loop(request))
        if ab and ab.user_id:
            notify(db, [ab.user_id], "Substitute changed", f"{_name(sub)} will no longer take {when}. The office will arrange another teacher.",
                   "timetable", link="/my-substitutions", channels=(), loop=_loop(request))
    elif sub and sub.user_id:
        notify(db, [sub.user_id], "Please take the substitute class", when + (f". {a.cancel_note}" if a.cancel_note else ""),
               "timetable", link="/my-substitutions", channels=(), loop=_loop(request))
    audit(db, p, "sub_cancel_decision", "substitute_assignments", a.id, after=body.model_dump(), request=request)
    db.commit()
    return _sub_row(db, a)


# ═════════════ Hall tickets and exam seats ═════════════
def _exam_papers(db: Session, a: Assessment, grade_id: int) -> list[dict]:
    subjects = {x.id: x.name for x in db.scalars(select(Subject))}
    rows = db.scalars(select(ExamSchedule).where(ExamSchedule.assessment_id == a.id, ExamSchedule.grade_id == grade_id,
                                                ExamSchedule.is_archived.is_(False)).order_by(ExamSchedule.exam_date, ExamSchedule.start_time))
    return [{"date": x.exam_date.isoformat(), "day": DAYS[x.exam_date.weekday()], "start": _hm(x.start_time), "end": _hm(x.end_time),
             "subject": subjects.get(x.subject_id, "")} for x in rows]


def _exams_for_grades(db: Session, grade_ids: set[int]) -> list[Assessment]:
    since = date.today() - timedelta(days=45)
    ids = set(db.scalars(select(ExamSchedule.assessment_id).where(ExamSchedule.grade_id.in_(grade_ids or {0}),
                                                                 ExamSchedule.exam_date >= since, ExamSchedule.is_archived.is_(False))))
    return sorted(db.scalars(select(Assessment).where(Assessment.id.in_(ids or {0}), Assessment.is_archived.is_(False))),
                  key=lambda a: (a.start_date or date.max))


@router.get("/exams", summary="Hall tickets and exam seats: my children (parents, students) or my class (class teacher)")
def class_exams(db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    if st:
        secs = [db.get(Section, i) for i in sorted(class_teacher_section_ids(db, p, st))]
        secs = [s for s in secs if s]
        out = []
        for a in _exams_for_grades(db, {s.grade_id for s in secs}):
            seats, _ = seating(db, a)
            for sec in secs:
                if not exam_takes_section(a, sec):
                    continue  # last year's class with this year's exam, or a regular class and an IIT test
                papers = _exam_papers(db, a, sec.grade_id)
                if not papers:
                    continue
                mine = [x for x in seats if x["section"] == sec.label]
                out.append({"exam_id": a.id, "exam": a.name, "section_id": sec.id, "section": sec.label, "papers": papers,
                            "seats": sorted(mine, key=lambda x: (x["roll"] or 0, x["name"]))})
        return {"role": "teacher", "exams": out}
    kids = [k for k in _family(db, p) if k.section_id]
    out = []
    grades = {k.section.grade_id for k in kids if k.section}
    for a in _exams_for_grades(db, grades):
        seats = {x["student_id"]: x for x in seating(db, a)[0]}
        for k in kids:
            if not exam_takes_section(a, k.section):
                continue
            papers = _exam_papers(db, a, k.section.grade_id)
            if not papers:
                continue
            s = seats.get(k.id)
            out.append({"exam_id": a.id, "exam": a.name, "student_id": k.id, "student": k.full_name, "section": k.section.label,
                        "room": s["room"] if s else "", "seat": s["seat"] if s else None, "papers": papers})
    return {"role": "family", "exams": out}


@router.get("/exams/{aid}/hall-ticket", summary="Hall ticket PDF: my child's, or my whole class's for a class teacher")
def class_hall_ticket(aid: int, section_id: int | None = None, student_id: int | None = None,
                      db: Session = Depends(get_db), p: Principal = Depends(current)):
    a = db.get(Assessment, aid) or _404("Exam not found")
    if student_id is not None:
        k = db.get(Student, student_id) or _404()
        st = staff_for(db, p)
        allowed = k.id in {x.id for x in _family(db, p)} or p.can("exams:read") or \
            (st is not None and k.section_id in class_teacher_section_ids(db, p, st))
        if not allowed or not k.section_id:
            _403("You can only download your own child's hall ticket")
        return hall_ticket_pdf(db, a, db.get(Section, k.section_id), only_student=k.id)
    sec = db.get(Section, section_id) if section_id else None
    if not sec:
        _404("Class not found")
    if not (p.can("exams:read") or sec.id in class_teacher_section_ids(db, p)):
        _403("Only the class teacher can print this class's hall tickets")
    return hall_ticket_pdf(db, a, sec)


# ═════════════ Discipline notes ═════════════
def _disc_row(db: Session, r: DisciplineRecord) -> dict:
    s = db.get(Student, r.student_id)
    u = db.get(User, r.reported_by) if r.reported_by else None
    return {"id": r.id, "student_id": r.student_id, "student": s.full_name if s else "", "section": s.section.label if s and s.section else "",
            "date": r.date.isoformat(), "category": r.category, "description": r.description, "action_taken": r.action_taken,
            "by": u.full_name if u else "", "by_me": False}


@router.get("/discipline/students", summary="Students I can write notes on or ask parents to meet: my classes (teachers), everyone (leaders)")
def my_students(section_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    stmt = select(Student).where(Student.status == "active", Student.section_id.is_not(None))
    if section_id:
        stmt = stmt.where(Student.section_id == section_id)
    if not (_leader(p) or p.can("discipline:read")):
        if not st:
            return []
        stmt = stmt.where(Student.section_id.in_(_my_sections(db, p, st) or {0}))
    rows = sorted(db.scalars(stmt), key=lambda s: (s.section.label if s.section else "", s.roll_number or 0, s.full_name))
    return [{"id": s.id, "name": s.full_name, "section": s.section.label if s.section else "", "section_id": s.section_id, "roll": s.roll_number} for s in rows]


@router.get("/discipline", summary="Discipline notes: my students (teachers), my children (parents), everyone (leaders)")
def discipline_list(section_id: int | None = None, student_id: int | None = None, db: Session = Depends(get_db),
                    p: Principal = Depends(current)):
    stmt = select(DisciplineRecord).where(DisciplineRecord.is_archived.is_(False)).order_by(DisciplineRecord.date.desc(),
                                                                                         DisciplineRecord.id.desc()).limit(300)
    st = staff_for(db, p)
    if _leader(p) or p.can("discipline:read"):
        allowed = None
    elif st:
        allowed = _my_sections(db, p, st)
    else:
        kids = {k.id for k in _family(db, p)}
        rows = db.scalars(stmt.where(DisciplineRecord.student_id.in_(kids or {0})))
        return [_disc_row(db, r) for r in rows]
    if student_id:
        stmt = stmt.where(DisciplineRecord.student_id == student_id)
    ids = None
    if section_id or allowed is not None:
        secs = {section_id} if section_id else allowed
        if allowed is not None:
            secs = secs & allowed
        ids = set(db.scalars(select(Student.id).where(Student.section_id.in_(secs or {0}))))
        stmt = stmt.where(DisciplineRecord.student_id.in_(ids or {0}))
    out = []
    for r in db.scalars(stmt):
        d = _disc_row(db, r)
        d["by_me"] = r.reported_by == p.id
        out.append(d)
    return out


class DiscIn(BaseModel):
    student_id: int
    category: str = Field(min_length=2, max_length=50)
    description: str = Field(min_length=3, max_length=2000)
    action_taken: str = Field(default="", max_length=1000)
    on_date: date | None = None


@router.post("/discipline", summary="Class or subject teacher: add a discipline note; the parents see it at once")
def discipline_add(body: DiscIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    k = db.get(Student, body.student_id) or _404("Student not found")
    st = staff_for(db, p)
    if not (_leader(p) or p.can("discipline:write") or (st and k.section_id in _my_sections(db, p, st))):
        _403("You can add notes only for students you teach")
    r = DisciplineRecord(student_id=k.id, date=body.on_date or now_local().date(), category=body.category.strip(),
                         description=body.description.strip(), action_taken=body.action_taken.strip(), reported_by=p.id)
    db.add(r)
    db.flush()
    notify(db, guardian_user_ids(db, k.id), f"Note from school about {k.first_name}", f"{r.category}: {r.description[:200]}",
           "discipline", link="/parent/discipline", channels=(), loop=_loop(request))
    audit(db, p, "create", "discipline_records", r.id, after={"student": k.id, "category": r.category}, request=request)
    db.commit()
    return _disc_row(db, r)


@router.delete("/discipline/{rid}", summary="Remove a discipline note (its author or a leader)")
def discipline_del(rid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    r = db.get(DisciplineRecord, rid) or _404()
    if not (_leader(p) or r.reported_by == p.id):
        _403("Only the teacher who wrote it or a leader can remove this note")
    r.is_archived = True
    audit(db, p, "delete", "discipline_records", r.id, request=request)
    db.commit()
    return {"ok": True}


# ═════════════ Parent-teacher meeting requests ═════════════
def _mr_row(db: Session, m: MeetingRequest, p: Principal) -> dict:
    k, st = db.get(Student, m.student_id), db.get(Staff, m.staff_id)
    mine_to_answer = m.status == "requested" and ((m.from_side == "parent" and st and st.user_id == p.id) or
                                                  (m.from_side == "teacher" and p.id in _family_users(db, m.student_id)))
    d = {"id": m.id, "student_id": m.student_id, "student": k.full_name if k else "", "section": k.section.label if k and k.section else "",
         "teacher": _name(st), "staff_id": m.staff_id, "from": m.from_side, "reason": m.reason, "mode": m.mode,
         "proposed_at": _iso(m.proposed_at), "scheduled_at": _iso(m.scheduled_at), "status": m.status,
         "note": m.response_note, "to_answer": bool(mine_to_answer)}
    if m.mode == "video" and m.status == "accepted" and m.room:
        d["join_url"] = _jitsi(m.room)
    return d


@router.get("/meeting-requests", summary="Parent-teacher meeting requests, both ways")
def mr_list(db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(MeetingRequest).where(MeetingRequest.is_archived.is_(False)).order_by(MeetingRequest.id.desc()).limit(200)
    st = staff_for(db, p)
    if _leader(p):
        rows = db.scalars(stmt)
    elif st:
        rows = db.scalars(stmt.where(MeetingRequest.staff_id == st.id))
    else:
        kids = {k.id for k in _family(db, p)}
        rows = db.scalars(stmt.where(MeetingRequest.student_id.in_(kids or {0})))
    return [_mr_row(db, m, p) for m in rows]


@router.get("/meeting-requests/teachers", summary="Parent: the teachers I can ask for a meeting, per child")
def mr_teachers(db: Session = Depends(get_db), p: Principal = Depends(current)):
    out = []
    for k in _family(db, p):
        if not k.section_id:
            continue
        ct = _class_teacher(db, k.section_id)
        seen, ts = set(), []
        if ct:
            ts.append({"staff_id": ct.id, "name": _name(ct), "role": "Class teacher"})
            seen.add(ct.id)
        for ta in db.scalars(select(TeacherAssignment).where(TeacherAssignment.section_id == k.section_id,
                                                             TeacherAssignment.subject_id.is_not(None), TeacherAssignment.is_archived.is_(False))):
            if ta.staff_id in seen:
                continue
            seen.add(ta.staff_id)
            sub = db.get(Subject, ta.subject_id)
            ts.append({"staff_id": ta.staff_id, "name": _name(db.get(Staff, ta.staff_id)), "role": sub.name if sub else "Teacher"})
        out.append({"student_id": k.id, "name": k.full_name, "section": k.section.label if k.section else "", "teachers": ts})
    return out


class MrIn(BaseModel):
    student_id: int
    staff_id: int | None = None
    reason: str = Field(min_length=3, max_length=1000)
    proposed_at: datetime | None = None
    mode: str = Field(default="in_person", pattern="^(in_person|video)$")


@router.post("/meeting-requests", summary="Ask for a parent-teacher meeting (parent to teacher, or teacher to parent)")
def mr_add(body: MrIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    k = db.get(Student, body.student_id) or _404("Student not found")
    st = staff_for(db, p)
    if body.proposed_at and _local(body.proposed_at) < now_local():
        raise HTTPException(422, "Pick a time from now on")
    if st and not p.has_role("parent"):
        if not (_leader(p) or k.section_id in _my_sections(db, p, st)):
            _403("You can ask only the parents of students you teach")
        side, staff = "teacher", st
    else:
        if k.id not in {x.id for x in _family(db, p)}:
            _403("Pick one of your own children")
        staff = db.get(Staff, body.staff_id) if body.staff_id else _class_teacher(db, k.section_id)
        if not staff:
            raise HTTPException(422, "This class has no class teacher yet")
        teaches = staff.id in {ta.staff_id for ta in db.scalars(select(TeacherAssignment).where(
            TeacherAssignment.section_id == k.section_id, TeacherAssignment.is_archived.is_(False)))}
        ct = _class_teacher(db, k.section_id)
        if not teaches and not (ct and ct.id == staff.id):
            _403("This teacher doesn't teach your child's class")
        side = "parent"
    m = MeetingRequest(student_id=k.id, staff_id=staff.id, from_side=side, requested_by=p.id, reason=body.reason.strip(),
                       proposed_at=body.proposed_at, mode=body.mode)
    db.add(m)
    db.flush()
    when = f" Suggested time: {_local(body.proposed_at).strftime('%a %d %b, %I:%M %p')}." if body.proposed_at else ""
    if side == "parent":
        if staff.user_id:
            notify(db, [staff.user_id], f"Parent asks to meet about {k.full_name}", m.reason[:200] + when, "ptm",
                   link="/meetings/parents", channels=(), loop=_loop(request))
    else:
        notify(db, guardian_user_ids(db, k.id), f"{_name(staff)} would like to meet you about {k.first_name}", m.reason[:200] + when,
               "ptm", link="/parent-meeting", channels=(), loop=_loop(request))
    audit(db, p, "create", "meeting_requests", m.id, after={"student": k.id, "side": side}, request=request)
    db.commit()
    return _mr_row(db, m, p)


class MrAnswer(BaseModel):
    action: str = Field(pattern="^(accept|decline|suggest|done|cancel)$")
    at: datetime | None = None
    note: str = Field(default="", max_length=300)


@router.post("/meeting-requests/{mid}/answer", summary="Accept, decline or suggest another time; mark done; or cancel")
def mr_answer(mid: int, body: MrAnswer, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    m = db.get(MeetingRequest, mid) or _404()
    st = db.get(Staff, m.staff_id)
    is_teacher = (st and st.user_id == p.id) or _leader(p)
    is_family = p.id in _family_users(db, m.student_id)
    if not (is_teacher or is_family):
        _403()
    me_side = "teacher" if is_teacher else "parent"
    k = db.get(Student, m.student_id)
    if body.action in ("accept", "decline", "suggest"):
        if m.status != "requested":
            raise HTTPException(409, "This request has already been answered")
        if m.from_side == me_side and not _leader(p):
            raise HTTPException(409, "Waiting for the other side to answer")
    if body.action == "accept":
        at = body.at or m.proposed_at
        if not at:
            raise HTTPException(422, "Pick a time for the meeting")
        m.status, m.scheduled_at = "accepted", at
        if m.mode == "video" and not m.room:
            m.room = _room()
    elif body.action == "decline":
        m.status = "declined"
    elif body.action == "suggest":
        if not body.at:
            raise HTTPException(422, "Pick the time you suggest")
        m.proposed_at, m.from_side = body.at, me_side
    elif body.action == "done":
        if not is_teacher:
            _403("The teacher marks the meeting as done")
        m.status = "done"
    else:
        m.status = "cancelled"
    if body.at and _local(body.at) < now_local() and body.action in ("accept", "suggest"):
        raise HTTPException(422, "Pick a time from now on")
    m.response_note = body.note.strip() or m.response_note
    when = _local(m.scheduled_at or m.proposed_at).strftime("%a %d %b, %I:%M %p") if (m.scheduled_at or m.proposed_at) else ""
    words = {"accept": f"Meeting fixed for {when}", "decline": "Meeting request declined", "suggest": f"New time suggested: {when}",
             "done": "Meeting marked as done", "cancel": "Meeting cancelled"}[body.action]
    if me_side == "teacher":
        notify(db, guardian_user_ids(db, m.student_id), f"{words}: {k.full_name if k else ''}", m.response_note, "ptm",
               link="/parent-meeting", channels=(), loop=_loop(request))
    elif st and st.user_id:
        notify(db, [st.user_id], f"{words}: {k.full_name if k else ''}", m.response_note, "ptm", link="/meetings/parents",
               channels=(), loop=_loop(request))
    audit(db, p, f"meeting_{body.action}", "meeting_requests", m.id, request=request)
    db.commit()
    return _mr_row(db, m, p)


# ═════════════ Live sessions: class meetings with parents, doubt sessions ═════════════
def _can_see_session(db: Session, s: ClassSession, p: Principal, st: Staff | None) -> str:
    """'host', 'watch' (leaders and the class teacher, who can see the log and join), 'join' or ''."""
    if st and st.id == s.staff_id:
        return "host"
    if _leader(p) or (st and s.section_id in class_teacher_section_ids(db, p, st)):
        return "watch"
    kids = _family(db, p)
    in_section = any(k.section_id == s.section_id for k in kids)
    if s.kind == "class":
        return "join" if p.has_role("parent") and in_section else ""
    if s.student_id in {k.id for k in kids}:
        return "join"
    if s.open_to_section and in_section and s.status in ("scheduled", "live", "ended"):
        return "join"
    return ""


def _sess_row(db: Session, s: ClassSession, access: str) -> dict:
    k = db.get(Student, s.student_id) if s.student_id else None
    sub = db.get(Subject, s.subject_id) if s.subject_id else None
    d = {"id": s.id, "kind": s.kind, "title": s.title, "section_id": s.section_id, "section": _label(db, s.section_id),
         "teacher": _name(db.get(Staff, s.staff_id)), "subject": sub.name if sub else "", "student": k.full_name if k else "",
         "doubt": s.doubt, "status": s.status, "scheduled_at": _iso(s.scheduled_at), "minutes": s.minutes,
         "open_to_section": s.open_to_section, "started_at": _iso(s.started_at), "ended_at": _iso(s.ended_at), "note": s.note,
         "access": access, "joined": len(s.joins or [])}
    if access in ("host", "watch"):
        d["log"] = s.joins or []
    return d


@router.get("/sessions", summary="Live video sessions I host, can join or look after")
def sessions_list(db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    since = datetime.now(timezone.utc) - timedelta(days=30)
    rows = db.scalars(select(ClassSession).where(ClassSession.is_archived.is_(False), ClassSession.created_at >= since)
                      .order_by(ClassSession.id.desc()).limit(300))
    out = []
    for s in rows:
        acc = _can_see_session(db, s, p, st)
        if acc:
            out.append(_sess_row(db, s, acc))
    can_class = sorted(class_teacher_section_ids(db, p, st)) if st else []
    subjects = []
    for k in _family(db, p) if p.has_role("student") else []:
        for ta in db.scalars(select(TeacherAssignment).where(TeacherAssignment.section_id == k.section_id,
                                                             TeacherAssignment.subject_id.is_not(None), TeacherAssignment.is_archived.is_(False))):
            sub = db.get(Subject, ta.subject_id)
            if sub and sub.code != "ASM":
                subjects.append({"subject_id": sub.id, "subject": sub.name, "teacher": _name(db.get(Staff, ta.staff_id))})
    return {"sessions": out, "class_sections": [{"section_id": i, "section": _label(db, i)} for i in can_class],
            "doubt_subjects": sorted({x["subject_id"]: x for x in subjects}.values(), key=lambda x: x["subject"])}


class ClassMeetIn(BaseModel):
    section_id: int | None = None
    title: str = Field(default="Class parents' meeting", min_length=2, max_length=200)


@router.post("/sessions/class", summary="Class teacher: start a live video meeting with the parents of my class now")
def session_class(body: ClassMeetIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    own = class_teacher_section_ids(db, p, st) if st else set()
    sec_id = body.section_id or (next(iter(own)) if len(own) == 1 else None)
    if not st or sec_id not in own:
        _403("Only the class teacher can start a meeting for this class")
    if db.scalar(select(ClassSession.id).where(ClassSession.kind == "class", ClassSession.section_id == sec_id,
                                               ClassSession.status == "live", ClassSession.is_archived.is_(False))):
        raise HTTPException(409, "A meeting for this class is already live. End it before starting another.")
    now = datetime.now(timezone.utc)
    s = ClassSession(kind="class", section_id=sec_id, staff_id=st.id, title=body.title.strip(), status="live", room=_room(),
                     scheduled_at=now, started_at=now, joins=[])
    db.add(s)
    db.flush()
    fam = set()
    for kid in db.scalars(select(Student.id).where(Student.section_id == sec_id, Student.status == "active")):
        fam |= set(guardian_user_ids(db, kid))
    notify(db, fam, f"Class meeting live: {_label(db, sec_id)}", f"{_name(st)} has started '{s.title}'. Open the portal and tap Join.",
           "meeting", link="/class-sessions", channels=(), loop=_loop(request))
    audit(db, p, "start_class_meeting", "class_sessions", s.id, request=request)
    db.commit()
    return {**_sess_row(db, s, "host"), "join_url": _jitsi(s.room)}


class DoubtIn(BaseModel):
    subject_id: int
    doubt: str = Field(min_length=5, max_length=1500)


@router.post("/sessions/doubt", summary="Student: ask a subject teacher for a doubt-clearing video session")
def session_doubt(body: DoubtIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    me = student_for(db, p)
    if not me or not me.section_id:
        _403("Doubt sessions are asked for from a student's own login")
    ta = db.scalar(select(TeacherAssignment).where(TeacherAssignment.section_id == me.section_id, TeacherAssignment.subject_id == body.subject_id,
                                                   TeacherAssignment.is_archived.is_(False)))
    if not ta:
        raise HTTPException(422, "No teacher takes this subject in your class")
    sub = db.get(Subject, body.subject_id)
    s = ClassSession(kind="doubt", section_id=me.section_id, staff_id=ta.staff_id, subject_id=body.subject_id, student_id=me.id,
                     title=f"{sub.name if sub else 'Doubt'}: doubt session", doubt=body.doubt.strip(), status="requested", joins=[])
    db.add(s)
    db.flush()
    st = db.get(Staff, ta.staff_id)
    if st and st.user_id:
        notify(db, [st.user_id], f"Doubt session asked: {me.full_name}", s.doubt[:200], "meeting", link="/class-sessions",
               channels=(), loop=_loop(request))
    notify(db, guardian_user_ids(db, me.id), f"{me.first_name} asked for a doubt session", f"{s.title} with {_name(st)}. "
           "You will see the time here once the teacher sets it, and you can join too.", "meeting", link="/class-sessions",
           channels=(), loop=_loop(request))
    audit(db, p, "request_doubt_session", "class_sessions", s.id, request=request)
    db.commit()
    return _sess_row(db, s, "join")


def _busy(db: Session, st: Staff, start: datetime, minutes: int) -> str:
    """Why the teacher can't hold a session then, or '' if it's in their free time."""
    loc = _local(start)
    d = loc.date()
    if loc.time() < time(7, 0) or (loc + timedelta(minutes=minutes)).time() > time(20, 0) or (loc + timedelta(minutes=minutes)).date() != d:
        return "Pick a time between 7 AM and 8 PM"
    if is_holiday(db, d):
        return ""
    a, b = loc.time(), (loc + timedelta(minutes=minutes)).time()
    periods = {x.id: x for x in db.scalars(select(Period))}
    for e in db.scalars(select(TimetableEntry).where(TimetableEntry.staff_id == st.id, TimetableEntry.day_of_week == d.weekday(),
                                                     TimetableEntry.is_archived.is_(False), tt_in_year())):
        per = periods.get(e.period_id)
        if per and a < per.end_time and per.start_time < b:
            return f"You have {_label(db, e.section_id)} in period {per.number} then. Pick a free period or a holiday."
    for x in db.scalars(select(SubstituteAssignment).where(SubstituteAssignment.substitute_staff_id == st.id, SubstituteAssignment.on_date == d,
                                                          SubstituteAssignment.is_archived.is_(False))):
        per = periods.get(x.period_id)
        if per and a < per.end_time and per.start_time < b:
            return f"You are covering {_label(db, x.section_id)} in period {per.number} then"
    return ""


class ScheduleIn(BaseModel):
    at: datetime
    minutes: int = Field(default=30, ge=10, le=90)
    open_to_section: bool = False
    note: str = Field(default="", max_length=300)


@router.post("/sessions/{sid}/schedule", summary="Teacher: set the time for a doubt session, in a free period or on a holiday")
def session_schedule(sid: int, body: ScheduleIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(ClassSession, sid) or _404()
    st = staff_for(db, p)
    if not st or st.id != s.staff_id:
        _403("Only the teacher asked can set the time")
    if s.kind != "doubt" or s.status not in ("requested", "scheduled"):
        raise HTTPException(409, "This session can't be rescheduled now")
    if _local(body.at) < now_local():
        raise HTTPException(422, "Pick a time from now on")
    why = _busy(db, st, body.at, body.minutes)
    if why:
        raise HTTPException(422, why)
    s.scheduled_at, s.minutes, s.open_to_section, s.note, s.status = body.at, body.minutes, body.open_to_section, body.note.strip(), "scheduled"
    if not s.room:
        s.room = _room()
    when = _local(body.at).strftime("%a %d %b, %I:%M %p")
    users = _family_users(db, s.student_id) if s.student_id else set()
    if s.open_to_section:
        for kid in db.scalars(select(Student).where(Student.section_id == s.section_id, Student.status == "active")):
            if kid.user_id:
                users.add(kid.user_id)
    notify(db, users, f"Doubt session: {s.title}", f"{_name(st)} will take it on {when}, in the portal."
           + (" Anyone in the class can join." if s.open_to_section else ""), "meeting", link="/class-sessions",
           channels=(), loop=_loop(request))
    audit(db, p, "schedule_doubt_session", "class_sessions", s.id, after={"at": body.at.isoformat(), "open": body.open_to_section},
          request=request)
    db.commit()
    return _sess_row(db, s, "host")


class NoteIn(BaseModel):
    note: str = Field(default="", max_length=300)


@router.post("/sessions/{sid}/decline", summary="Teacher: say no to a doubt session, with a reason")
def session_decline(sid: int, body: NoteIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(ClassSession, sid) or _404()
    st = staff_for(db, p)
    if not st or st.id != s.staff_id or s.status not in ("requested", "scheduled"):
        _403()
    s.status, s.note = "declined", body.note.strip()
    if s.student_id:
        notify(db, _family_users(db, s.student_id), f"Doubt session not possible: {s.title}", s.note, "meeting",
               link="/class-sessions", channels=(), loop=_loop(request))
    audit(db, p, "decline_doubt_session", "class_sessions", s.id, request=request)
    db.commit()
    return _sess_row(db, s, "host")


@router.post("/sessions/{sid}/start", summary="Teacher: open the video room for a scheduled session")
def session_start(sid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(ClassSession, sid) or _404()
    st = staff_for(db, p)
    if not st or st.id != s.staff_id:
        _403("Only the teacher can start this session")
    if s.status not in ("scheduled", "live"):
        raise HTTPException(409, "Set a time for this session first")
    if s.status == "scheduled":
        why = _busy(db, st, datetime.now(timezone.utc), min(s.minutes, 30)) if s.kind == "doubt" else ""
        if why and "between 7 AM" not in why:
            raise HTTPException(422, why)
        s.status, s.started_at = "live", datetime.now(timezone.utc)
        users = _family_users(db, s.student_id) if s.student_id else set()
        if s.open_to_section:
            users |= {k.user_id for k in db.scalars(select(Student).where(Student.section_id == s.section_id, Student.status == "active")) if k.user_id}
        notify(db, users, f"Live now: {s.title}", "Open the portal and tap Join.", "meeting", link="/class-sessions",
               channels=(), loop=_loop(request))
    s.joins = list(s.joins or []) + [{"user_id": p.id, "name": p.user.full_name, "role": "teacher",
                                      "at": datetime.now(timezone.utc).isoformat()}]
    audit(db, p, "start_session", "class_sessions", s.id, request=request)
    db.commit()
    return {**_sess_row(db, s, "host"), "join_url": _jitsi(s.room)}


@router.post("/sessions/{sid}/join", summary="Join a live session; every join is logged")
def session_join(sid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(ClassSession, sid) or _404()
    st = staff_for(db, p)
    acc = _can_see_session(db, s, p, st)
    if not acc:
        _403("This session isn't for your account")
    if s.status != "live":
        raise HTTPException(409, "The teacher hasn't started this session yet")
    role = "teacher" if acc == "host" else "leader" if acc == "watch" else "parent" if p.has_role("parent") else "student"
    s.joins = list(s.joins or []) + [{"user_id": p.id, "name": p.user.full_name, "role": role, "at": datetime.now(timezone.utc).isoformat()}]
    audit(db, p, "join_session", "class_sessions", s.id, request=request)
    db.commit()
    return {**_sess_row(db, s, acc), "join_url": _jitsi(s.room)}


@router.post("/sessions/{sid}/end", summary="Teacher (or a leader): end a live session")
def session_end(sid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(ClassSession, sid) or _404()
    st = staff_for(db, p)
    acc = _can_see_session(db, s, p, st)
    if acc not in ("host", "watch"):
        _403()
    if s.status in ("requested", "scheduled", "live"):
        s.status, s.ended_at = "ended", datetime.now(timezone.utc)
        s.room = s.room + "-closed" if s.room and not s.room.endswith("-closed") else s.room
    audit(db, p, "end_session", "class_sessions", s.id, request=request)
    db.commit()
    return _sess_row(db, s, acc)


# ═════════════ Class teacher: timetable and fee status ═════════════
def _ct_section(db: Session, p: Principal, section_id: int | None, need_fees: bool = False) -> Section:
    own = class_teacher_section_ids(db, p)
    sid = section_id or (next(iter(own)) if len(own) == 1 else None)
    sec = db.get(Section, sid) if sid else None
    if not sec:
        raise HTTPException(422, "Pick a class")
    ok = sec.id in own or (p.can("fees:read") if need_fees else (_leader(p) or p.can("timetable:read")))
    if not ok:
        _403("This is for the class teacher of this class")
    return sec


@router.get("/my-classes", summary="Classes I'm class teacher of")
def my_classes(db: Session = Depends(get_db), p: Principal = Depends(current)):
    return [{"section_id": i, "section": _label(db, i)} for i in sorted(class_teacher_section_ids(db, p))]


@router.get("/timetable", summary="Class teacher: my class's weekly timetable")
def class_timetable(section_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    sec = _ct_section(db, p, section_id)
    periods = sorted(db.scalars(select(Period).where(Period.is_archived.is_(False))), key=lambda x: x.number)
    subjects = {x.id: x.name for x in db.scalars(select(Subject))}
    grid: dict[int, dict[int, dict]] = {}
    for e in db.scalars(select(TimetableEntry).where(TimetableEntry.section_id == sec.id, TimetableEntry.is_archived.is_(False))):
        grid.setdefault(e.day_of_week, {})[e.period_id] = {"subject": subjects.get(e.subject_id, ""), "teacher": _name(db.get(Staff, e.staff_id))}
    return {"section_id": sec.id, "section": sec.label,
            "periods": [{"id": x.id, "number": x.number, "start": _hm(x.start_time), "end": _hm(x.end_time), "is_break": x.is_break} for x in periods],
            "days": [{"day": DAYS[d], "slots": [grid.get(d, {}).get(x.id) for x in periods]} for d in range(6)]}


@router.get("/fees", summary="Class teacher: who in my class has paid and who still owes")
def class_fees(section_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    sec = _ct_section(db, p, section_id, need_fees=True)
    studs = sorted(db.scalars(select(Student).where(Student.section_id == sec.id, Student.status == "active")),
                   key=lambda s: (s.roll_number or 0, s.full_name))
    inv: dict[int, list[FeeInvoice]] = {}
    for i in db.scalars(select(FeeInvoice).where(FeeInvoice.student_id.in_([s.id for s in studs] or [0]),
                                                FeeInvoice.is_archived.is_(False), FeeInvoice.status != "cancelled")):
        inv.setdefault(i.student_id, []).append(i)
    rows, tot = [], {"billed": Decimal(0), "paid": Decimal(0), "due": Decimal(0)}
    today = date.today()
    for s in studs:
        xs = inv.get(s.id, [])
        billed = sum((x.net_amount or 0 for x in xs), Decimal(0))
        paid = sum((x.paid_amount or 0 for x in xs), Decimal(0))
        due = max(billed - paid, Decimal(0))
        overdue = any(x.status in ("unpaid", "partial") and x.due_date < today for x in xs)
        nxt = min((x.due_date for x in xs if x.status in ("unpaid", "partial")), default=None)
        tot["billed"] += billed
        tot["paid"] += paid
        tot["due"] += due
        rows.append({"student_id": s.id, "name": s.full_name, "roll": s.roll_number, "admission_number": s.admission_number,
                     "billed": float(billed), "paid": float(paid), "due": float(due),
                     "status": "Paid" if due == 0 and billed > 0 else "No fees yet" if billed == 0 else "Overdue" if overdue else "Due",
                     "next_due": nxt.isoformat() if nxt else None})
    return {"section_id": sec.id, "section": sec.label, "rows": rows, "totals": {k: float(v) for k, v in tot.items()},
            "paid_count": sum(1 for r in rows if r["status"] == "Paid"), "owing_count": sum(1 for r in rows if r["due"] > 0)}


class RemindIn(BaseModel):
    section_id: int | None = None
    student_ids: list[int] | None = None
    message: str = Field(default="", max_length=300)


@router.post("/fees/remind", summary="Class teacher: send a portal reminder to the parents of children with dues")
def class_fee_remind(body: RemindIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    data = class_fees(body.section_id, db, p)
    pick = set(body.student_ids or [])
    n = 0
    for r in data["rows"]:
        if r["due"] <= 0 or (pick and r["student_id"] not in pick):
            continue
        uids = guardian_user_ids(db, r["student_id"])
        if not uids:
            continue
        when = f" by {date.fromisoformat(r['next_due']).strftime('%d %b')}" if r["next_due"] else ""
        notify(db, uids, f"Fee reminder from the class teacher: {r['name']}",
               f"Rs. {r['due']:,.0f} is due{when}. You can pay at the office or in the app." + (f" {body.message.strip()}" if body.message.strip() else ""),
               "fees", link="/parent/fees", channels=(), loop=_loop(request))
        n += 1
    audit(db, p, "class_fee_reminder", "fee_invoices", None, after={"section": data["section_id"], "families": n}, request=request)
    db.commit()
    return {"families_notified": n}

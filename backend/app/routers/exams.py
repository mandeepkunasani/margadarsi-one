"""Examinations, marks (with audit + correction workflow), grading, report cards, publication; homework & study materials."""
import csv
import io
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..services.years import exam_section_conds
from ..services.years import sections_in_year
from ..crud import crud_router
from ..db import get_db
from ..deps import (Principal, accessible_student_ids, assert_student_access, audit, current, parent_student_ids, require,
                    staff_for, student_for, teacher_can_subject, teacher_section_ids, to_dict)
from ..models import (AcademicYear, Assessment, Attendance, ExamSchedule, GradeScale, Homework, HomeworkAttachment, HomeworkSubmission,
                      Mark, MarkCorrectionRequest, ReportCard, SchoolProfile, Section, Staff, Student, StudyMaterial, Subject,
                      TeacherAssignment, Grade)
from ..services.infra import save_upload, sign_key
from ..services.notify import notify
from ..services.pdf import report_card_pdf, report_cards_pdf
from .attendance import guardian_user_ids

router = APIRouter(prefix="/api/exams", tags=["exams"])


def _sched_ser(db, e):
    s, g = db.get(Subject, e.subject_id), db.get(Grade, e.grade_id)
    return {"subject_name": s.name if s else "", "grade_name": g.name if g else ""}


def _iit_assess_scope(db, p, stmt):
    from ..services.iit_scope import only_iit
    return stmt.where(Assessment.category == "iit") if only_iit(p) else stmt


def _iit_assess_save(db, p, obj, data, is_new):
    from ..services.iit_scope import only_iit
    if only_iit(p):
        obj.category = "iit"  # the IIT admin's tests are always IIT Foundation tests


assessments = crud_router(Assessment, "/api/exams/assessments", "exams", search=["name"], exclude_write={"status"},
                          scope=_iit_assess_scope, before_save=_iit_assess_save)
def _sched_year(stmt, val):
    from ..services.years import current_year_id
    yid = current_year_id() if val == "current" else int(val) if str(val).isdigit() else None
    if yid is None:
        raise HTTPException(422, "Invalid academic year")
    return stmt.where(ExamSchedule.assessment_id.in_(select(Assessment.id).where(Assessment.academic_year_id == yid)))


def _iit_sched_scope(db, p, stmt):
    from ..services.iit_scope import only_iit
    return stmt.where(ExamSchedule.assessment_id.in_(select(Assessment.id).where(Assessment.category == "iit"))) if only_iit(p) else stmt


def _iit_sched_save(db, p, obj, data, is_new):
    from ..services.iit_scope import only_iit
    a = db.get(Assessment, obj.assessment_id) if obj.assessment_id else None
    if only_iit(p) and (not a or a.category != "iit"):
        raise HTTPException(403, "The IIT admin manages only IIT Foundation tests")


schedules = crud_router(ExamSchedule, "/api/exams/schedules", "exams", serializer=_sched_ser, default_sort="exam_date",
                        extra_filters={"academic_year_id": _sched_year}, scope=_iit_sched_scope, before_save=_iit_sched_save)
scales = crud_router(GradeScale, "/api/exams/grade-scales", "exams", default_sort="-min_percent")


def grade_for(db: Session, pct: float) -> tuple[str, str]:
    for g in db.scalars(select(GradeScale).where(GradeScale.is_archived.is_(False)).order_by(GradeScale.min_percent.desc())):
        if g.min_percent <= pct <= g.max_percent + 0.0001:
            return g.grade, g.remark
    return "", ""


def _check_marks_access(db, p, section_id, subject_id):
    if p.can("exams:write"):
        return
    if not teacher_can_subject(db, p, section_id, subject_id):
        raise HTTPException(403, "You are not assigned to teach this subject in this class")


@router.get("/marks-options", summary="Classes and subjects that have a paper in this exam, with how many marks are in")
def marks_options(assessment_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    from ..services.iit_scope import only_iit
    if only_iit(p) and (getattr(db.get(Assessment, assessment_id), "category", "") or "") != "iit":
        raise HTTPException(403, "The IIT admin sees only IIT Foundation tests")
    mine = None  # office staff see every class; a teacher sees only the class subjects they teach
    if not p.can("exams:write"):
        st = staff_for(db, p)
        if not st:
            raise HTTPException(403, "Not allowed")
        mine = {(sec_id, sub_id) for sec_id, sub_id in db.execute(select(TeacherAssignment.section_id, TeacherAssignment.subject_id).where(
            TeacherAssignment.staff_id == st.id, TeacherAssignment.is_archived.is_(False), TeacherAssignment.subject_id.is_not(None)))}
    a = db.get(Assessment, assessment_id)
    if not a:
        raise HTTPException(404, "Exam not found")
    scheds = db.scalars(select(ExamSchedule).where(ExamSchedule.assessment_id == a.id)).all()
    by_grade: dict[int, set[int]] = {}
    for sc in scheds:
        by_grade.setdefault(sc.grade_id, set()).add(sc.subject_id)
    secs = sorted(db.scalars(select(Section).where(Section.grade_id.in_(list(by_grade) or [-1]), *exam_section_conds(a))).all(), key=lambda s: (s.grade.order, s.name))
    subs = {s.id: s.name for s in db.scalars(select(Subject).where(Subject.id.in_({x for v in by_grade.values() for x in v} or {-1})))}
    counts = dict(((r[0], r[1]), r[2]) for r in db.execute(
        select(Student.section_id, Mark.subject_id, func.count(Mark.id)).join(Student, Student.id == Mark.student_id)
        .where(Mark.assessment_id == a.id, (Mark.marks_obtained.is_not(None)) | Mark.is_absent).group_by(Student.section_id, Mark.subject_id)))
    out = []
    for sec in secs:
        for sid in sorted(by_grade.get(sec.grade_id, ()), key=lambda i: subs.get(i, "")):
            if mine is not None and (sec.id, sid) not in mine:
                continue
            out.append({"key": f"{sec.id}-{sid}", "section_id": sec.id, "subject_id": sid, "label": f"{sec.label} · {subs.get(sid, '')}",
                        "entered": counts.get((sec.id, sid), 0)})
    return out


@router.get("/marks-sheet", summary="Marks entry sheet for one exam, class and subject")
def marks_sheet(assessment_id: int, section_id: int, subject_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    _check_marks_access(db, p, section_id, subject_id)
    a, sec = db.get(Assessment, assessment_id), db.get(Section, section_id)
    if not a or not sec:
        raise HTTPException(404, "Not found")
    sch = db.scalar(select(ExamSchedule).where(ExamSchedule.assessment_id == a.id, ExamSchedule.grade_id == sec.grade_id,
                                               ExamSchedule.subject_id == subject_id))
    studs = db.scalars(select(Student).where(Student.section_id == section_id, Student.status == "active").order_by(Student.roll_number, Student.first_name)).all()
    marks = {m.student_id: m for m in db.scalars(select(Mark).where(Mark.assessment_id == a.id, Mark.subject_id == subject_id,
                                                                     Mark.student_id.in_([s.id for s in studs] or [-1])))}
    return {"assessment": to_dict(a), "max_marks": sch.max_marks if sch else 100, "pass_marks": sch.pass_marks if sch else 35,
            "locked": a.status in ("approved", "published") and not p.has_role("super_admin"),
            "admin_override": a.status in ("approved", "published") and p.has_role("super_admin"),
            "has_paper": sch is not None, "status": a.status,
            "entered": sum(1 for m in marks.values() if m.marks_obtained is not None or m.is_absent),
            "rows": [{"student_id": s.id, "name": s.full_name, "roll_number": s.roll_number,
                      "mark_id": marks[s.id].id if s.id in marks else None,
                      "marks_obtained": marks[s.id].marks_obtained if s.id in marks else None,
                      "is_absent": marks[s.id].is_absent if s.id in marks else False,
                      "remarks": marks[s.id].remarks if s.id in marks else ""} for s in studs]}


class MarkEntry(BaseModel):
    student_id: int
    marks_obtained: float | None = None
    is_absent: bool = False
    remarks: str = ""


class MarksIn(BaseModel):
    assessment_id: int
    section_id: int
    subject_id: int
    entries: list[MarkEntry]
    reason: str = ""


def _save_marks(db: Session, p: Principal, body: MarksIn, request: Request) -> dict:
    _check_marks_access(db, p, body.section_id, body.subject_id)
    a, sec = db.get(Assessment, body.assessment_id), db.get(Section, body.section_id)
    if not a or not sec:
        raise HTTPException(404, "Exam or section not found")
    locked = a.status in ("approved", "published")
    if locked and not p.has_role("super_admin"):
        raise HTTPException(409, "Marks are locked for this exam. Submit a correction request instead.")
    # The admin may change anything, even after approval; each such change is kept in the audit log with a reason.
    reason = body.reason.strip()
    if locked and not reason:
        changed = False
        for e in body.entries:
            m = db.scalar(select(Mark).where(Mark.assessment_id == a.id, Mark.student_id == e.student_id, Mark.subject_id == body.subject_id))
            cur = (m.marks_obtained, m.is_absent) if m else (None, False)
            if cur != ((None if e.is_absent else e.marks_obtained), e.is_absent):
                changed = True
                break
        if changed:
            raise HTTPException(422, f"These marks are already {a.status}. Please give a reason for the change.")
    office = p.can("exams:write")
    sch = db.scalar(select(ExamSchedule).where(ExamSchedule.assessment_id == a.id, ExamSchedule.grade_id == sec.grade_id,
                                               ExamSchedule.subject_id == body.subject_id))
    mx = sch.max_marks if sch else 100
    valid = set(db.scalars(select(Student.id).where(Student.section_id == sec.id)))
    saved = 0
    for e in body.entries:
        if e.student_id not in valid:
            raise HTTPException(422, f"Student {e.student_id} not in this section")
        if not e.is_absent and e.marks_obtained is not None and not (0 <= e.marks_obtained <= mx):
            raise HTTPException(422, f"Marks must be between 0 and {mx:g}")
        m = db.scalar(select(Mark).where(Mark.assessment_id == a.id, Mark.student_id == e.student_id, Mark.subject_id == body.subject_id))
        if m:
            if (m.marks_obtained, m.is_absent) != (e.marks_obtained, e.is_absent):
                audit(db, p, "update", "marks", m.id, before={"marks": m.marks_obtained, "absent": m.is_absent},
                      after={"marks": e.marks_obtained, "absent": e.is_absent}, reason=reason, request=request)
        else:
            m = Mark(assessment_id=a.id, student_id=e.student_id, subject_id=body.subject_id)
            db.add(m)
            if office and (e.marks_obtained is not None or e.is_absent):
                db.flush()
                audit(db, p, "create", "marks", m.id, after={"marks": e.marks_obtained, "absent": e.is_absent,
                      "student_id": e.student_id, "subject_id": body.subject_id}, reason=reason, request=request)
        m.marks_obtained, m.is_absent, m.remarks, m.max_marks, m.entered_by = (None if e.is_absent else e.marks_obtained), e.is_absent, e.remarks, mx, p.id
        saved += 1
    if a.status in ("draft", "scheduled"):
        a.status = "marks_entry"
    db.flush()
    # Keep this class's results current so the office sees totals, grades and ranks as marks come in.
    compute_cards(db, a, sec.id)
    db.commit()
    return {"ok": True, "saved": saved}


@router.post("/marks", summary="Save marks for a class & subject (teachers: only assigned subjects)")
def save_marks(body: MarksIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    return _save_marks(db, p, body, request)


@router.post("/marks/import", summary="Bulk import marks from CSV: admission_number, marks_obtained, is_absent, remarks")
def import_marks(request: Request, assessment_id: int = Form(...), section_id: int = Form(...), subject_id: int = Form(...),
                       file: UploadFile = File(...), db: Session = Depends(get_db), p: Principal = Depends(current)):
    rows = list(csv.DictReader(io.StringIO(file.file.read().decode("utf-8-sig"))))
    by_adm = {s.admission_number: s.id for s in db.scalars(select(Student).where(Student.section_id == section_id))}
    entries, errors = [], []
    for i, r in enumerate(rows, 2):
        sid = by_adm.get((r.get("admission_number") or "").strip())
        if not sid:
            errors.append({"row": i, "error": "admission_number not in this section"})
            continue
        absent = (r.get("is_absent") or "").strip().lower() in ("1", "true", "yes", "ab")
        try:
            val = None if absent or not (r.get("marks_obtained") or "").strip() else float(r["marks_obtained"])
        except ValueError:
            errors.append({"row": i, "error": "marks_obtained must be a number"})
            continue
        entries.append(MarkEntry(student_id=sid, marks_obtained=val, is_absent=absent, remarks=r.get("remarks") or ""))
    if errors:
        return {"ok": False, "errors": errors}
    return _save_marks(db, p, MarksIn(assessment_id=assessment_id, section_id=section_id, subject_id=subject_id, entries=entries,
                                      reason="csv import"), request)


class CorrectionIn(BaseModel):
    mark_id: int
    new_marks: float
    reason: str = Field(min_length=5)


@router.post("/corrections", summary="Request a correction to locked marks")
def request_correction(body: CorrectionIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    m = db.get(Mark, body.mark_id)
    if not m:
        raise HTTPException(404, "Mark not found")
    s = db.get(Student, m.student_id)
    _check_marks_access(db, p, s.section_id, m.subject_id)
    if not 0 <= body.new_marks <= m.max_marks:
        raise HTTPException(422, "Invalid marks")
    c = MarkCorrectionRequest(mark_id=m.id, requested_by=p.id, new_marks=body.new_marks, reason=body.reason)
    db.add(c)
    db.flush()
    audit(db, p, "create", "mark_corrections", c.id, request=request)
    db.commit()
    return to_dict(c)


@router.get("/corrections")
def list_corrections(status: str = "pending", db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(MarkCorrectionRequest).where(MarkCorrectionRequest.status == status)
    if not p.can("exams:approve"):
        stmt = stmt.where(MarkCorrectionRequest.requested_by == p.id)
    out = []
    for c in db.scalars(stmt.order_by(MarkCorrectionRequest.id.desc())):
        m = db.get(Mark, c.mark_id)
        s, sub, a = db.get(Student, m.student_id), db.get(Subject, m.subject_id), db.get(Assessment, m.assessment_id)
        out.append(to_dict(c, extra={"student_name": s.full_name, "subject": sub.name, "exam": a.name, "old_marks": m.marks_obtained}))
    return out


class DecideIn(BaseModel):
    approve: bool


@router.post("/corrections/{cid}/decide", summary="Headmaster approves/rejects a marks correction (report cards recompute)")
def decide_correction(cid: int, body: DecideIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("exams:approve"))):
    c = db.get(MarkCorrectionRequest, cid)
    if not c or c.status != "pending":
        raise HTTPException(404, "Pending request not found")
    c.status, c.decided_by = ("approved" if body.approve else "rejected"), p.id
    if body.approve:
        m = db.get(Mark, c.mark_id)
        audit(db, p, "correct", "marks", m.id, before={"marks": m.marks_obtained}, after={"marks": c.new_marks}, reason=c.reason, request=request)
        m.marks_obtained, m.is_absent = c.new_marks, False
        db.flush()
        s = db.get(Student, m.student_id)
        compute_cards(db, db.get(Assessment, m.assessment_id), s.section_id)
    db.commit()
    return to_dict(c)


@router.post("/assessments/{aid}/approve-marks", summary="Headmaster approves and locks all marks for an exam")
def approve_marks(aid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("exams:approve"))):
    a = db.get(Assessment, aid) or _404()
    for m in db.scalars(select(Mark).where(Mark.assessment_id == aid)):
        m.status = "approved"
    a.status = "approved"
    audit(db, p, "approve", "assessments", aid, request=request)
    db.commit()
    return to_dict(a)


def _404():
    raise HTTPException(404, "Not found")


def compute_cards(db: Session, a: Assessment, section_id: int | None = None) -> int:
    stmt = select(Student).where(Student.status == "active", Student.is_archived.is_(False))
    if section_id:
        stmt = stmt.where(Student.section_id == section_id)
    elif a.grade_ids:
        stmt = stmt.where(Student.section_id.in_(select(Section.id).where(Section.grade_id.in_(a.grade_ids), *exam_section_conds(a))))
    studs = db.scalars(stmt).all()
    subj = {s.id: s.name for s in db.scalars(select(Subject))}
    by_section: dict[int, list[ReportCard]] = {}
    for s in studs:
        marks = db.scalars(select(Mark).where(Mark.assessment_id == a.id, Mark.student_id == s.id)).all()
        if not marks:
            continue
        rows, tot, mx, failed = [], 0.0, 0.0, False
        for m in sorted(marks, key=lambda m: subj.get(m.subject_id, "")):
            sec = db.get(Section, s.section_id)
            sch = db.scalar(select(ExamSchedule).where(ExamSchedule.assessment_id == a.id, ExamSchedule.subject_id == m.subject_id,
                                                       ExamSchedule.grade_id == (sec.grade_id if sec else -1)))
            pass_marks = sch.pass_marks if sch else m.max_marks * a.pass_percent / 100
            got = 0 if m.is_absent or m.marks_obtained is None else m.marks_obtained
            pct = 100 * got / m.max_marks if m.max_marks else 0
            res = "pass" if got >= pass_marks else "fail"
            failed |= res == "fail"
            rows.append({"subject_id": m.subject_id, "subject": subj.get(m.subject_id, ""), "max": m.max_marks, "obtained": got,
                         "absent": m.is_absent, "grade": grade_for(db, pct)[0], "result": res})
            tot += got
            mx += m.max_marks
        pct = round(100 * tot / mx, 2) if mx else 0
        rc = db.scalar(select(ReportCard).where(ReportCard.assessment_id == a.id, ReportCard.student_id == s.id))
        if not rc:
            rc = ReportCard(assessment_id=a.id, student_id=s.id)
            db.add(rc)
        rc.subjects, rc.total_obtained, rc.total_max, rc.percentage = rows, tot, mx, pct
        rc.overall_grade, rc.result = grade_for(db, pct)[0], "fail" if failed else "pass"
        by_section.setdefault(s.section_id, []).append(rc)
    for cards in by_section.values():
        if a.ranking_enabled:
            for i, rc in enumerate(sorted(cards, key=lambda c: -c.percentage), 1):
                rc.rank = i
        else:
            for rc in cards:
                rc.rank = None
    db.flush()
    return sum(len(v) for v in by_section.values())


@router.post("/assessments/{aid}/generate", summary="Compute report cards from saved marks")
def generate(aid: int, section_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("exams:write"))):
    a = db.get(Assessment, aid) or _404()
    n = compute_cards(db, a, section_id)
    db.commit()
    return {"ok": True, "report_cards": n}


@router.post("/assessments/{aid}/publish", summary="Publish report cards to students and parents (marks must be approved)")
def publish(aid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("exams:approve"))):
    a = db.get(Assessment, aid) or _404()
    if a.status != "approved":
        raise HTTPException(409, "Approve marks before publishing")
    compute_cards(db, a)
    now = datetime.now(timezone.utc)
    cards = db.scalars(select(ReportCard).where(ReportCard.assessment_id == aid)).all()
    for rc in cards:
        rc.is_published, rc.published_at = True, now
        s = db.get(Student, rc.student_id)
        notify(db, guardian_user_ids(db, s.id) + ([s.user_id] if s.user_id else []), f"Results published: {a.name}",
               f"{s.first_name}'s {a.name} report card is now available.", "exam", loop=getattr(request.app.state, "loop", None))
    a.status = "published"
    audit(db, p, "publish", "assessments", aid, after={"cards": len(cards)}, request=request)
    db.commit()
    return {"ok": True, "published": len(cards)}


@router.post("/assessments/{aid}/unpublish")
def unpublish(aid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("exams:approve"))):
    a = db.get(Assessment, aid) or _404()
    for rc in db.scalars(select(ReportCard).where(ReportCard.assessment_id == aid)):
        rc.is_published = False
    a.status = "approved"
    audit(db, p, "unpublish", "assessments", aid, request=request)
    db.commit()
    return {"ok": True}


class RemarksIn(BaseModel):
    teacher_remarks: str | None = None
    principal_remarks: str | None = None


@router.patch("/report-cards/{rid}/remarks")
def remarks(rid: int, body: RemarksIn, db: Session = Depends(get_db), p: Principal = Depends(current)):
    rc = db.get(ReportCard, rid) or _404()
    s = db.get(Student, rc.student_id)
    if body.principal_remarks is not None:
        if not p.can("exams:approve"):
            raise HTTPException(403, "Only the headmaster can add principal remarks")
        rc.principal_remarks = body.principal_remarks
    if body.teacher_remarks is not None:
        if not (p.can("exams:write") or s.section_id in teacher_section_ids(db, p)):
            raise HTTPException(403, "Not your class")
        rc.teacher_remarks = body.teacher_remarks
    db.commit()
    return to_dict(rc)


def _card_out(db, rc):
    s, a = db.get(Student, rc.student_id), db.get(Assessment, rc.assessment_id)
    return to_dict(rc, extra={"student_name": s.full_name, "roll_number": s.roll_number, "exam": a.name,
                              "section_id": s.section_id, "section_label": s.section.label if s.section else ""})


@router.get("/report-cards", summary="Report cards for staff (all) or for a student (published only for parents/students)")
def list_cards(assessment_id: int | None = None, section_id: int | None = None, student_id: int | None = None,
               db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(ReportCard)
    staff_view = p.can("exams:read")
    if not staff_view:
        secs = teacher_section_ids(db, p)
        allowed = accessible_student_ids(db, p) or set()
        if student_id:
            assert_student_access(db, p, student_id)
        ids = {student_id} if student_id else allowed
        stmt = stmt.where(ReportCard.student_id.in_(ids or [-1]))
        # parents & students only ever see published cards; teachers see their own classes' drafts
        if not secs:
            stmt = stmt.where(ReportCard.is_published.is_(True))
    if assessment_id:
        stmt = stmt.where(ReportCard.assessment_id == assessment_id)
    if section_id:
        stmt = stmt.where(ReportCard.student_id.in_(select(Student.id).where(Student.section_id == section_id)))
    if student_id and staff_view:
        stmt = stmt.where(ReportCard.student_id == student_id)
    return [_card_out(db, rc) for rc in db.scalars(stmt.order_by(ReportCard.id))]


@router.get("/report-cards/{rid}/pdf")
def card_pdf(rid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    rc = db.get(ReportCard, rid) or _404()
    if not p.can("exams:read"):
        assert_student_access(db, p, rc.student_id)
        if not rc.is_published and not teacher_section_ids(db, p):
            raise HTTPException(404, "Not found")
    s, a = db.get(Student, rc.student_id), db.get(Assessment, rc.assessment_id)
    y = db.get(AcademicYear, a.academic_year_id)
    buf = report_card_pdf(db.scalar(select(SchoolProfile)), rc, s, a, y.name if y else "", _attendance_upto(db, a, y, [s.id]).get(s.id))
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="report_{s.admission_number.replace("/", "-")}.pdf"'})


@router.get("/progress", summary="How far marks entry has got for an exam, by class and subject")
def progress(assessment_id: int, db: Session = Depends(get_db), p: Principal = Depends(require("exams:read"))):
    a = db.get(Assessment, assessment_id) or _404()
    subj = {s.id: s.name for s in db.scalars(select(Subject))}
    sched = db.scalars(select(ExamSchedule).where(ExamSchedule.assessment_id == a.id, ExamSchedule.is_archived.is_(False))).all()
    by_grade: dict[int, list[ExamSchedule]] = {}
    for e in sched:
        by_grade.setdefault(e.grade_id, []).append(e)
    secs = db.scalars(select(Section).where(Section.academic_year_id == a.academic_year_id, Section.is_archived.is_(False))).all()
    out = []
    for sec in sorted(secs, key=lambda x: (x.grade_id, x.name)):
        studs = list(db.scalars(select(Student.id).where(Student.section_id == sec.id, Student.status == "active")))
        for e in sorted(by_grade.get(sec.grade_id, []), key=lambda x: x.exam_date):
            ta = db.scalar(select(TeacherAssignment).where(TeacherAssignment.section_id == sec.id, TeacherAssignment.subject_id == e.subject_id,
                                                           TeacherAssignment.is_archived.is_(False)))
            st = db.get(Staff, ta.staff_id) if ta else None
            entered = db.scalar(select(func.count()).select_from(Mark).where(
                Mark.assessment_id == a.id, Mark.subject_id == e.subject_id, Mark.student_id.in_(studs or [-1]),
                (Mark.marks_obtained.is_not(None)) | Mark.is_absent.is_(True))) or 0
            out.append({"section_id": sec.id, "section": sec.label, "subject_id": e.subject_id, "subject": subj.get(e.subject_id, ""),
                        "exam_date": e.exam_date.isoformat(), "teacher": st.full_name if st else "", "students": len(studs), "entered": entered})
    return out


@router.get("/analysis", summary="Subject-wise and class-wise performance for an exam")
def analysis(assessment_id: int, db: Session = Depends(get_db), p: Principal = Depends(require("exams:read", "reports:read"))):
    rows = db.execute(select(Mark.subject_id, func.avg(100 * Mark.marks_obtained / Mark.max_marks), func.count())
                      .where(Mark.assessment_id == assessment_id, Mark.is_absent.is_(False)).group_by(Mark.subject_id)).all()
    subj = {s.id: s.name for s in db.scalars(select(Subject))}
    cards = db.scalars(select(ReportCard).where(ReportCard.assessment_id == assessment_id)).all()
    by_sec: dict[str, list[float]] = {}
    for rc in cards:
        s = db.get(Student, rc.student_id)
        by_sec.setdefault(s.section.label if s.section else "-", []).append(rc.percentage)
    return {"subjects": [{"subject": subj.get(sid, ""), "average_percent": round(avg or 0, 1), "students": n} for sid, avg, n in rows],
            "sections": [{"section": k, "average_percent": round(sum(v) / len(v), 1), "students": len(v)} for k, v in sorted(by_sec.items())],
            "pass_count": sum(1 for c in cards if c.result == "pass"), "fail_count": sum(1 for c in cards if c.result == "fail")}


# ───────────── Homework & study materials ─────────────
hw = APIRouter(prefix="/api/homework", tags=["homework"])


class HomeworkIn(BaseModel):
    section_id: int
    subject_id: int
    title: str = Field(min_length=2)
    description: str = ""
    due_date: date
    max_marks: float | None = None
    links: list[str] = []
    allow_late: bool = True


def _hw_ser(db, h: Homework):
    sub, sec = db.get(Subject, h.subject_id), db.get(Section, h.section_id)
    atts = db.scalars(select(HomeworkAttachment).where(HomeworkAttachment.homework_id == h.id, HomeworkAttachment.is_archived.is_(False)))
    n_sub = db.scalar(select(func.count()).select_from(HomeworkSubmission).where(HomeworkSubmission.homework_id == h.id))
    return to_dict(h, extra={"subject_name": sub.name if sub else "", "section_label": sec.label if sec else "", "submissions": n_sub,
                             "attachments": [{"id": a.id, "name": a.original_name, "url": sign_key(a.file_key)} for a in atts]})


@hw.post("", summary="Create homework (teachers: only for assigned class+subject)")
def create_hw(body: HomeworkIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    if not p.can("homework:write") and not teacher_can_subject(db, p, body.section_id, body.subject_id):
        raise HTTPException(403, "You are not assigned to this class and subject")
    if not st:
        raise HTTPException(422, "No staff profile linked to your account")
    if body.due_date < date.today():
        raise HTTPException(422, "Due date cannot be in the past")
    h = Homework(**body.model_dump(), staff_id=st.id, assigned_date=date.today())
    db.add(h)
    db.flush()
    sec = db.get(Section, h.section_id)
    ids = []
    for s in db.scalars(select(Student).where(Student.section_id == h.section_id, Student.status == "active")):
        ids += guardian_user_ids(db, s.id) + ([s.user_id] if s.user_id else [])
    notify(db, ids, f"New homework: {h.title}", f"{sec.label if sec else ''} — due {h.due_date:%d-%m-%Y}", "homework", channels=(),
           loop=getattr(request.app.state, "loop", None))
    audit(db, p, "create", "homework", h.id, request=request)
    db.commit()
    return _hw_ser(db, h)


@hw.post("/{hid}/attachments")
async def add_attachment(hid: int, file: UploadFile = File(...), db: Session = Depends(get_db), p: Principal = Depends(current)):
    h = db.get(Homework, hid) or _404()
    st = staff_for(db, p)
    if not p.can("homework:write") and not (st and st.id == h.staff_id):
        raise HTTPException(403, "Only the teacher who set this homework can attach files")
    key, name = await save_upload(file, f"homework/{hid}")
    db.add(HomeworkAttachment(homework_id=hid, file_key=key, original_name=name))
    db.commit()
    return _hw_ser(db, h)


@hw.get("", summary="Homework visible to you (teacher: own classes; student: own class; parent: children's classes)")
def list_hw(section_id: int | None = None, student_id: int | None = None, year_id: int | None = None,
            db: Session = Depends(get_db), p: Principal = Depends(current)):
    # one academic year at a time (default: the current one); a section picked already fixes the year
    stmt = select(Homework).where(Homework.is_archived.is_(False))
    if not section_id:
        stmt = stmt.where(Homework.section_id.in_(sections_in_year(year_id)))
    if not (p.can("homework:read") or staff_for(db, p)):
        from .checkins import now_local
        stmt = stmt.where(Homework.assigned_date <= now_local().date())  # students and parents see homework once it is set
    if p.can("homework:read"):
        secs = None
    else:
        secs = set(teacher_section_ids(db, p))
        if p.has_role("student") and (s := student_for(db, p)) and s.section_id:
            secs.add(s.section_id)
        if p.has_role("parent"):
            kids = parent_student_ids(db, p)
            if student_id:
                kids &= {student_id}
            secs |= set(db.scalars(select(Student.section_id).where(Student.id.in_(kids or [-1]))))
        stmt = stmt.where(Homework.section_id.in_(secs or [-1]))
    if section_id:
        stmt = stmt.where(Homework.section_id == section_id)
    out = []
    me_student = student_for(db, p) if p.has_role("student") else None
    for h in db.scalars(stmt.order_by(Homework.due_date.desc()).limit(200)):
        d = _hw_ser(db, h)
        sid = (me_student.id if me_student else None) or student_id
        if sid:
            sub = db.scalar(select(HomeworkSubmission).where(HomeworkSubmission.homework_id == h.id, HomeworkSubmission.student_id == sid))
            d["my_submission"] = to_dict(sub, extra={"url": sign_key(sub.file_key) if sub.file_key else ""}) if sub else None
        out.append(d)
    return out


@hw.post("/{hid}/submit", summary="Student submits (or resubmits) homework with text and/or a file")
async def submit(hid: int, request: Request, text: str = Form(""), file: UploadFile | None = File(None),
                 db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = student_for(db, p)
    h = db.get(Homework, hid)
    if not s or not h or s.section_id != h.section_id:
        raise HTTPException(403, "This homework is not assigned to you")
    late = date.today() > h.due_date
    if late and not h.allow_late:
        raise HTTPException(409, "Late submissions are closed for this homework")
    if not text.strip() and not file:
        raise HTTPException(422, "Add text or a file")
    sub = db.scalar(select(HomeworkSubmission).where(HomeworkSubmission.homework_id == hid, HomeworkSubmission.student_id == s.id))
    if sub and sub.status == "reviewed":
        raise HTTPException(409, "Already reviewed by the teacher")
    if not sub:
        sub = HomeworkSubmission(homework_id=hid, student_id=s.id, attempt=0)
        db.add(sub)
    sub.text, sub.submitted_at, sub.is_late, sub.status, sub.attempt = text, datetime.now(timezone.utc), late, "submitted", (sub.attempt or 0) + 1
    if file:
        sub.file_key, sub.original_name = await save_upload(file, f"submissions/{hid}")
    db.commit()
    return to_dict(sub)


@hw.get("/{hid}/submissions")
def submissions(hid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    h = db.get(Homework, hid) or _404()
    if not p.can("homework:read") and h.section_id not in teacher_section_ids(db, p):
        raise HTTPException(403, "Not your class")
    subs = {x.student_id: x for x in db.scalars(select(HomeworkSubmission).where(HomeworkSubmission.homework_id == hid))}
    out = []
    for s in db.scalars(select(Student).where(Student.section_id == h.section_id, Student.status == "active").order_by(Student.roll_number)):
        x = subs.get(s.id)
        out.append({"student_id": s.id, "name": s.full_name, "roll_number": s.roll_number,
                    "submission": to_dict(x, extra={"url": sign_key(x.file_key) if x.file_key else ""}) if x else None})
    return out


class ReviewIn(BaseModel):
    marks: float | None = None
    feedback: str = ""
    status: str = Field(default="reviewed", pattern=r"^(reviewed|returned)$")


@hw.post("/submissions/{sid}/review", summary="Teacher reviews a submission (marks + feedback, or return for resubmission)")
def review(sid: int, body: ReviewIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    x = db.get(HomeworkSubmission, sid) or _404()
    h = db.get(Homework, x.homework_id)
    if not p.can("homework:write") and not teacher_can_subject(db, p, h.section_id, h.subject_id):
        raise HTTPException(403, "Not your class")
    if body.marks is not None and h.max_marks is not None and not 0 <= body.marks <= h.max_marks:
        raise HTTPException(422, "Invalid marks")
    x.marks, x.feedback, x.status = body.marks, body.feedback, body.status
    s = db.get(Student, x.student_id)
    notify(db, ([s.user_id] if s.user_id else []) + guardian_user_ids(db, s.id), f"Homework {body.status}: {h.title}",
           body.feedback[:200], "homework", channels=(), loop=getattr(request.app.state, "loop", None))
    db.commit()
    return to_dict(x)


@hw.get("/report/completion", summary="Homework completion by section")
def completion(section_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    secs = None if p.can("homework:read") else teacher_section_ids(db, p)
    if secs is not None and not secs:
        raise HTTPException(403, "Not allowed")
    stmt = select(Homework).where(Homework.is_archived.is_(False))
    if section_id:
        stmt = stmt.where(Homework.section_id == section_id)
    if secs is not None:
        stmt = stmt.where(Homework.section_id.in_(secs))
    out = []
    for h in db.scalars(stmt.order_by(Homework.due_date.desc()).limit(100)):
        strength = db.scalar(select(func.count()).select_from(Student).where(Student.section_id == h.section_id, Student.status == "active"))
        n = db.scalar(select(func.count()).select_from(HomeworkSubmission).where(HomeworkSubmission.homework_id == h.id))
        late = db.scalar(select(func.count()).select_from(HomeworkSubmission).where(HomeworkSubmission.homework_id == h.id, HomeworkSubmission.is_late.is_(True)))
        sec, sub = db.get(Section, h.section_id), db.get(Subject, h.subject_id)
        out.append({"homework_id": h.id, "title": h.title, "section": sec.label if sec else "", "subject": sub.name if sub else "",
                    "due_date": h.due_date.isoformat(), "strength": strength, "submitted": n, "late": late,
                    "completion_percent": round(100 * n / strength, 1) if strength else 0})
    return out


@hw.post("/materials", summary="Upload study material (file and/or link)")
async def add_material(request: Request, title: str = Form(...), grade_id: int = Form(...), subject_id: int = Form(...),
                       description: str = Form(""), link: str = Form(""), file: UploadFile | None = File(None),
                       db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.can("homework:write") or p.has_role("teacher")):
        raise HTTPException(403, "Not allowed")
    if p.has_role("teacher") and not p.can("homework:write"):
        secs = teacher_section_ids(db, p, subject_id)
        if not db.scalar(select(Section.id).where(Section.id.in_(secs or [-1]), Section.grade_id == grade_id)):
            raise HTTPException(403, "You don't teach this subject in this grade")
    m = StudyMaterial(title=title, grade_id=grade_id, subject_id=subject_id, description=description, link=link, uploaded_by=p.id)
    if file:
        m.file_key, m.original_name = await save_upload(file, "materials")
    if not m.file_key and not link:
        raise HTTPException(422, "Add a file or a link")
    db.add(m)
    db.commit()
    return to_dict(m)


@hw.get("/materials")
def list_materials(grade_id: int | None = None, subject_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(StudyMaterial).where(StudyMaterial.is_archived.is_(False))
    if not (p.can("homework:read") or p.has_role("teacher")):
        grades = set()
        sids = accessible_student_ids(db, p) or set()
        for s in db.scalars(select(Student).where(Student.id.in_(sids or [-1]))):
            if s.section:
                grades.add(s.section.grade_id)
        stmt = stmt.where(StudyMaterial.grade_id.in_(grades or [-1]))
    if grade_id:
        stmt = stmt.where(StudyMaterial.grade_id == grade_id)
    if subject_id:
        stmt = stmt.where(StudyMaterial.subject_id == subject_id)
    subj = {s.id: s.name for s in db.scalars(select(Subject))}
    grs = {g.id: g.name for g in db.scalars(select(Grade))}
    return [to_dict(m, extra={"subject_name": subj.get(m.subject_id, ""), "grade_name": grs.get(m.grade_id, ""),
                              "url": sign_key(m.file_key) if m.file_key else m.link}) for m in db.scalars(stmt.order_by(StudyMaterial.id.desc()))]


@hw.delete("/materials/{mid}")
def del_material(mid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    m = db.get(StudyMaterial, mid) or _404()
    if not p.can("homework:write") and m.uploaded_by != p.id:
        raise HTTPException(403, "Not allowed")
    m.is_archived = True
    db.commit()
    return {"ok": True}


def _attendance_upto(db: Session, a: Assessment, y, student_ids: list[int]) -> dict[int, dict]:
    """Daily attendance from the start of the school year to the exam's last paper (or today, if sooner)."""
    last = db.scalar(select(func.max(ExamSchedule.exam_date)).where(ExamSchedule.assessment_id == a.id, ExamSchedule.is_archived.is_(False)))
    to = min(last or date.today(), date.today())
    start = getattr(y, "start_date", None) or date(to.year if to.month >= 6 else to.year - 1, 6, 1)
    rows = db.execute(select(Attendance.student_id, Attendance.status, func.count()).where(
        Attendance.student_id.in_(student_ids), Attendance.period_number == 0, Attendance.date >= start, Attendance.date <= to)
        .group_by(Attendance.student_id, Attendance.status)).all()
    out: dict[int, dict] = {}
    for sid, st, n in rows:
        d = out.setdefault(sid, {"present": 0.0, "marked": 0, "to": to})
        d["marked"] += n
        d["present"] += n if st in ("present", "late") else (0.5 * n if st == "half_day" else 0)
    for d in out.values():
        d["percent"] = 100 * d["present"] / d["marked"] if d["marked"] else 0
    return out


@router.get("/assessments/{aid}/report-cards.pdf", summary="Print every report card of a class for one exam, one page per student")
def class_cards_pdf(aid: int, section_id: int, db: Session = Depends(get_db), p: Principal = Depends(require("exams:read"))):
    a = db.get(Assessment, aid) or _404()
    y = db.get(AcademicYear, a.academic_year_id)
    studs = {s.id: s for s in db.scalars(select(Student).where(Student.section_id == section_id))}
    cards = db.scalars(select(ReportCard).where(ReportCard.assessment_id == aid, ReportCard.student_id.in_(list(studs)))).all()
    cards = sorted(cards, key=lambda c: (studs[c.student_id].roll_number or 9999, studs[c.student_id].first_name))
    att = _attendance_upto(db, a, y, list(studs))
    buf = report_cards_pdf(db.scalar(select(SchoolProfile)), [(c, studs[c.student_id], att.get(c.student_id)) for c in cards], a, y.name if y else "")
    sec = db.get(Section, section_id)
    name = f"report_cards_{a.name}_{sec.label if sec else section_id}".replace(" ", "_").replace("/", "-")
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})

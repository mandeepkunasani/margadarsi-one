"""Learning and care: online MCQ tests with weak topics, parent-teacher meeting slots, health records, syllabus and
weekly lesson plans, results insights for staff and the feedback box. Messages go to the portal only."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..services.years import sections_in_year
from ..db import get_db
from ..deps import (Principal, audit, class_teacher_section_ids, current, parent_student_ids, staff_for, student_for,
                    teacher_can_subject, teacher_section_ids, to_dict)
from ..models import (Assessment, DbBackup, Feedback, Grade, HealthRecord, LessonPlan, Mark, ProctorFrame, PtmSlot, Quiz, QuizAttempt, QuizQuestion,
                      QuizSession,
                      Section, Staff, Student, Subject, SyllabusUnit, TeacherAssignment, User)
from ..services.gps import staff_with_roles
from ..services.notify import notify
from .attendance import guardian_user_ids

router = APIRouter(prefix="/api/learn", tags=["learning"])
backups = APIRouter(prefix="/api/backups", tags=["backups"])
LEADERS = ("super_admin", "chairman", "director", "principal")
REVIEWERS = ("super_admin", "principal")
HEALTH_STAFF = ("super_admin", "principal", "nurse")


def _404(what="Not found"):
    raise HTTPException(404, what)


def _403(what="This is not available for your account"):
    raise HTTPException(403, what)


def _leader(p: Principal) -> bool:
    return p.has_role(*LEADERS)


def _staff_name(st: Staff | None) -> str:
    return f"{st.first_name} {st.last_name}".strip() if st else ""


def _sec_label(db: Session, sid: int | None) -> str:
    s = db.get(Section, sid) if sid else None
    return s.label if s else ""


def _sub_name(db: Session, sid: int | None) -> str:
    s = db.get(Subject, sid) if sid else None
    return s.name if s else ""


def _family_sections(db: Session, p: Principal) -> dict[int, list[Student]]:
    """Sections of the children this parent or student may act for, with those children."""
    ids = set(parent_student_ids(db, p)) if p.has_role("parent") else set()
    me = student_for(db, p) if p.has_role("student") else None
    if me:
        ids.add(me.id)
    out: dict[int, list[Student]] = defaultdict(list)
    for s in db.scalars(select(Student).where(Student.id.in_(ids or {0}), Student.status == "active")):
        if s.section_id:
            out[s.section_id].append(s)
    return out


def _my_child(db: Session, p: Principal, student_id: int | None) -> Student:
    fam = [s for kids in _family_sections(db, p).values() for s in kids]
    if student_id is None and len(fam) == 1:
        return fam[0]
    s = next((x for x in fam if x.id == student_id), None)
    return s or _403("Pick one of your own children")


def _teaches(db: Session, p: Principal, section_id: int, subject_id: int | None = None) -> bool:
    if _leader(p):
        return True
    from ..services.iit_scope import is_iit_section, is_iit_subject, only_iit
    if only_iit(p):
        return is_iit_section(db, section_id) and (subject_id is None or is_iit_subject(db, subject_id))
    if subject_id is not None and teacher_can_subject(db, p, section_id, subject_id):
        return True
    return section_id in class_teacher_section_ids(db, p)


# ═════════════ Online MCQ tests ═════════════
class QIn(BaseModel):
    text: str = Field(min_length=2)
    options: list[str] = Field(min_length=2, max_length=6)
    answer: int = 0
    topic: str = ""
    marks: float = 1


class QuizIn(BaseModel):
    title: str = Field(min_length=2)
    section_id: int
    section_ids: list[int] | None = None  # write the test in these sections too (the whole class)
    all_sections: bool = False  # every section of this class (IIT sections stay with IIT sections)
    subject_id: int
    instructions: str = ""
    opens_on: date | None = None
    due_on: date | None = None
    minutes: int | None = None
    status: str = "draft"
    show_answers: bool = True
    proctored: bool = True
    questions: list[QIn] = []


def qsecs(q: Quiz) -> list[int]:
    return list(dict.fromkeys([q.section_id] + [int(x) for x in (q.section_ids or [])]))


def _watch_secs(db: Session, p: Principal, q: Quiz) -> list[int]:
    """Sections whose students this staff member sees for this test: leaders and the IIT admin see every section;
    a teacher sees only the sections they teach this subject in (or are class teacher of)."""
    from ..services.iit_scope import only_iit
    secs = qsecs(q)
    if _leader(p) or only_iit(p):
        return [x for x in secs if _teaches(db, p, x, q.subject_id)]
    mine = set(teacher_section_ids(db, p, q.subject_id)) | set(class_teacher_section_ids(db, p))
    return [x for x in secs if x in mine or (q.subject_id and teacher_can_subject(db, p, x, q.subject_id))]


def _quiz_visible(db: Session, p: Principal, q: Quiz) -> str:
    """'staff' when they can manage it, 'family' when they can take it, else ''."""
    if _watch_secs(db, p, q):
        return "staff"
    if q.status != "draft" and set(qsecs(q)) & set(_family_sections(db, p)):
        return "family"
    return ""


def _secs_label(db: Session, q: Quiz) -> str:
    secs = qsecs(q)
    if len(secs) == 1:
        return _sec_label(db, secs[0])
    objs = [db.get(Section, x) for x in secs]
    g = objs[0].grade.name if objs and objs[0] and objs[0].grade else ""
    return f"{g} — {len(secs)} sections ({', '.join(o.name for o in objs if o)})"


def _questions(db: Session, quiz_id: int) -> list[QuizQuestion]:
    return list(db.scalars(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz_id, QuizQuestion.is_archived.is_(False))
                           .order_by(QuizQuestion.number, QuizQuestion.id)))


def _quiz_row(db: Session, q: Quiz, fam: dict[int, list[Student]] | None = None) -> dict:
    qs = _questions(db, q.id)
    d = to_dict(q, extra={"section": _secs_label(db, q), "sections": len(qsecs(q)), "subject": _sub_name(db, q.subject_id),
                          "teacher": _staff_name(db.get(Staff, q.staff_id) if q.staff_id else None),
                          "questions": len(qs), "total": sum(x.marks for x in qs),
                          "attempts": len(list(db.scalars(select(QuizAttempt.id).where(QuizAttempt.quiz_id == q.id, QuizAttempt.is_archived.is_(False)))))})
    if fam is not None:
        kids = [k for sid in qsecs(q) for k in fam.get(sid, [])]
        mine = {a.student_id: a for a in db.scalars(select(QuizAttempt).where(QuizAttempt.is_archived.is_(False),
            QuizAttempt.quiz_id == q.id, QuizAttempt.student_id.in_([k.id for k in kids] or [0])))}
        d["children"] = [{"student_id": k.id, "name": k.full_name, "score": mine[k.id].score if k.id in mine else None,
                          "done": k.id in mine} for k in kids]
    return d


@router.get("/quizzes")
def list_quizzes(section_id: int | None = None, year_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(Quiz).where(Quiz.is_archived.is_(False)).order_by(Quiz.opens_on.desc(), Quiz.id.desc())
    if section_id:
        stmt = stmt.where(Quiz.section_id == section_id)
    else:
        stmt = stmt.where(Quiz.section_id.in_(sections_in_year(year_id)))  # one academic year at a time
    if _leader(p):
        return [_quiz_row(db, q) for q in db.scalars(stmt.limit(300))]
    from ..services.iit_scope import iit_section_ids_q, only_iit
    if only_iit(p):
        from ..services.iit_scope import iit_subject_ids_q
        return [_quiz_row(db, q) for q in db.scalars(stmt.where(Quiz.section_id.in_(iit_section_ids_q()), Quiz.subject_id.in_(iit_subject_ids_q())).limit(300))]
    mine = teacher_section_ids(db, p) | class_teacher_section_ids(db, p)
    fam = _family_sections(db, p)
    want = mine | set(fam)
    out = []
    cand = [q for q in db.scalars(stmt.where((Quiz.section_id.in_(want or {0})) | (Quiz.section_ids.is_not(None))).limit(3000))
            if set(qsecs(q)) & want][:300]
    for q in cand:
        kind = _quiz_visible(db, p, q)
        if kind == "staff":
            out.append(_quiz_row(db, q))
        elif kind == "family":
            out.append(_quiz_row(db, q, fam))
    return out


def _save_questions(db: Session, quiz: Quiz, qs: list[QIn]):
    for old in _questions(db, quiz.id):
        old.is_archived = True
    for i, x in enumerate(qs, 1):
        opts = [o.strip() for o in x.options if o.strip()]
        if len(opts) < 2:
            raise HTTPException(422, f"Question {i} needs at least two options")
        if not 0 <= x.answer < len(opts):
            raise HTTPException(422, f"Question {i}: pick which option is correct")
        db.add(QuizQuestion(quiz_id=quiz.id, number=i, text=x.text.strip(), options=opts, answer=x.answer,
                            topic=x.topic.strip()[:100] or "General", marks=x.marks or 1))


@router.post("/quizzes")
def create_quiz(body: QuizIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    secs = _pick_sections(db, p, body)
    if body.status not in ("draft", "open", "closed"):
        raise HTTPException(422, "Status must be draft, open or closed")
    if body.status == "open" and not body.questions:
        raise HTTPException(422, "Add at least one question before opening the test")
    st = staff_for(db, p)
    q = Quiz(**body.model_dump(exclude={"questions", "section_ids", "all_sections"}), section_ids=secs if len(secs) > 1 else None,
             staff_id=st.id if st else None)
    db.add(q)
    db.flush()
    _save_questions(db, q, body.questions)
    audit(db, p, "create", "quizzes", q.id, after={"title": q.title}, request=request)
    if q.status == "open":
        _announce_quiz(db, q, request)
    db.commit()
    return _quiz_row(db, q)


def _pick_sections(db: Session, p: Principal, body) -> list[int]:
    """The sections writing the test: one section, a chosen list, or the whole class. Each must be one the person may set it for."""
    base = db.get(Section, body.section_id) or _404()
    if body.all_sections:
        iit = (base.name or "").upper().startswith("IIT")
        secs = [x.id for x in db.scalars(select(Section).where(Section.grade_id == base.grade_id, Section.academic_year_id == base.academic_year_id,
                                                             Section.is_archived.is_(False)).order_by(Section.name))
                if (x.name or "").upper().startswith("IIT") == iit]
    else:
        secs = list(dict.fromkeys([body.section_id] + list(body.section_ids or [])))
    ok = [x for x in secs if _teaches(db, p, x, body.subject_id)]
    if body.section_id not in ok:
        _403("You can set tests only for classes and subjects you teach")
    return [body.section_id] + [x for x in ok if x != body.section_id]


def _announce_quiz(db: Session, q: Quiz, request: Request):
    kids = list(db.scalars(select(Student.id).where(Student.section_id.in_(qsecs(q)), Student.status == "active")))
    users = {u for k in kids for u in guardian_user_ids(db, k)} | set(db.scalars(select(Student.user_id).where(Student.id.in_(kids or [0]),
                                                                                             Student.user_id.is_not(None))))
    due = f" Due {q.due_on.strftime('%d %b')}." if q.due_on else ""
    notify(db, users, f"New online test: {q.title}", f"{_sub_name(db, q.subject_id)} for {_secs_label(db, q)}.{due}",
           "homework", link="/tests", channels=(), loop=getattr(request.app.state, "loop", None))


@router.put("/quizzes/{qid}")
def update_quiz(qid: int, body: QuizIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = db.get(Quiz, qid) or _404()
    if _quiz_visible(db, p, q) != "staff" or not _teaches(db, p, body.section_id, body.subject_id):
        _403("Only the subject teacher, class teacher or school leaders can change this test")
    taken = db.scalar(select(QuizAttempt.id).where(QuizAttempt.quiz_id == q.id, QuizAttempt.is_archived.is_(False))) is not None
    was = q.status
    for k, v in body.model_dump(exclude={"questions", "section_ids", "all_sections"}).items():
        if taken and k in ("section_id", "subject_id"):
            continue
        setattr(q, k, v)
    if not taken and (body.all_sections or body.section_ids):
        secs = _pick_sections(db, p, body)
        q.section_ids = secs if len(secs) > 1 else None
    if body.questions and not taken:
        _save_questions(db, q, body.questions)
    elif body.questions and taken:
        # after students have answered, only wording and topics may change, so scores stay fair
        old = _questions(db, q.id)
        if len(old) != len(body.questions):
            raise HTTPException(409, "Students have already taken this test, so questions can't be added or removed")
        for o, n in zip(old, body.questions):
            if n.answer != o.answer:
                raise HTTPException(409, "Students have already taken this test, so the correct answers can't change")
            o.text, o.topic = n.text.strip(), (n.topic.strip()[:100] or "General")
    if q.status == "open" and not _questions(db, q.id):
        raise HTTPException(422, "Add at least one question before opening the test")
    audit(db, p, "update", "quizzes", q.id, after={"status": q.status}, request=request)
    if was == "draft" and q.status == "open":
        _announce_quiz(db, q, request)
    db.commit()
    return _quiz_row(db, q)


@router.delete("/quizzes/{qid}")
def delete_quiz(qid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = db.get(Quiz, qid) or _404()
    if _quiz_visible(db, p, q) != "staff":
        _403()
    q.is_archived = True
    audit(db, p, "archive", "quizzes", q.id, request=request)
    db.commit()
    return {"ok": True}


@router.get("/quizzes/{qid}")
def get_quiz(qid: int, student_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = db.get(Quiz, qid)
    if not q or q.is_archived:
        _404()
    kind = _quiz_visible(db, p, q)
    if not kind:
        _403()
    qs = _questions(db, q.id)
    out = _quiz_row(db, q, _family_sections(db, p) if kind == "family" else None)
    attempt = None
    if kind == "family":
        kid = _my_child(db, p, student_id) if student_id or p.has_role("student") else None
        if kid:
            attempt = db.scalar(select(QuizAttempt).where(QuizAttempt.quiz_id == q.id, QuizAttempt.student_id == kid.id, QuizAttempt.is_archived.is_(False)))
    reveal = kind == "staff" or (attempt is not None and q.show_answers)
    out["items"] = [{"id": x.id, "number": x.number, "text": x.text, "options": x.options, "topic": x.topic, "marks": x.marks,
                     **({"answer": x.answer} if reveal else {}),
                     **({"chosen": (attempt.answers or {}).get(str(x.id))} if attempt else {})} for x in qs]
    out["attempt"] = to_dict(attempt) if attempt else None
    return out


class AttemptIn(BaseModel):
    student_id: int | None = None
    answers: dict[str, int]


@router.post("/quizzes/{qid}/attempt")
def take_quiz(qid: int, body: AttemptIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = db.get(Quiz, qid) or _404()
    if q.is_archived or _quiz_visible(db, p, q) != "family":
        _403("This test isn't for your class")
    kid = _my_child(db, p, body.student_id)
    if kid.section_id not in qsecs(q):
        _403("This test is for another class")
    today = date.today()
    if q.status != "open" or (q.opens_on and today < q.opens_on):
        raise HTTPException(409, "This test isn't open")
    if q.due_on and today > q.due_on:
        raise HTTPException(409, "The last day for this test has passed")
    if db.scalar(select(QuizAttempt.id).where(QuizAttempt.quiz_id == q.id, QuizAttempt.student_id == kid.id, QuizAttempt.is_archived.is_(False))):
        raise HTTPException(409, f"{kid.first_name} has already taken this test")
    sess = None
    if q.proctored:
        sess = db.scalar(select(QuizSession).where(QuizSession.quiz_id == q.id, QuizSession.student_id == kid.id, QuizSession.is_archived.is_(False)))
        if not sess or sess.status != "live" or not (sess.camera_ok and sess.screen_ok):
            raise HTTPException(409, "This test is watched: share your camera and screen first" if not sess or sess.status == "live"
                                else "The teacher stopped this test for you")
        if not sess.last_seen_at or datetime.now(timezone.utc) - _aware(sess.last_seen_at) > timedelta(seconds=120):
            raise HTTPException(409, "Your camera and screen stopped reaching the school. Share them again, then hand in.")
        sess.status = "submitted"
    qs = _questions(db, q.id)
    score = sum(x.marks for x in qs if body.answers.get(str(x.id)) == x.answer)
    a = QuizAttempt(quiz_id=q.id, student_id=kid.id, answers={k: v for k, v in body.answers.items()},
                    score=score, total=sum(x.marks for x in qs), submitted_at=datetime.now(timezone.utc))
    db.add(a)
    db.flush()
    audit(db, p, "attempt", "quiz_attempts", a.id, after={"quiz": q.id, "student": kid.id, "score": score}, request=request)
    db.commit()
    return get_quiz(qid, kid.id, db, p)


@router.get("/quizzes/{qid}/results")
def quiz_results(qid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = db.get(Quiz, qid) or _404()
    if _quiz_visible(db, p, q) != "staff":
        _403()
    qs = _questions(db, q.id)
    attempts = {a.student_id: a for a in db.scalars(select(QuizAttempt).where(QuizAttempt.quiz_id == q.id, QuizAttempt.is_archived.is_(False)))}
    vis = _watch_secs(db, p, q)
    kids = list(db.scalars(select(Student).where(Student.section_id.in_(vis or [0]), Student.status == "active")
                           .order_by(Student.section_id, Student.roll_number, Student.first_name)))
    attempts = {k: v for k, v in attempts.items() if k in {x.id for x in kids}}
    topic = defaultdict(lambda: [0, 0])
    per_q = []
    for x in qs:
        right = sum(1 for a in attempts.values() if (a.answers or {}).get(str(x.id)) == x.answer)
        per_q.append({"number": x.number, "text": x.text, "topic": x.topic, "right": right, "of": len(attempts)})
        topic[x.topic][0] += right
        topic[x.topic][1] += len(attempts)
    total = sum(x.marks for x in qs)
    return {"quiz": _quiz_row(db, q), "total": total,
            "students": [{"student_id": k.id, "roll": k.roll_number, "name": k.full_name, "section": _sec_label(db, k.section_id),
                          "score": attempts[k.id].score if k.id in attempts else None,
                          "percent": round(100 * attempts[k.id].score / total) if k.id in attempts and total else None}
                         for k in kids],
            "questions": per_q,
            "topics": sorted([{"topic": t, "percent": round(100 * r / n) if n else None} for t, (r, n) in topic.items()],
                             key=lambda r: (r["percent"] is None, r["percent"] or 0))}


@router.get("/weak-topics")
def weak_topics(student_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    """Per topic, how many test questions this child answered right; under 60% is a topic to practise."""
    if student_id is None or not (p.can("students:read") or _staff_sees_student(db, p, student_id)):
        kid = _my_child(db, p, student_id)
        student_id = kid.id
    kid = db.get(Student, student_id) or _404()
    tally = defaultdict(lambda: {"right": 0, "of": 0, "subject": ""})
    tests = []
    for a in db.scalars(select(QuizAttempt).where(QuizAttempt.student_id == kid.id, QuizAttempt.is_archived.is_(False)).order_by(QuizAttempt.id.desc())):
        q = db.get(Quiz, a.quiz_id)
        if not q or q.is_archived:
            continue
        sub = _sub_name(db, q.subject_id)
        tests.append({"quiz_id": q.id, "title": q.title, "subject": sub, "score": a.score, "total": a.total,
                      "date": a.submitted_at.date().isoformat()})
        for x in _questions(db, q.id):
            t = tally[(sub, x.topic)]
            t["subject"] = sub
            t["of"] += 1
            t["right"] += 1 if (a.answers or {}).get(str(x.id)) == x.answer else 0
    topics = [{"subject": s, "topic": t, "right": v["right"], "of": v["of"], "percent": round(100 * v["right"] / v["of"]),
               "weak": v["right"] / v["of"] < 0.6} for (s, t), v in tally.items() if v["of"]]
    topics.sort(key=lambda r: r["percent"])
    return {"student": {"id": kid.id, "name": kid.full_name, "section": _sec_label(db, kid.section_id)},
            "tests": tests, "topics": topics, "weak": [t for t in topics if t["weak"]]}


def _staff_sees_student(db: Session, p: Principal, student_id: int) -> bool:
    s = db.get(Student, student_id)
    return bool(s and s.section_id and (_leader(p) or s.section_id in teacher_section_ids(db, p)))


# ═════════════ Parent-teacher meetings ═════════════
class SlotsIn(BaseModel):
    on_date: date
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    minutes: int = Field(10, ge=5, le=60)
    place: str = ""
    section_id: int | None = None
    staff_id: int | None = None


def _class_teacher(db: Session, section_id: int | None) -> int | None:
    sec = db.get(Section, section_id) if section_id else None
    if not sec:
        return None
    if sec.class_teacher_id:
        return sec.class_teacher_id
    return db.scalar(select(TeacherAssignment.staff_id).where(TeacherAssignment.section_id == sec.id,
                                                              TeacherAssignment.is_class_teacher.is_(True),
                                                              TeacherAssignment.is_archived.is_(False)))


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def _fmt(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def _slot_row(db: Session, s: PtmSlot, me: Principal | None = None) -> dict:
    st = db.get(Staff, s.staff_id)
    kid = db.get(Student, s.student_id) if s.student_id else None
    d = to_dict(s, extra={"teacher": _staff_name(st), "section": _sec_label(db, s.section_id),
                          "student": kid.full_name if kid else ""})
    if me is not None and not (s.booked_by == me.id):
        d.pop("topic", None)
        d["student"] = "" if s.status == "booked" else d["student"]
    return d


@router.get("/ptm")
def ptm_list(on_date: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    stmt = select(PtmSlot).where(PtmSlot.is_archived.is_(False), PtmSlot.status != "cancelled")
    if on_date:
        stmt = stmt.where(PtmSlot.on_date == on_date)
    else:
        stmt = stmt.where(PtmSlot.on_date >= date.today() - timedelta(days=30))
    stmt = stmt.order_by(PtmSlot.on_date, PtmSlot.start_time)
    if _leader(p):
        return {"role": "staff", "slots": [_slot_row(db, s) for s in db.scalars(stmt)]}
    if st and p.has_role("teacher"):
        return {"role": "staff", "slots": [_slot_row(db, s) for s in db.scalars(stmt.where(PtmSlot.staff_id == st.id))]}
    fam = _family_sections(db, p)
    if not fam:
        return {"role": "family", "slots": [], "teachers": []}
    cts = {sid: _class_teacher(db, sid) for sid in fam}
    teachers = {t for t in cts.values() if t}
    rows = [s for s in db.scalars(stmt.where(PtmSlot.staff_id.in_(teachers or {0}))) if s.on_date >= date.today() or s.booked_by == p.id]
    return {"role": "family",
            "children": [{"student_id": k.id, "name": k.full_name, "section_id": sid, "section": _sec_label(db, sid),
                          "class_teacher": _staff_name(db.get(Staff, cts[sid])) if cts[sid] else ""}
                         for sid, ks in fam.items() for k in ks],
            "slots": [_slot_row(db, s, p) for s in rows if s.status == "open" or s.booked_by == p.id]}


@router.post("/ptm/slots")
def ptm_make(body: SlotsIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    if body.staff_id and body.staff_id != (st.id if st else None):
        if not _leader(p):
            _403("You can only offer your own meeting times")
        st = db.get(Staff, body.staff_id) or _404("Teacher not found")
    if not st:
        _403("Only teachers can offer meeting times")
    if body.on_date < date.today():
        raise HTTPException(422, "Pick today or a later date")
    a, b = _hm(body.start_time), _hm(body.end_time)
    if b - a < body.minutes:
        raise HTTPException(422, "The end time must be after the start time")
    sec = body.section_id
    if sec is None:
        own = [i for i in db.scalars(select(Section.id).where(Section.is_archived.is_(False))) if _class_teacher(db, i) == st.id]
        sec = own[0] if len(own) == 1 else None
    existing = {(s.start_time) for s in db.scalars(select(PtmSlot).where(PtmSlot.staff_id == st.id, PtmSlot.on_date == body.on_date,
                                                                          PtmSlot.is_archived.is_(False), PtmSlot.status != "cancelled"))}
    made = 0
    t = a
    while t + body.minutes <= b and made < 60:
        if _fmt(t) not in existing:
            db.add(PtmSlot(staff_id=st.id, section_id=sec, on_date=body.on_date, start_time=_fmt(t),
                           end_time=_fmt(t + body.minutes), place=body.place.strip()[:100]))
            made += 1
        t += body.minutes
    audit(db, p, "create", "ptm_slots", None, after={"date": body.on_date, "count": made, "staff": st.id}, request=request)
    db.commit()
    return {"made": made}


class BookIn(BaseModel):
    student_id: int | None = None
    topic: str = ""


@router.post("/ptm/{sid}/book")
def ptm_book(sid: int, body: BookIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(PtmSlot, sid) or _404()
    kid = _my_child(db, p, body.student_id)
    if _class_teacher(db, kid.section_id) != s.staff_id:
        _403("This teacher isn't your child's class teacher")
    if s.status != "open" or s.is_archived or s.on_date < date.today():
        raise HTTPException(409, "Someone has just booked this time. Please pick another.")
    taken = db.scalar(select(PtmSlot.id).where(PtmSlot.staff_id == s.staff_id, PtmSlot.on_date == s.on_date,
                                               PtmSlot.student_id == kid.id, PtmSlot.status == "booked", PtmSlot.is_archived.is_(False)))
    if taken:
        raise HTTPException(409, f"You already have a meeting about {kid.first_name} that day")
    s.status, s.student_id, s.booked_by, s.topic = "booked", kid.id, p.id, body.topic.strip()[:200]
    st = db.get(Staff, s.staff_id)
    if st and st.user_id:
        notify(db, [st.user_id], f"Parent meeting booked: {kid.full_name}",
               f"{s.on_date.strftime('%a %d %b')} at {s.start_time}." + (f" Topic: {s.topic}" if s.topic else ""),
               "ptm", link="/meetings/parents", channels=(), loop=getattr(request.app.state, "loop", None))
    audit(db, p, "book", "ptm_slots", s.id, after={"student": kid.id}, request=request)
    db.commit()
    return _slot_row(db, s, p)


@router.post("/ptm/{sid}/cancel")
def ptm_cancel(sid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(PtmSlot, sid) or _404()
    st = staff_for(db, p)
    is_staff = _leader(p) or (st is not None and st.id == s.staff_id)
    if not is_staff and s.booked_by != p.id:
        _403()
    loop = getattr(request.app.state, "loop", None)
    if s.status == "booked":
        kid = db.get(Student, s.student_id) if s.student_id else None
        if is_staff and s.booked_by:
            notify(db, [s.booked_by], "Parent meeting cancelled",
                   f"The school cancelled your {s.on_date.strftime('%d %b')} {s.start_time} meeting. Please book another time.",
                   "ptm", link="/parent-meeting", channels=(), loop=loop)
        elif not is_staff:
            t = db.get(Staff, s.staff_id)
            if t and t.user_id:
                notify(db, [t.user_id], "Parent meeting cancelled",
                       f"{kid.full_name if kid else 'A parent'}: {s.on_date.strftime('%d %b')} {s.start_time}", "ptm",
                       link="/meetings/parents", channels=(), loop=loop)
    if is_staff and s.status == "open":
        s.status = "cancelled"
    else:
        s.status, s.student_id, s.booked_by, s.topic = ("cancelled" if is_staff else "open"), None, None, ""
    audit(db, p, "cancel", "ptm_slots", s.id, request=request)
    db.commit()
    return {"ok": True}


class SlotNote(BaseModel):
    status: str | None = None
    teacher_note: str | None = None


@router.patch("/ptm/{sid}")
def ptm_note(sid: int, body: SlotNote, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(PtmSlot, sid) or _404()
    st = staff_for(db, p)
    if not (_leader(p) or (st and st.id == s.staff_id)):
        _403()
    if body.status and body.status in ("done", "booked"):
        s.status = body.status
    if body.teacher_note is not None:
        s.teacher_note = body.teacher_note[:2000]
    audit(db, p, "update", "ptm_slots", s.id, request=request)
    db.commit()
    return _slot_row(db, s)


# ═════════════ Health records ═════════════
class HealthIn(BaseModel):
    on_date: date | None = None
    height_cm: float | None = Field(None, ge=30, le=250)
    weight_kg: float | None = Field(None, ge=5, le=200)
    eye_left: str = ""
    eye_right: str = ""
    blood_group: str = ""
    allergies: str = ""
    notes: str = ""


def _health_access(db: Session, p: Principal, student_id: int) -> str:
    """'edit' for admin, headmaster, nurse and the class teacher; 'view' for the child's parents."""
    s = db.get(Student, student_id) or _404("Student not found")
    if p.has_role(*HEALTH_STAFF):
        return "edit"
    if s.section_id and s.section_id in class_teacher_section_ids(db, p):
        return "edit"
    if p.has_role("parent") and student_id in parent_student_ids(db, p):
        return "view"
    _403("Health records are seen only by the class teacher, the headmaster, the admin and the child's parents")


def _bmi(r: HealthRecord) -> float | None:
    if r.height_cm and r.weight_kg:
        return round(r.weight_kg / (r.height_cm / 100) ** 2, 1)
    return None


@router.get("/health/student/{student_id}")
def health_get(student_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    access = _health_access(db, p, student_id)
    s = db.get(Student, student_id)
    rows = list(db.scalars(select(HealthRecord).where(HealthRecord.student_id == student_id, HealthRecord.is_archived.is_(False))
                           .order_by(HealthRecord.on_date.desc(), HealthRecord.id.desc())))
    if access == "edit" and not p.has_role("super_admin"):
        audit(db, p, "view", "health_records", student_id, request=request)
        db.commit()
    return {"student": {"id": s.id, "name": s.full_name, "section": _sec_label(db, s.section_id), "blood_group": s.blood_group},
            "can_edit": access == "edit",
            "records": [to_dict(r, extra={"bmi": _bmi(r)}) for r in rows]}


@router.post("/health/student/{student_id}")
def health_add(student_id: int, body: HealthIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if _health_access(db, p, student_id) != "edit":
        _403("Only the class teacher, the headmaster, the nurse or the admin can record health checks")
    r = HealthRecord(student_id=student_id, recorded_by=p.id, **body.model_dump(exclude={"on_date"}),
                     on_date=body.on_date or date.today())
    r.blood_group = r.blood_group.strip().upper()[:5]
    db.add(r)
    s = db.get(Student, student_id)
    if r.blood_group and not s.blood_group:
        s.blood_group = r.blood_group
    db.flush()
    audit(db, p, "create", "health_records", r.id, after={"student": student_id}, request=request)
    db.commit()
    return to_dict(r, extra={"bmi": _bmi(r)})


@router.patch("/health/records/{rid}")
def health_edit(rid: int, body: HealthIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    r = db.get(HealthRecord, rid) or _404()
    if _health_access(db, p, r.student_id) != "edit":
        _403()
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(r, k, v)
    audit(db, p, "update", "health_records", r.id, request=request)
    db.commit()
    return to_dict(r, extra={"bmi": _bmi(r)})


@router.delete("/health/records/{rid}")
def health_delete(rid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    r = db.get(HealthRecord, rid) or _404()
    if _health_access(db, p, r.student_id) != "edit":
        _403()
    r.is_archived = True
    audit(db, p, "archive", "health_records", r.id, request=request)
    db.commit()
    return {"ok": True}


@router.get("/health/sections")
def health_sections(db: Session = Depends(get_db), p: Principal = Depends(current)):
    """Classes whose health records this person can open."""
    if p.has_role(*HEALTH_STAFF):
        secs = list(db.scalars(select(Section).where(Section.is_archived.is_(False))))
    else:
        secs = [db.get(Section, i) for i in class_teacher_section_ids(db, p)]
    secs = [s for s in secs if s]
    secs.sort(key=lambda s: (s.grade.order if s.grade else 0, s.name))
    return [{"id": s.id, "label": s.label} for s in secs]


@router.get("/health/section/{section_id}")
def health_section(section_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.has_role(*HEALTH_STAFF) or section_id in class_teacher_section_ids(db, p)):
        _403("Only the class teacher, the headmaster, the nurse or the admin can see a class's health records")
    kids = list(db.scalars(select(Student).where(Student.section_id == section_id, Student.status == "active")
                           .order_by(Student.roll_number, Student.first_name)))
    latest: dict[int, HealthRecord] = {}
    for r in db.scalars(select(HealthRecord).where(HealthRecord.student_id.in_([k.id for k in kids] or [0]),
                                                   HealthRecord.is_archived.is_(False)).order_by(HealthRecord.on_date, HealthRecord.id)):
        latest[r.student_id] = r
    return [{"student_id": k.id, "roll": k.roll_number, "name": k.full_name, "blood_group": (latest.get(k.id).blood_group if latest.get(k.id) else "") or k.blood_group,
             "last": to_dict(latest[k.id], extra={"bmi": _bmi(latest[k.id])}) if k.id in latest else None} for k in kids]


@router.get("/health/mine")
def health_mine(db: Session = Depends(get_db), p: Principal = Depends(current)):
    out = []
    for sid in sorted(parent_student_ids(db, p)) if p.has_role("parent") else []:
        out.append(_health_view(db, p, sid))
    return out


def _health_view(db: Session, p: Principal, sid: int) -> dict:
    s = db.get(Student, sid)
    rows = list(db.scalars(select(HealthRecord).where(HealthRecord.student_id == sid, HealthRecord.is_archived.is_(False))
                           .order_by(HealthRecord.on_date.desc())))
    return {"student": {"id": s.id, "name": s.full_name, "section": _sec_label(db, s.section_id), "blood_group": s.blood_group},
            "can_edit": False, "records": [to_dict(r, extra={"bmi": _bmi(r)}) for r in rows]}


# ═════════════ Syllabus and weekly lesson plans ═════════════
class UnitsIn(BaseModel):
    grade_id: int
    subject_id: int
    titles: list[str] = Field(min_length=1)


def _can_plan_subject(db: Session, p: Principal, grade_id: int, subject_id: int) -> bool:
    if _leader(p):
        return True
    secs = [db.get(Section, i) for i in teacher_section_ids(db, p, subject_id)]
    return any(s and s.grade_id == grade_id for s in secs)


@router.get("/syllabus")
def syllabus(grade_id: int, subject_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    return [to_dict(u) for u in db.scalars(select(SyllabusUnit).where(
        SyllabusUnit.grade_id == grade_id, SyllabusUnit.subject_id == subject_id, SyllabusUnit.is_archived.is_(False))
        .order_by(SyllabusUnit.number, SyllabusUnit.id))]


@router.post("/syllabus")
def syllabus_add(body: UnitsIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not _can_plan_subject(db, p, body.grade_id, body.subject_id):
        _403("Only teachers of this subject and school leaders can change its syllabus")
    n = len(syllabus(body.grade_id, body.subject_id, db, p))
    for t in body.titles:
        if t.strip():
            n += 1
            db.add(SyllabusUnit(grade_id=body.grade_id, subject_id=body.subject_id, number=n, title=t.strip()[:200]))
    audit(db, p, "create", "syllabus_units", None, after={"grade": body.grade_id, "subject": body.subject_id}, request=request)
    db.commit()
    return syllabus(body.grade_id, body.subject_id, db, p)


class UnitEdit(BaseModel):
    title: str | None = None
    number: int | None = None


@router.patch("/syllabus/{uid}")
def syllabus_edit(uid: int, body: UnitEdit, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    u = db.get(SyllabusUnit, uid) or _404()
    if not _can_plan_subject(db, p, u.grade_id, u.subject_id):
        _403()
    if body.title:
        u.title = body.title.strip()[:200]
    if body.number:
        u.number = body.number
    audit(db, p, "update", "syllabus_units", u.id, request=request)
    db.commit()
    return to_dict(u)


@router.delete("/syllabus/{uid}")
def syllabus_delete(uid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    u = db.get(SyllabusUnit, uid) or _404()
    if not _can_plan_subject(db, p, u.grade_id, u.subject_id):
        _403()
    u.is_archived = True
    audit(db, p, "archive", "syllabus_units", u.id, request=request)
    db.commit()
    return {"ok": True}


class PlanIn(BaseModel):
    section_id: int
    subject_id: int
    week_start: date
    unit_ids: list[int] = []
    topics: str = ""
    objectives: str = ""
    activities: str = ""
    homework: str = ""
    submit: bool = False


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _plan_row(db: Session, lp: LessonPlan) -> dict:
    units = {u.id: u.title for u in db.scalars(select(SyllabusUnit).where(SyllabusUnit.id.in_(lp.unit_ids or [0])))}
    rv = db.get(User, lp.reviewed_by) if lp.reviewed_by else None
    return to_dict(lp, extra={"section": _sec_label(db, lp.section_id), "subject": _sub_name(db, lp.subject_id),
                              "teacher": _staff_name(db.get(Staff, lp.staff_id) if lp.staff_id else None),
                              "units": [units[i] for i in (lp.unit_ids or []) if i in units],
                              "reviewer": rv.full_name if rv else ""})


@router.get("/lesson-plans")
def plans(section_id: int | None = None, status: str | None = None, week: date | None = None, year_id: int | None = None,
          db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(LessonPlan).where(LessonPlan.is_archived.is_(False)).order_by(LessonPlan.week_start.desc(), LessonPlan.id.desc())
    if section_id:
        stmt = stmt.where(LessonPlan.section_id == section_id)
    else:
        stmt = stmt.where(LessonPlan.section_id.in_(sections_in_year(year_id)))  # one academic year at a time
    if status:
        stmt = stmt.where(LessonPlan.status == status)
    if week:
        stmt = stmt.where(LessonPlan.week_start == _monday(week))
    if not _leader(p):
        st = staff_for(db, p)
        if not st:
            _403()
        stmt = stmt.where(LessonPlan.section_id.in_(teacher_section_ids(db, p) or {0}))
    return [_plan_row(db, lp) for lp in db.scalars(stmt.limit(400))]


@router.post("/lesson-plans")
def plan_save(body: PlanIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not _teaches(db, p, body.section_id, body.subject_id):
        _403("You can write plans only for classes and subjects you teach")
    wk = _monday(body.week_start)
    lp = db.scalar(select(LessonPlan).where(LessonPlan.section_id == body.section_id, LessonPlan.subject_id == body.subject_id,
                                            LessonPlan.week_start == wk))
    if lp and lp.status == "approved" and not p.has_role(*REVIEWERS):
        raise HTTPException(409, "This week's plan is already approved. Ask the headmaster to return it if it needs changes.")
    st = staff_for(db, p)
    if not lp:
        lp = LessonPlan(section_id=body.section_id, subject_id=body.subject_id, week_start=wk, staff_id=st.id if st else None)
        db.add(lp)
    lp.is_archived = False
    for k in ("unit_ids", "topics", "objectives", "activities", "homework"):
        setattr(lp, k, getattr(body, k))
    if not lp.topics.strip():
        raise HTTPException(422, "Write what you'll teach this week")
    if body.submit:
        lp.status, lp.review_note = "submitted", ""
    elif lp.status not in ("approved",):
        lp.status = "draft" if lp.status != "returned" else "returned"
    db.flush()
    if body.submit:
        notify(db, staff_with_roles(db, ["principal"]), f"Lesson plan to review: {_sub_name(db, lp.subject_id)} {_sec_label(db, lp.section_id)}",
               f"Week of {wk.strftime('%d %b')}", "academics", link="/lesson-plans", channels=(),
               loop=getattr(request.app.state, "loop", None))
    audit(db, p, "save", "lesson_plans", lp.id, after={"status": lp.status}, request=request)
    db.commit()
    return _plan_row(db, lp)


class ReviewIn(BaseModel):
    action: str  # approve|return
    note: str = ""


@router.post("/lesson-plans/{pid}/review")
def plan_review(pid: int, body: ReviewIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not p.has_role(*REVIEWERS):
        _403("Only the headmaster or the admin reviews lesson plans")
    lp = db.get(LessonPlan, pid) or _404()
    if body.action not in ("approve", "return"):
        raise HTTPException(422, "Choose approve or return")
    if body.action == "return" and not body.note.strip():
        raise HTTPException(422, "Say what to change")
    lp.status = "approved" if body.action == "approve" else "returned"
    lp.review_note, lp.reviewed_by = body.note.strip()[:300], p.id
    st = db.get(Staff, lp.staff_id) if lp.staff_id else None
    if st and st.user_id:
        notify(db, [st.user_id], f"Lesson plan {'approved' if lp.status == 'approved' else 'returned'}",
               f"{_sub_name(db, lp.subject_id)} {_sec_label(db, lp.section_id)}, week of {lp.week_start.strftime('%d %b')}"
               + (f": {lp.review_note}" if lp.review_note else ""), "academics", link="/lesson-plans", channels=(),
               loop=getattr(request.app.state, "loop", None))
    audit(db, p, body.action, "lesson_plans", lp.id, reason=body.note, request=request)
    db.commit()
    return _plan_row(db, lp)


@router.get("/syllabus-progress")
def progress(section_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (_leader(p) or section_id in teacher_section_ids(db, p)):
        _403()
    sec = db.get(Section, section_id) or _404()
    done: dict[int, set[int]] = defaultdict(set)
    planned: dict[int, set[int]] = defaultdict(set)
    for lp in db.scalars(select(LessonPlan).where(LessonPlan.section_id == section_id, LessonPlan.is_archived.is_(False))):
        (done if lp.status == "approved" else planned)[lp.subject_id] |= set(lp.unit_ids or [])
    units: dict[int, list[SyllabusUnit]] = defaultdict(list)
    for u in db.scalars(select(SyllabusUnit).where(SyllabusUnit.grade_id == sec.grade_id, SyllabusUnit.is_archived.is_(False))):
        units[u.subject_id].append(u)
    subs = [s for s in db.scalars(select(Subject).where(Subject.is_archived.is_(False))) if sec.grade_id in (s.grade_ids or [])]
    out = []
    for s in sorted(subs, key=lambda x: x.name):
        ids = {u.id for u in units.get(s.id, [])}
        d, pl = len(done[s.id] & ids), len((planned[s.id] - done[s.id]) & ids)
        out.append({"subject_id": s.id, "subject": s.name, "units": len(ids), "covered": d, "planned": pl,
                    "percent": round(100 * d / len(ids)) if ids else None})
    return {"section": sec.label, "grade_id": sec.grade_id, "subjects": out}


# ═════════════ Results insights (staff only) ═════════════
def _pct(m: Mark) -> float | None:
    if m.is_absent or m.marks_obtained is None or not m.max_marks:
        return None
    return 100 * m.marks_obtained / m.max_marks


@router.get("/insights/assessments")
def insight_exams(db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (_leader(p) or staff_for(db, p)):
        _403("Results insights are for staff")
    have = set(db.scalars(select(Mark.assessment_id).distinct()))
    return [{"id": a.id, "name": a.name, "category": a.category, "start_date": a.start_date, "status": a.status}
            for a in db.scalars(select(Assessment).where(Assessment.id.in_(have or {0}), Assessment.is_archived.is_(False))
                                .order_by(Assessment.start_date.desc().nulls_last()))]


@router.get("/insights")
def insights(assessment_id: int | None = None, section_id: int | None = None, db: Session = Depends(get_db),
             p: Principal = Depends(current)):
    """Class and subject averages for one exam, and students who are falling behind: under 40%, or 15 points or more
    below their previous exam."""
    # A class teacher sees every subject of their own section; a subject teacher sees only their subject in the
    # sections they teach. School leaders and the exam office see everything.
    pairs: set[tuple[int, int]] | None = None
    own: set[int] = set()
    if _leader(p) or (p.can("exams:read") and not p.has_role("teacher")):
        allowed = None
    elif (st := staff_for(db, p)):
        own = class_teacher_section_ids(db, p, st)
        pairs = {(t.section_id, t.subject_id) for t in db.scalars(select(TeacherAssignment).where(
            TeacherAssignment.staff_id == st.id, TeacherAssignment.is_archived.is_(False), TeacherAssignment.subject_id.is_not(None)))}
        allowed = own | {s_ for s_, _ in pairs}
    else:
        _403("Results insights are for staff")
    exams = insight_exams(db, p)
    if not exams:
        return {"exam": None, "sections": [], "subjects": [], "behind": [], "exams": []}
    a = db.get(Assessment, assessment_id) if assessment_id else db.get(Assessment, exams[0]["id"])
    if not a:
        _404()
    order = [e["id"] for e in exams]
    prev_id = order[order.index(a.id) + 1] if a.id in order and order.index(a.id) + 1 < len(order) else None
    kids = {s.id: s for s in db.scalars(select(Student).where(Student.status == "active"))}
    if allowed is not None:
        kids = {i: s for i, s in kids.items() if s.section_id in allowed}
    if section_id:
        kids = {i: s for i, s in kids.items() if s.section_id == section_id}

    def per_student(aid):
        tot: dict[int, list[float]] = defaultdict(list)
        subj: dict[int, dict[int, float]] = defaultdict(dict)
        for m in db.scalars(select(Mark).where(Mark.assessment_id == aid, Mark.student_id.in_(list(kids) or [0]),
                                               Mark.is_archived.is_(False))):
            pc = _pct(m)
            if pairs is not None and kids[m.student_id].section_id not in own and (kids[m.student_id].section_id, m.subject_id) not in pairs:
                continue
            if pc is not None:
                tot[m.student_id].append(pc)
                subj[m.student_id][m.subject_id] = pc
        return {k: sum(v) / len(v) for k, v in tot.items() if v}, subj

    now, now_subj = per_student(a.id)
    before = per_student(prev_id)[0] if prev_id else {}
    sec_scores: dict[int, list[float]] = defaultdict(list)
    for sid, v in now.items():
        sec_scores[kids[sid].section_id].append(v)
    sub_scores: dict[int, list[float]] = defaultdict(list)
    for sid, d in now_subj.items():
        for sub, v in d.items():
            sub_scores[sub].append(v)
    names = {s.id: s.name for s in db.scalars(select(Subject))}
    behind = []
    for sid, v in now.items():
        drop = (before[sid] - v) if sid in before else None
        if v < 40 or (drop is not None and drop >= 15):
            weak = sorted(((names.get(x, ""), round(y)) for x, y in now_subj[sid].items() if y < 40), key=lambda t: t[1])
            behind.append({"student_id": sid, "name": kids[sid].full_name, "section": _sec_label(db, kids[sid].section_id),
                           "percent": round(v), "previous": round(before[sid]) if sid in before else None,
                           "reason": "Below 40%" if v < 40 else f"Down {round(drop)} points",
                           "weak_subjects": [f"{n} {p_}%" for n, p_ in weak]})
    behind.sort(key=lambda r: r["percent"])
    secs = [{"section_id": k, "section": _sec_label(db, k), "average": round(sum(v) / len(v), 1), "students": len(v),
             "pass_rate": round(100 * sum(1 for x in v if x >= (a.pass_percent or 35)) / len(v))}
            for k, v in sec_scores.items() if v]
    secs.sort(key=lambda r: r["section"])
    subs = sorted([{"subject_id": k, "subject": names.get(k, ""), "average": round(sum(v) / len(v), 1)}
                   for k, v in sub_scores.items() if v], key=lambda r: r["average"])
    return {"exam": {"id": a.id, "name": a.name, "previous": next((e["name"] for e in exams if e["id"] == prev_id), None)},
            "exams": exams, "sections": secs, "subjects": subs, "behind": behind[:200],
            "overall": round(sum(now.values()) / len(now), 1) if now else None}


# ═════════════ Feedback box ═════════════
class FeedbackIn(BaseModel):
    kind: str = "suggestion"
    category: str = "General"
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=4000)
    anonymous: bool = False


class FeedbackEdit(BaseModel):
    status: str | None = None
    response: str | None = None


FEEDBACK_ADMINS = ("super_admin", "chairman", "director", "principal")


def _role_word(p: Principal) -> str:
    for r, w in (("parent", "Parent"), ("student", "Student"), ("teacher", "Teacher")):
        if p.has_role(r):
            return w
    return "Staff"


@router.post("/feedback")
def feedback_add(body: FeedbackIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if p.has_role(*FEEDBACK_ADMINS):
        _403("School leaders resolve complaints. Parents, students and staff raise them from their own portals.")
    if body.kind not in ("suggestion", "complaint", "praise"):
        raise HTTPException(422, "Choose suggestion, complaint or praise")
    f = Feedback(user_id=None if body.anonymous else p.id, from_role=_role_word(p), anonymous=body.anonymous,
                 kind=body.kind, category=body.category.strip()[:40] or "General", subject=body.subject.strip(), body=body.body.strip())
    db.add(f)
    db.flush()
    notify(db, staff_with_roles(db, list(FEEDBACK_ADMINS)), f"New {f.kind}: {f.subject}",
           f"From {'someone who chose to stay anonymous' if f.anonymous else (p.user.full_name or 'a user')} ({f.from_role})",
           "feedback", link="/feedback", channels=(), loop=getattr(request.app.state, "loop", None))
    if not body.anonymous:
        audit(db, p, "create", "feedback", f.id, request=request)
    db.commit()
    return {"id": f.id, "anonymous": f.anonymous}


def _fb_row(db: Session, f: Feedback, admin: bool) -> dict:
    u = db.get(User, f.user_id) if f.user_id and admin else None
    h = db.get(User, f.handled_by) if f.handled_by else None
    cb = db.get(User, f.closed_by) if f.closed_by else None
    d = to_dict(f, extra={"from_name": "Anonymous" if f.anonymous else (u.full_name if u else ""),
                          "handled_by_name": h.full_name if h else "", "closed_by_name": cb.full_name if cb else ""})
    if not admin:
        d.pop("user_id", None)
    return d


@router.get("/feedback/mine")
def feedback_mine(db: Session = Depends(get_db), p: Principal = Depends(current)):
    return [_fb_row(db, f, False) for f in db.scalars(select(Feedback).where(Feedback.user_id == p.id, Feedback.is_archived.is_(False))
                                                     .order_by(Feedback.id.desc()))]


@router.get("/feedback")
def feedback_all(status: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not p.has_role(*FEEDBACK_ADMINS):
        _403("Only school leaders see the feedback box")
    stmt = select(Feedback).where(Feedback.is_archived.is_(False)).order_by(Feedback.id.desc())
    if status:
        stmt = stmt.where(Feedback.status == status)
    rows = list(db.scalars(stmt.limit(500)))
    counts = defaultdict(int)
    for f in db.scalars(select(Feedback).where(Feedback.is_archived.is_(False))):
        counts[f.status] += 1
    return {"counts": counts, "items": [_fb_row(db, f, True) for f in rows]}


@router.patch("/feedback/{fid}")
def feedback_edit(fid: int, body: FeedbackEdit, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not p.has_role(*FEEDBACK_ADMINS):
        _403()
    f = db.get(Feedback, fid) or _404()
    if body.status:
        if body.status not in ("open", "in_progress"):
            raise HTTPException(422, "Use Close, with a reason, to close it")
        if f.status == "closed":
            raise HTTPException(409, "It's closed. Reopen it first.")
        f.status = body.status
    if body.response is not None:
        f.response = body.response.strip()[:4000]
    f.handled_by = p.id
    if f.user_id and (body.status or body.response):
        notify(db, [f.user_id], f"Your {f.kind} was updated: {f.subject}",
               ({"open": "Open", "in_progress": "Being looked at", "closed": "Resolved and closed"}[f.status])
               + (f". Reply: {f.response[:300]}" if f.response else ""), "feedback", link="/feedback",
               channels=(), loop=getattr(request.app.state, "loop", None))
    audit(db, p, "update", "feedback", f.id, after={"status": f.status}, request=request)
    db.commit()
    return _fb_row(db, f, True)


class CloseIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


@router.post("/feedback/{fid}/close", summary="Leaders: close a complaint or suggestion with the reason; records who and when")
def feedback_close(fid: int, body: CloseIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not p.has_role(*FEEDBACK_ADMINS):
        _403()
    f = db.get(Feedback, fid) or _404()
    if f.status == "closed":
        raise HTTPException(409, "Already closed")
    f.status, f.close_reason, f.closed_by, f.closed_at = "closed", body.reason.strip(), p.id, datetime.now(timezone.utc)
    f.closed_on = date.today()
    f.handled_by = p.id
    if f.user_id:
        notify(db, [f.user_id], f"Your {f.kind} was closed: {f.subject}", f"Closed by {p.user.full_name}. Reason: {f.close_reason[:300]}",
               "feedback", link="/feedback", channels=(), loop=getattr(request.app.state, "loop", None))
    audit(db, p, "close", "feedback", f.id, after={"reason": f.close_reason}, request=request)
    db.commit()
    return _fb_row(db, f, True)


@router.post("/feedback/{fid}/reopen", summary="Leaders: reopen a closed item")
def feedback_reopen(fid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not p.has_role(*FEEDBACK_ADMINS):
        _403()
    f = db.get(Feedback, fid) or _404()
    before = {"reason": f.close_reason, "closed_by": f.closed_by}
    f.status, f.close_reason, f.closed_by, f.closed_at, f.closed_on = "open", "", None, None, None
    audit(db, p, "reopen", "feedback", f.id, before=before, request=request)
    db.commit()
    return _fb_row(db, f, True)


# ═════════════ Database copies (admin only) ═════════════
def _admin_only(p: Principal):
    if "super_admin" not in p.roles:
        _403("Only the admin can see database copies")


def _bk_row(db: Session, b: DbBackup) -> dict:
    u = db.get(User, b.taken_by) if b.taken_by else None
    return {"id": b.id, "taken_at": b.taken_at, "for_date": b.for_date, "kind": b.kind, "tables": b.tables, "rows": b.rows,
            "size_bytes": b.size_bytes, "taken_by": u.full_name if u else "Automatic"}


@backups.get("")
def backup_list(db: Session = Depends(get_db), p: Principal = Depends(current)):
    _admin_only(p)
    return [_bk_row(db, b) for b in db.scalars(select(DbBackup).order_by(DbBackup.taken_at.desc()))]


@backups.post("")
def backup_now(request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    _admin_only(p)
    from ..services.backup import make_backup
    b = make_backup(db, "manual", p.id)
    audit(db, p, "backup", "db_backups", b.id, after={"rows": b.rows}, request=request)
    db.commit()
    return _bk_row(db, b)


@backups.get("/{bid}/download")
def backup_download(bid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    _admin_only(p)
    b = db.get(DbBackup, bid) or _404()
    audit(db, p, "download", "db_backups", b.id, request=request)
    db.commit()
    name = f"margadarsi-one-{b.taken_at.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime('%Y-%m-%d-%H%M')}.jsonl.gz"
    return Response(b.data, media_type="application/gzip", headers={"Content-Disposition": f'attachment; filename="{name}"'})



# ═════════════ Proctored (watched) online tests ═════════════
def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


class ProctorStartIn(BaseModel):
    student_id: int | None = None
    camera: bool
    screen: bool


@router.post("/quizzes/{qid}/proctor/start", summary="Student: start a watched test after allowing the webcam and screen sharing")
def proctor_start(qid: int, body: ProctorStartIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = db.get(Quiz, qid) or _404()
    if q.is_archived or _quiz_visible(db, p, q) != "family":
        _403("This test isn't for your class")
    kid = _my_child(db, p, body.student_id)
    if not (body.camera and body.screen):
        raise HTTPException(422, "Allow both the camera and screen sharing to write this test")
    if q.status != "open":
        raise HTTPException(409, "This test isn't open")
    if db.scalar(select(QuizAttempt.id).where(QuizAttempt.quiz_id == q.id, QuizAttempt.student_id == kid.id, QuizAttempt.is_archived.is_(False))):
        raise HTTPException(409, "Already handed in")
    now = datetime.now(timezone.utc)
    s = db.scalar(select(QuizSession).where(QuizSession.quiz_id == q.id, QuizSession.student_id == kid.id, QuizSession.is_archived.is_(False)))
    if s and s.status == "stopped":
        raise HTTPException(409, "The teacher stopped this test for you. Ask your teacher.")
    if not s:
        s = QuizSession(quiz_id=q.id, student_id=kid.id, started_at=now, flags=[])
        db.add(s)
    s.camera_ok, s.screen_ok, s.last_seen_at, s.status = True, True, now, "live"
    s.flags = list(s.flags or []) + [{"at": now.isoformat(), "kind": "started", "note": "Camera and screen shared"}]
    db.flush()
    audit(db, p, "proctor_start", "quiz_sessions", s.id, after={"quiz": q.id, "student": kid.id}, request=request)
    db.commit()
    return {"session_id": s.id}


def _my_session(db: Session, p: Principal, sid: int) -> QuizSession:
    s = db.get(QuizSession, sid) or _404()
    _my_child(db, p, s.student_id)
    return s


@router.post("/proctor/{sid}/frame", summary="Student's browser: the latest webcam or screen picture (JPEG body), every few seconds")
async def proctor_frame(sid: int, kind: str, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if kind not in ("camera", "screen"):
        raise HTTPException(422, "kind is camera or screen")
    s = _my_session(db, p, sid)
    data = await request.body()
    if not data or len(data) > 400_000 or not data.startswith(b"\xff\xd8"):
        raise HTTPException(422, "Send a JPEG picture under 400 KB")
    now = datetime.now(timezone.utc)
    f = db.scalar(select(ProctorFrame).where(ProctorFrame.session_id == sid, ProctorFrame.kind == kind))
    if f:
        f.data, f.taken_at = data, now
    else:
        db.add(ProctorFrame(session_id=sid, kind=kind, data=data, taken_at=now))
    s.last_seen_at = now
    db.commit()
    return {"status": s.status}


class ProctorEventIn(BaseModel):
    kind: str = Field(pattern="^(tab_hidden|tab_back|camera_off|screen_off|fullscreen_exit|shared_again|window_blur)$")
    note: str = Field(default="", max_length=120)


@router.post("/proctor/{sid}/event", summary="Student's browser: something to note (left the tab, stopped the camera or screen share…)")
def proctor_event(sid: int, body: ProctorEventIn, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = _my_session(db, p, sid)
    now = datetime.now(timezone.utc)
    s.flags = (list(s.flags or []) + [{"at": now.isoformat(), "kind": body.kind, "note": body.note}])[-200:]
    if body.kind == "camera_off":
        s.camera_ok = False
    elif body.kind == "screen_off":
        s.screen_ok = False
    elif body.kind == "shared_again":
        s.camera_ok = s.screen_ok = True
    s.last_seen_at = now
    db.commit()
    return {"status": s.status, "camera_ok": s.camera_ok, "screen_ok": s.screen_ok}


WARN = {"tab_hidden", "camera_off", "screen_off", "fullscreen_exit", "window_blur"}


@router.get("/quizzes/{qid}/proctor", summary="Teachers and administrators: watch every student writing this test, live")
def proctor_watch(qid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = db.get(Quiz, qid) or _404()
    if _quiz_visible(db, p, q) != "staff":
        _403("Only the subject teacher, class teacher, IIT admin (IIT tests) and school administrators can watch this test")
    now = datetime.now(timezone.utc)
    sess = {s.student_id: s for s in db.scalars(select(QuizSession).where(QuizSession.quiz_id == q.id, QuizSession.is_archived.is_(False)))}
    done = set(db.scalars(select(QuizAttempt.student_id).where(QuizAttempt.quiz_id == q.id, QuizAttempt.is_archived.is_(False))))
    frames = {(sid, kind): t for sid, kind, t in db.execute(select(ProctorFrame.session_id, ProctorFrame.kind, ProctorFrame.taken_at)
                                                               .where(ProctorFrame.session_id.in_([s.id for s in sess.values()] or [0])))}
    rows = []
    vis = _watch_secs(db, p, q)
    for st in db.scalars(select(Student).where(Student.section_id.in_(vis or [0]), Student.status == "active")
                         .order_by(Student.section_id, Student.roll_number, Student.first_name)):
        s = sess.get(st.id)
        seen = _aware(s.last_seen_at) if s and s.last_seen_at else None
        online = bool(s and s.status == "live" and seen and now - seen < timedelta(seconds=45))
        warns = [f for f in (s.flags or []) if f.get("kind") in WARN] if s else []
        rows.append({"student_id": st.id, "name": st.full_name, "roll": st.roll_number, "section": _sec_label(db, st.section_id), "session_id": s.id if s else None,
                     "status": "handed_in" if st.id in done else (s.status if s else "not_started"), "online": online,
                     "camera_ok": bool(s and s.camera_ok), "screen_ok": bool(s and s.screen_ok),
                     "last_seen": seen.isoformat() if seen else None, "warnings": len(warns), "flags": (s.flags or [])[-15:] if s else [],
                     "camera_at": frames.get((s.id, "camera")).isoformat() if s and frames.get((s.id, "camera")) else None,
                     "screen_at": frames.get((s.id, "screen")).isoformat() if s and frames.get((s.id, "screen")) else None})
    return {"quiz": {"id": q.id, "title": q.title, "section": _secs_label(db, q), "watching": [_sec_label(db, x) for x in vis], "subject": _sub_name(db, q.subject_id),
                     "minutes": q.minutes, "proctored": q.proctored, "status": q.status}, "students": rows}


@router.get("/proctor/{sid}/frame/{kind}", summary="Watchers: the latest picture of a student's webcam or screen")
def proctor_frame_view(sid: int, kind: str, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(QuizSession, sid) or _404()
    q = db.get(Quiz, s.quiz_id)
    st = db.get(Student, s.student_id)
    if _quiz_visible(db, p, q) != "staff" or not st or st.section_id not in _watch_secs(db, p, q):
        _403()
    f = db.scalar(select(ProctorFrame).where(ProctorFrame.session_id == sid, ProctorFrame.kind == kind)) or _404()
    return Response(f.data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


class ProctorStopIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


@router.post("/proctor/{sid}/stop", summary="Watcher: stop a student's test (e.g. caught cheating); they can no longer hand it in")
def proctor_stop(sid: int, body: ProctorStopIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(QuizSession, sid) or _404()
    _st = db.get(Student, s.student_id)
    if not _st or _st.section_id not in _watch_secs(db, p, db.get(Quiz, s.quiz_id)):
        _403("This student is not in a section you teach for this test")
    if _quiz_visible(db, p, db.get(Quiz, s.quiz_id)) != "staff":
        _403()
    now = datetime.now(timezone.utc)
    s.status, s.stopped_by = "stopped", p.id
    s.flags = list(s.flags or []) + [{"at": now.isoformat(), "kind": "stopped", "note": body.reason}]
    audit(db, p, "proctor_stop", "quiz_sessions", s.id, after={"reason": body.reason}, request=request)
    db.commit()
    return {"ok": True}


@router.get("/proctor/{sid}/status", summary="Student's browser: is my watched test still live?")
def proctor_status(sid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = _my_session(db, p, sid)
    stop = next((f for f in reversed(s.flags or []) if f.get("kind") == "stopped"), None)
    return {"status": s.status, "reason": stop.get("note") if stop else ""}



def _staff_quiz(db: Session, p: Principal, qid: int) -> Quiz:
    q = db.get(Quiz, qid) or _404()
    if _quiz_visible(db, p, q) != "staff":
        _403("Only the subject teacher, class teacher, IIT admin (IIT tests) and school administrators can do this")
    return q


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


@router.post("/quizzes/{qid}/cancel", summary="Cancel a test for the whole class: answers so far are kept aside (archived) and it can be held again")
def cancel_quiz(qid: int, body: CancelIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = _staff_quiz(db, p, qid)
    now = datetime.now(timezone.utc)
    n_att = n_sess = 0
    for a in db.scalars(select(QuizAttempt).where(QuizAttempt.quiz_id == q.id, QuizAttempt.is_archived.is_(False))):
        a.is_archived = True
        n_att += 1
    for s in db.scalars(select(QuizSession).where(QuizSession.quiz_id == q.id, QuizSession.is_archived.is_(False))):
        s.flags = list(s.flags or []) + [{"at": now.isoformat(), "kind": "stopped", "note": f"Test cancelled: {body.reason}"}]
        s.status, s.stopped_by, s.is_archived = "stopped", p.id, True
        n_sess += 1
    q.status = "draft"
    kids = list(db.scalars(select(Student.id).where(Student.section_id.in_(qsecs(q)), Student.status == "active")))
    users = {u for k in kids for u in guardian_user_ids(db, k)} | set(db.scalars(select(Student.user_id).where(Student.id.in_(kids or [0]), Student.user_id.is_not(None))))
    notify(db, users, f"Online test cancelled: {q.title}", f"{body.reason}. It will be held again; you will get a message when it opens.", "homework",
           link="/tests", channels=(), loop=getattr(request.app.state, "loop", None))
    audit(db, p, "cancel", "quizzes", q.id, after={"reason": body.reason, "attempts_set_aside": n_att, "sessions_stopped": n_sess}, request=request)
    db.commit()
    return {"ok": True, "attempts_set_aside": n_att, "sessions_stopped": n_sess}


class ReconductIn(BaseModel):
    opens_on: date | None = None
    due_on: date | None = None


@router.post("/quizzes/{qid}/reconduct", summary="Open a cancelled test again for the class, with new dates")
def reconduct_quiz(qid: int, body: ReconductIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = _staff_quiz(db, p, qid)
    if not _questions(db, q.id):
        raise HTTPException(422, "Add at least one question first")
    q.opens_on, q.due_on, q.status = body.opens_on or date.today(), body.due_on, "open"
    _announce_quiz(db, q, request)
    audit(db, p, "reconduct", "quizzes", q.id, after={"opens_on": str(q.opens_on), "due_on": str(q.due_on)}, request=request)
    db.commit()
    return _quiz_row(db, q)


@router.post("/proctor/{sid}/allow-again", summary="Let one student write the test again (their stopped attempt is kept aside)")
def proctor_allow_again(sid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    s = db.get(QuizSession, sid) or _404()
    _st = db.get(Student, s.student_id)
    if not _st or _st.section_id not in _watch_secs(db, p, db.get(Quiz, s.quiz_id)):
        _403("This student is not in a section you teach for this test")
    _staff_quiz(db, p, s.quiz_id)
    now = datetime.now(timezone.utc)
    s.flags = list(s.flags or []) + [{"at": now.isoformat(), "kind": "allowed_again", "note": "Allowed to write again"}]
    s.is_archived = True
    for a in db.scalars(select(QuizAttempt).where(QuizAttempt.quiz_id == s.quiz_id, QuizAttempt.student_id == s.student_id, QuizAttempt.is_archived.is_(False))):
        a.is_archived = True
    audit(db, p, "allow_again", "quiz_sessions", s.id, request=request)
    db.commit()
    return {"ok": True}

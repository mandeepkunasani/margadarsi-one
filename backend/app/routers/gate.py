"""QR gate passes. The office (admin, chairman, directors, headmaster, receptionist) or the child's class teacher makes a pass;
parents and students only see it (and show its QR); the watchman, the office or the class teacher scans it.

- pickup by a registered parent: the parent makes the pass in the parent portal; it names that parent.
- pickup by anyone else (uncle, neighbour, driver...): the pass must be made in the student portal with the
  person's name, relation and phone, and the watchman must take that person's photo before the child can go.
- visit: a parent coming into the school; scanning it writes the visitor log.
A pass works once, on its own day. The child's parents are told in the app when it is used."""
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Principal, audit, class_teacher_section_ids, current, parent_student_ids, staff_for, student_for, to_dict
from ..models import GatePass, GateToken, Guardian, MediaFile, Period, Student, StudentGuardian, TimetableEntry, Visitor
from ..services.years import tt_in_year
from ..services.notify import notify
from .attendance import guardian_user_ids
from .checkins import now_local
from .extras import _qr_svg, media_id, signed

router = APIRouter(prefix="/api/gate", tags=["gate"])
PREFIX = "MOGATE:"


def _loop(request: Request):
    return getattr(request.app.state, "loop", None)


def _guardians(db: Session, student_id: int) -> list[Guardian]:
    return list(db.scalars(select(Guardian).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id).where(
        StudentGuardian.student_id == student_id, StudentGuardian.verified.is_(True), StudentGuardian.is_archived.is_(False),
        Guardian.is_archived.is_(False))))


def _relation(db: Session, student_id: int, guardian_id: int) -> str:
    return db.scalar(select(StudentGuardian.relationship_type).where(StudentGuardian.student_id == student_id,
                                                                     StudentGuardian.guardian_id == guardian_id)) or "parent"


def _view(db: Session, t: GateToken, with_qr: bool = False) -> dict:
    s = db.get(Student, t.student_id)
    d = to_dict(t, exclude={"code"} if not with_qr else set())
    d.update({"student": s.full_name if s else "", "admission_number": s.admission_number if s else "",
              "section": s.section.label if s and s.section else "",
              "photo_view": signed(t.photo_url) if t.photo_url else "", "needs_photo": not t.registered})
    if with_qr and t.status == "active":
        d["qr_text"] = PREFIX + t.code
        d["qr_svg"] = _qr_svg(PREFIX + t.code)
    return d


class PassIn(BaseModel):
    student_id: int
    kind: str = Field(default="pickup", pattern="^(pickup|visit)$")
    guardian_id: int | None = None  # student portal: a registered parent or guardian is collecting
    collector_name: str = Field(default="", max_length=120)
    collector_relation: str = Field(default="", max_length=40)
    collector_phone: str = Field(default="", max_length=20)
    reason: str = Field(default="", max_length=200)
    to_meet: str = Field(default="", max_length=120)
    valid_on: date | None = None


ISSUERS = ("super_admin", "chairman", "director")


def _issue_sections(db: Session, p: Principal) -> set[int] | None:
    """None = any class (office: admin, chairman, directors, headmaster, receptionist); else the class teacher's own classes."""
    if p.can("gate:issue") or p.has_role(*ISSUERS):
        return None
    st = staff_for(db, p)
    return set(class_teacher_section_ids(db, p, st)) if st else set()


@router.get("/students", summary="Office / class teacher: students they can make a gate pass for, with registered parents")
def issue_students(q: str = "", db: Session = Depends(get_db), p: Principal = Depends(current)):
    secs = _issue_sections(db, p)
    if secs is not None and not secs:
        raise HTTPException(403, "Only the office, the administrators and class teachers make gate passes")
    stmt = select(Student).where(Student.status == "active", Student.is_archived.is_(False))
    if secs is not None:
        stmt = stmt.where(Student.section_id.in_(secs))
    for w in q.split():
        like = f"%{w}%"
        stmt = stmt.where(Student.first_name.ilike(like) | Student.last_name.ilike(like) | Student.admission_number.ilike(like))
    if secs is None and not q.strip():
        return []
    rows = db.scalars(stmt.order_by(Student.section_id, Student.roll_number, Student.first_name).limit(60))
    return [{"id": k.id, "name": k.full_name, "section": k.section.label if k.section else "", "admission_number": k.admission_number,
             "guardians": [{"id": g.id, "name": g.full_name, "relation": _relation(db, k.id, g.id), "phone": g.phone or ""}
                           for g in _guardians(db, k.id)]} for k in rows]


@router.post("/passes", summary="Make a QR gate pass (office, administrators, the child's class teacher). Parents and students can't.")
def make_pass(body: PassIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = db.get(Student, body.student_id)
    if not st or st.status != "active":
        raise HTTPException(404, "Student not found")
    secs = _issue_sections(db, p)
    if secs is not None and st.section_id not in secs:
        raise HTTPException(403, "Gate passes are made by the office, the administrators or the child's class teacher. "
                                 "Parents and students can't make them.")
    today = now_local().date()
    valid_on = body.valid_on or today
    if valid_on < today or valid_on > today + timedelta(days=7):
        raise HTTPException(422, "A pass can be for today or the next 7 days")
    t = GateToken(code=secrets.token_urlsafe(12), kind=body.kind, student_id=st.id, issued_by=p.id, reason=body.reason.strip(),
                  to_meet=body.to_meet.strip(), valid_on=valid_on, status="active", issued_as="office" if secs is None else "class teacher")
    reg = {g.id: g for g in _guardians(db, st.id)}
    if body.guardian_id:
        g = reg.get(body.guardian_id)
        if not g:
            raise HTTPException(422, "That person isn't a registered parent or guardian of this student")
        t.guardian_id, t.registered = g.id, True
        t.collector_name, t.collector_phone = g.full_name, g.phone or ""
        t.collector_relation = _relation(db, st.id, g.id)
    else:
        name, phone = body.collector_name.strip(), re.sub(r"[^0-9+]", "", body.collector_phone)
        if len(name) < 2 or not body.collector_relation.strip() or len(phone) < 10:
            raise HTTPException(422, "Give the name, relation and mobile number of the person")
        t.registered = False
        t.collector_name, t.collector_relation, t.collector_phone = name, body.collector_relation.strip(), phone
    # one live pass per child, kind and day: a new one replaces the old
    for old in db.scalars(select(GateToken).where(GateToken.student_id == st.id, GateToken.kind == t.kind,
                                                  GateToken.valid_on == valid_on, GateToken.status == "active")):
        old.status = "cancelled"
    db.add(t)
    db.flush()
    uids = [u for u in guardian_user_ids(db, st.id) if u != p.id]
    if uids:
        what = "visit pass" if t.kind == "visit" else "pickup pass"
        notify(db, uids, "Gate pass from school", f"The school made a {what} for {st.full_name} on {valid_on.strftime('%d %b')}: "
               f"{t.collector_name} ({t.collector_relation}). Show the QR in the Gate pass page at the gate.", "attendance",
               link="/parent/gate-pass", channels=(), loop=_loop(request))
    audit(db, p, "create", "gate_tokens", t.id, after={"student_id": st.id, "kind": t.kind, "collector": t.collector_name,
                                                        "registered": t.registered, "valid_on": valid_on.isoformat()}, request=request)
    db.commit()
    return _view(db, t, with_qr=True)


@router.get("/passes/mine", summary="My passes (parent: my children's; student: mine), recent and upcoming")
def my_passes(db: Session = Depends(get_db), p: Principal = Depends(current)):
    ids = set(parent_student_ids(db, p)) if p.has_role("parent") else set()
    if p.has_role("student") and (s := student_for(db, p)):
        ids.add(s.id)
    since = now_local().date() - timedelta(days=7)
    rows = db.scalars(select(GateToken).where(GateToken.student_id.in_(ids or {0}), GateToken.valid_on >= since,
                                              GateToken.is_archived.is_(False)).order_by(GateToken.valid_on.desc(), GateToken.id.desc()))
    kids = [{"id": k.id, "name": k.full_name, "section": k.section.label if k.section else "",
             "guardians": [{"id": g.id, "name": g.full_name, "relation": _relation(db, k.id, g.id)} for g in _guardians(db, k.id)]}
            for k in db.scalars(select(Student).where(Student.id.in_(ids or {0})))]
    return {"students": kids, "passes": [_view(db, t, with_qr=True) for t in rows]}


@router.post("/passes/{tid}/cancel", summary="Cancel a pass that hasn't been used")
def cancel_pass(tid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    t = db.get(GateToken, tid)
    secs = _issue_sections(db, p)
    st = db.get(Student, t.student_id) if t else None
    if not t or not st or (secs is not None and st.section_id not in secs):
        raise HTTPException(404, "Pass not found")
    if t.status != "active":
        raise HTTPException(409, "This pass was already used or cancelled")
    t.status = "cancelled"
    db.commit()
    return {"ok": True}


def _teacher_sections_now(db: Session, p: Principal) -> set[int]:
    """Sections a teacher may let a child go from: the class they are class teacher of, and the class they are
    teaching right now by the timetable (10 minutes either side of the period)."""
    st = staff_for(db, p)
    if not st:
        return set()
    secs = set(class_teacher_section_ids(db, p, st))
    now = now_local()
    if now.weekday() <= 5:
        t = now.time()
        lo = (datetime.combine(now.date(), t) + timedelta(minutes=10)).time()
        hi = (datetime.combine(now.date(), t) - timedelta(minutes=10)).time()
        rows = db.execute(select(TimetableEntry.section_id).join(Period, Period.id == TimetableEntry.period_id).where(
            TimetableEntry.staff_id == st.id, TimetableEntry.day_of_week == now.weekday(), TimetableEntry.is_archived.is_(False),
            tt_in_year(), Period.start_time <= lo, Period.end_time >= hi)).scalars()
        secs |= set(rows)
    return secs


def _may_handle(db: Session, p: Principal, t: GateToken, write: bool) -> bool:
    if p.can("gate:write" if write else "gate:read"):
        return True
    if t.kind != "pickup":
        return False  # visitors come in at the gate
    s = db.get(Student, t.student_id)
    return bool(s and s.section_id in _teacher_sections_now(db, p))


NOT_YOURS = ("Only the watchman, the office, this child's class teacher or the teacher taking this class right now "
             "can let the child go.")


def _find(db: Session, code: str) -> GateToken:
    code = (code or "").strip()
    if code.upper().startswith(PREFIX):
        code = code[len(PREFIX):]
    t = db.scalar(select(GateToken).where(GateToken.code == code, GateToken.is_archived.is_(False))) if code else None
    if not t:
        raise HTTPException(404, "Not a school gate pass. Don't let the child go; call the office.")
    return t


def _problems(t: GateToken, today: date) -> list[str]:
    out = []
    if t.status == "used":
        out.append(f"Already used at {t.used_at.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime('%d %b %H:%M') if t.used_at else 'an earlier time'}")
    if t.status == "cancelled":
        out.append("This pass was cancelled")
    if t.valid_on != today:
        out.append(f"This pass is for {t.valid_on.strftime('%d %b %Y')}, not today")
    return out


@router.get("/scan", summary="Watchman: check a scanned pass")
def scan(code: str, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.can("gate:read") or staff_for(db, p)):
        raise HTTPException(403, NOT_YOURS)
    t = _find(db, code)
    if not _may_handle(db, p, t, write=False):
        raise HTTPException(403, NOT_YOURS)
    s = db.get(Student, t.student_id)
    probs = _problems(t, now_local().date())
    if s is None or s.status != "active":
        probs.append("Student is not active in the school")
    d = _view(db, t)
    d.update({"ok": not probs, "problems": probs, "student_photo": signed(s.photo_url) if s and s.photo_url else "",
              "code": PREFIX + t.code})
    return d


class AdmitIn(BaseModel):
    code: str
    photo_url: str = ""  # /api/media/<id>, the photo the watchman took


@router.post("/scan/admit", summary="Watchman: let the child go (or the visitor in) on a valid pass")
def admit(body: AdmitIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.can("gate:write") or staff_for(db, p)):
        raise HTTPException(403, NOT_YOURS)
    t = _find(db, body.code)
    if not _may_handle(db, p, t, write=True):
        raise HTTPException(403, NOT_YOURS)
    now = now_local()
    probs = _problems(t, now.date())
    if probs:
        raise HTTPException(409, probs[0])
    photo = ""
    if body.photo_url:
        mid = media_id(body.photo_url)
        m = db.get(MediaFile, mid) if mid else None
        if not m or m.uploaded_by != p.id:
            raise HTTPException(422, "Take the photo again")
        photo = f"/api/media/{m.id}"
    if not t.registered and not photo:
        raise HTTPException(422, f"{t.collector_name} is not a registered parent. Take their photo before the child goes.")
    s = db.get(Student, t.student_id)
    t.status, t.used_at, t.scanned_by, t.photo_url = "used", datetime.now(timezone.utc), p.id, photo
    told = 0
    if t.kind == "pickup":
        g = GatePass(student_id=s.id, on_date=now.date(), out_time=now.strftime("%H:%M"), collected_by=t.collector_name,
                     relation=t.collector_relation, phone=t.collector_phone, reason=t.reason, approved_by=p.id, photo_url=photo, pass_id=t.id)
        db.add(g)
        db.flush()
        uids = guardian_user_ids(db, s.id)
        if uids:
            who = f"{t.collector_name} ({t.collector_relation})" if t.collector_relation else t.collector_name
            notify(db, uids, "Early pickup", f"{s.full_name} left school at {g.out_time} today with {who}, on a QR gate pass."
                   + (" The watchman took their photo." if photo else "") + (f" Reason: {t.reason}." if t.reason else ""),
                   "attendance", link="/parent/gate-pass", channels=(), loop=_loop(request))
        g.parents_told = told = len(uids)
    else:
        v = Visitor(on_date=now.date(), name=t.collector_name, phone=t.collector_phone, purpose=t.reason or "Parent visit",
                    to_meet=t.to_meet, in_time=now.strftime("%H:%M"), badge_no=t.code[:6].upper(),
                    notes=f"QR visitor pass for {s.full_name} ({s.section.label if s.section else ''})")
        db.add(v)
        db.flush()
        t.visitor_id = v.id
    audit(db, p, "gate_scan", "gate_tokens", t.id, after={"kind": t.kind, "student_id": s.id, "collector": t.collector_name,
                                                           "photo": bool(photo)}, request=request)
    db.commit()
    return {"ok": True, "kind": t.kind, "student": s.full_name, "collector": t.collector_name, "parents_told": told, "at": now.strftime("%H:%M")}


@router.get("/today", summary="Passes scanned or waiting today")
def today_list(on_date: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    d = on_date or now_local().date()
    stmt = select(GateToken).where(GateToken.valid_on == d, GateToken.is_archived.is_(False)).order_by(GateToken.status, GateToken.id.desc())
    if not p.can("gate:read"):
        st = staff_for(db, p)
        if not st:
            raise HTTPException(403, NOT_YOURS)
        secs = set(class_teacher_section_ids(db, p, st)) | _teacher_sections_now(db, p)
        stmt = stmt.where(GateToken.kind == "pickup", GateToken.student_id.in_(select(Student.id).where(Student.section_id.in_(secs or {0}))))
    return [_view(db, t) for t in db.scalars(stmt)]

"""Office tools: substitute teachers, certificates, exam hall tickets and seating, gate passes, the visitor log and
library look-up by ID card. Every message here goes only to the portal; nothing is sent by SMS, WhatsApp or email."""
import hashlib
import hmac
import io
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..services.years import exam_section_conds, exam_takes_section
from ..services.years import tt_in_year
from ..config import settings
from ..crud import crud_router
from ..db import get_db
from ..deps import Principal, audit, current, parent_student_ids, require, staff_for, student_for, to_dict
from ..models import (Assessment, Book, Certificate, CertificateRequest, ExamSchedule, GatePass, Grade, Guardian, LeaveRequest, LibraryLoan, Role, UserRoleAssignment,
                      Period, SchoolProfile, Section, Staff, StaffAttendance, Student, StudentGuardian, SubstituteAssignment,
                      Subject, SystemSetting, TimetableEntry, Visitor)
from ..services.certpdf import build_certificate, clean_signature, date_in_words
from ..services.gps import staff_with_roles
from ..services.notify import notify
from .attendance import guardian_user_ids
from .checkins import now_local
from .extras import _year, base_url

router = APIRouter(prefix="/api/office", tags=["office"])
public_certs = APIRouter(prefix="/api/public/certificates", tags=["public"])
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _404(what="Not found"):
    raise HTTPException(404, what)


def _setting(db: Session, key: str, default):
    s = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
    return s.value if s and s.value is not None else default


def _put_setting(db: Session, key: str, value, desc: str):
    s = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
    if not s:
        s = SystemSetting(key=key, description=desc)
        db.add(s)
    s.value = value


def _hhmm(t) -> str:
    return t.strftime("%H:%M") if t else ""


def _loop(request: Request):
    return getattr(request.app.state, "loop", None)


# ───────────── substitute teachers ─────────────
def _absent_staff(db: Session, d: date) -> dict[int, str]:
    out: dict[int, str] = {}
    for a in db.scalars(select(StaffAttendance).where(StaffAttendance.date == d, StaffAttendance.status.in_(["absent", "leave"]),
                                                      StaffAttendance.is_archived.is_(False))):
        out[a.staff_id] = "On leave" if a.status == "leave" else "Absent"
    for l in db.scalars(select(LeaveRequest).where(LeaveRequest.staff_id.is_not(None), LeaveRequest.status == "approved",
                                                   LeaveRequest.from_date <= d, LeaveRequest.to_date >= d,
                                                   LeaveRequest.is_archived.is_(False))):
        out[l.staff_id] = f"On {l.leave_type} leave"
    return out


def _day_entries(db: Session, d: date) -> list[TimetableEntry]:
    if d.weekday() > 5:
        return []
    return list(db.scalars(select(TimetableEntry).where(TimetableEntry.day_of_week == d.weekday(),
                                                       TimetableEntry.is_archived.is_(False), tt_in_year())))


@router.get("/substitutes", summary="Absent teachers' periods for a day, with free teachers who could cover each one")
def substitutes(on_date: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("timetable:read"))):
    d = on_date or now_local().date()
    absent = _absent_staff(db, d)
    entries = _day_entries(db, d)
    periods = {x.id: x for x in db.scalars(select(Period))}
    busy: dict[int, set[int]] = {}
    load: dict[int, int] = {}
    teaches: dict[int, set[tuple[int, int]]] = {}  # staff -> {(grade_id, subject_id)}
    sections = {s.id: s for s in db.scalars(select(Section))}
    for e in db.scalars(select(TimetableEntry).where(TimetableEntry.is_archived.is_(False), tt_in_year())):
        sec = sections.get(e.section_id)
        if sec:
            teaches.setdefault(e.staff_id, set()).add((sec.grade_id, e.subject_id))
    for e in entries:
        busy.setdefault(e.staff_id, set()).add(e.period_id)
        load[e.staff_id] = load.get(e.staff_id, 0) + 1
    subs = list(db.scalars(select(SubstituteAssignment).where(SubstituteAssignment.on_date == d,
                                                            SubstituteAssignment.is_archived.is_(False))))
    for s in subs:
        busy.setdefault(s.substitute_staff_id, set()).add(s.period_id)
        load[s.substitute_staff_id] = load.get(s.substitute_staff_id, 0) + 1
    by_slot = {(s.period_id, s.section_id): s for s in subs}
    teacher_ids = set(teaches)
    staff = {s.id: s for s in db.scalars(select(Staff).where(Staff.id.in_(teacher_ids | set(absent) or {0}),
                                                            Staff.is_archived.is_(False)))}
    subjects = {x.id: x.name for x in db.scalars(select(Subject))}
    out = []
    for sid, why in absent.items():
        st = staff.get(sid) or db.get(Staff, sid)
        if not st:
            continue
        rows = []
        for e in sorted([e for e in entries if e.staff_id == sid], key=lambda e: periods[e.period_id].number if e.period_id in periods else 0):
            per, sec = periods.get(e.period_id), sections.get(e.section_id)
            if not per or not sec:
                continue
            free = []
            for tid in teacher_ids:
                t = staff.get(tid)
                if not t or tid in absent or t.employment_status != "active" or e.period_id in busy.get(tid, set()):
                    continue
                same = (sec.grade_id, e.subject_id) in teaches.get(tid, set())
                subj = any(x[1] == e.subject_id for x in teaches.get(tid, set()))
                free.append({"staff_id": tid, "name": t.full_name, "periods_today": load.get(tid, 0),
                             "fit": "Teaches this subject to this class" if same else ("Teaches this subject" if subj else "")})
            free.sort(key=lambda f: (0 if f["fit"].endswith("class") else 1 if f["fit"] else 2, f["periods_today"], f["name"]))
            a = by_slot.get((e.period_id, e.section_id))
            rows.append({"period_id": per.id, "period": per.number, "start": _hhmm(per.start_time), "end": _hhmm(per.end_time),
                         "section_id": sec.id, "section": sec.label, "subject_id": e.subject_id, "subject": subjects.get(e.subject_id, ""),
                         "assigned": {"id": a.id, "staff_id": a.substitute_staff_id,
                                      "name": staff[a.substitute_staff_id].full_name if a.substitute_staff_id in staff else ""} if a else None,
                         "free": free[:8]})
        from ..services.leave_pay import EARNED, period_pay, unpaid_leave_days
        unpaid = bool(unpaid_leave_days(db, sid, d, d))
        pp = float(period_pay(db, sid, d)) if unpaid else 0.0
        earned_today = db.scalar(select(LeaveRequest.id).where(LeaveRequest.staff_id == sid, LeaveRequest.status == "approved",
                                                              LeaveRequest.leave_type == EARNED, LeaveRequest.from_date <= d, LeaveRequest.to_date >= d)) is not None
        out.append({"staff_id": sid, "name": st.full_name, "reason": why, "periods": rows, "pay_per_period": pp,
                    "pay_note": (f"Rs. {pp:,.2f} of {st.first_name}'s pay goes to the substitute for each period covered" if pp
                                 else "Earned (paid) leave: no pay moves" if earned_today else "No pay moves for this day")})
    out.sort(key=lambda x: x["name"])
    teachers = sorted([{"id": t.id, "name": t.full_name} for tid, t in staff.items() if tid in teacher_ids and tid not in absent
                       and t.employment_status == "active"], key=lambda x: x["name"])
    return {"date": d.isoformat(), "day": DAYS[d.weekday()], "absent": out, "teachers": teachers,
            "covered": sum(1 for a in out for r in a["periods"] if r["assigned"]),
            "uncovered": sum(1 for a in out for r in a["periods"] if not r["assigned"])}


class AbsentIn(BaseModel):
    staff_id: int
    on_date: date
    note: str = Field(default="", max_length=200)


@router.post("/substitutes/absent", summary="Mark a teacher absent for the day so their periods can be covered")
def mark_absent(body: AbsentIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("timetable:write"))):
    st = db.get(Staff, body.staff_id) or _404("Teacher not found")
    a = db.scalar(select(StaffAttendance).where(StaffAttendance.staff_id == st.id, StaffAttendance.date == body.on_date))
    if a and a.status in ("absent", "leave"):
        return {"ok": True}
    if a:
        a.status, a.remarks = "absent", (body.note or "Marked absent for cover")[:255]
    else:
        db.add(StaffAttendance(staff_id=st.id, date=body.on_date, status="absent", remarks=(body.note or "Marked absent for cover")[:255]))
    audit(db, p, "mark_absent", "staff_attendance", st.id, after=body.model_dump(mode="json"), request=request)
    db.commit()
    return {"ok": True}


class SubIn(BaseModel):
    on_date: date
    period_id: int
    section_id: int
    substitute_staff_id: int
    note: str = Field(default="", max_length=200)


@router.post("/substitutes", summary="Confirm a substitute for one period; they see it in their portal")
def assign_sub(body: SubIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("timetable:write"))):
    if body.on_date.weekday() > 5:
        raise HTTPException(422, "There are no classes on Sunday")
    e = db.scalar(select(TimetableEntry).where(TimetableEntry.section_id == body.section_id, TimetableEntry.period_id == body.period_id,
                                               TimetableEntry.day_of_week == body.on_date.weekday(), TimetableEntry.is_archived.is_(False)))
    if not e:
        raise HTTPException(422, "That class has no period then in the timetable")
    sub = db.get(Staff, body.substitute_staff_id) or _404("Teacher not found")
    if sub.id == e.staff_id:
        raise HTTPException(422, "Pick a teacher other than the one who is away")
    if sub.id in _absent_staff(db, body.on_date):
        raise HTTPException(409, f"{sub.full_name} is away that day too")
    clash = any(x.staff_id == sub.id and x.period_id == body.period_id for x in _day_entries(db, body.on_date))
    other = db.scalar(select(SubstituteAssignment).where(SubstituteAssignment.on_date == body.on_date, SubstituteAssignment.period_id == body.period_id,
                                                        SubstituteAssignment.substitute_staff_id == sub.id, SubstituteAssignment.section_id != body.section_id,
                                                        SubstituteAssignment.is_archived.is_(False)))
    if clash or other:
        raise HTTPException(409, f"{sub.full_name} already has a class in that period")
    a = db.scalar(select(SubstituteAssignment).where(SubstituteAssignment.on_date == body.on_date, SubstituteAssignment.period_id == body.period_id,
                                                    SubstituteAssignment.section_id == body.section_id))
    if not a:
        a = SubstituteAssignment(on_date=body.on_date, period_id=body.period_id, section_id=body.section_id)
        db.add(a)
    a.subject_id, a.absent_staff_id, a.substitute_staff_id = e.subject_id, e.staff_id, sub.id
    a.note, a.confirmed_by, a.is_archived = body.note, p.id, False
    db.flush()
    per, sec, subj = db.get(Period, body.period_id), db.get(Section, body.section_id), db.get(Subject, e.subject_id)
    if sub.user_id:
        notify(db, [sub.user_id], "Substitute class",
               f"Please take {sec.label} ({subj.name if subj else ''}) in period {per.number if per else ''} "
               f"({_hhmm(per.start_time) if per else ''}) on {body.on_date.strftime('%d %b')}." + (f" {body.note}" if body.note else ""),
               "timetable", link="/my-substitutions", channels=(), loop=_loop(request))
    ab = db.get(Staff, e.staff_id)
    if ab and ab.user_id:
        notify(db, [ab.user_id], "Your class is covered",
               f"{sub.full_name} will take {sec.label} ({subj.name if subj else ''}) in period {per.number if per else ''} "
               f"on {body.on_date.strftime('%d %b')}.", "timetable", link="/my-substitutions", channels=(), loop=_loop(request))
    a.cancel_status, a.cancel_reason, a.cancel_note = "", "", ""
    audit(db, p, "assign_substitute", "substitute_assignments", a.id, after=body.model_dump(mode="json"), request=request)
    db.commit()
    return {"ok": True, "id": a.id}


@router.delete("/substitutes/{aid}", summary="Take a substitute off a period")
def remove_sub(aid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("timetable:write"))):
    a = db.get(SubstituteAssignment, aid) or _404()
    a.is_archived = True
    audit(db, p, "remove_substitute", "substitute_assignments", a.id, request=request)
    db.commit()
    return {"ok": True}


@router.get("/substitutes/mine", summary="My substitute classes from today on")
def my_subs(db: Session = Depends(get_db), p: Principal = Depends(current)):
    from ..services.leave_pay import period_pay, unpaid_leave_days
    st = staff_for(db, p)
    if not st:
        return []
    out = []
    for a in db.scalars(select(SubstituteAssignment).where(SubstituteAssignment.substitute_staff_id == st.id,
                                                          SubstituteAssignment.on_date >= now_local().date(),
                                                          SubstituteAssignment.is_archived.is_(False)).order_by(SubstituteAssignment.on_date)):
        per, sec, subj, ab = db.get(Period, a.period_id), db.get(Section, a.section_id), db.get(Subject, a.subject_id) if a.subject_id else None, db.get(Staff, a.absent_staff_id)
        out.append({"id": a.id, "date": a.on_date.isoformat(), "day": DAYS[a.on_date.weekday()], "period": per.number if per else None,
                    "start": _hhmm(per.start_time) if per else "", "end": _hhmm(per.end_time) if per else "",
                    "section": sec.label if sec else "", "subject": subj.name if subj else "", "for": ab.full_name if ab else "", "note": a.note,
                    "pay": float(period_pay(db, a.absent_staff_id, a.on_date)) if unpaid_leave_days(db, a.absent_staff_id, a.on_date, a.on_date) else 0.0})
    return out


# ───────────── certificates ─────────────
KINDS = {"transfer": ("TC", "Transfer Certificate"), "bonafide": ("BC", "Bonafide Certificate"), "study": ("SC", "Study Certificate")}
DEFAULT_TEMPLATES = {
    "bonafide": "This is to certify that {name}, {relation} {father}, is a bonafide student of {school}, studying in {class} "
                "during the academic year {year}. Admission number {admission_number}, date of birth {dob}. "
                "This certificate is issued for the purpose of {purpose}.",
    "study": "This is to certify that {name}, {relation} {father}, studied in {school} from {admission_date} and is "
             "studying in {class} in the academic year {year}. Admission number {admission_number}, date of birth {dob}. "
             "This certificate is issued for the purpose of {purpose}.",
    "transfer": "This is to certify that {name}, {relation} {father}, admission number {admission_number}, was a student of "
                "{school} from {admission_date} and studied up to {class} in the academic year {year}. "
                "The student's conduct was {conduct}. The student left the school on {leaving_date} for this reason: {reason}.",
}


def cert_sig(serial: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"cert:{serial}".encode(), hashlib.sha256).hexdigest()[:12]


def cert_verify_url(request, serial: str) -> str:
    return f"{base_url(request)}/verify-certificate/{serial}/{cert_sig(serial)}"


def _father(db: Session, sid: int) -> tuple[str, str]:
    links = db.scalars(select(StudentGuardian).where(StudentGuardian.student_id == sid, StudentGuardian.is_archived.is_(False))).all()
    order = {"father": 0, "mother": 1}
    for l in sorted(links, key=lambda l: order.get(l.relationship_type, 2)):
        g = db.get(Guardian, l.guardian_id)
        if g:
            return ("child of", g.full_name)
    return ("", "")


def _fmt(d) -> str:
    return d.strftime("%d-%m-%Y") if d else "—"


def _cert_text(db: Session, c: Certificate) -> tuple[str, str]:
    s = db.get(Student, c.student_id)
    school = db.scalar(select(SchoolProfile))
    y = _year(db)
    rel, father = _father(db, s.id)
    f = c.fields or {}
    data = {"name": s.full_name, "relation": rel, "father": father or "", "school": (school.name if school else settings.SCHOOL_NAME),
            "class": f"Class {s.section.label}" if s.section else "", "year": y.name if y else "",
            "admission_number": s.admission_number, "dob": _fmt(s.dob), "admission_date": _fmt(s.admission_date),
            "purpose": c.purpose or "official use", "conduct": f.get("conduct") or "good",
            "leaving_date": f.get("leaving_date") or _fmt(c.issued_on), "reason": f.get("reason") or "at the parent's request"}
    tpl = (_setting(db, "certificate_templates", {}) or {}).get(c.kind) or DEFAULT_TEMPLATES[c.kind]
    try:
        text = tpl.format(**data)
    except (KeyError, IndexError, ValueError):
        text = DEFAULT_TEMPLATES[c.kind].format(**data)
    return KINDS[c.kind][1], text.replace(", ,", ",").replace(",  ", ", ").replace(" , ", ", ")


SIG_KEY = "headmaster_signature"
CERT_LEADERS = ["super_admin", "principal", "chairman", "director"]


def _signature(db: Session) -> dict | None:
    v = _setting(db, SIG_KEY, None)
    return v if isinstance(v, dict) and v.get("image") else None


def _school_info(db: Session) -> dict:
    sp = db.scalar(select(SchoolProfile))
    name = sp.name if sp else settings.SCHOOL_NAME
    addr = (sp.address if sp and sp.address else "") or ", ".join(
        x for x in [sp.village if sp else "", (sp.district + " District") if sp and sp.district else "", sp.state if sp else "",
                    sp.pincode if sp else ""] if x)
    return {"name": name, "tagline": f"English Medium · {sp.board}" if sp and sp.board else "", "address": addr,
            "phone": sp.phone if sp else "", "email": sp.email if sp else "", "udise": sp.udise_code if sp else "",
            "village": (sp.village if sp else "") or "Bantumilli",
            "seal_bottom": " - ".join(x for x in [(sp.village if sp else "") or "Bantumilli", sp.pincode if sp else ""] if x), "short": name.replace(" High School", "").replace(" School", "")}


def _tc_rows(db: Session, c: Certificate) -> list[tuple[str, str]]:
    s = db.get(Student, c.student_id)
    y = _year(db)
    _rel, father = _father(db, s.id)
    f = c.fields or {}
    return [("Name of the pupil", s.full_name),
            ("Name of the father / guardian", father),
            ("Date of birth (in figures)", _fmt(s.dob)),
            ("Date of birth (in words)", date_in_words(s.dob)),
            ("Admission number", s.admission_number),
            ("Date of admission", _fmt(s.admission_date)),
            ("Class in which the pupil was studying at the time of leaving", f"Class {s.section.label}" if s.section else ""),
            ("Academic year", y.name if y else ""),
            ("Whether qualified for promotion to a higher class", f.get("promotion") or ""),
            ("Whether all dues to the school have been paid", f.get("fees") or ""),
            ("Conduct and character", (f.get("conduct") or "good").capitalize()),
            ("Date on which the pupil left the school", f.get("leaving_date") or _fmt(c.issued_on)),
            ("Reason for leaving", f.get("reason") or "At the parent's request"),
            ("Date of issue of this certificate", _fmt(c.issued_on)),
            ("Remarks", f.get("remarks") or "")]


def cert_pdf(db: Session, c: Certificate, request) -> io.BytesIO:
    title, text = _cert_text(db, c)
    s = db.get(Student, c.student_id)
    f = c.fields or {}
    sig = _signature(db)
    signer = None
    if f.get("signed_by"):
        signer = {"name": f["signed_by"], "signed_on": date.fromisoformat(f.get("signed_on") or c.issued_on.isoformat()),
                  "image": sig.get("image") if sig else None}
    body = rows = None
    if c.kind == "transfer":
        rows = _tc_rows(db, c)
    else:
        body = text
        rows = [("Name of the student", s.full_name), ("Admission number", s.admission_number),
                ("Class and section", f"Class {s.section.label}" if s.section else ""), ("Date of birth", _fmt(s.dob))]
    return build_certificate(title=title, school=_school_info(db), serial=c.serial_no, issued_on=c.issued_on,
                             admission_number=s.admission_number, body_html=body, rows=rows,
                             qr_url=cert_verify_url(request, c.serial_no), signer=signer, cancelled=c.revoked)


# ───────────── the headmaster's signature ─────────────
# The headmaster's signature goes on every certificate. The headmaster or the administrator sets it; each change is logged.
class SignatureIn(BaseModel):
    image: str = Field(min_length=30, max_length=8_000_000)  # a data URL: a photo of the signature or one drawn on screen


def _sig_store(db: Session) -> dict:
    v = _setting(db, SIG_KEY, {})
    return dict(v) if isinstance(v, dict) else {}


def _clean_upload(image: str) -> str:
    import base64
    if not image.startswith("data:image/") or "," not in image:
        raise HTTPException(422, "Send a picture of the signature.")
    try:
        png = clean_signature(base64.b64decode(image.split(",", 1)[1], validate=False))
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "That picture could not be read. Try a JPG or PNG photo of the signature.")
    return "data:image/png;base64," + base64.b64encode(png).decode()


def _user_name(db: Session, uid: int) -> str:
    from ..models import User
    u = db.get(User, uid)
    return u.full_name if u else ""


@router.get("/signature", summary="Whether the headmaster's signature is set for certificates")
def get_signature(db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.can("certificates:read") or p.has_role("principal")):
        raise HTTPException(403, "Not available for your role")
    st = _sig_store(db)
    see = p.has_role("principal") or "super_admin" in p.roles
    out = {"set": bool(st.get("image")), "name": st.get("name", ""), "set_on": st.get("set_on", ""), "set_at": st.get("set_at", ""),
           "set_by": st.get("set_by_name", ""), "can_set": see}
    if see:
        out["image"] = st.get("image", "")
    return out


@router.put("/signature", summary="Headmaster or administrator: set the headmaster's signature used on certificates")
def put_signature(body: SignatureIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.has_role("principal") or "super_admin" in p.roles):
        raise HTTPException(403, "Only the headmaster or the administrator can set the signature for certificates.")
    img = _clean_upload(body.image)
    now = now_local()
    from ..models import User
    hm = db.scalar(select(User).join(UserRoleAssignment, UserRoleAssignment.user_id == User.id).join(Role)
                   .where(Role.code == "principal", User.status == "active"))
    who = _user_name(db, p.id)
    st = {"image": img, "user_id": hm.id if hm else p.id, "name": (hm.full_name if hm else who) or "Headmaster",
          "set_on": now.date().isoformat(), "set_at": now.isoformat(timespec="minutes"), "set_by": p.id, "set_by_name": who}
    _put_setting(db, SIG_KEY, st, "The headmaster's signature, placed on every certificate")
    audit(db, p, "update", "system_settings", SIG_KEY, after={"name": st["name"], "set_by": who, "set_at": st["set_at"]}, request=request)
    db.commit()
    return {"ok": True, "image": img}


@router.delete("/signature", summary="Remove the headmaster's signature; certificates then wait until a new one is added")
def del_signature(request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not (p.has_role("principal") or "super_admin" in p.roles):
        raise HTTPException(403, "Only the headmaster or the administrator can remove the signature.")
    st: dict = {}
    _put_setting(db, SIG_KEY, st, "The headmaster's signature, placed on every certificate")
    audit(db, p, "delete", "system_settings", SIG_KEY, request=request)
    db.commit()
    return {"ok": True}


def _cert_out(db: Session, c: Certificate, request=None) -> dict:
    s = db.get(Student, c.student_id)
    return {**to_dict(c), "kind_label": KINDS[c.kind][1], "student": s.full_name if s else "", "admission_number": s.admission_number if s else "",
            "section": s.section.label if s and s.section else "", "verify_url": cert_verify_url(request, c.serial_no) if request else ""}


@router.get("/certificates", summary="Certificates issued, newest first")
def list_certs(q: str | None = None, kind: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("certificates:read"))):
    stmt = select(Certificate).where(Certificate.is_archived.is_(False)).order_by(Certificate.id.desc()).limit(300)
    if kind:
        stmt = stmt.where(Certificate.kind == kind)
    if q:
        for w in q.split()[:6]:  # every word must match the name, admission number or certificate number
            like = f"%{w}%"
            ids = select(Student.id).where(Student.first_name.ilike(like) | Student.last_name.ilike(like) | Student.admission_number.ilike(like))
            stmt = stmt.where((Certificate.student_id.in_(ids)) | (Certificate.serial_no.ilike(like)))
    return [_cert_out(db, c) for c in db.scalars(stmt)]


class CertIn(BaseModel):
    kind: str = Field(pattern=r"^(transfer|bonafide|study)$")
    student_id: int
    purpose: str = Field(default="", max_length=200)
    issued_on: date | None = None
    conduct: str = Field(default="", max_length=60)
    leaving_date: str = Field(default="", max_length=20)
    reason: str = Field(default="", max_length=200)
    promotion: str = Field(default="", max_length=120)
    fees: str = Field(default="", max_length=120)
    remarks: str = Field(default="", max_length=200)


SIG_PENDING = ("Signature pending: the headmaster has to add their signature once, in My signature, "
               "before certificates can be issued.")


def _issue(db: Session, p: Principal, body: CertIn, request: Request) -> Certificate:
    s = db.get(Student, body.student_id) or _404("Student not found")
    sig = _signature(db)
    if not sig:
        raise HTTPException(409, SIG_PENDING)
    d = body.issued_on or now_local().date()
    pre = f"{KINDS[body.kind][0]}/{d.year}/"
    last = db.scalar(select(func.max(Certificate.serial_no)).where(Certificate.serial_no.like(pre + "%")))
    n = int(last.rsplit("/", 1)[1]) + 1 if last else 1
    fields = {k: v for k, v in {"conduct": body.conduct, "leaving_date": body.leaving_date, "reason": body.reason,
                                "promotion": body.promotion, "fees": body.fees, "remarks": body.remarks}.items() if v}
    fields.update(signed_by=sig.get("name") or "Headmaster", signed_on=now_local().date().isoformat())
    c = Certificate(serial_no=f"{pre}{n:04d}", kind=body.kind, student_id=s.id, issued_on=d, purpose=body.purpose,
                    fields=fields, issued_by=p.id)
    db.add(c)
    db.flush()
    audit(db, p, "issue", "certificates", c.id, after={"serial": c.serial_no, "kind": c.kind, "student_id": s.id}, request=request)
    return c


@router.post("/certificates", summary="Issue a certificate with the next serial number, signed by the headmaster")
def issue_cert(body: CertIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("certificates:write"))):
    c = _issue(db, p, body, request)
    db.commit()
    return _cert_out(db, c, request)


@router.get("/certificates/{cid}/pdf", summary="Print a certificate")
def cert_print(cid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("certificates:read"))):
    c = db.get(Certificate, cid) or _404()
    buf = cert_pdf(db, c, request)
    name = c.serial_no.replace("/", "-")
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})


class RevokeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


@router.post("/certificates/{cid}/revoke", summary="Cancel a certificate; its check page then says it is not valid")
def cert_revoke(cid: int, body: RevokeIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("certificates:write"))):
    c = db.get(Certificate, cid) or _404()
    c.revoked, c.revoke_reason = True, body.reason
    audit(db, p, "revoke", "certificates", c.id, reason=body.reason, request=request)
    db.commit()
    return {"ok": True}


# ───────────── certificates asked for online by parents and students ─────────────
STATUS_WORDS = {"requested": "Requested", "in_progress": "Being prepared", "ready": "Ready", "rejected": "Not issued"}


def _family_ids(db: Session, p: Principal) -> set[int]:
    ids = set(parent_student_ids(db, p))
    me = student_for(db, p)
    if me:
        ids.add(me.id)
    return ids


def _family_users(db: Session, sid: int) -> set[int]:
    uids = set(guardian_user_ids(db, sid))
    s = db.get(Student, sid)
    if s and s.user_id:
        uids.add(s.user_id)
    return uids


def _req_out(db: Session, r: CertificateRequest) -> dict:
    s = db.get(Student, r.student_id)
    c = db.get(Certificate, r.certificate_id) if r.certificate_id else None
    return {**to_dict(r), "kind_label": KINDS[r.kind][1], "status_label": STATUS_WORDS.get(r.status, r.status),
            "student": s.full_name if s else "", "admission_number": s.admission_number if s else "",
            "section": s.section.label if s and s.section else "", "requested_by_name": _user_name(db, r.requested_by) if r.requested_by else "",
            "serial_no": c.serial_no if c else "", "certificate_revoked": bool(c and c.revoked)}


class ReqIn(BaseModel):
    student_id: int
    kind: str = Field(pattern=r"^(transfer|bonafide|study)$")
    purpose: str = Field(default="", max_length=200)
    reason: str = Field(default="", max_length=300)


@router.post("/certificate-requests", summary="Parent or student: ask the school for a certificate")
def request_cert(body: ReqIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if body.student_id not in _family_ids(db, p):
        raise HTTPException(403, "You can ask only for your own child's certificate.")
    if body.kind == "transfer" and len(body.reason.strip()) < 3:
        raise HTTPException(422, "Please say why the child is leaving, for the transfer certificate.")
    open_one = db.scalar(select(CertificateRequest.id).where(CertificateRequest.student_id == body.student_id, CertificateRequest.kind == body.kind,
                                                             CertificateRequest.status.in_(["requested", "in_progress"]),
                                                             CertificateRequest.is_archived.is_(False)))
    if open_one:
        raise HTTPException(409, "This certificate has already been asked for and the office is working on it.")
    r = CertificateRequest(student_id=body.student_id, kind=body.kind, purpose=body.purpose.strip(), reason=body.reason.strip(),
                           status="requested", requested_by=p.id)
    db.add(r)
    db.flush()
    s = db.get(Student, body.student_id)
    notify(db, staff_with_roles(db, CERT_LEADERS), f"{KINDS[r.kind][1]} asked for",
           f"{s.full_name} ({s.section.label if s.section else ''}): {r.purpose or 'no purpose given'}", "certificates",
           link="/office/certificates", channels=(), loop=_loop(request))
    audit(db, p, "create", "certificate_requests", r.id, after={"kind": r.kind, "student_id": r.student_id}, request=request)
    db.commit()
    return _req_out(db, r)


@router.get("/my-certificates", summary="Parent or student: certificates issued to my children and the ones I asked for")
def my_certs(db: Session = Depends(get_db), p: Principal = Depends(current)):
    ids = _family_ids(db, p)
    if not ids:
        return {"certificates": [], "requests": []}
    certs = db.scalars(select(Certificate).where(Certificate.student_id.in_(ids), Certificate.is_archived.is_(False))
                       .order_by(Certificate.id.desc())).all()
    reqs = db.scalars(select(CertificateRequest).where(CertificateRequest.student_id.in_(ids), CertificateRequest.is_archived.is_(False))
                      .order_by(CertificateRequest.id.desc())).all()
    return {"certificates": [_cert_out(db, c) for c in certs], "requests": [_req_out(db, r) for r in reqs]}


@router.get("/my-certificates/{cid}/pdf", summary="Parent or student: download one of my child's certificates")
def my_cert_pdf(cid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    c = db.get(Certificate, cid) or _404()
    if c.student_id not in _family_ids(db, p) or c.is_archived:
        _404()
    buf = cert_pdf(db, c, request)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f'inline; filename="{c.serial_no.replace("/", "-")}.pdf"'})


@router.get("/certificate-requests", summary="Office: certificates parents and students asked for")
def list_requests(status: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("certificates:read"))):
    stmt = select(CertificateRequest).where(CertificateRequest.is_archived.is_(False)).order_by(CertificateRequest.id.desc()).limit(300)
    if status == "open":
        stmt = stmt.where(CertificateRequest.status.in_(["requested", "in_progress"]))
    elif status:
        stmt = stmt.where(CertificateRequest.status == status)
    return [_req_out(db, r) for r in db.scalars(stmt)]


def _req_for_office(db: Session, rid: int) -> CertificateRequest:
    r = db.get(CertificateRequest, rid) or _404("Request not found")
    if r.status in ("ready", "rejected"):
        raise HTTPException(409, "This request is already closed.")
    return r


@router.post("/certificate-requests/{rid}/start", summary="Office: mark a request as being prepared")
def start_request(rid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("certificates:write"))):
    r = _req_for_office(db, rid)
    r.status, r.handled_by = "in_progress", p.id
    notify(db, _family_users(db, r.student_id), f"{KINDS[r.kind][1]} is being prepared", "The school office is working on it.",
           "certificates", link="/my-certificates", channels=(), loop=_loop(request))
    audit(db, p, "start", "certificate_requests", r.id, request=request)
    db.commit()
    return _req_out(db, r)


class ReqIssueIn(BaseModel):
    purpose: str | None = Field(default=None, max_length=200)
    conduct: str = Field(default="", max_length=60)
    leaving_date: str = Field(default="", max_length=20)
    reason: str | None = Field(default=None, max_length=200)
    promotion: str = Field(default="", max_length=120)
    fees: str = Field(default="", max_length=120)
    remarks: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=300)


@router.post("/certificate-requests/{rid}/issue", summary="Office: make the certificate, signed by the headmaster, and tell the family")
def issue_request(rid: int, body: ReqIssueIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("certificates:write"))):
    r = _req_for_office(db, rid)
    c = _issue(db, p, CertIn(kind=r.kind, student_id=r.student_id, purpose=body.purpose if body.purpose is not None else r.purpose,
                              conduct=body.conduct, leaving_date=body.leaving_date,
                              reason=(body.reason if body.reason is not None else r.reason)[:200], promotion=body.promotion,
                              fees=body.fees, remarks=body.remarks), request)
    r.status, r.handled_by, r.certificate_id, r.note = "ready", p.id, c.id, body.note.strip()
    notify(db, _family_users(db, r.student_id), f"{KINDS[r.kind][1]} is ready",
           f"Certificate {c.serial_no} is ready to download in Certificates." + (f" {r.note}" if r.note else ""),
           "certificates", link="/my-certificates", channels=(), loop=_loop(request))
    audit(db, p, "issue", "certificate_requests", r.id, after={"certificate": c.serial_no}, request=request)
    db.commit()
    return {**_req_out(db, r), "certificate": _cert_out(db, c, request)}


class ReqRejectIn(BaseModel):
    note: str = Field(min_length=3, max_length=300)


@router.post("/certificate-requests/{rid}/reject", summary="Office: say no to a request, with the reason")
def reject_request(rid: int, body: ReqRejectIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("certificates:write"))):
    r = _req_for_office(db, rid)
    r.status, r.handled_by, r.note = "rejected", p.id, body.note.strip()
    notify(db, _family_users(db, r.student_id), f"{KINDS[r.kind][1]} not issued", r.note, "certificates",
           link="/my-certificates", channels=(), loop=_loop(request))
    audit(db, p, "reject", "certificate_requests", r.id, reason=r.note, request=request)
    db.commit()
    return _req_out(db, r)


@router.get("/certificate-templates", summary="Wording of each certificate")
def get_templates(db: Session = Depends(get_db), p: Principal = Depends(require("certificates:read"))):
    saved = _setting(db, "certificate_templates", {}) or {}
    return {"templates": {k: saved.get(k) or v for k, v in DEFAULT_TEMPLATES.items()}, "defaults": DEFAULT_TEMPLATES,
            "placeholders": ["name", "relation", "father", "school", "class", "year", "admission_number", "dob", "admission_date",
                             "purpose", "conduct", "leaving_date", "reason"]}


class TemplatesIn(BaseModel):
    templates: dict[str, str]


@router.put("/certificate-templates", summary="Change the wording of the certificates (admin)")
def put_templates(body: TemplatesIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("settings:write"))):
    clean = {k: v.strip()[:2000] for k, v in body.templates.items() if k in DEFAULT_TEMPLATES and v.strip()}
    _put_setting(db, "certificate_templates", clean, "Wording of transfer, bonafide and study certificates")
    audit(db, p, "update", "system_settings", "certificate_templates", after=clean, request=request)
    db.commit()
    return {"ok": True}


@public_certs.get("/{serial_a}/{serial_b}/{serial_c}/{sig}", summary="Check a certificate: name, number, date and whether it is genuine")
def verify_cert(serial_a: str, serial_b: str, serial_c: str, sig: str, db: Session = Depends(get_db)):
    serial = f"{serial_a}/{serial_b}/{serial_c}"
    school = db.scalar(select(SchoolProfile))
    base = {"school": school.name if school else settings.SCHOOL_NAME, "serial": serial}
    if not hmac.compare_digest(cert_sig(serial), sig or ""):
        return {**base, "valid": False, "reason": "This certificate could not be verified."}
    c = db.scalar(select(Certificate).where(Certificate.serial_no == serial, Certificate.is_archived.is_(False)))
    if not c:
        return {**base, "valid": False, "reason": "No certificate with this number was issued."}
    if c.revoked:
        return {**base, "valid": False, "reason": "This certificate was cancelled by the school."}
    s = db.get(Student, c.student_id)
    return {**base, "valid": True, "kind": KINDS[c.kind][1], "name": s.full_name if s else "", "issued_on": c.issued_on.isoformat()}


# ───────────── exam rooms, seating and hall tickets ─────────────
def _rooms(db: Session) -> list[dict]:
    saved = _setting(db, "exam_rooms", None)
    if saved:
        return saved
    y = _year(db)
    stmt = select(Section).where(Section.is_archived.is_(False))
    if y:
        stmt = stmt.where(Section.academic_year_id == y.id)
    secs = db.scalars(stmt).all()
    rooms = sorted({s.room or f"Room {s.label}" for s in secs})
    return [{"name": r, "capacity": 30} for r in rooms]


@router.get("/exam-rooms", summary="Rooms used for exams and how many sit in each")
def get_rooms(db: Session = Depends(get_db), p: Principal = Depends(require("exams:read"))):
    return _rooms(db)


class RoomIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    capacity: int = Field(ge=1, le=200)


@router.put("/exam-rooms", summary="Set the exam rooms")
def put_rooms(body: list[RoomIn], request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("exams:write"))):
    rooms = [r.model_dump() for r in body]
    _put_setting(db, "exam_rooms", rooms, "Exam rooms and seats in each")
    audit(db, p, "update", "system_settings", "exam_rooms", after={"rooms": rooms}, request=request)
    db.commit()
    return rooms


def seating(db: Session, a: Assessment) -> tuple[list[dict], int]:
    """Seat every student who writes this exam. Classes are interleaved so neighbours come from different classes."""
    grade_ids = sorted({x.grade_id for x in db.scalars(select(ExamSchedule).where(ExamSchedule.assessment_id == a.id,
                                                                                 ExamSchedule.is_archived.is_(False)))})
    grades = {g.id: g for g in db.scalars(select(Grade).where(Grade.id.in_(grade_ids or [0])))}
    queues = []
    for gid in sorted(grade_ids, key=lambda g: getattr(grades.get(g), "order", 0)):
        studs = db.scalars(select(Student).join(Section, Student.section_id == Section.id).where(
            Section.grade_id == gid, *exam_section_conds(a), Student.status == "active", Student.is_archived.is_(False))).all()
        queues.append(sorted(studs, key=lambda s: (s.section.label if s.section else "", s.roll_number or 0, s.full_name)))
    order = []
    while any(queues):
        for q in queues:
            if q:
                order.append(q.pop(0))
    seats, i = [], 0
    rooms = _rooms(db)
    for r in rooms:
        for n in range(1, int(r["capacity"]) + 1):
            if i >= len(order):
                break
            s = order[i]
            seats.append({"student_id": s.id, "name": s.full_name, "admission_number": s.admission_number,
                          "section": s.section.label if s.section else "", "roll": s.roll_number, "room": r["name"], "seat": n})
            i += 1
    return seats, len(order) - i


def _iit_only_exam(db, p, aid: int):
    from ..services.iit_scope import only_iit
    if only_iit(p) and (getattr(db.get(Assessment, aid), "category", "") or "") != "iit":
        raise HTTPException(403, "The IIT admin sees only IIT Foundation tests")


@router.get("/exams/{aid}/seating", summary="Seating plan for an exam (PDF with fmt=pdf)")
def seating_plan(aid: int, fmt: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("exams:read"))):
    _iit_only_exam(db, p, aid)
    a = db.get(Assessment, aid) or _404("Exam not found")
    seats, unseated = seating(db, a)
    by_room: dict[str, list] = {}
    for s in seats:
        by_room.setdefault(s["room"], []).append(s)
    if fmt != "pdf":
        return {"exam": a.name, "rooms": [{"room": k, "count": len(v), "seats": v} for k, v in by_room.items()],
                "students": len(seats), "unseated": unseated}
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, Spacer
    from ..services.pdf import _build, _grid, _header, styles
    school = db.scalar(select(SchoolProfile))
    story = []
    for k, v in by_room.items():
        story += _header(f"{a.name}: seating plan, {k}", school)
        story.append(Paragraph(f"{len(v)} students", styles["Normal"]))
        story.append(Spacer(1, 3 * mm))
        story.append(_grid([["Seat", "Name", "Class", "Roll", "Admission no."]] +
                           [[x["seat"], x["name"], x["section"], x["roll"] or "", x["admission_number"]] for x in v],
                           widths=[14 * mm, 70 * mm, 28 * mm, 16 * mm, 32 * mm]))
        story.append(PageBreak())
    if unseated:
        story.append(Paragraph(f"<font color='red'>{unseated} students have no seat. Add rooms or seats.</font>", styles["Normal"]))
    if not story:
        story = _header(f"{a.name}: seating plan", school) + [Paragraph("No exam papers are set for this exam yet.", styles["Normal"])]
    elif isinstance(story[-1], PageBreak):
        story.pop()
    buf = _build(story)
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="seating-{aid}.pdf"'})


@router.get("/exams/{aid}/hall-tickets", summary="Hall tickets for a class (PDF), two to a page")
def hall_tickets(aid: int, section_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("exams:read"))):
    _iit_only_exam(db, p, aid)
    a = db.get(Assessment, aid) or _404("Exam not found")
    sec = db.get(Section, section_id) or _404("Class not found")
    return hall_ticket_pdf(db, a, sec)


def hall_ticket_pdf(db: Session, a: Assessment, sec: Section, only_student: int | None = None):
    """Hall tickets for one class, or for one child in it."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, Spacer, Table, TableStyle
    from ..services.pdf import _build, styles
    if not exam_takes_section(a, sec):
        raise HTTPException(409, f"{sec.label} doesn't write {a.name}" + (" (IIT Foundation sections only)" if a.category == "iit" else ""))
    papers = db.scalars(select(ExamSchedule).where(ExamSchedule.assessment_id == a.id, ExamSchedule.grade_id == sec.grade_id,
                                                  ExamSchedule.is_archived.is_(False)).order_by(ExamSchedule.exam_date, ExamSchedule.start_time)).all()
    subjects = {x.id: x.name for x in db.scalars(select(Subject))}
    seat_of = {s["student_id"]: s for s in seating(db, a)[0]}
    school = db.scalar(select(SchoolProfile))
    studs = db.scalars(select(Student).where(Student.section_id == sec.id, Student.status == "active", Student.is_archived.is_(False))).all()
    studs = sorted(studs, key=lambda s: (s.roll_number or 0, s.full_name))
    if only_student:
        studs = [s for s in studs if s.id == only_student]
    story = []
    rows = [["Date", "Day", "Time", "Subject", "Invigilator sign"]] + [
        [x.exam_date.strftime("%d-%m-%Y"), DAYS[x.exam_date.weekday()][:3], f"{_hhmm(x.start_time)}–{_hhmm(x.end_time)}",
         subjects.get(x.subject_id, ""), ""] for x in papers]
    for s in studs:
        seat = seat_of.get(s.id)
        head = Table([[Paragraph(f"<b>{school.name if school else settings.SCHOOL_NAME}</b><br/>Hall ticket: {a.name}", styles["Normal"]),
                       Paragraph(f"<b>{s.full_name}</b><br/>Class {sec.label} · Roll {s.roll_number or '—'}<br/>Adm. no. {s.admission_number}"
                                 f"<br/>Room {seat['room'] if seat else '—'} · Seat {seat['seat'] if seat else '—'}", styles["Normal"])]],
                     colWidths=[85 * mm, 95 * mm])
        head.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#1e3a5f")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                  ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#eef2f7"))]))
        t = Table(rows, colWidths=[24 * mm, 14 * mm, 28 * mm, 64 * mm, 50 * mm])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]))
        sign = Paragraph("<br/>Student's signature ____________________ &nbsp;&nbsp;&nbsp; Headmaster ____________________", styles["Normal"])
        story.append(KeepTogether([head, Spacer(1, 2 * mm), t, sign, Spacer(1, 10 * mm)]))
    if not story:
        story = [Paragraph("No students in this class.", styles["Normal"])]
    if not papers:
        story.insert(0, Paragraph("<font color='red'>This exam has no papers for this class yet.</font>", styles["Normal"]))
    buf = _build(story)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f'inline; filename="hall-tickets-{sec.label.replace(" ", "")}.pdf"'})


# ───────────── gate passes and visitors ─────────────
@router.get("/gate-passes", summary="Children taken home early on a day")
def list_passes(on_date: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("gate:read"))):
    d = on_date or now_local().date()
    out = []
    for g in db.scalars(select(GatePass).where(GatePass.on_date == d, GatePass.is_archived.is_(False)).order_by(GatePass.id.desc())):
        s = db.get(Student, g.student_id)
        from .extras import signed
        out.append({**to_dict(g), "student": s.full_name if s else "", "section": s.section.label if s and s.section else "",
                    "photo_view": signed(g.photo_url) if g.photo_url else "", "by_qr": bool(g.pass_id)})
    return out


class PassIn(BaseModel):
    student_id: int
    collected_by: str = Field(min_length=2, max_length=120)
    relation: str = Field(default="", max_length=40)
    phone: str = Field(default="", max_length=20)
    reason: str = Field(default="", max_length=200)


@router.post("/gate-passes", summary="Record an early pickup; the child's parents are told in the portal")
def add_pass(body: PassIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("gate:write"))):
    s = db.get(Student, body.student_id) or _404("Student not found")
    now = now_local()
    g = GatePass(student_id=s.id, on_date=now.date(), out_time=now.strftime("%H:%M"), approved_by=p.id, **body.model_dump(exclude={"student_id"}))
    db.add(g)
    db.flush()
    uids = guardian_user_ids(db, s.id)
    if uids:
        who = body.collected_by + (f" ({body.relation})" if body.relation else "")
        notify(db, uids, "Early pickup", f"{s.full_name} left school at {g.out_time} today with {who}."
               + (f" Reason: {body.reason}." if body.reason else ""), "attendance", channels=(), loop=_loop(request))
    g.parents_told = len(uids)
    audit(db, p, "create", "gate_passes", g.id, after=body.model_dump(), request=request)
    db.commit()
    return {**to_dict(g), "student": s.full_name}


def _visitor_save(db, p, obj, data, is_new):
    if is_new:
        now = now_local()
        obj.on_date = obj.on_date or now.date()
        obj.in_time = obj.in_time or now.strftime("%H:%M")


visitors = crud_router(Visitor, "/api/office/visitors", "gate", search=["name", "phone", "purpose", "to_meet"], default_sort="-id",
                       before_save=_visitor_save)


@router.post("/visitors/{vid}/out", summary="Note the time a visitor left")
def visitor_out(vid: int, db: Session = Depends(get_db), p: Principal = Depends(require("gate:write"))):
    v = db.get(Visitor, vid) or _404()
    v.out_time = now_local().strftime("%H:%M")
    db.commit()
    return to_dict(v)


# ───────────── library by ID card ─────────────
@router.get("/library-lookup", summary="Find a student from a scanned ID card or typed code, with their books")
def library_lookup(code: str, db: Session = Depends(get_db), p: Principal = Depends(require("library:read"))):
    c = code.strip()
    if "/verify/" in c:
        parts = c.split("/verify/", 1)[1].split("/")
        c = parts[1] if len(parts) > 1 else ""
    s = db.scalar(select(Student).where((Student.student_code == c) | (Student.admission_number == c)))
    if not s:
        raise HTTPException(404, "No student with that card")
    loans = []
    for l in db.scalars(select(LibraryLoan).where(LibraryLoan.student_id == s.id, LibraryLoan.status == "issued")):
        b = db.get(Book, l.book_id)
        late = (now_local().date() - l.due_date).days
        loans.append({"id": l.id, "book_title": b.title if b else "", "due_date": l.due_date.isoformat(), "late_days": max(0, late)})
    return {"student_id": s.id, "name": s.full_name, "section": s.section.label if s.section else "",
            "admission_number": s.admission_number, "loans": loans}

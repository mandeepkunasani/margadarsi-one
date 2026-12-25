"""Staff attendance by QR scan or manual entry.

Teachers scan the poster inside a classroom at the start of each of their periods; other staff scan the poster in the
headmaster's room once a day. A scan made within the school's radius counts straight away. A staff member who can't scan
asks for a manual entry, which counts once an approver (admin, chairman, directors or headmaster) accepts it. Until the
admin sets the school's location point, scans also wait for an approver. Location is read once, at the moment of marking, and only
the distance from the school is kept, never the coordinates.
"""
import hashlib
import hmac
import io
import math
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..services.years import tt_in_year
from ..config import settings
from ..db import get_db
from ..deps import Principal, audit, current, require, staff_for
from ..models import (AcademicYear, CalendarEvent, Period, SchoolProfile, Section, Staff, StaffAttendance, StaffCheckin,
                      Subject, SystemSetting, TimetableEntry)
from .extras import base_url, staff_role

router = APIRouter(prefix="/api/staff-checkins", tags=["staff attendance by scan"])
APPROVE = "staff_checkin:approve"
TZ = ZoneInfo("Asia/Kolkata")
EARLY_MIN = 5  # a period's scan opens this many minutes before it starts
GPS_SLACK = 25  # metres of phone GPS error forgiven on top of the radius
MARK = "Marked by staff scan"


def now_local() -> datetime:
    return datetime.now(TZ)


# ── settings: the school's location point, radius, poster keys ──
def _setting(db: Session, key: str) -> SystemSetting | None:
    return db.scalar(select(SystemSetting).where(SystemSetting.key == key))


def geo(db: Session) -> dict:
    s = _setting(db, "checkin_geo")
    v = (s.value if s else None) or {}
    sp = db.scalar(select(SchoolProfile))
    return {"lat": v.get("lat", sp.latitude if sp else None), "lng": v.get("lng", sp.longitude if sp else None),
            "radius_m": int(v.get("radius_m") or 50), "set": bool(v.get("set"))}


def _keys(db: Session) -> dict:
    s = _setting(db, "checkin_keys")
    return dict((s.value if s else None) or {})


def _sig(code: str, v: int) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"checkin:{code}:{v}".encode(), hashlib.sha256).hexdigest()[:10]


def poster_token(db: Session, code: str) -> str:
    v = int(_keys(db).get(code, 1))
    return f"{code}.{v}.{_sig(code, v)}"


def parse_token(db: Session, token: str) -> tuple[str, int | None]:
    try:
        code, v, sig = (token or "").split(".")
        v = int(v)
    except ValueError:
        raise HTTPException(400, "This QR code isn't one of the school's attendance posters.")
    if not hmac.compare_digest(_sig(code, v), sig):
        raise HTTPException(400, "This QR code isn't one of the school's attendance posters.")
    if int(_keys(db).get(code, 1)) != v:
        raise HTTPException(400, "This poster has been replaced. Please scan the new poster.")
    if code == "o":
        return "office", None
    if code.startswith("c") and code[1:].isdigit():
        return "class", int(code[1:])
    raise HTTPException(400, "This QR code isn't one of the school's attendance posters.")


def _distance(lat1, lng1, lat2, lng2) -> float:
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class Where(BaseModel):
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    accuracy: float | None = Field(None, ge=0, le=100000)


def check_location(db: Session, w: Where, required: bool) -> tuple[int | None, str]:
    """Returns (distance in metres, state). Refuses when the person is too far from the school."""
    g = geo(db)
    if not g["set"]:
        return None, "not_set"
    if w.lat is None or w.lng is None:
        if required:
            raise HTTPException(400, "Please allow location so the app can check you are at school. "
                                     "If it won't work, ask the headmaster for a manual entry.")
        return None, "unavailable"
    d = _distance(w.lat, w.lng, g["lat"], g["lng"])
    if d > g["radius_m"] + min(w.accuracy or 0, GPS_SLACK):
        raise HTTPException(400, f"You are about {round(d)} m from the school. Attendance can only be marked "
                                 f"within {g['radius_m']} m of the school.")
    return round(d), "ok"


# ── school days and timetable ──
def is_holiday(db: Session, d: date) -> str:
    if d.weekday() == 6:
        return "Sunday"
    if d.weekday() == 5 and 8 <= d.day <= 14:
        return "Second Saturday"
    ev = db.scalar(select(CalendarEvent).where(CalendarEvent.kind == "holiday", CalendarEvent.is_archived.is_(False),
                                               CalendarEvent.start_date <= d, CalendarEvent.end_date >= d))
    return ev.title if ev else ""


def _hm(t) -> str:
    return t.strftime("%H:%M") if t else ""


def _year_sections(db: Session) -> list[Section]:
    y = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    q = select(Section).where(Section.is_archived.is_(False))
    if y:
        q = q.where(Section.academic_year_id == y.id)
    return sorted(db.scalars(q).unique().all(), key=lambda s: ((s.grade.order if s.grade else 0), s.name))


def day_periods(db: Session, staff_id: int, d: date) -> list[tuple[TimetableEntry, Period]]:
    rows = db.execute(select(TimetableEntry, Period).join(Period, Period.id == TimetableEntry.period_id)
                      .where(TimetableEntry.staff_id == staff_id, TimetableEntry.day_of_week == d.weekday(),
                             TimetableEntry.is_archived.is_(False), tt_in_year())).all()
    return sorted(rows, key=lambda r: r[1].start_time)


def _names(db: Session):
    secs = {s.id: s.label for s in db.scalars(select(Section)).unique()}
    subs = {s.id: s.name for s in db.scalars(select(Subject))}
    pers = {p.id: p for p in db.scalars(select(Period))}
    return secs, subs, pers


def _row(c: StaffCheckin, st: Staff | None, secs, subs, pers) -> dict:
    p = pers.get(c.period_id) if c.period_id else None
    return {"id": c.id, "staff_id": c.staff_id, "name": st.full_name if st else "", "role": staff_role(st) if st else "",
            "date": c.on_date.isoformat(), "time": c.at_time, "method": c.method, "place": c.place,
            "where": secs.get(c.section_id, "") if c.place == "class" else "Headmaster's room",
            "period": p.number if p else None, "period_time": f"{_hm(p.start_time)}–{_hm(p.end_time)}" if p else "",
            "subject": subs.get(c.subject_id, ""), "distance_m": c.distance_m, "location": c.location,
            "reason": c.reason, "status": c.status, "decision_note": c.decision_note}


def _existing(db: Session, staff_id: int, d: date, place: str, period_id: int | None) -> StaffCheckin | None:
    q = select(StaffCheckin).where(StaffCheckin.staff_id == staff_id, StaffCheckin.on_date == d,
                                   StaffCheckin.is_archived.is_(False), StaffCheckin.status != "rejected")
    q = q.where(StaffCheckin.period_id == period_id) if place == "class" else q.where(StaffCheckin.place == "office")
    return db.scalar(q)


def _me(db: Session, p: Principal) -> Staff:
    st = staff_for(db, p)
    if not st:
        raise HTTPException(403, "Only school staff mark attendance here.")
    return st


# ── staff: look at a poster, scan, ask for a manual entry, see their own day ──
@router.get("/place", summary="What a poster's QR code points to")
def place(token: str, db: Session = Depends(get_db), p: Principal = Depends(current)):
    kind, sid = parse_token(db, token)
    sec = db.get(Section, sid) if sid else None
    g = geo(db)
    return {"place": kind, "section_id": sid, "label": sec.label if sec else "Headmaster's room",
            "location_check": g["set"], "radius_m": g["radius_m"]}


class ScanIn(Where):
    token: str = Field(max_length=80)


@router.post("/scan", summary="Mark attendance by scanning a classroom or office poster (waits for approval)")
def scan(body: ScanIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = _me(db, p)
    kind, sid = parse_token(db, body.token)
    now = now_local()
    d = now.date()
    off = is_holiday(db, d)
    if off:
        raise HTTPException(400, f"There is no school today ({off}).")
    dist, loc = check_location(db, body, required=True)
    period_id = subject_id = None
    if kind == "class":
        sec = db.get(Section, sid)
        if not sec:
            raise HTTPException(400, "This classroom poster is for a class that no longer exists.")
        mine = [r for r in day_periods(db, st.id, d) if r[0].section_id == sid]
        if not mine:
            raise HTTPException(400, f"You have no period in {sec.label} today. Scan the poster of the class you are teaching.")
        t = now.time()
        hit = next((r for r in mine if (datetime.combine(d, r[1].start_time) - timedelta(minutes=EARLY_MIN)).time() <= t <= r[1].end_time), None)
        if not hit:
            nxt = next((r for r in mine if r[1].start_time > t), None)
            msg = f"Your period in {sec.label} isn't on now."
            msg += f" Your next one is period {nxt[1].number} at {_hm(nxt[1].start_time)}." if nxt else " You have no more periods there today."
            raise HTTPException(400, msg + " If you were in class, ask the headmaster for a manual entry.")
        period_id, subject_id = hit[1].id, hit[0].subject_id
    dup = _existing(db, st.id, d, kind, period_id)
    if dup:
        secs, subs, pers = _names(db)
        return {"already": True, **_row(dup, st, secs, subs, pers)}
    c = StaffCheckin(staff_id=st.id, on_date=d, at_time=now.strftime("%H:%M"), method="scan", place=kind, section_id=sid,
                     period_id=period_id, subject_id=subject_id, distance_m=dist, location=loc)
    if loc == "ok":  # scanned at school: counts straight away, no approval needed
        c.status, c.decided_at, c.decision_note = "approved", now.strftime("%Y-%m-%d %H:%M"), f"Automatic: scanned {dist} m from school"
    db.add(c)
    db.flush()
    if c.status == "approved":
        _sync_attendance(db, st.id, d)
    audit(db, p, "staff_scan", "staff_checkins", c.id, after={"place": kind, "section_id": sid, "period_id": period_id,
                                                             "distance_m": dist}, request=request)
    db.commit()
    secs, subs, pers = _names(db)
    return {"already": False, **_row(c, st, secs, subs, pers)}


class ManualIn(Where):
    on_date: date | None = None
    period_id: int | None = None  # teachers: which of their periods
    reason: str = Field(min_length=3, max_length=300)


@router.post("/manual", summary="Ask for a manual attendance entry (the headmaster or another approver accepts it)")
def manual(body: ManualIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = _me(db, p)
    now = now_local()
    d = body.on_date or now.date()
    if d > now.date() or d < now.date() - timedelta(days=7):
        raise HTTPException(400, "A manual entry can be asked for today or the last 7 days.")
    off = is_holiday(db, d)
    if off:
        raise HTTPException(400, f"That day was not a school day ({off}).")
    if d == now.date():
        dist, loc = check_location(db, body, required=False)
    else:
        dist, loc = None, "earlier_day"
    kind, sid, subject_id = "office", None, None
    if body.period_id:
        hit = next((r for r in day_periods(db, st.id, d) if r[1].id == body.period_id), None)
        if not hit:
            raise HTTPException(400, "That period isn't on your timetable for that day.")
        kind, sid, subject_id = "class", hit[0].section_id, hit[0].subject_id
    dup = _existing(db, st.id, d, kind, body.period_id if kind == "class" else None)
    if dup:
        raise HTTPException(400, "This is already marked or waiting for approval.")
    c = StaffCheckin(staff_id=st.id, on_date=d, at_time=now.strftime("%H:%M") if d == now.date() else "", method="manual",
                     place=kind, section_id=sid, period_id=body.period_id if kind == "class" else None, subject_id=subject_id,
                     distance_m=dist, location=loc, reason=body.reason.strip())
    db.add(c)
    db.flush()
    audit(db, p, "staff_manual_request", "staff_checkins", c.id, after={"date": d.isoformat(), "period_id": body.period_id,
                                                                       "location": loc}, request=request)
    db.commit()
    secs, subs, pers = _names(db)
    return _row(c, st, secs, subs, pers)


REG_STATE = {"present": "approved", "late": "approved", "half_day": "approved", "absent": "absent", "leave": "leave"}


def _reg(att: StaffAttendance | None) -> str:
    """The state the day register gives, when it was marked by hand (not copied from scans)."""
    if not att or (att.remarks or "").startswith(MARK):
        return ""
    return REG_STATE.get(att.status, "")


def _staff_day(db: Session, st: Staff, d: date, checks: list[StaffCheckin], secs, subs, pers, now: datetime,
               att: StaffAttendance | None = None) -> dict:
    """One staff member's day: each timetable period with its status, plus the office check-in.
    Where nobody scanned, the day register (marked by an approver or the HR register) fills the gap."""
    out = []
    reg = _reg(att)
    for te, per in day_periods(db, st.id, d) if st.staff_type == "teaching" else []:
        c = next((x for x in checks if x.period_id == per.id and x.status != "rejected"), None) or \
            next((x for x in checks if x.period_id == per.id), None)
        if c:
            state = c.status
        elif reg:
            state = reg
        elif d < now.date() or (d == now.date() and now.time() > per.end_time):
            state = "missed"
        elif d == now.date() and now.time() >= per.start_time:
            state = "now"
        else:
            state = "upcoming"
        out.append({"period_id": per.id, "period": per.number, "time": f"{_hm(per.start_time)}–{_hm(per.end_time)}",
                    "class": secs.get(te.section_id, ""), "subject": subs.get(te.subject_id, ""), "state": state,
                    "checkin_id": c.id if c else None, "method": c.method if c else ("register" if reg else ""),
                    "at": c.at_time if c else ""})
    office = next((x for x in checks if x.place == "office" and x.status != "rejected"), None) or \
        next((x for x in checks if x.place == "office"), None)
    done = sum(1 for x in out if x["state"] == "approved")
    return {"staff_id": st.id, "name": st.full_name, "role": staff_role(st), "periods": out,
            "office": {"state": office.status, "checkin_id": office.id, "method": office.method, "at": office.at_time} if office else
            {"state": reg, "method": "register"} if reg else
            {"state": "missed" if d < now.date() or now.hour >= 12 else "upcoming"},
            "day_status": att.status if att else "",
            "attended": done, "scheduled": len(out), "pending": sum(1 for x in out if x["state"] == "pending"),
            "missed": sum(1 for x in out if x["state"] == "missed")}


@router.get("/mine", summary="My attendance today: my periods and their status")
def mine(on: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = _me(db, p)
    now = now_local()
    d = on or now.date()
    secs, subs, pers = _names(db)
    checks = db.scalars(select(StaffCheckin).where(StaffCheckin.staff_id == st.id, StaffCheckin.on_date == d,
                                                   StaffCheckin.is_archived.is_(False))).all()
    recent = db.scalars(select(StaffCheckin).where(StaffCheckin.staff_id == st.id, StaffCheckin.is_archived.is_(False))
                        .order_by(StaffCheckin.on_date.desc(), StaffCheckin.id.desc()).limit(40)).all()
    g = geo(db)
    att = db.scalar(select(StaffAttendance).where(StaffAttendance.staff_id == st.id, StaffAttendance.date == d))
    return {"date": d.isoformat(), "holiday": is_holiday(db, d), "day": _staff_day(db, st, d, list(checks), secs, subs, pers, now, att),
            "recent": [_row(c, st, secs, subs, pers) for c in recent], "teacher": st.staff_type == "teaching",
            "location_check": g["set"], "radius_m": g["radius_m"]}


# ── approvers ──
def _sync_attendance(db: Session, staff_id: int, d: date):
    """Keep the day's staff attendance (used by payroll) in step with accepted scans."""
    ok = db.scalars(select(StaffCheckin).where(StaffCheckin.staff_id == staff_id, StaffCheckin.on_date == d,
                                               StaffCheckin.status == "approved", StaffCheckin.is_archived.is_(False))).all()
    row = db.scalar(select(StaffAttendance).where(StaffAttendance.staff_id == staff_id, StaffAttendance.date == d))
    if ok:
        first = min((c.at_time for c in ok if c.at_time), default="")
        t = datetime.strptime(first, "%H:%M").time() if first else None
        late = False  # teachers start at different periods, so lateness is read from the period grid instead
        if not row:
            db.add(StaffAttendance(staff_id=staff_id, date=d, status="late" if late else "present", check_in=t, late=late, remarks=MARK))
        elif row.status in ("absent",) or row.remarks.startswith(MARK):
            row.status, row.check_in, row.late, row.remarks = ("late" if late else "present"), t, late, MARK
    elif row and row.remarks.startswith(MARK):
        db.delete(row)


class DecideIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str = Field("", max_length=200)


def _decide(db: Session, p: Principal, c: StaffCheckin, decision: str, note: str):
    c.status = "approved" if decision == "approve" else "rejected"
    c.decided_by, c.decided_at, c.decision_note = p.id, now_local().strftime("%Y-%m-%d %H:%M"), note.strip()
    db.flush()
    _sync_attendance(db, c.staff_id, c.on_date)


@router.post("/{cid}/decide", summary="Accept or turn down one scan or manual entry")
def decide(cid: int, body: DecideIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    c = db.get(StaffCheckin, cid)
    if not c or c.is_archived:
        raise HTTPException(404, "Not found")
    before = c.status
    _decide(db, p, c, body.decision, body.note)
    audit(db, p, f"staff_checkin_{body.decision}", "staff_checkins", c.id, before={"status": before},
          after={"status": c.status, "note": c.decision_note}, request=request)
    db.commit()
    secs, subs, pers = _names(db)
    return _row(c, db.get(Staff, c.staff_id), secs, subs, pers)


class DecideAllIn(BaseModel):
    on: date
    ids: list[int] | None = None


class MarkIn(BaseModel):
    staff_id: int
    on_date: date | None = None
    status: str = Field(pattern="^(present|absent|leave)$")
    period_id: int | None = None  # one period; leave out for the whole day
    reason: str = Field(min_length=3, max_length=200)


@router.post("/mark", summary="Mark a staff member present, absent or on leave for a period or the whole day (approvers, no request needed)")
def mark(body: MarkIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    st = db.get(Staff, body.staff_id)
    if not st or st.is_archived:
        raise HTTPException(404, "Staff member not found")
    now = now_local()
    d = body.on_date or now.date()
    if d > now.date():
        raise HTTPException(400, "Attendance can't be marked for a future day.")
    off = is_holiday(db, d)
    if off:
        raise HTTPException(400, f"That day was not a school day ({off}).")
    periods = day_periods(db, st.id, d) if st.staff_type == "teaching" else []
    if body.period_id:
        hit = next((r for r in periods if r[1].id == body.period_id), None)
        if not hit:
            raise HTTPException(400, "That period isn't on their timetable for that day.")
        targets = [("class", hit[1].id, hit[0].section_id, hit[0].subject_id)]
    else:
        targets = [("class", per.id, te.section_id, te.subject_id) for te, per in periods] + [("office", None, None, None)]
    state = {"present": "approved", "absent": "absent", "leave": "leave"}[body.status]
    stamp = now.strftime("%Y-%m-%d %H:%M")
    reason = body.reason.strip()
    changed = []
    for place, pid, sid, subj in targets:
        c = _existing(db, st.id, d, place, pid)
        if not c:
            c = StaffCheckin(staff_id=st.id, on_date=d, at_time=now.strftime("%H:%M") if d == now.date() else "", method="admin",
                             place=place, section_id=sid, period_id=pid, subject_id=subj, location="by_approver", reason=reason)
            db.add(c)
        elif c.status == state:
            continue
        c.status, c.decided_by, c.decided_at, c.decision_note = state, p.id, stamp, reason
        changed.append(pid or "day")
    db.flush()
    row = db.scalar(select(StaffAttendance).where(StaffAttendance.staff_id == st.id, StaffAttendance.date == d))
    if body.period_id:
        _sync_attendance(db, st.id, d)
    else:  # whole day: the day register (used by payroll) says the same
        if not row:
            row = StaffAttendance(staff_id=st.id, date=d, status=body.status)
            db.add(row)
        row.status, row.late, row.remarks = body.status, False, f"Marked by approver: {reason}"[:250]
    audit(db, p, "staff_attendance_mark", "staff_checkins", st.id,
          after={"date": d.isoformat(), "status": body.status, "period_id": body.period_id, "count": len(changed)},
          reason=reason, request=request)
    db.commit()
    return {"ok": True, "updated": len(changed), "status": body.status, "date": d.isoformat(), "name": st.full_name}


@router.post("/approve-all", summary="Accept every waiting entry for a day (or the ones listed)")
def approve_all(body: DecideAllIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    q = select(StaffCheckin).where(StaffCheckin.on_date == body.on, StaffCheckin.status == "pending", StaffCheckin.is_archived.is_(False))
    if body.ids:
        q = q.where(StaffCheckin.id.in_(body.ids))
    rows = db.scalars(q).all()
    for c in rows:
        _decide(db, p, c, "approve", "")
    audit(db, p, "staff_checkin_approve_all", "staff_checkins", None, after={"date": body.on.isoformat(), "count": len(rows)}, request=request)
    db.commit()
    return {"approved": len(rows)}


@router.get("", summary="Scans and manual entries for a day")
def listing(on: date | None = None, status: str = "", db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    d = on or now_local().date()
    q = select(StaffCheckin).where(StaffCheckin.on_date == d, StaffCheckin.is_archived.is_(False))
    if status:
        q = q.where(StaffCheckin.status == status)
    rows = db.scalars(q.order_by(StaffCheckin.at_time, StaffCheckin.id)).all()
    staff = {s.id: s for s in db.scalars(select(Staff).where(Staff.id.in_({r.staff_id for r in rows} or {0})))}
    secs, subs, pers = _names(db)
    return {"date": d.isoformat(), "items": [_row(c, staff.get(c.staff_id), secs, subs, pers) for c in rows],
            "pending": sum(1 for r in rows if r.status == "pending")}


@router.get("/pending-count", summary="How many entries are waiting for approval (all days)")
def pending_count(db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    rows = db.scalars(select(StaffCheckin.on_date).where(StaffCheckin.status == "pending", StaffCheckin.is_archived.is_(False))).all()
    days: dict[str, int] = {}
    for d in rows:
        days[d.isoformat()] = days.get(d.isoformat(), 0) + 1
    return {"pending": len(rows), "days": days}


def _active_staff(db: Session) -> list[Staff]:
    rows = db.scalars(select(Staff).where(Staff.is_archived.is_(False), Staff.employment_status == "active")).all()
    order = {"Headmaster": 0, "Teacher": 1, "Office & support": 2, "Driver": 3, "Bus attendant": 4}
    return sorted([s for s in rows if staff_role(s) not in ("Chairman", "Director")],
                  key=lambda s: (order.get(staff_role(s), 9), s.full_name))


@router.get("/grid", summary="The day period by period: who attended, who is waiting for approval, who missed")
def grid(on: date | None = None, db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    now = now_local()
    d = on or now.date()
    secs, subs, pers = _names(db)
    checks = db.scalars(select(StaffCheckin).where(StaffCheckin.on_date == d, StaffCheckin.is_archived.is_(False))).all()
    by: dict[int, list] = {}
    for c in checks:
        by.setdefault(c.staff_id, []).append(c)
    att = {a.staff_id: a for a in db.scalars(select(StaffAttendance).where(StaffAttendance.date == d))}
    rows = [_staff_day(db, s, d, by.get(s.id, []), secs, subs, pers, now, att.get(s.id)) for s in _active_staff(db)]
    periods = sorted([x for x in pers.values() if not x.is_break], key=lambda x: x.start_time)
    teachers = [r for r in rows if r["role"] in ("Teacher", "Headmaster") and r["scheduled"]]
    others = [r for r in rows if r not in teachers]
    return {"date": d.isoformat(), "holiday": is_holiday(db, d),
            "periods": [{"id": x.id, "number": x.number, "time": f"{_hm(x.start_time)}–{_hm(x.end_time)}"} for x in periods],
            "teachers": teachers, "others": others,
            "totals": {"scheduled": sum(r["scheduled"] for r in teachers), "attended": sum(r["attended"] for r in teachers),
                       "pending": sum(r["pending"] for r in teachers) + sum(1 for r in others if r["office"]["state"] == "pending"),
                       "missed": sum(r["missed"] for r in teachers),
                       "staff_checked_in": sum(1 for r in others if r["office"]["state"] == "approved"), "staff": len(others)}}


@router.get("/month", summary="Monthly summary per staff member")
def month(year: int, month: int, db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    if not (1 <= month <= 12):
        raise HTTPException(400, "Month must be 1 to 12")
    now = now_local()
    start = date(year, month, 1)
    end = (date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1))
    last = min(end, now.date())
    days = [start + timedelta(days=i) for i in range(max(0, (last - start).days + 1))]
    school_days = [d for d in days if not is_holiday(db, d)]
    checks = db.scalars(select(StaffCheckin).where(StaffCheckin.on_date >= start, StaffCheckin.on_date <= end,
                                                   StaffCheckin.is_archived.is_(False))).all()
    att = db.scalars(select(StaffAttendance).where(StaffAttendance.date >= start, StaffAttendance.date <= end)).all()
    tt = db.scalars(select(TimetableEntry).where(TimetableEntry.is_archived.is_(False), tt_in_year())).all()
    pers = {x.id: x for x in db.scalars(select(Period))}
    per_dow: dict[tuple[int, int], int] = {}
    for e in tt:
        per_dow[(e.staff_id, e.day_of_week)] = per_dow.get((e.staff_id, e.day_of_week), 0) + 1
    out = []
    for s in _active_staff(db):
        mine = [c for c in checks if c.staff_id == s.id]
        teacher = s.staff_type == "teaching"
        if teacher:
            sched = 0
            for d in school_days:
                n = per_dow.get((s.id, d.weekday()), 0)
                if d == now.date():  # today counts only periods that have ended
                    n = sum(1 for e in tt if e.staff_id == s.id and e.day_of_week == d.weekday()
                            and pers.get(e.period_id) and pers[e.period_id].end_time < now.time())
                sched += n
            got = sum(1 for c in mine if c.place == "class" and c.status == "approved")
            pend = sum(1 for c in mine if c.status == "pending")
            scanned_days = {c.on_date for c in mine if c.place == "class"}
            for x in att:  # days marked present by hand with no scans count every period of that day
                if x.staff_id == s.id and x.date in school_days and x.date not in scanned_days and _reg(x) == "approved":
                    got += per_dow.get((s.id, x.date.weekday()), 0) if x.date != now.date() else sum(
                        1 for e in tt if e.staff_id == s.id and e.day_of_week == x.date.weekday()
                        and pers.get(e.period_id) and pers[e.period_id].end_time < now.time())
        else:
            sched = len(school_days)
            got_days = {c.on_date for c in mine if c.place == "office" and c.status == "approved"}
            got_days |= {x.date for x in att if x.staff_id == s.id and x.date in school_days and _reg(x) == "approved"}
            got = len(got_days)
            pend = sum(1 for c in mine if c.status == "pending")
        a = [x for x in att if x.staff_id == s.id]
        out.append({"staff_id": s.id, "name": s.full_name, "role": staff_role(s), "unit": "periods" if teacher else "days",
                    "scheduled": sched, "attended": got, "pending": pend, "missed": max(0, sched - got - pend),
                    "rate": round(100 * got / sched) if sched else None,
                    "days_present": sum(1 for x in a if x.status in ("present", "late", "half_day")),
                    "days_leave": sum(1 for x in a if x.status == "leave"),
                    "by_scan": sum(1 for c in mine if c.method == "scan" and c.status == "approved"),
                    "by_manual": sum(1 for c in mine if c.method in ("manual", "admin") and c.status == "approved")})
    return {"year": year, "month": month, "school_days": len(school_days), "rows": out}


# ── admin: the school's location point and the posters ──
class GeoIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    radius_m: int = Field(50, ge=20, le=1000)


@router.get("/settings", summary="The school's location point and radius for marking attendance")
def get_settings(db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    return geo(db)


@router.put("/settings", summary="Set the school's location point and radius (admin)")
def put_settings(body: GeoIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("settings:write"))):
    s = _setting(db, "checkin_geo")
    val = {"lat": body.lat, "lng": body.lng, "radius_m": body.radius_m, "set": True}
    if s:
        s.value = val
    else:
        db.add(SystemSetting(key="checkin_geo", value=val, description="Where staff may mark attendance"))
    audit(db, p, "set_checkin_location", "system_settings", None, after={"radius_m": body.radius_m}, request=request)
    db.commit()
    return geo(db)


@router.get("/posters", summary="The posters that can be printed")
def posters(db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    k = _keys(db)
    return {"posters": [{"code": "o", "label": "Headmaster's room (all other staff)", "version": int(k.get("o", 1))}] +
            [{"code": f"c{s.id}", "label": s.label, "version": int(k.get(f"c{s.id}", 1))} for s in _year_sections(db)]}


@router.get("/posters.pdf", summary="Print QR posters: all, the office one, or one class")
def posters_pdf(request: Request, which: str = "all", db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    secs = _year_sections(db)
    items = []
    if which in ("all", "o"):
        items.append(("o", "Headmaster's room", "Office, support, transport and all other staff scan here once a day."))
    for s in secs:
        if which in ("all", "classes", f"c{s.id}"):
            items.append((f"c{s.id}", s.label, "Teachers scan here at the start of each period they teach in this class."))
    if not items:
        raise HTTPException(404, "No such poster")
    school = db.scalar(select(SchoolProfile))
    g = geo(db)
    pdf = _posters_pdf(school, [(label, note, f"{base_url(request)}/checkin?p={poster_token(db, code)}") for code, label, note in items],
                       g["radius_m"] if g["set"] else None)
    return StreamingResponse(pdf, media_type="application/pdf",
                             headers={"Content-Disposition": f'inline; filename="attendance-posters-{which}.pdf"'})


class RotateIn(BaseModel):
    which: str = Field(max_length=20)  # all|o|c<section id>


@router.post("/posters/rotate", summary="Replace posters: the old ones stop working (print the new ones)")
def rotate(body: RotateIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require(APPROVE))):
    codes = ["o"] + [f"c{s.id}" for s in _year_sections(db)]
    pick = codes if body.which == "all" else [c for c in codes if c == body.which]
    if not pick:
        raise HTTPException(404, "No such poster")
    s = _setting(db, "checkin_keys")
    k = dict((s.value if s else None) or {})
    for c in pick:
        k[c] = int(k.get(c, 1)) + 1
    if s:
        s.value = k
    else:
        db.add(SystemSetting(key="checkin_keys", value=k, description="Attendance poster versions"))
    audit(db, p, "rotate_checkin_posters", "system_settings", None, after={"which": body.which}, request=request)
    db.commit()
    return {"replaced": len(pick)}


def _posters_pdf(school, items: list[tuple[str, str, str]], radius: int | None) -> io.BytesIO:
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as pdfcanvas

    buf = io.BytesIO()
    c = pdfcanvas.Canvas(buf, pagesize=A4)
    pw, ph = A4
    name = (school.name if school else settings.SCHOOL_NAME) or settings.SCHOOL_NAME
    navy = colors.HexColor("#1c4370")
    for label, note, url in items:
        c.setFillColor(navy)
        c.rect(0, ph - 45 * mm, pw, 45 * mm, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 22)
        c.drawCentredString(pw / 2, ph - 20 * mm, name)
        c.setFont("Helvetica", 14)
        c.drawCentredString(pw / 2, ph - 32 * mm, "Staff attendance: scan to mark")
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 44)
        c.drawCentredString(pw / 2, ph - 75 * mm, label)
        w = QrCodeWidget(url)
        b = w.getBounds()
        size = 120 * mm
        d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
        d.add(w)
        renderPDF.draw(d, c, (pw - size) / 2, ph - 205 * mm)
        c.setFont("Helvetica", 13)
        c.setFillColor(colors.HexColor("#334155"))
        y = ph - 220 * mm
        lines = [note, "Open your phone camera, scan the code, and sign in to Margadarsi One if asked.",
                 "Your attendance counts once the headmaster or another approver accepts it."]
        if radius:
            lines.append(f"The app checks you are within {radius} m of the school when you scan. Location is not tracked.")
        for line in lines:
            c.drawCentredString(pw / 2, y, line)
            y -= 8 * mm
        c.showPage()
    c.save()
    buf.seek(0)
    return buf

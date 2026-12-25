"""Pictures, student profiles, gallery, achievements wall, ID cards with QR, and the daily class diary."""
import hashlib
import hmac
import os
import re
import time
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..crud import crud_router
from ..db import get_db
from ..deps import (Principal, accessible_student_ids, assert_student_access, audit, class_teacher_section_ids, current,
                    parent_student_ids, require, staff_for, student_for, teacher_section_ids, to_dict)
from ..models import (AcademicYear, Achievement, Assessment, Attendance, DiaryEntry, GalleryItem, Homework, HomeworkSubmission,
                      MediaFile, ReportCard, SchoolProfile, Section, Staff, Student, Subject, User)

MEDIA_RE = re.compile(r"^/api/media/(\d+)$")
MAGIC = {"image/jpeg": [b"\xff\xd8\xff"], "image/png": [b"\x89PNG\r\n\x1a\n"], "image/webp": [b"RIFF"]}
MAX_BYTES = 2 * 1024 * 1024


def _404():
    raise HTTPException(404, "Not found")


# ───────────── stored pictures ─────────────
media = APIRouter(prefix="/api/media", tags=["pictures"])


def _media_sig(mid: int, exp: int) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"media:{mid}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def signed(url: str) -> str:
    """Give a private stored picture a link that works in an <img> for about half a day; other links pass through."""
    m = MEDIA_RE.match(url or "")
    if not m:
        return url or ""
    step = 12 * 3600
    exp = (int(time.time()) // step + 2) * step  # same link for a while so phones can cache it
    mid = int(m.group(1))
    return f"{url}?exp={exp}&sig={_media_sig(mid, exp)}"


def media_id(url: str) -> int | None:
    m = MEDIA_RE.match(url or "")
    return int(m.group(1)) if m else None


def media_bytes(db: Session, url: str) -> bytes | None:
    mid = media_id(url)
    if not mid:
        return None
    return db.scalar(select(MediaFile.data).where(MediaFile.id == mid, MediaFile.is_archived.is_(False)))


def set_public(db: Session, url: str, public: bool) -> None:
    mid = media_id(url)
    m = db.get(MediaFile, mid) if mid else None
    if m:
        m.is_public = bool(public)


def _is_staff(p: Principal) -> bool:
    return any(r not in ("parent", "student") for r in p.roles)


@media.post("", summary="Upload a picture (resized in the browser first)")
async def upload(file: UploadFile = File(...), purpose: str = Form("general"), db: Session = Depends(get_db),
                 p: Principal = Depends(current)):
    own = purpose in ("id_photo", "profile_photo")  # anyone may upload a picture of themselves
    if not _is_staff(p) and not own:
        raise HTTPException(403, "Only school staff can upload pictures")
    if not _is_staff(p):
        since = datetime.now(timezone.utc) - timedelta(days=1)
        if (db.scalar(select(func.count()).select_from(MediaFile).where(MediaFile.uploaded_by == p.id, MediaFile.created_at >= since)) or 0) >= 20:
            raise HTTPException(429, "Too many pictures today. Try again tomorrow.")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Picture larger than 2 MB")
    mime = next((k for k, sigs in MAGIC.items() if any(data.startswith(s) for s in sigs)), None)
    if not mime or (mime == "image/webp" and data[8:12] != b"WEBP"):
        raise HTTPException(422, "Only JPEG, PNG or WebP pictures")
    purpose = purpose if purpose in ("student_photo", "staff_photo", "gallery", "achievement", "diary", "id_photo", "profile_photo", "gate_photo") else "general"
    m = MediaFile(mime=mime, size=len(data), purpose=purpose, is_public=False, uploaded_by=p.id, data=data)
    db.add(m)
    db.commit()
    return {"id": m.id, "url": f"/api/media/{m.id}", "view_url": signed(f"/api/media/{m.id}")}


@media.get("/{mid}", summary="Show a stored picture")
def show(mid: int, exp: int | None = None, sig: str | None = None, db: Session = Depends(get_db)):
    row = db.execute(select(MediaFile.mime, MediaFile.is_public, MediaFile.data)
                     .where(MediaFile.id == mid, MediaFile.is_archived.is_(False))).first() or _404()
    if not row.is_public:
        if not exp or not sig or exp < time.time() or not hmac.compare_digest(_media_sig(mid, exp), sig):
            raise HTTPException(403, "Link expired")
    cache = "public, max-age=86400" if row.is_public else "private, max-age=21600"
    return Response(content=row.data, media_type=row.mime, headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})


# ───────────── student profile ─────────────
profiles = APIRouter(prefix="/api/profiles", tags=["profiles"])


def _year(db: Session) -> AcademicYear | None:
    return db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))


def _attendance(db: Session, student_id: int, start: date | None) -> dict:
    q = select(Attendance.status, func.count()).where(Attendance.student_id == student_id, Attendance.period_number == 0,
                                                      Attendance.date <= date.today(), Attendance.is_archived.is_(False))
    if start:
        q = q.where(Attendance.date >= start)
    counts = dict(db.execute(q.group_by(Attendance.status)).all())
    total = sum(counts.values())
    present = counts.get("present", 0) + counts.get("late", 0) + 0.5 * counts.get("half_day", 0)
    return {"days": total, "present": present, "absent": counts.get("absent", 0), "leave": counts.get("leave", 0),
            "late": counts.get("late", 0), "percent": round(present * 100 / total, 1) if total else None}


@profiles.get("/students/{student_id}", summary="Student profile: photo, class, attendance, marks trend and badges")
def student_profile(student_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    assert_student_access(db, p, student_id)
    s = db.get(Student, student_id) or _404()
    y = _year(db)
    att = _attendance(db, s.id, y.start_date if y else None)
    cards = db.execute(select(ReportCard, Assessment).join(Assessment, Assessment.id == ReportCard.assessment_id)
                       .where(ReportCard.student_id == s.id, ReportCard.is_published.is_(True), ReportCard.is_archived.is_(False))
                       .order_by(Assessment.start_date, Assessment.id)).all()
    trend = [{"exam": a.name, "date": a.start_date.isoformat() if a.start_date else None, "percent": round(rc.percentage or 0, 1),
              "grade": rc.overall_grade, "rank": rc.rank} for rc, a in cards]
    # homework done so far this year
    hw_total = hw_done = 0
    if s.section_id:
        hw_ids = list(db.scalars(select(Homework.id).where(Homework.section_id == s.section_id, Homework.is_archived.is_(False),
                                                            Homework.due_date <= date.today(),
                                                            *( [Homework.assigned_date >= y.start_date] if y else []))))
        hw_total = len(hw_ids)
        if hw_ids:
            hw_done = db.scalar(select(func.count()).select_from(HomeworkSubmission).where(
                HomeworkSubmission.student_id == s.id, HomeworkSubmission.homework_id.in_(hw_ids))) or 0
    ach = db.scalars(select(Achievement).where(Achievement.student_id == s.id, Achievement.is_archived.is_(False))
                     .order_by(Achievement.award_date.desc().nullslast(), Achievement.id.desc())).all()
    badges = []
    if att["percent"] is not None and att["days"] >= 20:
        if att["percent"] >= 98:
            badges.append({"icon": "🏅", "label": "Perfect attendance", "hint": f"{att['percent']}% this year"})
        elif att["percent"] >= 95:
            badges.append({"icon": "⭐", "label": "Regular attender", "hint": f"{att['percent']}% this year"})
    if trend:
        last = trend[-1]
        if last["rank"] == 1:
            badges.append({"icon": "🥇", "label": "Class topper", "hint": last["exam"]})
        elif last["rank"] in (2, 3):
            badges.append({"icon": "🏆", "label": "Top 3 in class", "hint": last["exam"]})
        if last["percent"] >= 90:
            badges.append({"icon": "🎯", "label": "90% club", "hint": f"{last['percent']}% in {last['exam']}"})
        if len(trend) >= 2 and trend[-1]["percent"] - trend[-2]["percent"] >= 5:
            badges.append({"icon": "📈", "label": "Rising star", "hint": f"Up {round(trend[-1]['percent'] - trend[-2]['percent'], 1)} points"})
    if hw_total >= 5 and hw_done / hw_total >= 0.9:
        badges.append({"icon": "📚", "label": "Homework hero", "hint": f"{hw_done} of {hw_total} done"})
    cat_icon = {"topper": "🥇", "sports": "⚽", "star": "🌟", "cultural": "🎭", "other": "🎖️"}
    for a in ach[:6]:
        badges.append({"icon": cat_icon.get(a.category, "🎖️"), "label": a.title, "hint": a.award_date.isoformat() if a.award_date else ""})
    return {
        "id": s.id, "name": s.full_name, "first_name": s.first_name, "photo": signed(s.photo_url),
        "class": s.section.label if s.section else "", "section_id": s.section_id, "roll_number": s.roll_number,
        "admission_number": s.admission_number, "student_code": s.student_code, "dob": s.dob.isoformat() if s.dob else None,
        "blood_group": s.blood_group, "village": s.village, "year": y.name if y else "",
        "attendance": att, "marks_trend": trend, "homework": {"total": hw_total, "done": hw_done},
        "badges": badges, "achievements": [_ach_out(db, a) for a in ach],
        "can_edit": p.can("students:write"),
    }


class PhotoIn(BaseModel):
    url: str = Field("", max_length=500)


@profiles.put("/students/{student_id}/photo", summary="Set or clear a student's photo")
def student_photo(student_id: int, body: PhotoIn, request: Request, db: Session = Depends(get_db),
                  p: Principal = Depends(require("students:write"))):
    s = db.get(Student, student_id) or _404()
    if body.url and not media_id(body.url):
        raise HTTPException(422, "Upload the picture first")
    s.photo_url = body.url
    audit(db, p, "photo", "students", s.id, request=request)
    db.commit()
    return {"photo": signed(s.photo_url)}


def _leader(db, u: User | None) -> bool:
    codes = {a.role.code for a in (u.roles if u else []) if a.role}
    return bool(codes & {"chairman", "director", "super_admin"})


def _set_user_photo(db, u: User, url: str):
    st = db.scalar(select(Staff).where(Staff.user_id == u.id, Staff.is_archived.is_(False)))
    if st:
        st.photo_url = url
    u.photo_url = url


def _own_media(db: Session, p: Principal, url: str) -> None:
    """A picture someone sets on themselves must be one they uploaded."""
    if not url:
        return
    mid = media_id(url)
    if not mid:
        raise HTTPException(422, "Upload the picture first")
    if not _is_staff(p) and db.scalar(select(MediaFile.uploaded_by).where(MediaFile.id == mid)) != p.id:
        raise HTTPException(403, "Upload your own picture")


def _official(db: Session, u: User) -> tuple[str, object]:
    """Where this person's ID photo lives: their staff record, their student record, or (parents, leaders) the user."""
    st = db.scalar(select(Staff).where(Staff.user_id == u.id, Staff.is_archived.is_(False)))
    if st:
        return "staff", st
    stu = db.scalar(select(Student).where(Student.user_id == u.id, Student.is_archived.is_(False)))
    if stu:
        return "student", stu
    return "user", u


@profiles.get("/me/photos", summary="My ID photo (set once) and my private profile photo")
def my_photos(db: Session = Depends(get_db), p: Principal = Depends(current)):
    u = db.get(User, p.id)
    kind, rec = _official(db, u)
    idp = rec.photo_url or ""
    leader = _leader(db, u)
    return {"id_photo": signed(idp), "id_locked": bool(idp) and not leader, "leader": leader, "kind": kind,
            "profile_photo": signed(u.profile_photo_url or "")}


@profiles.put("/me/photo", summary="Set my ID photo: once for everyone; the chairman, directors and admin can change theirs")
def my_photo(body: PhotoIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    u = db.get(User, p.id)
    _own_media(db, p, body.url)
    kind, rec = _official(db, u)
    if not _leader(db, u):
        if rec.photo_url:
            raise HTTPException(403, "Your ID photo is already set. Ask the office to change it.")
        if not body.url:
            raise HTTPException(422, "Choose a photo")
    if kind == "staff" or rec is u:
        _set_user_photo(db, u, body.url)
    else:
        rec.photo_url = body.url
    audit(db, p, "photo", "users", u.id, after={"kind": kind, "self": True}, request=request)
    db.commit()
    return {"photo": signed(body.url)}


@profiles.put("/me/profile-photo", summary="Set or clear my profile picture. Only I see it.")
def my_profile_photo(body: PhotoIn, db: Session = Depends(get_db), p: Principal = Depends(current)):
    _own_media(db, p, body.url)
    u = db.get(User, p.id)
    u.profile_photo_url = body.url
    db.commit()
    return {"profile_photo": signed(body.url)}


@profiles.get("/guardians", summary="Parents with their ID photo, for the admin")
def guardian_photos(q: str = "", db: Session = Depends(get_db), p: Principal = Depends(require("guardians:write", "students:write"))):
    from ..models import Guardian
    stmt = select(Guardian).where(Guardian.is_archived.is_(False), Guardian.user_id.is_not(None))
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(Guardian.full_name.ilike(like) | Guardian.phone.ilike(like))
    out = []
    for g in db.scalars(stmt.order_by(Guardian.full_name).limit(30)):
        u = db.get(User, g.user_id)
        out.append({"id": g.id, "user_id": g.user_id, "name": g.full_name, "phone": g.phone, "photo": signed(u.photo_url if u else "")})
    return out


@profiles.put("/users/{user_id}/photo", summary="The admin sets the ID photo of a chairman, director, administrator or parent")
def user_photo(user_id: int, body: PhotoIn, request: Request, db: Session = Depends(get_db),
               p: Principal = Depends(require("staff:write", "students:write"))):
    u = db.get(User, user_id) or _404()
    kind, _ = _official(db, u)
    if kind == "student" or (kind == "staff" and not _leader(db, u)):
        raise HTTPException(400, "Use the staff or student photo instead")
    if not _leader(db, u) and not p.can("students:write") and not p.has_role("super_admin"):
        raise HTTPException(403, "Only the office can change a parent's photo")
    if body.url and not media_id(body.url):
        raise HTTPException(422, "Upload the picture first")
    _set_user_photo(db, u, body.url)
    audit(db, p, "photo", "users", u.id, request=request)
    db.commit()
    return {"photo": signed(body.url)}


@profiles.put("/staff/{staff_id}/photo", summary="Set or clear a staff member's photo")
def staff_photo(staff_id: int, body: PhotoIn, request: Request, db: Session = Depends(get_db),
                p: Principal = Depends(require("staff:write"))):
    st = db.get(Staff, staff_id) or _404()
    if body.url and not media_id(body.url):
        raise HTTPException(422, "Upload the picture first")
    st.photo_url = body.url
    audit(db, p, "photo", "staff", st.id, request=request)
    db.commit()
    return {"photo": signed(st.photo_url)}


# ───────────── gallery ─────────────
def gallery_ser(db, g: GalleryItem):
    return {"view_url": g.image_url if (g.is_public and media_id(g.image_url) is None) else signed(g.image_url)}


def gallery_after(db, g: GalleryItem):
    set_public(db, g.image_url, g.is_public and not g.is_archived)


gallery_api = APIRouter(prefix="/api/gallery", tags=["gallery"])


@gallery_api.get("", summary="Albums for parents, students and staff")
def albums(db: Session = Depends(get_db), p: Principal = Depends(current)):
    q = select(GalleryItem).where(GalleryItem.is_archived.is_(False))
    if not _is_staff(p):
        q = q.where(GalleryItem.visible_to_parents.is_(True))
    out: dict[str, dict] = {}
    for g in db.scalars(q.order_by(GalleryItem.event_date.desc().nullslast(), GalleryItem.id.desc()).limit(600)):
        a = out.setdefault(g.album or "General", {"album": g.album or "General", "date": None, "photos": []})
        if g.event_date and (not a["date"] or g.event_date.isoformat() > a["date"]):
            a["date"] = g.event_date.isoformat()
        a["photos"].append({**to_dict(g), **gallery_ser(db, g)})
    return sorted(out.values(), key=lambda a: a["date"] or "", reverse=True)


class PhotosIn(BaseModel):
    album: str = Field(..., min_length=1, max_length=100)
    title: str = Field("", max_length=200)
    caption: str = Field("", max_length=300)
    event_date: date | None = None
    urls: list[str] = Field(..., min_length=1, max_length=40)
    is_public: bool = False
    visible_to_parents: bool = True


@gallery_api.post("/photos", summary="Add photos to an album")
def add_photos(body: PhotosIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not _is_staff(p):
        raise HTTPException(403, "Only school staff can add photos")
    public = body.is_public and p.can("website:write")  # only the admin puts photos on the website
    made = []
    for i, u in enumerate(body.urls):
        if not media_id(u):
            raise HTTPException(422, "Upload the pictures first")
        g = GalleryItem(title=body.title or body.album, image_url=u, caption=body.caption, album=body.album.strip(),
                        event_date=body.event_date, is_public=public, visible_to_parents=body.visible_to_parents)
        db.add(g)
        set_public(db, u, public)
        made.append(g)
    db.flush()
    audit(db, p, "upload", "gallery_items", made[0].id, request=request, after={"count": len(made), "album": body.album})
    db.commit()
    return {"added": len(made), "public": public}


# ───────────── achievements ─────────────
def _ach_out(db, a: Achievement) -> dict:
    d = to_dict(a)
    name, cls = a.name_text, a.class_label
    if a.student_id:
        s = db.get(Student, a.student_id)
        if s:
            name, cls = s.full_name, cls or (s.section.label if s.section else "")
    elif a.staff_id:
        st = db.get(Staff, a.staff_id)
        if st:
            name, cls = st.full_name, cls or st.designation
    if a.category == "alumni" and a.class_label:
        cls = a.class_label if a.class_label.lower().startswith("batch") else f"Batch of {a.class_label}"
    d.update({"name": name, "class": cls, "view_url": signed(a.image_url)})
    return d


def ach_before(db, p, obj, data, is_new):
    if data.get("category") and data["category"] not in ("topper", "sports", "star", "cultural", "alumni", "other"):
        raise HTTPException(422, "Category must be topper, sports, star, cultural, alumni or other")
    if (data.get("category") or getattr(obj, "category", "")) == "alumni":
        if not (data.get("name_text") or getattr(obj, "name_text", "")).strip():
            raise HTTPException(422, "Type the alumnus's name")
        data["student_id"] = None


def ach_after(db, a: Achievement):
    set_public(db, a.image_url, a.is_public and not a.is_archived)


achievements = crud_router(Achievement, "/api/achievements", "website", search=["title", "name_text", "class_label"],
                           serializer=lambda db, a: _ach_out(db, a), before_save=ach_before, after_change=ach_after,
                           default_sort="-award_date", read_perm="website:read", write_perm="website:write")
wall = APIRouter(prefix="/api/wall", tags=["achievements"])


@wall.get("/achievements", summary="Achievements wall for dashboards")
def achievements_wall(limit: int = 12, q: str | None = None, grade_id: int | None = None, section_id: int | None = None,
                      db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = (select(Achievement).where(Achievement.is_archived.is_(False))
            .order_by(Achievement.is_featured.desc(), Achievement.award_date.desc().nullslast(), Achievement.id.desc()))
    if not (q or grade_id or section_id):
        return [_ach_out(db, a) for a in db.scalars(stmt.limit(min(max(limit, 1), 50)))]
    from ..models import Section
    sec_ids: set[int] | None = None
    if section_id:
        sec_ids = {section_id}
    elif grade_id:
        sec_ids = set(db.scalars(select(Section.id).where(Section.grade_id == grade_id)))
    labels = {sec.label.lower() for sec in db.scalars(select(Section).where(Section.id.in_(sec_ids)))} if sec_ids else set()
    needle = (q or "").strip().lower()
    out = []
    for a in db.scalars(stmt.limit(2000)):
        d = _ach_out(db, a)
        if sec_ids is not None:
            st = db.get(Student, a.student_id) if a.student_id else None
            if not ((st and st.section_id in sec_ids) or (a.class_label or "").strip().lower() in labels):
                continue
        if needle and needle not in " ".join(str(d.get(k) or "") for k in ("name", "title", "class", "description")).lower():
            continue
        out.append(d)
        if len(out) >= 200:
            break
    return out


def public_achievements(db: Session) -> list[dict]:
    rows = db.scalars(select(Achievement).where(Achievement.is_archived.is_(False), Achievement.is_public.is_(True))
                      .order_by(Achievement.is_featured.desc(), Achievement.award_date.desc().nullslast()).limit(12)).all()
    out = []
    for a in rows:
        d = _ach_out(db, a)
        out.append({k: d[k] for k in ("id", "title", "category", "name", "class", "description", "award_date", "is_featured")}
                   | {"image": a.image_url})
    return out


def public_gallery(db: Session) -> list[dict]:
    rows = db.scalars(select(GalleryItem).where(GalleryItem.is_archived.is_(False), GalleryItem.is_public.is_(True))
                      .order_by(GalleryItem.event_date.desc().nullslast(), GalleryItem.id.desc()).limit(48)).all()
    return [{"id": g.id, "title": g.title, "image_url": g.image_url, "caption": g.caption, "album": g.album,
             "event_date": g.event_date.isoformat() if g.event_date else None} for g in rows]


# ───────────── ID cards ─────────────
ids = APIRouter(prefix="/api/id-cards", tags=["id cards"])


def _id_sig(kind: str, code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"id:{kind}:{code}".encode(), hashlib.sha256).hexdigest()[:12]


def base_url(request: Request | None) -> str:
    env = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if env:
        return env
    return str(request.base_url).rstrip("/") if request else ""


def verify_url(request, kind: str, code: str) -> str:
    return f"{base_url(request)}/verify/{kind}/{code}/{_id_sig(kind, code)}"


def _student_card(db, request, s: Student, year: str) -> dict:
    code = s.student_code or s.admission_number
    return {"kind": "s", "id": s.id, "name": s.full_name, "line1": f"Class {s.section.label}" if s.section else "",
            "line2": f"Roll {s.roll_number}" if s.roll_number else "", "code": code, "adm": s.admission_number,
            "blood": s.blood_group, "dob": s.dob.isoformat() if s.dob else None, "photo_url": s.photo_url,
            "valid": year, "verify": verify_url(request, "s", code)}


# Card colour by role, so a card can be told apart at a glance.
ROLE_BANDS = {"Chairman": "#7a1f1f", "Director": "#7a1f1f", "Administrator": "#334155", "Headmaster": "#5b2a86",
              "Teacher": "#1c4370", "Office & support": "#0f766e", "Driver": "#c2410c", "Bus attendant": "#a16207"}
MGMT_ROLES = (("chairman", "Chairman", "Chairman & Founder"), ("director", "Director", "Director"),
              ("super_admin", "Administrator", "Administrator"))


def staff_role(st: Staff) -> str:
    d = (st.designation or "").lower()
    if "chairman" in d:
        return "Chairman"
    if "director" in d:
        return "Director"
    if "headmaster" in d or "principal" in d:
        return "Headmaster"
    if st.staff_type == "teaching":
        return "Teacher"
    if st.staff_type == "driver":
        return "Driver"
    if st.staff_type == "attendant":
        return "Bus attendant"
    return "Office & support"


def _staff_card(db, request, st: Staff, year: str) -> dict:
    code = st.employee_id or f"STF{st.id}"
    role = staff_role(st)
    return {"kind": "t", "id": st.id, "name": st.full_name, "line1": st.designation, "line2": st.department, "code": code,
            "adm": "", "blood": "", "dob": None, "photo_url": st.photo_url, "valid": year, "role": role, "band": ROLE_BANDS[role],
            "verify": verify_url(request, "t", code)}


def _mgmt_role(u: User) -> tuple[str, str] | None:
    codes = {a.role.code for a in u.roles if a.role}
    return next(((r, title) for code, r, title in MGMT_ROLES if code in codes), None)


def _mgmt_card(request, u: User, year: str) -> dict:
    role, title = _mgmt_role(u) or ("Administrator", "Administrator")
    code = f"MGT{u.id}"
    return {"kind": "t", "id": -u.id, "user_id": u.id, "name": u.full_name, "line1": title, "line2": "Management", "code": code,
            "adm": "", "blood": "", "dob": None, "photo_url": u.photo_url or "", "valid": year, "role": role, "band": ROLE_BANDS[role],
            "verify": verify_url(request, "t", code)}


def management_without_staff(db) -> list[User]:
    """Chairman, directors and the administrator who have a login but no staff record."""
    from ..models import Role, UserRoleAssignment
    rows = db.scalars(select(User).join(UserRoleAssignment, UserRoleAssignment.user_id == User.id).join(Role, Role.id == UserRoleAssignment.role_id)
                      .where(Role.code.in_([c for c, _, _ in MGMT_ROLES]), User.is_archived.is_(False), User.status == "active")).unique().all()
    with_staff = set(db.scalars(select(Staff.user_id).where(Staff.user_id.is_not(None), Staff.is_archived.is_(False))))
    order = {c: i for i, (c, _, _) in enumerate(MGMT_ROLES)}
    out = [u for u in rows if u.id not in with_staff]
    return sorted(out, key=lambda u: (min(order.get(a.role.code, 9) for a in u.roles if a.role), u.id))


def _qr_svg(text: str) -> str:
    from reportlab.graphics import renderSVG
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    w = QrCodeWidget(text)
    x0, y0, x1, y1 = w.getBounds()
    d = Drawing(120, 120, transform=[120 / (x1 - x0), 0, 0, 120 / (y1 - y0), 0, 0])
    d.add(w)
    svg = renderSVG.drawToString(d)
    return svg[svg.find("<svg"):]


def _phone(card: dict) -> dict:
    c = dict(card)
    c["photo"] = signed(c.pop("photo_url"))
    c["qr_svg"] = _qr_svg(c["verify"])
    return c


@ids.get("/me", summary="ID cards to show on the phone")
def my_cards(request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    y = _year(db)
    yn = y.name if y else ""
    out = []
    st = staff_for(db, p)
    if st:
        out.append(_phone(_staff_card(db, request, st, yn)))
    else:
        u = db.get(User, p.id)
        if u and _mgmt_role(u):
            out.append(_phone(_mgmt_card(request, u, yn)))
    sids = set(parent_student_ids(db, p)) if p.has_role("parent") else set()
    me = student_for(db, p) if p.has_role("student") else None
    if me:
        sids.add(me.id)
    for s in db.scalars(select(Student).where(Student.id.in_(sids or {0})).order_by(Student.first_name)):
        out.append(_phone(_student_card(db, request, s, yn)))
    return out


@ids.get("/students", summary="Students of a class with their photo, for the admin's ID card list")
def student_cards(section_id: int, db: Session = Depends(get_db), p: Principal = Depends(require("students:read"))):
    rows = db.scalars(select(Student).where(Student.section_id == section_id, Student.status == "active", Student.is_archived.is_(False))
                      .order_by(Student.roll_number, Student.first_name)).all()
    return [{"id": s.id, "name": s.full_name, "code": s.student_code or s.admission_number, "roll": s.roll_number,
             "photo": signed(s.photo_url)} for s in rows]


@ids.get("/student/{student_id}", summary="One student's ID card for the phone")
def student_card(student_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    assert_student_access(db, p, student_id)
    s = db.get(Student, student_id) or _404()
    y = _year(db)
    return _phone(_student_card(db, request, s, y.name if y else ""))


def _with_photos(db, cards: list[dict]) -> list[dict]:
    for c in cards:
        c["photo_bytes"] = media_bytes(db, c["photo_url"])
    return cards


def students_pdf(db, request, rows: list[Student]):
    from ..services.pdf import id_cards_pdf
    y = _year(db)
    cards = _with_photos(db, [_student_card(db, request, s, y.name if y else "") for s in rows])
    return id_cards_pdf(db.scalar(select(SchoolProfile)), cards, "Student")


@ids.get("/staff.pdf", summary="Staff ID cards to print")
def staff_pdf(request: Request, staff_type: str | None = None, ids_: str | None = None, db: Session = Depends(get_db),
              p: Principal = Depends(require("staff:read"))):
    from ..services.pdf import id_cards_pdf
    y = _year(db)
    yn = y.name if y else ""
    q = select(Staff).where(Staff.is_archived.is_(False), Staff.employment_status == "active")
    raw = request.query_params.get("ids") or ids_
    if raw:
        q = q.where(Staff.id.in_([int(x) for x in raw.split(",") if x.strip().isdigit()]))
    rows = db.scalars(q.order_by(Staff.first_name).limit(400)).all()
    users = request.query_params.get("users") or ""
    if staff_type in ("management", "Chairman", "Director", "Administrator") or users:
        rows = [st for st in rows if staff_role(st) in ("Chairman", "Director")] if not raw else rows
    elif staff_type:
        rows = [st for st in rows if staff_role(st) == staff_type or st.staff_type == staff_type]
    mg = []
    if not raw and (not staff_type or staff_type == "management" or users):
        mg = management_without_staff(db)
        if users:
            want = {int(x) for x in users.split(",") if x.strip().isdigit()}
            mg = [u for u in mg if u.id in want]
            rows = []
    rank = {r: i for i, r in enumerate(ROLE_BANDS)}
    cards = [_mgmt_card(request, u, yn) for u in mg] + sorted([_staff_card(db, request, st, yn) for st in rows],
                                                             key=lambda c: (rank.get(c["role"], 9), c["name"]))
    cards = _with_photos(db, cards)
    buf = id_cards_pdf(db.scalar(select(SchoolProfile)), cards, "Staff")
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="staff_id_cards.pdf"'})


@ids.get("/staff", summary="Every staff and management card, with role and colour, for the print page")
def staff_cards_list(request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("staff:read"))):
    y = _year(db)
    yn = y.name if y else ""
    rows = db.scalars(select(Staff).where(Staff.is_archived.is_(False), Staff.employment_status == "active").order_by(Staff.first_name)).all()
    rank = {r: i for i, r in enumerate(ROLE_BANDS)}
    cards = [_mgmt_card(request, u, yn) for u in management_without_staff(db)] + sorted(
        [_staff_card(db, request, st, yn) for st in rows], key=lambda c: (rank.get(c["role"], 9), c["name"]))
    return {"roles": [{"role": r, "band": b, "count": sum(1 for c in cards if c["role"] == r)} for r, b in ROLE_BANDS.items()],
            "cards": [{k: c[k] for k in ("id", "user_id", "name", "line1", "code", "role", "band") if k in c}
                      | {"photo": signed(c["photo_url"])} for c in cards]}


@ids.get("/staff/{staff_id}", summary="One staff member's card for the phone (admin view)")
def staff_card_one(staff_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("staff:read"))):
    y = _year(db)
    yn = y.name if y else ""
    if staff_id < 0:
        u = db.get(User, -staff_id)
        if not u or not _mgmt_role(u):
            _404()
        return _phone(_mgmt_card(request, u, yn))
    st = db.get(Staff, staff_id) or _404()
    return _phone(_staff_card(db, request, st, yn))


def verify_card(db: Session, kind: str, code: str, sig: str) -> dict:
    """What a scanned card shows to anyone: name, class or role, and whether it is valid. Nothing else."""
    if kind not in ("s", "t") or not hmac.compare_digest(_id_sig(kind, code), sig or ""):
        return {"valid": False, "reason": "This card could not be verified."}
    y = _year(db)
    school = db.scalar(select(SchoolProfile))
    base = {"school": school.name if school else settings.SCHOOL_NAME, "year": y.name if y else ""}
    if kind == "s":
        s = db.scalar(select(Student).where((Student.student_code == code) | (Student.admission_number == code)))
        if not s or s.is_archived or s.status != "active":
            return {**base, "valid": False, "reason": "This student is not on the school roll now."}
        return {**base, "valid": True, "type": "Student", "name": s.full_name, "detail": f"Class {s.section.label}" if s.section else ""}
    if code.startswith("MGT"):
        u = db.get(User, int(code[3:]) if code[3:].isdigit() else 0)
        r = _mgmt_role(u) if u and not u.is_archived and u.status == "active" else None
        if not r:
            return {**base, "valid": False, "reason": "This person is not on the staff list now."}
        return {**base, "valid": True, "type": "Management", "name": u.full_name, "detail": r[1]}
    st = db.scalar(select(Staff).where(Staff.employee_id == code)) if not code.startswith("STF") else \
        db.get(Staff, int(code[3:]) if code[3:].isdigit() else 0)
    if not st or st.is_archived or st.employment_status != "active":
        return {**base, "valid": False, "reason": "This person is not on the staff list now."}
    return {**base, "valid": True, "type": staff_role(st), "name": st.full_name, "detail": st.designation}


# ───────────── daily diary ─────────────
diary = APIRouter(prefix="/api/diary", tags=["diary"])


def _can_post(db, p: Principal, section_id: int) -> bool:
    return p.can("academics:write") or section_id in class_teacher_section_ids(db, p)


def _diary_sections(db, p: Principal, student_id: int | None) -> set[int] | None:
    """None = all sections."""
    if student_id:
        assert_student_access(db, p, student_id)
        s = db.get(Student, student_id) or _404()
        return {s.section_id} if s.section_id else set()
    if p.can("academics:read") or p.can("students:read"):
        return None
    if p.has_role("teacher"):
        return teacher_section_ids(db, p)
    allowed = accessible_student_ids(db, p) or set()
    return set(db.scalars(select(Student.section_id).where(Student.id.in_(allowed or {0})))) - {None}


def _entry_out(db, e: DiaryEntry) -> dict:
    d = to_dict(e)
    d["view_url"] = signed(e.image_url)
    return d


@diary.get("", summary="Daily diary feed: teacher note, class photo and homework per day")
def feed(section_id: int | None = None, student_id: int | None = None, days: int = 14, db: Session = Depends(get_db),
         p: Principal = Depends(current)):
    allowed = _diary_sections(db, p, student_id)
    if section_id is None:
        if allowed is None or len(allowed) != 1:
            return {"section": None, "can_post": False, "sections": _section_list(db, allowed), "days": []}
        section_id = next(iter(allowed))
    if allowed is not None and section_id not in allowed:
        raise HTTPException(403, "You do not have access to this class")
    sec = db.get(Section, section_id) or _404()
    start = date.today() - timedelta(days=min(max(days, 1), 60))
    entries = db.scalars(select(DiaryEntry).where(DiaryEntry.section_id == section_id, DiaryEntry.is_archived.is_(False),
                                                 DiaryEntry.entry_date >= start).order_by(DiaryEntry.id)).all()
    hws = db.execute(select(Homework, Subject.name).join(Subject, Subject.id == Homework.subject_id, isouter=True)
                     .where(Homework.section_id == section_id, Homework.is_archived.is_(False), Homework.assigned_date >= start,
                            Homework.assigned_date <= date.today())).all()
    byday: dict[str, dict] = {}
    for e in entries:
        byday.setdefault(e.entry_date.isoformat(), {"date": e.entry_date.isoformat(), "entries": [], "homework": []})["entries"].append(_entry_out(db, e))
    for h, sub in hws:
        byday.setdefault(h.assigned_date.isoformat(), {"date": h.assigned_date.isoformat(), "entries": [], "homework": []})["homework"].append(
            {"id": h.id, "subject": sub or "", "title": h.title, "description": h.description, "due_date": h.due_date.isoformat()})
    return {"section": {"id": sec.id, "label": sec.label}, "can_post": _can_post(db, p, section_id),
            "sections": _section_list(db, allowed) if allowed is None or len(allowed) > 1 else [],
            "days": sorted(byday.values(), key=lambda d: d["date"], reverse=True)}


def _section_list(db, allowed: set[int] | None) -> list[dict]:
    q = select(Section).where(Section.is_archived.is_(False))
    y = _year(db)
    if y:
        q = q.where(Section.academic_year_id == y.id)
    if allowed is not None:
        q = q.where(Section.id.in_(allowed or {0}))
    rows = db.scalars(q).all()
    return sorted([{"id": s.id, "label": s.label, "order": (s.grade.order if s.grade and hasattr(s.grade, "order") else 0)} for s in rows],
                  key=lambda r: (r["order"], r["label"]))


class DiaryIn(BaseModel):
    section_id: int
    entry_date: date
    note: str = Field("", max_length=4000)
    image_url: str = Field("", max_length=500)


@diary.post("", summary="Post the day's diary note and class photo")
def post_entry(body: DiaryIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not _can_post(db, p, body.section_id):
        raise HTTPException(403, "Only the class teacher or the office can post in this class diary")
    if not body.note.strip() and not body.image_url:
        raise HTTPException(422, "Write a note or add a photo")
    if body.image_url and not media_id(body.image_url):
        raise HTTPException(422, "Upload the picture first")
    if body.entry_date > date.today() + timedelta(days=1):
        raise HTTPException(422, "The diary is for today or earlier")
    e = DiaryEntry(section_id=body.section_id, entry_date=body.entry_date, note=body.note.strip(), image_url=body.image_url, posted_by=p.id)
    db.add(e)
    db.flush()
    audit(db, p, "create", "diary_entries", e.id, request=request)
    db.commit()
    return _entry_out(db, e)


@diary.put("/{eid}", summary="Change a diary entry")
def edit_entry(eid: int, body: DiaryIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    e = db.get(DiaryEntry, eid) or _404()
    if not (p.can("academics:write") or (e.posted_by == p.id and _can_post(db, p, e.section_id))):
        raise HTTPException(403, "Only the teacher who posted it or the office can change it")
    if body.image_url and not media_id(body.image_url):
        raise HTTPException(422, "Upload the picture first")
    e.note, e.image_url, e.entry_date = body.note.strip(), body.image_url, body.entry_date
    audit(db, p, "update", "diary_entries", e.id, request=request)
    db.commit()
    return _entry_out(db, e)


@diary.delete("/{eid}", summary="Remove a diary entry")
def delete_entry(eid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    e = db.get(DiaryEntry, eid) or _404()
    if not (p.can("academics:write") or (e.posted_by == p.id and _can_post(db, p, e.section_id))):
        raise HTTPException(403, "Only the teacher who posted it or the office can remove it")
    e.is_archived = True
    audit(db, p, "archive", "diary_entries", e.id, request=request)
    db.commit()
    return {"ok": True}

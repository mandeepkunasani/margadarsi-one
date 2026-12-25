"""Super Admin / IT: users, roles, approvals, invitations, settings, school profile, audit."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..crud import crud_router
from ..db import get_db
from ..deps import Principal, audit, require, to_dict
from ..models import (AuditLog, LoginHistory, OTPCode, RefreshSession, Role, SchoolProfile, Staff, Student, StudentGuardian,
                      SystemSetting, User, UserRoleAssignment)
from ..roles import PRIVILEGED_ROLES
from ..security import hash_password, hash_secret, new_otp, password_problems
from ..services.infra import cache
from ..services.notify import channel_status
from .auth import now, user_payload

router = APIRouter(prefix="/api/admin", tags=["admin"])


def user_row(db: Session, u: User) -> dict:
    d = to_dict(u)
    d["notification_prefs"] = {k: v for k, v in (u.notification_prefs or {}).items() if k != "issued_password"}
    d["roles"] = u.role_codes
    return d


@router.get("/users", summary="List users with search, role and status filters")
def list_users(q: str | None = None, role: str | None = None, status: str | None = None, page: int = 1,
               page_size: int = Query(25, le=200), db: Session = Depends(get_db), p: Principal = Depends(require("users:read"))):
    stmt = select(User)
    if q and q.strip():
        from ..models import Guardian, Staff, Student
        for word in q.split()[:6]:  # every word must match: "Gopi Tummala" finds Gopi + Tummala
            like = f"%{word.lower()}%"
            stmt = stmt.where(or_(func.lower(User.full_name).like(like), func.lower(User.username).like(like),
                                  User.phone.like(like), func.lower(User.email).like(like),
                                  User.id.in_(select(Staff.user_id).where(or_(func.lower(Staff.first_name).like(like), func.lower(Staff.last_name).like(like),
                                                                              func.lower(Staff.employee_id).like(like), Staff.phone.like(like)))),
                                  User.id.in_(select(Student.user_id).where(or_(func.lower(Student.first_name).like(like), func.lower(Student.last_name).like(like),
                                                                                func.lower(Student.admission_number).like(like)))),
                                  User.id.in_(select(Guardian.user_id).where(or_(func.lower(Guardian.full_name).like(like), Guardian.phone.like(like))))))
    if status:
        stmt = stmt.where(User.status == status)
    if role:
        stmt = stmt.join(UserRoleAssignment, UserRoleAssignment.user_id == User.id).join(Role).where(Role.code == role)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(User.id.desc()).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"items": [user_row(db, u) for u in rows], "total": total, "page": page, "page_size": page_size}


class UserCreateIn(BaseModel):
    full_name: str = Field(min_length=2)
    username: str = Field(min_length=3, pattern=r"^[a-zA-Z0-9._@-]+$")
    email: EmailStr | None = None
    phone: str | None = Field(default=None, pattern=r"^[6-9]\d{9}$")
    password: str
    roles: list[str]
    staff_id: int | None = None


def _set_roles(db: Session, p: Principal, u: User, codes: list[str]):
    if any(c in PRIVILEGED_ROLES for c in codes) and "super_admin" not in p.roles:
        raise HTTPException(403, "Only a Super Administrator can grant privileged roles")
    if "super_admin" in codes and "super_admin" not in p.roles:
        raise HTTPException(403, "Only a Super Administrator can create another Super Administrator")
    roles = list(db.scalars(select(Role).where(Role.code.in_(codes))))
    if len(roles) != len(set(codes)):
        raise HTTPException(422, "Unknown role")
    u.roles.clear()
    db.flush()
    for r in roles:
        u.roles.append(UserRoleAssignment(user_id=u.id, role_id=r.id, assigned_by=p.id))


@router.post("/users", status_code=201, summary="Create an account directly (admin-provisioned, active immediately)")
def create_user(body: UserCreateIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("users:write"))):
    if probs := password_problems(body.password):
        raise HTTPException(422, "Password needs " + ", ".join(probs))
    clash = db.scalar(select(User).where(or_(User.username == body.username.lower(),
                                             User.email == (body.email or "§"), User.phone == (body.phone or "§"))))
    if clash:
        raise HTTPException(409, "Username, email or phone already in use")
    u = User(full_name=body.full_name, username=body.username.lower(), email=body.email, phone=body.phone,
             password_hash=hash_password(body.password), status="active")
    db.add(u)
    db.flush()
    _set_roles(db, p, u, body.roles)
    if body.staff_id:
        st = db.get(Staff, body.staff_id)
        if not st or st.user_id:
            raise HTTPException(422, "Staff record not found or already linked")
        st.user_id = u.id
    audit(db, p, "create", "users", u.id, after={"username": u.username, "roles": body.roles}, request=request)
    db.commit()
    return user_row(db, u)


class UserUpdateIn(BaseModel):
    full_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    roles: list[str] | None = None


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdateIn, request: Request, db: Session = Depends(get_db),
                p: Principal = Depends(require("users:write"))):
    u = db.get(User, user_id) or _404()
    before = user_row(db, u)
    if "super_admin" in u.role_codes and "super_admin" not in p.roles:
        raise HTTPException(403, "Cannot modify a Super Administrator")
    for k in ("full_name", "email", "phone"):
        v = getattr(body, k)
        if v is not None:
            setattr(u, k, v or None)
    if body.roles is not None:
        _set_roles(db, p, u, body.roles)
        u.token_version += 1  # role change → re-login
    audit(db, p, "update", "users", u.id, before=before, after=user_row(db, u), request=request)
    db.commit()
    return user_row(db, u)


def _404():
    raise HTTPException(404, "Not found")


class ApproveIn(BaseModel):
    roles: list[str] | None = None
    staff_id: int | None = None


@router.get("/pending", summary="Self-registered accounts waiting for approval")
def pending(db: Session = Depends(get_db), p: Principal = Depends(require("users:write", "transport:write"))):
    stmt = select(User).where(User.status == "pending").order_by(User.id)
    if not p.can("users:write"):  # transport manager sees driver/attendant requests only
        stmt = stmt.where(User.requested_role.in_(["driver", "attendant"]))
    return [user_row(db, u) for u in db.scalars(stmt)]


@router.post("/users/{user_id}/approve", summary="Approve a pending registration and assign its role")
def approve(user_id: int, body: ApproveIn, request: Request, db: Session = Depends(get_db),
            p: Principal = Depends(require("users:write", "transport:write"))):
    u = db.get(User, user_id) or _404()
    if u.status != "pending":
        raise HTTPException(409, "Account is not pending")
    req = u.requested_role or "teacher"
    if not p.can("users:write") and req not in ("driver", "attendant"):
        raise HTTPException(403, "Transport managers approve only drivers and attendants")
    roles = body.roles or [{"staff": "receptionist"}.get(req, req)]
    if not p.can("users:write") and any(r not in ("driver", "attendant") for r in roles):
        raise HTTPException(403, "Transport managers can assign only driver/attendant roles")
    if p.can("users:write"):
        _set_roles(db, p, u, roles)
    else:
        for r in db.scalars(select(Role).where(Role.code.in_(roles))):
            u.roles.append(UserRoleAssignment(user_id=u.id, role_id=r.id, assigned_by=p.id))
    if body.staff_id:
        st = db.get(Staff, body.staff_id)
        if not st or st.user_id:
            raise HTTPException(422, "Staff record not found or already linked")
        st.user_id = u.id
    u.status = "active"
    audit(db, p, "approve", "users", u.id, after={"roles": roles}, request=request)
    db.commit()
    return user_row(db, u)


@router.post("/users/{user_id}/reject")
def reject(user_id: int, request: Request, reason: str = "", db: Session = Depends(get_db),
           p: Principal = Depends(require("users:write", "transport:write"))):
    u = db.get(User, user_id) or _404()
    if u.status != "pending":
        raise HTTPException(409, "Account is not pending")
    u.status = "rejected"
    audit(db, p, "reject", "users", u.id, reason=reason, request=request)
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/deactivate", summary="Deactivate account and revoke every session")
def deactivate(user_id: int, request: Request, reason: str = "", db: Session = Depends(get_db),
               p: Principal = Depends(require("users:write"))):
    u = db.get(User, user_id) or _404()
    if u.id == p.id:
        raise HTTPException(400, "You cannot deactivate yourself")
    if "super_admin" in u.role_codes and "super_admin" not in p.roles:
        raise HTTPException(403, "Cannot deactivate a Super Administrator")
    u.status = "deactivated"
    u.token_version += 1
    for s in db.scalars(select(RefreshSession).where(RefreshSession.user_id == u.id)):
        s.revoked = True
    audit(db, p, "deactivate", "users", u.id, reason=reason, request=request)
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/activate")
def reactivate(user_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("users:write"))):
    u = db.get(User, user_id) or _404()
    u.status, u.failed_logins, u.locked_until = "active", 0, None
    audit(db, p, "reactivate", "users", u.id, request=request)
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/revoke-sessions")
def revoke_sessions(user_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("users:write"))):
    u = db.get(User, user_id) or _404()
    u.token_version += 1
    for s in db.scalars(select(RefreshSession).where(RefreshSession.user_id == u.id)):
        s.revoked = True
    audit(db, p, "revoke_sessions", "users", u.id, request=request)
    db.commit()
    return {"ok": True}


class ResetPwIn(BaseModel):
    new_password: str


@router.post("/users/{user_id}/reset-password")
def admin_reset_password(user_id: int, body: ResetPwIn, request: Request, db: Session = Depends(get_db),
                         p: Principal = Depends(require("users:write"))):
    u = db.get(User, user_id) or _404()
    if "super_admin" in u.role_codes and "super_admin" not in p.roles:
        raise HTTPException(403, "Cannot reset a Super Administrator's password")
    if probs := password_problems(body.new_password):
        raise HTTPException(422, "Password needs " + ", ".join(probs))
    u.password_hash = hash_password(body.new_password)
    u.token_version += 1
    audit(db, p, "reset_password", "users", u.id, request=request)
    db.commit()
    return {"ok": True}


class InviteIn(BaseModel):
    kind: str = Field(pattern=r"^(student|staff)$")
    target_id: int
    valid_days: int = Field(default=14, ge=1, le=60)


@router.post("/invitations", summary="Issue a one-time activation code for a student or staff member")
def invite(body: InviteIn, request: Request, db: Session = Depends(get_db),
           p: Principal = Depends(require("users:write", "admissions:write", "staff:write", "transport:write"))):
    model = Student if body.kind == "student" else Staff
    target = db.get(model, body.target_id) or _404()
    if body.kind == "staff" and not p.can("users:write") and not p.can("staff:write"):
        if target.staff_type not in ("driver", "attendant"):
            raise HTTPException(403, "Transport managers can invite only drivers and attendants")
    if body.kind == "student" and not (p.can("users:write") or p.can("admissions:write")):
        raise HTTPException(403, "Not allowed")
    if target.user_id:
        raise HTTPException(409, "Account already active")
    code = new_otp() + new_otp()[:2]  # 8 digits
    dest = f"{body.kind}:{target.id}"
    for old in db.scalars(select(OTPCode).where(OTPCode.destination == dest, OTPCode.used.is_(False))):
        old.used = True
    db.add(OTPCode(destination=dest, purpose="invite", code_hash=hash_secret(code), expires_at=now() + timedelta(days=body.valid_days)))
    audit(db, p, "invite", body.kind, target.id, request=request)
    db.commit()
    ident = target.admission_number if body.kind == "student" else target.employee_id
    return {"code": code, "identifier": ident, "expires_in_days": body.valid_days,
            "instructions": f"Open the portal → Activate account → enter {'admission number' if body.kind == 'student' else 'employee ID'} "
                            f"{ident} and this code. The code works once."}


@router.get("/audit-logs", summary="Audit trail")
def audit_logs(entity: str | None = None, action: str | None = None, user_id: int | None = None, page: int = 1,
               page_size: int = Query(50, le=500), db: Session = Depends(get_db), p: Principal = Depends(require("audit:read"))):
    stmt = select(AuditLog)
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size))
    names = dict(db.execute(select(User.id, User.full_name)).all())
    return {"items": [to_dict(r, extra={"user_name": names.get(r.user_id, "System")}) for r in rows], "total": total}


@router.get("/login-history")
def login_history(page: int = 1, page_size: int = Query(50, le=500), success: bool | None = None,
                  db: Session = Depends(get_db), p: Principal = Depends(require("audit:read"))):
    stmt = select(LoginHistory)
    if success is not None:
        stmt = stmt.where(LoginHistory.success.is_(success))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(LoginHistory.id.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"items": [to_dict(r) for r in rows], "total": total}


@router.get("/integrations", summary="Status of every external integration (never faked)")
def integrations(p: Principal = Depends(require("settings:read"))):
    return {
        "notifications": channel_status(),
        "payment_gateway": "configured" if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_WEBHOOK_SECRET else "not_configured",
        "realtime_cache": cache.backend,
        "database": "postgresql" if not settings.is_sqlite else "sqlite (development only)",
        "storage": f"local disk: {settings.STORAGE_DIR}",
        "malware_scanning": "not_configured (add ClamAV before production uploads)",
    }


@router.get("/school-profile")
def get_profile(db: Session = Depends(get_db), p: Principal = Depends(require("settings:read", "website:read"))):
    sp = db.scalar(select(SchoolProfile))
    return to_dict(sp) if sp else {}


@router.put("/school-profile")
def put_profile(body: dict, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("settings:write"))):
    sp = db.scalar(select(SchoolProfile)) or SchoolProfile(name=settings.SCHOOL_NAME)
    before = to_dict(sp) if sp.id else None
    allowed = {c.key for c in SchoolProfile.__table__.columns} - {"id", "created_at", "updated_at", "is_archived"}
    for k, v in body.items():
        if k in allowed:
            setattr(sp, k, v)
    db.add(sp)
    db.flush()
    audit(db, p, "update", "school_profiles", sp.id, before=before, after=to_dict(sp), request=request)
    db.commit()
    return to_dict(sp)


roles_router = crud_router(Role, "/api/admin/roles", "roles", search=["code", "name"], tag="admin")
settings_router = crud_router(SystemSetting, "/api/admin/settings", "settings", search=["key"], tag="admin")


# ── Logins for everyone: school-issued first passwords and the admin's login list ──
import csv as _csv
import io as _io
import secrets as _secrets

from fastapi.responses import StreamingResponse

from ..deps import require_role
from ..models import Grade, Guardian, Section, StudentGuardian
from ..security import seal_secret, unseal_secret

_LETTERS = "abcdefghjkmnpqrstuvwxyz"


def issue_password() -> str:
    return "".join(_secrets.choice(_LETTERS) for _ in range(4)) + "".join(_secrets.choice("23456789") for _ in range(4))


def staff_role_code(st: Staff) -> str:
    if st.staff_type == "teaching":
        return "principal" if (st.designation or "").lower().startswith("headmaster") else "teacher"
    if st.staff_type in ("driver", "attendant"):
        return st.staff_type
    d = (st.designation or "").lower()
    if "librar" in d:
        return "librarian"
    if "account" in d:
        return "accountant" if ("head" in d or d.strip() == "accountant") else "accountant_assistant"
    if d.startswith("pro") or " pro" in d or d.endswith("pro"):
        return "admissions_pro"
    if "admission" in d:
        return "receptionist"  # enquiries and applications are handled at the front office; PROs have their own role
    if "nurse" in d:
        return "nurse"
    if "reception" in d or "front office" in d:
        return "receptionist"
    if d.startswith("hr") or "human resource" in d:
        return "hr"
    if "iit" in d:
        return "iit_admin"
    if "watchman" in d or "security" in d:
        return "watchman"
    return "support_staff"


def _new_login(db: Session, username: str, full_name: str, role_code: str, role_ids: dict) -> tuple[User, str]:
    pw = issue_password()
    prefs = {"must_change_password": True}
    if settings.CREDENTIALS_KEY:
        prefs["issued_password"] = seal_secret(pw, settings.CREDENTIALS_KEY)
    u = User(username=username, full_name=full_name, password_hash=hash_password(pw), status="active", notification_prefs=prefs)
    db.add(u)
    db.flush()
    db.add(UserRoleAssignment(user_id=u.id, role_id=role_ids[role_code]))
    return u, pw


def _free_username(db: Session, base: str) -> str:
    name, n = base, 1
    while db.scalar(select(User.id).where(User.username == name)):
        n += 1
        name = f"{base}{n}"
    return name


@router.post("/logins/create-missing", summary="Create logins for staff, parents and students who have none (a batch at a time)")
def create_missing_logins(request: Request, limit: int = Query(60, le=200), db: Session = Depends(get_db),
                          p: Principal = Depends(require_role("super_admin"))):
    made, remaining = make_missing_logins(db, limit)
    if made:
        audit(db, p, "create_logins", "users", None, after={"created": made}, request=request)
    db.commit()
    return {"created": made, "remaining": remaining}


def make_missing_logins(db: Session, limit: int) -> tuple[int, int]:
    """Create up to `limit` logins for staff, parents and students who have none. Returns (created, still without a login).
    Used by the admin's Create logins button and by the background job (system setting 'create_missing_logins')."""
    role_ids = {r.code: r.id for r in db.scalars(select(Role))}
    made = 0
    for st in db.scalars(select(Staff).where(Staff.user_id.is_(None), Staff.is_archived.is_(False)).order_by(Staff.id)):
        if made >= limit:
            break
        if (st.designation or "").lower() in ("director", "chairman", "founder"):
            continue
        u, _ = _new_login(db, _free_username(db, (st.employee_id or f"staff{st.id}").lower()), st.full_name, staff_role_code(st), role_ids)
        st.user_id = u.id
        made += 1
    for g in db.scalars(select(Guardian).where(Guardian.user_id.is_(None), Guardian.is_archived.is_(False)).order_by(Guardian.id)):
        if made >= limit:
            break
        phone = "".join(c for c in (g.phone or "") if c.isdigit())[-10:]
        u, _ = _new_login(db, _free_username(db, phone or f"parent{g.id}"), g.full_name, "parent", role_ids)
        g.user_id = u.id
        # the school made both the link and the login, so the parent sees their children straight away
        for rel in db.scalars(select(StudentGuardian).where(StudentGuardian.guardian_id == g.id, StudentGuardian.is_archived.is_(False))):
            rel.verified = True
        made += 1
    for s in db.scalars(select(Student).where(Student.user_id.is_(None), Student.is_archived.is_(False)).order_by(Student.id)):
        if made >= limit:
            break
        u, _ = _new_login(db, _free_username(db, s.admission_number.lower().replace("/", "-")), s.full_name, "student", role_ids)
        s.user_id = u.id
        made += 1
    db.flush()
    remaining = (db.scalar(select(func.count(Staff.id)).where(Staff.user_id.is_(None), Staff.is_archived.is_(False),
                                                              func.lower(Staff.designation).notin_(["director", "chairman", "founder"]))) or 0) \
        + (db.scalar(select(func.count(Guardian.id)).where(Guardian.user_id.is_(None), Guardian.is_archived.is_(False))) or 0) \
        + (db.scalar(select(func.count(Student.id)).where(Student.user_id.is_(None), Student.is_archived.is_(False))) or 0)
    return made, remaining


def _login_rows(db: Session, group: str | None = None, q: str | None = None) -> list[dict]:
    users = {u.id: u for u in db.scalars(select(User))}
    secs = {s.id: s for s in db.scalars(select(Section))}
    grades = {g.id: g.name for g in db.scalars(select(Grade))}

    def cls(sec_id):
        s = secs.get(sec_id)
        return f"{grades.get(s.grade_id, '')} {s.name}".strip() if s else ""

    def pw(u: User):
        prefs = u.notification_prefs or {}
        sealed = prefs.get("issued_password")
        if sealed and settings.CREDENTIALS_KEY:
            return unseal_secret(sealed, settings.CREDENTIALS_KEY)
        return None

    def row(grp, u, detail):
        changed = not (u.notification_prefs or {}).get("must_change_password")
        return {"group": grp, "name": u.full_name, "detail": detail, "username": u.username, "password": None if changed else pw(u),
                "changed": changed, "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "role": ", ".join(u.role_codes)}

    out = []
    if group in (None, "", "staff"):
        for st in db.scalars(select(Staff).where(Staff.user_id.is_not(None), Staff.is_archived.is_(False)).order_by(Staff.staff_type, Staff.first_name)):
            if (u := users.get(st.user_id)):
                out.append(row("Staff", u, st.designation or st.staff_type))
    if group in (None, "", "parent"):
        kids: dict[int, list[str]] = {}
        stu = {s.id: s for s in db.scalars(select(Student).where(Student.is_archived.is_(False)))}
        for r in db.scalars(select(StudentGuardian)):
            if (s := stu.get(r.student_id)):
                kids.setdefault(r.guardian_id, []).append(f"{s.full_name} ({cls(s.section_id)})")
        for g in db.scalars(select(Guardian).where(Guardian.user_id.is_not(None), Guardian.is_archived.is_(False)).order_by(Guardian.full_name)):
            if (u := users.get(g.user_id)):
                out.append(row("Parent", u, "Parent of " + ", ".join(kids.get(g.id, [])) if kids.get(g.id) else "Parent"))
    if group in (None, "", "student"):
        for s in db.scalars(select(Student).where(Student.user_id.is_not(None), Student.is_archived.is_(False)).order_by(Student.section_id, Student.first_name)):
            if (u := users.get(s.user_id)):
                out.append(row("Student", u, cls(s.section_id)))
    if q:
        words = q.lower().split()
        out = [r for r in out if all(w in f"{r['name']} {r['username']} {r.get('detail') or ''}".lower() for w in words)]
    return out


@router.get("/logins", summary="Admin-only login list: usernames and school-issued first passwords not yet changed")
def login_list(request: Request, group: str | None = None, q: str | None = None, db: Session = Depends(get_db),
               p: Principal = Depends(require_role("super_admin"))):
    if "super_admin" not in p.roles:
        raise HTTPException(403, "Only the administrator can see the login list")
    rows = _login_rows(db, group, q)
    return {"items": rows, "total": len(rows), "changed": sum(1 for r in rows if r["changed"]),
            "sealed": bool(settings.CREDENTIALS_KEY),
}


@router.get("/logins.csv", summary="Download the login list as a spreadsheet (admin only)")
def login_list_csv(request: Request, group: str | None = None, db: Session = Depends(get_db),
                   p: Principal = Depends(require_role("super_admin"))):
    if "super_admin" not in p.roles:
        raise HTTPException(403, "Only the administrator can download the login list")
    buf = _io.StringIO()
    w = _csv.writer(buf)
    w.writerow(["Group", "Name", "Class / role", "Username", "First password", "Status"])
    for r in _login_rows(db, group):
        w.writerow([r["group"], r["name"], r["detail"], r["username"], r["password"] or "",
                    "Own password set" if r["changed"] else "Must change at first sign-in"])
    audit(db, p, "download_logins", "users", None, after={"group": group or "all"}, request=request)
    db.commit()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="margadarsi-logins-{group or "all"}.csv"'})

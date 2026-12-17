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
from ..models import (AuditLog, LoginHistory, OTPCode, RefreshSession, Role, SchoolProfile, Staff, Student,
                      SystemSetting, User, UserRoleAssignment)
from ..roles import PRIVILEGED_ROLES
from ..security import hash_password, hash_secret, new_otp, password_problems
from ..services.infra import cache
from ..services.notify import channel_status
from .auth import now, user_payload

router = APIRouter(prefix="/api/admin", tags=["admin"])


def user_row(db: Session, u: User) -> dict:
    d = to_dict(u)
    d["roles"] = u.role_codes
    return d


@router.get("/users", summary="List users with search, role and status filters")
def list_users(q: str | None = None, role: str | None = None, status: str | None = None, page: int = 1,
               page_size: int = Query(25, le=200), db: Session = Depends(get_db), p: Principal = Depends(require("users:read"))):
    stmt = select(User)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(User.full_name).like(like), func.lower(User.username).like(like),
                              User.phone.like(like), func.lower(User.email).like(like)))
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

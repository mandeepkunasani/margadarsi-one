"""Authentication, registration, verification, password reset, MFA, sessions."""
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import Principal, audit, client_ip, current
from ..models import (Guardian, LoginHistory, OTPCode, RefreshSession, Role, Staff, Student, StudentGuardian, User,
                      UserRoleAssignment)
from ..security import (create_access_token, create_refresh_token, decode_token, hash_password, hash_secret,
                        new_otp, new_totp_secret, password_problems, verify_password, verify_totp)
from ..services.infra import limiter
from ..services.notify import deliver_otp

router = APIRouter(prefix="/api/auth", tags=["auth"])

HOME = {  # landing dashboard per role (first matching role wins)
    "super_admin": "/admin", "chairman": "/director", "director": "/director", "principal": "/principal", "accountant": "/accounts",
    "accountant_assistant": "/accounts/desks", "admissions": "/admissions", "transport_manager": "/transport",
    "hr": "/hr", "librarian": "/library", "it_admin": "/admin", "receptionist": "/admissions", "nurse": "/nurse", "watchman": "/gate/scan", "iit_admin": "/iit-foundation", "admissions_pro": "/admissions/pro",
    "teacher": "/teacher", "driver": "/driver", "attendant": "/attendant", "parent": "/parent", "student": "/student",
    "support_staff": "/notices",
}


def now() -> datetime:
    return datetime.now(timezone.utc)


def aware(d: datetime | None) -> datetime | None:
    if d and d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d


def user_payload(db: Session, u: User) -> dict:
    roles = u.role_codes
    perms: set[str] = set()
    for r in db.scalars(select(Role).where(Role.code.in_(roles or ["-"]))):
        perms.update(r.permissions or [])
    home = next((HOME[r] for r in HOME if r in roles), "/pending")
    from .extras import signed
    return {"profile_photo": signed(u.profile_photo_url or ""), "id": u.id, "username": u.username, "full_name": u.full_name, "email": u.email, "phone": u.phone,
            "roles": roles, "permissions": sorted(perms), "home": home, "mfa_enabled": u.mfa_enabled,
            "status": u.status, "preferred_language": u.preferred_language,
            "notification_prefs": {k: v for k, v in (u.notification_prefs or {}).items() if k != "issued_password"}}


def clear_issued_password(u: User) -> None:
    """Once someone sets their own password, the school-issued one is forgotten."""
    prefs = dict(u.notification_prefs or {})
    if prefs.pop("issued_password", None) is not None or prefs.pop("must_change_password", None) is not None:
        prefs.pop("must_change_password", None)
        u.notification_prefs = prefs


def issue_tokens(db: Session, u: User, request: Request) -> dict:
    access = create_access_token(u.id, u.role_codes, u.token_version)
    refresh, jti, exp = create_refresh_token(u.id, u.token_version)
    db.add(RefreshSession(user_id=u.id, jti=jti, expires_at=exp, user_agent=request.headers.get("user-agent", "")[:255],
                          ip=client_ip(request)))
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_MINUTES * 60, "user": user_payload(db, u)}


def find_user(db: Session, ident: str) -> User | None:
    ident = ident.strip()
    return db.scalar(select(User).where(or_(User.username == ident.lower(), User.email == ident.lower(), User.phone == ident)))


class LoginIn(BaseModel):
    username: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=1, max_length=200)
    mfa_code: str | None = None


@router.post("/login", summary="Log in with username / email / phone and password")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not limiter.check(f"login:{ip}", settings.LOGIN_RATE_PER_IP) or not limiter.check(f"login:{body.username.lower()}", 10):
        raise HTTPException(429, "Too many login attempts. Please wait a minute.")
    u = find_user(db, body.username)

    def fail(reason: str, msg: str = "Invalid username or password", code: int = 401):
        db.add(LoginHistory(user_id=u.id if u else None, username=body.username[:255], success=False, reason=reason, ip=ip,
                            user_agent=request.headers.get("user-agent", "")[:255]))
        db.commit()
        raise HTTPException(code, msg)

    if not u or u.is_archived:
        fail("unknown_user")
    if u.locked_until and aware(u.locked_until) > now():
        fail("locked", "Account temporarily locked after repeated failures. Try again later.", 423)
    if not verify_password(body.password, u.password_hash):
        u.failed_logins += 1
        if u.failed_logins >= settings.LOGIN_MAX_ATTEMPTS:
            u.locked_until = now() + timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
            u.failed_logins = 0
        fail("bad_password")
    if u.status == "pending":
        fail("pending", "Your account is awaiting verification or approval by the school.", 403)
    if u.status != "active":
        fail("inactive", "This account is deactivated. Contact the school office.", 403)
    if u.mfa_enabled:
        if not body.mfa_code:
            raise HTTPException(401, detail={"mfa_required": True, "message": "Enter the 6-digit code from your authenticator app"})
        if not verify_totp(u.mfa_secret or "", body.mfa_code):
            fail("bad_mfa", "Invalid authentication code")
    u.failed_logins = 0
    u.locked_until = None
    u.last_login_at = now()
    db.add(LoginHistory(user_id=u.id, username=u.username, success=True, ip=ip,
                        user_agent=request.headers.get("user-agent", "")[:255]))
    out = issue_tokens(db, u, request)
    db.commit()
    return out


class RefreshIn(BaseModel):
    refresh_token: str


@router.post("/refresh", summary="Exchange a refresh token for new tokens (rotation)")
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    try:
        data = decode_token(body.refresh_token)
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid refresh token")
    if data.get("type") != "refresh":
        raise HTTPException(401, "Invalid refresh token")
    sess = db.scalar(select(RefreshSession).where(RefreshSession.jti == data["jti"]))
    u = db.get(User, int(data["sub"]))
    if not sess or sess.revoked or not u or u.status != "active" or data.get("tv") != u.token_version:
        raise HTTPException(401, "Session no longer valid")
    sess.revoked = True  # rotate
    out = issue_tokens(db, u, request)
    db.commit()
    return out


@router.post("/logout", summary="Revoke a refresh token")
def logout(body: RefreshIn, db: Session = Depends(get_db)):
    try:
        data = decode_token(body.refresh_token)
        sess = db.scalar(select(RefreshSession).where(RefreshSession.jti == data.get("jti")))
        if sess:
            sess.revoked = True
            db.commit()
    except jwt.PyJWTError:
        pass
    return {"ok": True}


@router.post("/logout-all", summary="Sign out of every device")
def logout_all(p: Principal = Depends(current), db: Session = Depends(get_db)):
    p.user.token_version += 1
    for s in db.scalars(select(RefreshSession).where(RefreshSession.user_id == p.id, RefreshSession.revoked.is_(False))):
        s.revoked = True
    db.commit()
    return {"ok": True}


@router.get("/me", summary="Current user, roles, permissions and home dashboard")
def me(p: Principal = Depends(current), db: Session = Depends(get_db)):
    return user_payload(db, p.user)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, p: Principal = Depends(current), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, p.user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if probs := password_problems(body.new_password):
        raise HTTPException(422, "Password needs " + ", ".join(probs))
    p.user.password_hash = hash_password(body.new_password)
    clear_issued_password(p.user)
    p.user.token_version += 1
    audit(db, p, "change_password", "users", p.id, request=request)
    db.commit()
    return {"ok": True, "message": "Password changed. Please sign in again."}


# ── OTP-based password reset ──
def _make_otp(db: Session, destination: str, purpose: str, user_id: int | None) -> tuple[str, str]:
    code = new_otp()
    db.add(OTPCode(user_id=user_id, destination=destination, purpose=purpose, code_hash=hash_secret(code),
                   expires_at=now() + timedelta(minutes=10)))
    return code, deliver_otp(destination, code, purpose)


def _check_otp(db: Session, destination: str, purpose: str, code: str) -> OTPCode:
    otp = db.scalar(select(OTPCode).where(OTPCode.destination == destination, OTPCode.purpose == purpose,
                                          OTPCode.used.is_(False)).order_by(OTPCode.id.desc()))
    if not otp or aware(otp.expires_at) < now() or otp.attempts >= 5:
        raise HTTPException(400, "Code expired. Request a new one.")
    otp.attempts += 1
    if otp.code_hash != hash_secret(code.strip()):
        db.commit()
        raise HTTPException(400, "Incorrect code")
    otp.used = True
    return otp


def _dev_hint(code: str, status: str) -> dict:
    """Only outside production and only when no delivery channel is configured, the code is returned so the
    flow can be tested locally. In production the code is never exposed."""
    if settings.ENV != "production" and status == "not_configured":
        return {"dev_code": code, "dev_note": "No SMS/email provider configured — code shown for local testing only"}
    return {}


class ForgotIn(BaseModel):
    identifier: str


@router.post("/forgot-password", summary="Send a reset code by email or SMS")
def forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    if not limiter.check(f"forgot:{client_ip(request)}", 5):
        raise HTTPException(429, "Too many requests")
    u = find_user(db, body.identifier)
    resp = {"ok": True, "message": "If the account exists, a reset code has been sent."}
    if u and u.status == "active":
        dest = u.email if (u.email and "@" in body.identifier) or not u.phone else u.phone
        code, status = _make_otp(db, dest, "reset", u.id)
        resp["delivery"] = status
        resp.update(_dev_hint(code, status))
        db.commit()
    return resp


class ResetIn(BaseModel):
    identifier: str
    code: str
    new_password: str


@router.post("/reset-password")
def reset(body: ResetIn, db: Session = Depends(get_db)):
    u = find_user(db, body.identifier)
    if not u:
        raise HTTPException(400, "Invalid code")
    dest = u.email if (u.email and "@" in body.identifier) or not u.phone else u.phone
    _check_otp(db, dest, "reset", body.code)
    if probs := password_problems(body.new_password):
        raise HTTPException(422, "Password needs " + ", ".join(probs))
    u.password_hash = hash_password(body.new_password)
    clear_issued_password(u)
    u.token_version += 1
    u.failed_logins, u.locked_until = 0, None
    db.commit()
    return {"ok": True}


# ── Registration ──
class ParentRegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str = Field(pattern=r"^[6-9]\d{9}$")
    email: EmailStr | None = None
    password: str
    admission_number: str
    guardian_code: str


@router.post("/register/parent", summary="Parent self-registration verified with admission number + guardian code")
def register_parent(body: ParentRegisterIn, request: Request, db: Session = Depends(get_db)):
    if not limiter.check(f"register:{client_ip(request)}", 10):
        raise HTTPException(429, "Too many attempts")
    if probs := password_problems(body.password):
        raise HTTPException(422, "Password needs " + ", ".join(probs))
    g = db.scalar(select(Guardian).where(Guardian.guardian_code == body.guardian_code.strip().upper()))
    st = db.scalar(select(Student).where(Student.admission_number == body.admission_number.strip()))
    link = db.scalar(select(StudentGuardian).where(StudentGuardian.guardian_id == g.id,
                                                   StudentGuardian.student_id == st.id)) if g and st else None
    if not link or g.phone[-10:] != body.phone:
        raise HTTPException(400, "We could not verify these details. Check the admission number, guardian code and the "
                                 "phone number registered with the school.")
    if g.user_id:
        raise HTTPException(409, "A parent account already exists for this guardian. Use 'Forgot password'.")
    if db.scalar(select(User).where(or_(User.phone == body.phone, User.email == (body.email or "§")))):
        raise HTTPException(409, "This phone or email is already registered")
    u = User(username=body.phone, phone=body.phone, email=(body.email or None), full_name=body.full_name,
             password_hash=hash_password(body.password), status="active", phone_verified=False)
    db.add(u)
    db.flush()
    u.roles.append(UserRoleAssignment(user_id=u.id, role_id=db.scalar(select(Role.id).where(Role.code == "parent"))))
    g.user_id = u.id
    # Every child already linked to this guardian becomes visible once the guardian is verified.
    for rel in db.scalars(select(StudentGuardian).where(StudentGuardian.guardian_id == g.id)):
        rel.verified = True
    audit(db, None, "register_parent", "users", u.id, after={"guardian_id": g.id}, request=request)
    db.commit()
    return {"ok": True, "message": "Account verified and created. You can now sign in with your phone number."}


class ActivateIn(BaseModel):
    admission_number: str | None = None  # for students
    employee_id: str | None = None  # for staff
    invite_code: str
    username: str = Field(min_length=3, max_length=60, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str


@router.post("/activate", summary="Activate a student or staff account using a school-issued invitation code")
def activate(body: ActivateIn, request: Request, db: Session = Depends(get_db)):
    if not limiter.check(f"activate:{client_ip(request)}", 10):
        raise HTTPException(429, "Too many attempts")
    if probs := password_problems(body.password):
        raise HTTPException(422, "Password needs " + ", ".join(probs))
    if body.admission_number:
        target = db.scalar(select(Student).where(Student.admission_number == body.admission_number.strip()))
        dest = f"student:{target.id}" if target else "-"
    elif body.employee_id:
        target = db.scalar(select(Staff).where(Staff.employee_id == body.employee_id.strip()))
        dest = f"staff:{target.id}" if target else "-"
    else:
        raise HTTPException(422, "Provide admission number or employee ID")
    if not target:
        raise HTTPException(400, "Invalid details")
    otp = _check_otp(db, dest, "invite", body.invite_code)
    if target.user_id:
        raise HTTPException(409, "Account already activated")
    if db.scalar(select(User.id).where(User.username == body.username.lower())):
        raise HTTPException(409, "Username taken")
    u = User(username=body.username.lower(), full_name=target.full_name, password_hash=hash_password(body.password),
             status="active", email=(getattr(target, "email", "") or None), phone=(getattr(target, "phone", "") or None))
    if u.email and db.scalar(select(User.id).where(User.email == u.email)):
        u.email = None
    if u.phone and db.scalar(select(User.id).where(User.phone == u.phone)):
        u.phone = None
    db.add(u)
    db.flush()
    if isinstance(target, Student):
        role_code = "student"
    else:
        role_code = {"driver": "driver", "attendant": "attendant", "teaching": "teacher"}.get(target.staff_type, "teacher")
    u.roles.append(UserRoleAssignment(user_id=u.id, role_id=db.scalar(select(Role.id).where(Role.code == role_code))))
    target.user_id = u.id
    audit(db, None, "activate", "users", u.id, after={"target": dest, "role": role_code}, request=request)
    db.commit()
    return {"ok": True, "role": role_code}


class StaffRegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str = Field(pattern=r"^[6-9]\d{9}$")
    email: EmailStr | None = None
    password: str
    requested_role: str = Field(pattern=r"^(teacher|staff|driver|attendant)$")
    note: str = ""


@router.post("/register/staff", summary="Teacher/staff/driver/attendant sign-up — stays pending until approved")
def register_staff(body: StaffRegisterIn, request: Request, db: Session = Depends(get_db)):
    if not limiter.check(f"register:{client_ip(request)}", 10):
        raise HTTPException(429, "Too many attempts")
    if probs := password_problems(body.password):
        raise HTTPException(422, "Password needs " + ", ".join(probs))
    if db.scalar(select(User).where(or_(User.phone == body.phone, User.email == (body.email or "§")))):
        raise HTTPException(409, "This phone or email is already registered")
    u = User(username=body.phone, phone=body.phone, email=body.email, full_name=body.full_name,
             password_hash=hash_password(body.password), status="pending", requested_role=body.requested_role)
    db.add(u)
    audit(db, None, "register_staff", "users", None, after={"phone": body.phone, "role": body.requested_role}, request=request)
    db.commit()
    approver = "the transport manager" if body.requested_role in ("driver", "attendant") else "the school administrator"
    return {"ok": True, "message": f"Registration received. Your account will be active once {approver} approves it."}


# ── MFA (TOTP) ──
@router.post("/mfa/setup", summary="Generate a TOTP secret for an authenticator app")
def mfa_setup(p: Principal = Depends(current), db: Session = Depends(get_db)):
    secret = new_totp_secret()
    p.user.mfa_secret = secret
    db.commit()
    label = f"MargadarsiOne:{p.user.username}"
    return {"secret": secret, "otpauth_url": f"otpauth://totp/{label}?secret={secret}&issuer=MargadarsiOne"}


class CodeIn(BaseModel):
    code: str


@router.post("/mfa/enable")
def mfa_enable(body: CodeIn, request: Request, p: Principal = Depends(current), db: Session = Depends(get_db)):
    if not p.user.mfa_secret or not verify_totp(p.user.mfa_secret, body.code):
        raise HTTPException(400, "Invalid code")
    p.user.mfa_enabled = True
    audit(db, p, "mfa_enable", "users", p.id, request=request)
    db.commit()
    return {"ok": True}


@router.post("/mfa/disable")
def mfa_disable(body: CodeIn, request: Request, p: Principal = Depends(current), db: Session = Depends(get_db)):
    if not p.user.mfa_enabled or not verify_totp(p.user.mfa_secret or "", body.code):
        raise HTTPException(400, "Invalid code")
    p.user.mfa_enabled, p.user.mfa_secret = False, None
    audit(db, p, "mfa_disable", "users", p.id, request=request)
    db.commit()
    return {"ok": True}


class PrefsIn(BaseModel):
    notification_prefs: dict | None = None
    preferred_language: str | None = Field(default=None, pattern=r"^(en|te)$")
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, pattern=r"^([6-9]\d{9})?$")


@router.patch("/me", summary="Update own profile details and preferences")
def update_me(body: PrefsIn, request: Request, p: Principal = Depends(current), db: Session = Depends(get_db)):
    sent = body.model_fields_set
    if "full_name" in sent and body.full_name:
        p.user.full_name = body.full_name.strip()
    if "email" in sent:
        email = (body.email or "").lower() or None
        if email and db.scalar(select(User.id).where(User.email == email, User.id != p.id)):
            raise HTTPException(409, "This email is already used by another account")
        p.user.email = email
    if "phone" in sent:
        phone = body.phone or None
        if phone and db.scalar(select(User.id).where(User.phone == phone, User.id != p.id)):
            raise HTTPException(409, "This mobile number is already used by another account")
        p.user.phone = phone
    if sent & {"full_name", "email", "phone"}:
        audit(db, p, "update_profile", "users", p.id, request=request)
    if body.notification_prefs is not None:
        p.user.notification_prefs = body.notification_prefs
    if body.preferred_language:
        p.user.preferred_language = body.preferred_language
    db.commit()
    return user_payload(db, p.user)

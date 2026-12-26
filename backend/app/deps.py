"""Request dependencies: authentication, RBAC, object-level scopes, audit and serialisation helpers."""
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Iterable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import (AuditLog, Guardian, Role, Section, Staff, Student, StudentGuardian, TeacherAssignment, User)
from .security import decode_token, has_permission

bearer = HTTPBearer(auto_error=False)


@dataclass
class Principal:
    user: User
    roles: list[str]
    perms: set[str] = field(default_factory=set)

    @property
    def id(self) -> int:
        return self.user.id

    def can(self, perm: str) -> bool:
        return has_permission(self.perms, perm)

    def has_role(self, *roles: str) -> bool:
        return any(r in self.roles for r in roles)


def _load_principal(db: Session, token: str) -> Principal:
    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    if payload.get("type") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token type")
    user = db.get(User, int(payload["sub"]))
    if not user or user.status != "active" or user.is_archived:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account inactive")
    if payload.get("tv") != user.token_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session revoked")
    roles = user.role_codes
    perms: set[str] = set()
    if roles:
        for r in db.scalars(select(Role).where(Role.code.in_(roles))):
            perms.update(r.permissions or [])
    return Principal(user=user, roles=roles, perms=perms)


def current(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Principal:
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return _load_principal(db, creds.credentials)


def principal_from_token(db: Session, token: str) -> Principal:
    return _load_principal(db, token)


def require(*perms: str):
    """Require ANY of the given permissions."""
    def dep(p: Principal = Depends(current)) -> Principal:
        if not any(p.can(x) for x in perms):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {' or '.join(perms)}")
        return p
    return dep


def require_role(*roles: str):
    def dep(p: Principal = Depends(current)) -> Principal:
        if not p.has_role(*roles) and "super_admin" not in p.roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This area is not available for your role")
        return p
    return dep


# ── object-level scopes ──
def staff_for(db: Session, p: Principal) -> Staff | None:
    return db.scalar(select(Staff).where(Staff.user_id == p.id))


def teacher_section_ids(db: Session, p: Principal, subject_id: int | None = None) -> set[int]:
    st = staff_for(db, p)
    if not st:
        return set()
    q = select(TeacherAssignment).where(TeacherAssignment.staff_id == st.id, TeacherAssignment.is_archived.is_(False))
    rows = list(db.scalars(q))
    own = class_teacher_section_ids(db, p, st)
    if subject_id is not None:
        return {a.section_id for a in rows if a.subject_id == subject_id or a.is_class_teacher} | own
    return {a.section_id for a in rows} | own


def class_teacher_section_ids(db: Session, p: Principal, st: Staff | None = None) -> set[int]:
    """Sections this user is the class teacher of: they look after every student and every subject in them."""
    st = st or staff_for(db, p)
    if not st:
        return set()
    ids = set(db.scalars(select(Section.id).where((Section.class_teacher_id == st.id) | (Section.class_teacher2_id == st.id),
                                                  Section.is_archived.is_(False))))
    ids |= set(db.scalars(select(TeacherAssignment.section_id).where(TeacherAssignment.staff_id == st.id,
                                                                     TeacherAssignment.is_class_teacher.is_(True),
                                                                     TeacherAssignment.is_archived.is_(False))))
    return ids


def teacher_can_subject(db: Session, p: Principal, section_id: int, subject_id: int) -> bool:
    st = staff_for(db, p)
    if not st:
        return False
    return db.scalar(select(TeacherAssignment.id).where(
        TeacherAssignment.staff_id == st.id, TeacherAssignment.section_id == section_id,
        TeacherAssignment.subject_id == subject_id, TeacherAssignment.is_archived.is_(False))) is not None


def guardian_for(db: Session, p: Principal) -> Guardian | None:
    return db.scalar(select(Guardian).where(Guardian.user_id == p.id))


def parent_student_ids(db: Session, p: Principal) -> set[int]:
    g = guardian_for(db, p)
    if not g:
        return set()
    return set(db.scalars(select(StudentGuardian.student_id).where(
        StudentGuardian.guardian_id == g.id, StudentGuardian.verified.is_(True), StudentGuardian.is_archived.is_(False))))


def student_for(db: Session, p: Principal) -> Student | None:
    return db.scalar(select(Student).where(Student.user_id == p.id))


def accessible_student_ids(db: Session, p: Principal) -> set[int] | None:
    """None = unrestricted (staff with students:read). Otherwise the set of student ids this user may see."""
    if p.can("students:read"):
        return None
    ids: set[int] = set()
    if p.has_role("parent"):
        ids |= parent_student_ids(db, p)
    if p.has_role("student"):
        s = student_for(db, p)
        if s:
            ids.add(s.id)
    if p.has_role("teacher"):
        secs = teacher_section_ids(db, p)
        if secs:
            ids |= set(db.scalars(select(Student.id).where(Student.section_id.in_(secs))))
    return ids


def assert_student_access(db: Session, p: Principal, student_id: int) -> None:
    ids = accessible_student_ids(db, p)
    if ids is not None and student_id not in ids:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this student")


# ── audit ──
def client_ip(request: Request | None) -> str:
    if not request:
        return ""
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")


def audit(db: Session, p: Principal | None, action: str, entity: str, entity_id: Any = None,
          before: dict | None = None, after: dict | None = None, reason: str = "", request: Request | None = None):
    db.add(AuditLog(user_id=p.id if p else None, action=action, entity=entity,
                    entity_id=str(entity_id) if entity_id is not None else None,
                    before=jsonable(before) if before else None, after=jsonable(after) if after else None,
                    reason=reason[:500], ip=client_ip(request)))


# ── serialisation ──
def jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date, time)):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [jsonable(x) for x in v]
    return v


SENSITIVE = {"password_hash", "mfa_secret", "api_key_hash", "code_hash"}


def to_dict(obj, exclude: Iterable[str] = (), extra: dict | None = None) -> dict:
    ex = set(exclude) | SENSITIVE
    d = {c.key: jsonable(getattr(obj, c.key)) for c in inspect(obj).mapper.column_attrs if c.key not in ex}
    if extra:
        d.update(jsonable(extra))
    return d


# ── two class teachers: each looks after half the class, by roll number ──
def section_halves(db: Session, section_id: int) -> tuple[list[int], list[int]]:
    """Students of a section split in two by roll number: the first half is the first class teacher's, the rest the second's."""
    ids = list(db.scalars(select(Student.id).where(Student.section_id == section_id, Student.status == "active", Student.is_archived.is_(False))
                          .order_by(Student.roll_number.is_(None), Student.roll_number, Student.first_name, Student.id)))
    cut = (len(ids) + 1) // 2
    return ids[:cut], ids[cut:]


def my_half(db: Session, st: Staff | None, section_id: int) -> set[int] | None:
    """For a class teacher of a two-teacher class: the students they look after. None = no split applies (the whole class)."""
    sec = db.get(Section, section_id)
    if not st or not sec or not sec.class_teacher2_id or not sec.class_teacher_id or sec.class_teacher_id == sec.class_teacher2_id:
        return None
    a, b = section_halves(db, section_id)
    if st.id == sec.class_teacher_id:
        return set(a)
    if st.id == sec.class_teacher2_id:
        return set(b)
    return None


def class_teacher_for_student(db: Session, student) -> Staff | None:
    """The class teacher who looks after this student (their half of the class)."""
    sec = db.get(Section, student.section_id) if student and student.section_id else None
    if not sec:
        return None
    if sec.class_teacher2_id and sec.class_teacher_id and student.id in set(section_halves(db, sec.id)[1]):
        return db.get(Staff, sec.class_teacher2_id)
    return db.get(Staff, sec.class_teacher_id) if sec.class_teacher_id else None

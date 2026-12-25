"""Fee desks: each accounts assistant looks after a set of classes. They see and collect only for those classes, and
every collection for a student of those classes counts under that assistant's desk (even when the administrator or
the accounts head entered it). The accounts head and the leaders see every desk."""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Grade, Section, Staff, Student, SystemSetting

KEY = "fee_desks"


def _assistants(db: Session) -> list[Staff]:
    return [s for s in db.scalars(select(Staff).where(Staff.is_archived.is_(False)).order_by(Staff.employee_id))
            if "account" in (s.designation or "").lower() and "assistant" in (s.designation or "").lower()]


def desks(db: Session) -> list[dict]:
    """[{staff_id, user_id, name, grade_ids}] — from the saved setting, else the grades split evenly in class order."""
    v = db.scalar(select(SystemSetting.value).where(SystemSetting.key == KEY))
    if isinstance(v, list) and v:
        out = []
        for d in v:
            st = db.get(Staff, d.get("staff_id"))
            if st and not st.is_archived:
                out.append({"staff_id": st.id, "user_id": st.user_id, "name": st.full_name, "grade_ids": list(d.get("grade_ids") or [])})
        if out:
            return out
    staff = _assistants(db)
    grades = [g.id for g in db.scalars(select(Grade).order_by(Grade.order, Grade.id))]
    if not staff:
        return []
    per = -(-len(grades) // len(staff))
    return [{"staff_id": st.id, "user_id": st.user_id, "name": st.full_name, "grade_ids": grades[i * per:(i + 1) * per]}
            for i, st in enumerate(staff)]


def my_grades(db: Session, p) -> set[int] | None:
    """The classes an accounts assistant may see; None = everything (accounts head, administrator, leaders)."""
    if not p.has_role("accountant_assistant") or p.has_role("super_admin", "chairman", "director", "principal", "accountant") or p.can("fees:approve"):
        return None
    for d in desks(db):
        if d["user_id"] == p.id:
            return set(d["grade_ids"])
    return set()


def grade_of(db: Session, s: Student | None) -> int | None:
    if not s or not s.section_id:
        return None
    sec = db.get(Section, s.section_id)
    return sec.grade_id if sec else None


def desk_user_for(db: Session, s: Student | None) -> int | None:
    g = grade_of(db, s)
    for d in desks(db):
        if g in d["grade_ids"]:
            return d["user_id"]
    return None


def collector_for(db: Session, p, s: Student | None) -> int:
    """Who a counter collection counts under: the assistant themself, else the assistant whose classes the student is in."""
    if p.has_role("accountant_assistant") and my_grades(db, p) is not None:
        return p.id
    return desk_user_for(db, s) or p.id


def money(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(Decimal("0.01"))

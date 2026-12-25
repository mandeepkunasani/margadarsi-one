"""IIT Foundation administrator: sees and manages only the IIT side — IIT sections, IIT faculty, IIT tests and their
timetables, hall tickets, marks and online tests. Leaders (administrator, chairman, director, headmaster) are never limited."""
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Section, Staff

LEADERS = ("super_admin", "chairman", "director", "principal")


def only_iit(p) -> bool:
    return bool(p) and p.has_role("iit_admin") and not p.has_role(*LEADERS)


def iit_section_ids_q():
    return select(Section.id).where(func.upper(Section.name).like("IIT%"))


def iit_section_ids(db: Session) -> set[int]:
    return set(db.scalars(iit_section_ids_q()))


def is_iit_section(db: Session, section_id: int | None) -> bool:
    sec = db.get(Section, section_id) if section_id else None
    return bool(sec and (sec.name or "").upper().startswith("IIT"))


def iit_staff_cond():
    return or_(func.upper(Staff.designation).like("%IIT%"), func.upper(Staff.department).like("%IIT%"))


def is_iit_staff(st: Staff | None) -> bool:
    return bool(st) and ("IIT" in (st.designation or "").upper() or "IIT" in (st.department or "").upper())

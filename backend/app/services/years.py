"""Academic-year scoping. Timetables, sections and class teachers belong to one academic year; a teacher's
periods, a day's periods and clash checks must only look at one year, or last year's timetable shows up as clashes."""
from sqlalchemy import select

from ..models import AcademicYear, Section, TimetableEntry


def current_year_id():
    return select(AcademicYear.id).where(AcademicYear.is_current.is_(True)).limit(1).scalar_subquery()


def tt_in_year(year_id=None):
    """Condition: timetable entry belongs to a section of that academic year (default: the current year)."""
    yid = year_id if year_id is not None else current_year_id()
    return TimetableEntry.section_id.in_(select(Section.id).where(Section.academic_year_id == yid))


def tt_same_year_as(section_id: int):
    """Condition: timetable entry belongs to the same academic year as this section."""
    y = select(Section.academic_year_id).where(Section.id == section_id).limit(1).scalar_subquery()
    return TimetableEntry.section_id.in_(select(Section.id).where(Section.academic_year_id == y))


def sections_in_year(year_id=None):
    """Sub-select of section ids in that academic year (default: the current year)."""
    yid = year_id if year_id is not None else current_year_id()
    return select(Section.id).where(Section.academic_year_id == yid)


def exam_section_conds(a) -> list:
    """Which sections sit this exam: its academic year's sections; for an IIT Foundation test ('iit') only IIT sections."""
    conds = []
    if getattr(a, "academic_year_id", None):
        conds.append(Section.academic_year_id == a.academic_year_id)
    if (getattr(a, "category", "") or "") == "iit":
        conds.append(Section.name.ilike("IIT%"))
    return conds


def exam_takes_section(a, sec) -> bool:
    if getattr(a, "academic_year_id", None) and sec.academic_year_id != a.academic_year_id:
        return False
    if (getattr(a, "category", "") or "") == "iit" and not (sec.name or "").upper().startswith("IIT"):
        return False
    return True

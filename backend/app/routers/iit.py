"""IIT Foundation programme, from 2027-28.

Class 6 gets the foundation free. At the end of Class 6 a selection exam (Maths, Physics, Chemistry, 100 marks each)
decides the scholarship on the IIT fee for the opt-in IIT stream in Classes 7 to 10, which runs in its own sections.
Everything here is admin-editable and kept in one setting, so the website and the fee structure read the same numbers."""
import copy
import re
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import Principal, audit, current, require, to_dict
from ..models import (AcademicYear, Concession, FeeCategory, FeeStructure, Grade, IITSelectionResult, Section, Student,
                      SystemSetting)

router = APIRouter(prefix="/api/iit", tags=["iit foundation"])
KEY = "iit_foundation"
IIT_FEE, IIT_BOOKS = ("IIT Foundation Fee", "IIT"), ("IIT Books Fee", "IIT_BOOKS")

DEFAULT = {
    "start_year": "2027-2028",
    "classes": [
        {"class": "Class 6", "fee": 0, "books": 0, "note": "Foundation classes free for every Class 6 student"},
        {"class": "Class 7", "fee": 15000, "books": 4500, "note": ""},
        {"class": "Class 8", "fee": 18000, "books": 5000, "note": ""},
        {"class": "Class 9", "fee": 24000, "books": 6000, "note": ""},
        {"class": "Class 10", "fee": 27000, "books": 7000, "note": ""},
    ],
    "exam": {"name": "IIT Foundation selection exam", "when": "At the end of Class 6",
             "who": "Our own Class 6 students and new students joining Class 7",
             "subjects": [{"name": "Maths", "marks": 100}, {"name": "Physics", "marks": 100}, {"name": "Chemistry", "marks": 100}]},
    "bands": [
        {"min_percent": 90, "off_percent": 80},
        {"min_percent": 85, "off_percent": 60},
        {"min_percent": 80, "off_percent": 40},
    ],
    "faculty": {"designation": "IIT Faculty", "note": "Specialist IIT faculty will join from 2027-28 on a higher pay grade."},
}


def _num(s: str) -> int | None:
    m = re.search(r"\d+", s or "")
    return int(m.group()) if m else None


def config(db: Session) -> dict:
    s = db.scalar(select(SystemSetting).where(SystemSetting.key == KEY))
    cfg = copy.deepcopy(DEFAULT)
    if s and isinstance(s.value, dict):
        cfg.update(s.value)
    cfg["bands"] = sorted(cfg.get("bands") or [], key=lambda b: -float(b.get("min_percent", 0)))
    cfg["exam"]["total"] = sum(int(x.get("marks", 0)) for x in cfg["exam"].get("subjects", []))
    return cfg


def band_for(cfg: dict, percent: float) -> float:
    for b in cfg["bands"]:
        if percent >= float(b["min_percent"]):
            return float(b["off_percent"])
    return 0.0


def public_view(db: Session) -> dict:
    c = config(db)
    return {k: c[k] for k in ("start_year", "classes", "exam", "bands", "faculty")}


class Band(BaseModel):
    min_percent: float = Field(ge=0, le=100)
    off_percent: float = Field(ge=0, le=100)


class ClassFee(BaseModel):
    model_config = {"populate_by_name": True}
    class_: str = Field(alias="class", min_length=1, max_length=20)
    fee: float = Field(ge=0)
    books: float = Field(ge=0)
    note: str = Field("", max_length=200)


class Subject(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    marks: int = Field(ge=1, le=1000)


class Exam(BaseModel):
    name: str = Field(max_length=100)
    when: str = Field(max_length=100)
    who: str = Field(max_length=200)
    subjects: list[Subject] = Field(min_length=1, max_length=6)


class Faculty(BaseModel):
    designation: str = Field(max_length=60)
    note: str = Field(max_length=300)


class ConfigIn(BaseModel):
    start_year: str = Field(max_length=20)
    classes: list[ClassFee] = Field(min_length=1, max_length=12)
    exam: Exam
    bands: list[Band] = Field(max_length=10)
    faculty: Faculty


@router.get("")
def get_config(db: Session = Depends(get_db), p: Principal = Depends(require("fees:read", "settings:read"))):
    return config(db)


@router.put("")
def put_config(body: ConfigIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("settings:write"))):
    mins = [b.min_percent for b in body.bands]
    if len(set(mins)) != len(mins):
        raise HTTPException(422, "Two scholarship bands start at the same percentage")
    before = config(db)
    val = body.model_dump(by_alias=True)
    s = db.scalar(select(SystemSetting).where(SystemSetting.key == KEY))
    if not s:
        s = SystemSetting(key=KEY, description="IIT Foundation programme: fees, books, selection exam and scholarship bands")
        db.add(s)
    s.value = val
    audit(db, p, "update", "iit_foundation", KEY, before=before, after=val, request=request)
    db.commit()
    return config(db)


def _year_named(db: Session, name: str) -> AcademicYear:
    y = db.scalar(select(AcademicYear).where(AcademicYear.name == name))
    if not y:
        raise HTTPException(404, f"Academic year {name} isn't set up yet. Add it under Academic years first.")
    return y


def _category(db: Session, name: str, code: str) -> FeeCategory:
    c = db.scalar(select(FeeCategory).where(FeeCategory.code == code)) or db.scalar(select(FeeCategory).where(FeeCategory.name == name))
    if not c:
        c = FeeCategory(name=name, code=code)
        db.add(c)
        db.flush()
    return c


@router.post("/setup")
def setup(request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("settings:write"))):
    """Put the IIT fee and IIT books fee into the fee structure of the start year, and make that year's sections:
    the same State syllabus sections as this year, plus one IIT section for each IIT class. Safe to run again."""
    cfg = config(db)
    y = _year_named(db, cfg["start_year"])
    cur = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    grades = {(_num(g.name) if _num(g.name) is not None else g.name): g for g in db.scalars(select(Grade).where(Grade.is_archived.is_(False)))}
    fee_cat, book_cat = _category(db, *IIT_FEE), _category(db, *IIT_BOOKS)
    fees = sections = 0
    iit_grades = []
    for row in cfg["classes"]:
        g = grades.get(_num(row["class"]))
        if not g:
            continue
        for cat, amt in ((fee_cat, row["fee"]), (book_cat, row["books"])):
            if not amt:
                continue
            fs = db.scalar(select(FeeStructure).where(FeeStructure.academic_year_id == y.id, FeeStructure.grade_id == g.id,
                                                      FeeStructure.category_id == cat.id))
            if not fs:
                fs = FeeStructure(academic_year_id=y.id, grade_id=g.id, category_id=cat.id, installments=2 if cat is fee_cat else 1)
                db.add(fs)
            fs.amount = Decimal(str(amt))
            fees += 1
        if row["fee"]:
            iit_grades.append(g.id)
    have = {(s.grade_id, s.name) for s in db.scalars(select(Section).where(Section.academic_year_id == y.id))}
    if cur and cur.id != y.id:
        for s in db.scalars(select(Section).where(Section.academic_year_id == cur.id, Section.is_archived.is_(False))):
            if s.name.upper().startswith("IIT") or (s.grade_id, s.name) in have:
                continue
            db.add(Section(grade_id=s.grade_id, academic_year_id=y.id, name=s.name, capacity=s.capacity, room=s.room))
            have.add((s.grade_id, s.name))
            sections += 1
    for gid in iit_grades:
        if not any(g == gid and n.upper().startswith("IIT") for g, n in have):
            db.add(Section(grade_id=gid, academic_year_id=y.id, name="IIT", capacity=40))
            sections += 1
    audit(db, p, "setup", "iit_foundation", y.id, after={"fee_rows": fees, "sections_added": sections}, request=request)
    db.commit()
    return {"year": y.name, "fee_rows": fees, "sections_added": sections}


class ResultIn(BaseModel):
    student_id: int | None = None
    candidate_name: str = Field("", max_length=120)
    for_class: str = Field("Class 7", max_length=20)
    maths: float = Field(ge=0)
    physics: float = Field(ge=0)
    chemistry: float = Field(ge=0)


def _ser(db: Session, r: IITSelectionResult) -> dict:
    d = to_dict(r)
    if r.student_id:
        st = db.get(Student, r.student_id)
        d["student_name"] = st.full_name if st else ""
        d["admission_no"] = st.admission_number if st else ""
        sec = db.get(Section, st.section_id) if st and st.section_id else None
        d["section_label"] = sec.label if sec else ""
    c = db.get(Concession, r.concession_id) if r.concession_id else None
    d["final"] = bool(c and not c.is_archived and (c.reason or "").startswith("Final"))
    d["scholarship_note"] = c.reason if c and not c.is_archived else ""
    return d


@router.get("/results")
def results(db: Session = Depends(get_db), p: Principal = Depends(require("fees:read", "settings:read"))):
    rows = db.scalars(select(IITSelectionResult).where(IITSelectionResult.is_archived.is_(False))
                      .order_by(IITSelectionResult.total.desc(), IITSelectionResult.id))
    return [_ser(db, r) for r in rows]


@router.post("/results")
def add_result(body: ResultIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write", "settings:write"))):
    cfg = config(db)
    subj = {s["name"].lower(): int(s["marks"]) for s in cfg["exam"]["subjects"]}
    for name, v in (("maths", body.maths), ("physics", body.physics), ("chemistry", body.chemistry)):
        if v > subj.get(name, 100):
            raise HTTPException(422, f"{name.title()} is out of {subj.get(name, 100)}")
    st = db.get(Student, body.student_id) if body.student_id else None
    if body.student_id and not st:
        raise HTTPException(404, "Student not found")
    if not st and not body.candidate_name.strip():
        raise HTTPException(422, "Pick a student, or type the new student's name")
    y = _year_named(db, cfg["start_year"])
    total = body.maths + body.physics + body.chemistry
    pct = round(total * 100 / (cfg["exam"]["total"] or 300), 2)
    off = band_for(cfg, pct)
    r = IITSelectionResult(academic_year_id=y.id, student_id=st.id if st else None,
                           candidate_name=st.full_name if st else body.candidate_name.strip(),
                           candidate_type="current" if st else "new", for_class=body.for_class,
                           maths=body.maths, physics=body.physics, chemistry=body.chemistry, total=total, percent=pct,
                           scholarship_percent=off, recorded_by=p.id)
    db.add(r)
    db.flush()
    if st and off:
        cat = _category(db, *IIT_FEE)
        c = Concession(student_id=st.id, academic_year_id=y.id, category_id=cat.id, kind="scholarship", percent=off,
                       reason=f"IIT Foundation selection exam: {total:g}/{cfg['exam']['total']} ({pct:g}%)", approved_by=p.id)
        db.add(c)
        db.flush()
        r.concession_id = c.id
    audit(db, p, "create", "iit_selection_results", r.id, after=to_dict(r), request=request)
    db.commit()
    return _ser(db, r)


@router.delete("/results/{rid}")
def remove_result(rid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("fees:write", "settings:write"))):
    r = db.get(IITSelectionResult, rid)
    if not r or r.is_archived:
        raise HTTPException(404, "Result not found")
    r.is_archived = True
    if r.concession_id and (c := db.get(Concession, r.concession_id)):
        c.is_archived = True
    audit(db, p, "archive", "iit_selection_results", r.id, request=request)
    db.commit()
    return {"ok": True}


@router.get("/collections", summary="IIT fee and IIT books: charged and collected, class by class and section by section, with class teachers")
def collections(year_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("fees:read", "reports:read"))):
    """Money is split by fee head inside each invoice: an invoice paid in part counts each line in proportion."""
    from ..models import FeeInvoice, Staff
    y = db.get(AcademicYear, year_id) if year_id else db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if not y:
        raise HTTPException(404, "Academic year not found")
    fee_cat, book_cat = _category(db, *IIT_FEE), _category(db, *IIT_BOOKS)
    grades = {g.id: g for g in db.scalars(select(Grade))}
    secs = [s for s in db.scalars(select(Section).where(Section.academic_year_id == y.id, Section.is_archived.is_(False)))
            if s.name.upper().startswith("IIT")]
    rows = []
    for s in sorted(secs, key=lambda s: (grades[s.grade_id].order if s.grade_id in grades else 99, s.name)):
        studs = db.scalars(select(Student.id).where(Student.section_id == s.id, Student.status == "active", Student.is_archived.is_(False))).all()
        r = {"section_id": s.id, "class": grades[s.grade_id].name if s.grade_id in grades else "", "section": s.name, "students": len(studs),
             "class_teacher": "", "scholarships": 0, "fee_gross": 0.0, "fee_discount": 0.0, "fee_charged": 0.0, "fee_collected": 0.0,
             "books_charged": 0.0, "books_collected": 0.0}
        if s.class_teacher_id and (t := db.get(Staff, s.class_teacher_id)):
            r["class_teacher"] = t.full_name
        if studs:
            r["scholarships"] = db.scalar(select(func.count(Concession.id)).where(Concession.student_id.in_(studs), Concession.academic_year_id == y.id,
                                                                                  Concession.category_id == fee_cat.id, Concession.is_archived.is_(False))) or 0
            for inv in db.scalars(select(FeeInvoice).where(FeeInvoice.student_id.in_(studs), FeeInvoice.academic_year_id == y.id,
                                                          FeeInvoice.status != "cancelled", FeeInvoice.is_archived.is_(False))):
                net_total = float(inv.net_amount or 0)
                share = float(inv.paid_amount or 0) / net_total if net_total else 0.0
                for it in inv.items or []:
                    amt, disc = float(it.get("amount") or 0), float(it.get("discount") or 0)
                    if it.get("category_id") == fee_cat.id:
                        r["fee_gross"] += amt
                        r["fee_discount"] += disc
                        r["fee_charged"] += amt - disc
                        r["fee_collected"] += (amt - disc) * share
                    elif it.get("category_id") == book_cat.id:
                        r["books_charged"] += amt - disc
                        r["books_collected"] += (amt - disc) * share
        for k in ("fee_gross", "fee_discount", "fee_charged", "fee_collected", "books_charged", "books_collected"):
            r[k] = round(r[k], 2)
        r["fee_due"] = round(r["fee_charged"] - r["fee_collected"], 2)
        r["books_due"] = round(r["books_charged"] - r["books_collected"], 2)
        rows.append(r)
    keys = ("students", "scholarships", "fee_gross", "fee_discount", "fee_charged", "fee_collected", "fee_due", "books_charged", "books_collected", "books_due")
    classes: dict[str, dict] = {}
    for r in rows:
        c = classes.setdefault(r["class"], {"class": r["class"], "sections": 0, **{k: 0 for k in keys}})
        c["sections"] += 1
        for k in keys:
            c[k] = round(c[k] + r[k], 2)
    totals = {k: round(sum(r[k] for r in rows), 2) for k in keys}
    return {"year": {"id": y.id, "name": y.name}, "sections": rows, "classes": list(classes.values()), "totals": totals}


FINAL_EDITORS = ("super_admin", "chairman", "director")


class ScholarshipIn(BaseModel):
    scholarship_percent: float = Field(ge=0, le=100)
    reason: str = Field(min_length=3, max_length=200)


@router.patch("/results/{rid}/scholarship", summary="Set a student's final IIT fee scholarship (administrator, chairman or director)")
def set_scholarship(rid: int, body: ScholarshipIn, request: Request, db: Session = Depends(get_db),
                    p: Principal = Depends(current)):
    """Overrides the band from the selection exam, e.g. a bigger discount for very high marks. Only on the IIT fee, never on
    books. This is the final figure for the student: the open IIT fee lines on their bills are worked out again at once."""
    from ..services.fees import reapply_concessions
    if not p.can("discounts:write"):
        raise HTTPException(403, "Only the administrator, chairman or a director can change a scholarship")
    r = db.get(IITSelectionResult, rid)
    if not r or r.is_archived:
        raise HTTPException(404, "Result not found")
    if not r.student_id:
        raise HTTPException(409, "Admit this candidate as a student first; the scholarship is set on the student")
    before = {"scholarship_percent": r.scholarship_percent}
    cat = _category(db, *IIT_FEE)
    c = db.get(Concession, r.concession_id) if r.concession_id else None
    if c is None or c.is_archived:
        c = Concession(student_id=r.student_id, academic_year_id=r.academic_year_id, category_id=cat.id, kind="scholarship",
                       percent=0, fixed_amount=0, reason="", approved_by=p.id)
        db.add(c)
        db.flush()
        r.concession_id = c.id
    c.category_id = cat.id  # always the IIT fee only
    c.percent = body.scholarship_percent
    c.fixed_amount = 0
    c.approved_by = p.id
    c.reason = f"Final, set by {p.user.full_name or 'administrator'}: {body.reason.strip()} (exam {r.total:g}/300, {r.percent:g}%)"[:200]
    r.scholarship_percent = body.scholarship_percent
    db.flush()
    changed = reapply_concessions(db, r.student_id, r.academic_year_id)
    audit(db, p, "set_scholarship", "iit_selection_results", r.id, before=before,
          after={"scholarship_percent": body.scholarship_percent, "invoices_updated": changed}, reason=body.reason, request=request)
    db.commit()
    out = _ser(db, r)
    out["invoices_updated"] = changed
    return out

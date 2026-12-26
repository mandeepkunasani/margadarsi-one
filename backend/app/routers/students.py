"""Students, guardians, lifecycle (promote/transfer/withdraw), documents, imports, ID cards, admission forms, admissions."""
import csv
import io
import secrets
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, inspect as sa_inspect, select
from sqlalchemy.orm import Session

from ..crud import crud_router
from ..db import get_db
from ..deps import Principal, assert_student_access, audit, current, require, staff_for, to_dict
from ..models import (AcademicYear, AdmissionApplication, Grade, Guardian, SchoolProfile, Section, Staff, Student,
                      StudentDocument, StudentGuardian, StudentHistory)
from ..services.infra import next_number, save_upload, sign_key
from ..services.pdf import admission_form_pdf, id_card_pdf

router = APIRouter(prefix="/api/students", tags=["students"])


def gen_guardian_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "G-" + "".join(secrets.choice(alphabet) for _ in range(6))


def _student_save(db: Session, p, s: Student, data: dict, is_new: bool):
    if not s.student_code:
        s.student_code = next_number(db, Student, Student.student_code, "MHS", 5)
    if s.section_id:
        sec = db.get(Section, s.section_id)
        if not sec:
            raise HTTPException(422, "Section not found")
        if not s.academic_year_id:
            s.academic_year_id = sec.academic_year_id
        moved = is_new or sa_inspect(s).attrs.section_id.history.has_changes()
        if moved:  # staying in (or returning to) one's own section never needs a new seat
            count = db.scalar(select(func.count()).select_from(Student).where(
                Student.section_id == sec.id, Student.status == "active", Student.id != (s.id or 0)))
            if count >= sec.capacity:
                raise HTTPException(409, f"Section {sec.label} is full ({sec.capacity})")
    if s.dob and s.dob > date.today():
        raise HTTPException(422, "Date of birth cannot be in the future")
    if s.admitted_by_staff_id:
        from ..services.admission_pro import is_pro
        if not is_pro(db.get(Staff, s.admitted_by_staff_id)):
            raise HTTPException(422, "“Admission given by” must be an admissions PRO")
    if is_new:
        db.flush()
        if s.admitted_by_staff_id:  # new admission brought by a PRO: Rs. 2,000 admission fee (Rs. 1,000 PRO, Rs. 1,000 management)
            from ..services.admission_pro import add_admission_fee
            add_admission_fee(db, s, s.academic_year_id)
        db.add(StudentHistory(student_id=s.id, event="admission", academic_year_id=s.academic_year_id, to_section_id=s.section_id,
                              performed_by=p.id if p else None))
    elif "section_id" in data:
        db.add(StudentHistory(student_id=s.id, event="section_change", academic_year_id=s.academic_year_id,
                              to_section_id=s.section_id, performed_by=p.id))


def _student_ser(db, s: Student):
    from ..models import Concession
    sc = db.scalar(select(Concession.reason).where(Concession.student_id == s.id, Concession.kind == "staff_child",
                                                   Concession.is_archived.is_(False), Concession.academic_year_id == s.academic_year_id).limit(1))
    pro = db.get(Staff, s.admitted_by_staff_id) if s.admitted_by_staff_id else None
    return {"full_name": s.full_name, "section_label": s.section.label if s.section else "", "has_account": bool(s.user_id),
            "admitted_by_name": pro.full_name if pro else "",
            "staff_child": bool(sc), "staff_child_of": (sc or "").replace("Staff child of ", "")}


def _guardian_save(db, p, g: Guardian, data, is_new):
    if not g.guardian_code:
        code = gen_guardian_code()
        while db.scalar(select(Guardian.id).where(Guardian.guardian_code == code)):
            code = gen_guardian_code()
        g.guardian_code = code


def _guardian_ser(db, g: Guardian):
    kids = db.execute(select(Student.id, Student.first_name, Student.last_name, StudentGuardian.relationship_type)
                      .join(StudentGuardian, StudentGuardian.student_id == Student.id)
                      .where(StudentGuardian.guardian_id == g.id, StudentGuardian.is_archived.is_(False))).all()
    return {"children": [{"id": k[0], "name": f"{k[1]} {k[2]}".strip(), "relationship": k[3]} for k in kids],
            "has_account": bool(g.user_id)}


def _in_year(stmt, val):
    """Students who were in a class in that academic year: their class now, or one they were promoted from or moved out of."""
    if val == "current":
        yid = select(AcademicYear.id).where(AcademicYear.is_current.is_(True)).limit(1).scalar_subquery()
    elif str(val).isdigit():
        yid = int(val)
    else:
        raise HTTPException(422, "Invalid academic year")
    secs = select(Section.id).where(Section.academic_year_id == yid)
    was = select(StudentHistory.student_id).where(StudentHistory.from_section_id.in_(secs))
    return stmt.where(Student.section_id.in_(secs) | Student.id.in_(was))


def _in_section(stmt, val):
    """Students in a section now, or who sat in it before (a past year's section)."""
    if not str(val).isdigit():
        raise HTTPException(422, "Invalid section")
    sid = int(val)
    was = select(StudentHistory.student_id).where(StudentHistory.from_section_id == sid)
    return stmt.where((Student.section_id == sid) | Student.id.in_(was))


def _student_desk_scope(db, p, stmt):
    from ..services.fee_desks import my_grades
    from ..services.iit_scope import iit_section_ids_q, only_iit
    if only_iit(p):
        stmt = stmt.where(Student.section_id.in_(iit_section_ids_q()))
    g = my_grades(db, p)
    if g is None:
        return stmt
    return stmt.where(Student.section_id.in_(select(Section.id).where(Section.grade_id.in_(g or {0}))))


students = crud_router(Student, "/api/students/records", "students", scope=_student_desk_scope, search=["first_name", "last_name", "admission_number", "student_code", "village"],
                       exclude_write={"user_id", "medical_notes"}, hidden_fields={"medical_notes"}, serializer=_student_ser,
                       before_save=_student_save, default_sort="first_name", extra_filters={"in_year": _in_year, "in_section": _in_section})
guardians = crud_router(Guardian, "/api/students/guardians", "guardians", search=["full_name", "phone", "guardian_code"],
                        exclude_write={"user_id"}, serializer=_guardian_ser, before_save=_guardian_save, default_sort="full_name")
links = crud_router(StudentGuardian, "/api/students/links", "guardians")


@router.get("/{student_id}/profile", summary="Full student profile (any authorised viewer: staff, own parent, self, own teacher)")
def profile(student_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    assert_student_access(db, p, student_id)
    s = db.get(Student, student_id)
    if not s:
        raise HTTPException(404, "Not found")
    gs = db.execute(select(Guardian, StudentGuardian).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                    .where(StudentGuardian.student_id == s.id, StudentGuardian.is_archived.is_(False))).all()
    year = db.get(AcademicYear, s.academic_year_id) if s.academic_year_id else None
    return to_dict(s, exclude={"medical_notes"}, extra={
        **_student_ser(db, s), "academic_year": year.name if year else "",
        "guardians": [to_dict(g, exclude={"guardian_code"} if not p.can("guardians:read") else set(),
                              extra={"relationship": r.relationship_type, "is_primary": r.is_primary,
                                     "is_emergency_contact": r.is_emergency_contact, "verified": r.verified}) for g, r in gs]})


class MedicalIn(BaseModel):
    medical_notes: str


@router.get("/{student_id}/medical", summary="Restricted medical / emergency notes (access is logged)")
def medical(student_id: int, request: Request, db: Session = Depends(get_db),
            p: Principal = Depends(require("medical:read", "students:write"))):
    s = db.get(Student, student_id) or _404()
    audit(db, p, "view_sensitive", "students.medical", s.id, request=request)
    db.commit()
    return {"student_id": s.id, "medical_notes": s.medical_notes, "blood_group": s.blood_group}


@router.put("/{student_id}/medical")
def set_medical(student_id: int, body: MedicalIn, request: Request, db: Session = Depends(get_db),
                p: Principal = Depends(require("medical:write", "students:write"))):
    s = db.get(Student, student_id) or _404()
    audit(db, p, "update_sensitive", "students.medical", s.id, request=request)
    s.medical_notes = body.medical_notes
    db.commit()
    return {"ok": True}


def _404():
    raise HTTPException(404, "Not found")


class LinkIn(BaseModel):
    guardian_id: int
    relationship_type: str = "father"
    is_primary: bool = False
    is_emergency_contact: bool = False


@router.post("/{student_id}/guardians", summary="Link a guardian to a student (verified when created by school staff)")
def link_guardian(student_id: int, body: LinkIn, request: Request, db: Session = Depends(get_db),
                  p: Principal = Depends(require("guardians:write"))):
    s, g = db.get(Student, student_id), db.get(Guardian, body.guardian_id)
    if not s or not g:
        raise HTTPException(404, "Student or guardian not found")
    if db.scalar(select(StudentGuardian).where(StudentGuardian.student_id == s.id, StudentGuardian.guardian_id == g.id,
                                               StudentGuardian.is_archived.is_(False))):
        raise HTTPException(409, "Already linked")
    rel = StudentGuardian(student_id=s.id, guardian_id=g.id, relationship_type=body.relationship_type,
                          is_primary=body.is_primary, is_emergency_contact=body.is_emergency_contact,
                          verified=bool(g.user_id))  # if guardian already holds a verified account, the school vouches for the link
    db.add(rel)
    db.flush()
    audit(db, p, "link_guardian", "students", s.id, after={"guardian_id": g.id}, request=request)
    db.commit()
    return to_dict(rel)


class LifecycleIn(BaseModel):
    student_ids: list[int] = Field(min_length=1)
    action: str = Field(pattern=r"^(promote|transfer|withdraw|section_change|alumni)$")
    to_section_id: int | None = None
    to_academic_year_id: int | None = None
    notes: str = ""


@router.post("/lifecycle", summary="Promote, transfer, withdraw or move students (bulk); every change goes to history")
def lifecycle(body: LifecycleIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("students:write"))):
    if body.action in ("promote", "section_change") and not body.to_section_id:
        raise HTTPException(422, "to_section_id is required")
    target = db.get(Section, body.to_section_id) if body.to_section_id else None
    done = []
    for sid in body.student_ids:
        s = db.get(Student, sid)
        if not s:
            continue
        frm = s.section_id
        if body.action in ("promote", "section_change"):
            s.section_id = target.id
            s.academic_year_id = target.academic_year_id
            s.roll_number = None
        elif body.action == "transfer":
            s.status = "transferred"
        elif body.action == "withdraw":
            s.status = "withdrawn"
        elif body.action == "alumni":
            s.status = "alumni"
        db.add(StudentHistory(student_id=s.id, event=body.action, academic_year_id=s.academic_year_id, from_section_id=frm,
                              to_section_id=s.section_id, notes=body.notes, performed_by=p.id))
        done.append(s.id)
    audit(db, p, body.action, "students", ",".join(map(str, done))[:50], after={"count": len(done), "to_section": body.to_section_id},
          reason=body.notes, request=request)
    db.commit()
    return {"ok": True, "updated": len(done)}


class UndoIn(BaseModel):
    notes: str = ""


@router.post("/{student_id}/undo-exit", summary="Undo a transfer, withdrawal or alumni mark: back to the same class and roll number")
def undo_exit(student_id: int, body: UndoIn, request: Request, db: Session = Depends(get_db),
              p: Principal = Depends(require("students:write"))):
    s = db.get(Student, student_id)
    if not s:
        raise HTTPException(404, "Student not found")
    if s.status not in ("transferred", "withdrawn", "alumni"):
        raise HTTPException(400, "This student is not marked as transferred, withdrawn or passed out.")
    before = s.status
    s.status = "active"  # their own seat: the section limit does not apply
    revoked = 0
    if before == "transferred":
        from ..models import Certificate
        for c in db.scalars(select(Certificate).where(Certificate.student_id == s.id, Certificate.kind == "transfer",
                                                      Certificate.revoked.is_(False))):
            c.revoked, c.revoke_reason = True, "Transfer undone"
            revoked += 1
    db.add(StudentHistory(student_id=s.id, event=f"{before}_undone", academic_year_id=s.academic_year_id,
                          from_section_id=s.section_id, to_section_id=s.section_id,
                          notes=body.notes or "Undone; back in the same class", performed_by=p.id))
    audit(db, p, f"{before}_undone", "students", s.id, before={"status": before}, after={"status": "active"},
          reason=body.notes, request=request)
    db.commit()
    return {"ok": True, "status": "active", "certificates_cancelled": revoked, "section": s.section.label if s.section else ""}


@router.post("/{section_id}/assign-rolls", summary="Assign roll numbers alphabetically within a section")
def assign_rolls(section_id: int, db: Session = Depends(get_db), p: Principal = Depends(require("students:write"))):
    rows = db.scalars(select(Student).where(Student.section_id == section_id, Student.status == "active")
                      .order_by(Student.first_name, Student.last_name)).all()
    for i, s in enumerate(rows, 1):
        s.roll_number = i
    db.commit()
    return {"ok": True, "count": len(rows)}


@router.get("/{student_id}/history", summary="Student lifecycle history")
def history(student_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    assert_student_access(db, p, student_id)
    out = []
    for h in db.scalars(select(StudentHistory).where(StudentHistory.student_id == student_id).order_by(StudentHistory.id)):
        f, t = db.get(Section, h.from_section_id) if h.from_section_id else None, db.get(Section, h.to_section_id) if h.to_section_id else None
        y = db.get(AcademicYear, h.academic_year_id) if h.academic_year_id else None
        out.append(to_dict(h, extra={"from": f.label if f else "", "to": t.label if t else "", "year": y.name if y else ""}))
    return out


IMPORT_FIELDS = ["admission_number", "first_name", "middle_name", "last_name", "dob", "gender", "blood_group", "address",
                 "village", "mandal", "district", "pincode", "previous_school", "admission_date", "grade", "section",
                 "roll_number", "guardian_name", "guardian_phone", "guardian_relationship", "guardian_email"]


@router.get("/import/template", summary="CSV template for bulk student import")
def import_template(p: Principal = Depends(require("students:write"))):
    return StreamingResponse(iter([",".join(IMPORT_FIELDS) + "\n"]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="student_import_template.csv"'})


def _parse_date(v: str) -> date | None:
    v = (v or "").strip()
    if not v:
        return None
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            from datetime import datetime
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"bad date '{v}' (use DD-MM-YYYY)")


@router.post("/import", summary="Bulk import students + guardians from CSV or Excel (all-or-nothing, with row errors)")
def import_students(request: Request, file: UploadFile = File(...), dry_run: bool = Form(False),
                          db: Session = Depends(get_db), p: Principal = Depends(require("students:write"))):
    raw = file.file.read()
    name = (file.filename or "").lower()
    if name.endswith(".xlsx"):
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(raw), read_only=True).active
        it = ws.iter_rows(values_only=True)
        headers = [str(h or "").strip() for h in next(it)]
        rows = [{headers[i]: ("" if v is None else (v.strftime("%d-%m-%Y") if hasattr(v, "strftime") else str(v)))
                 for i, v in enumerate(r)} for r in it if any(r)]
    else:
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    year = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if not year:
        raise HTTPException(422, "Set a current academic year first")
    sec_map = {(s.grade.name.lower(), s.name.lower()): s for s in db.scalars(select(Section).where(Section.academic_year_id == year.id))}
    errors, created = [], 0
    for i, r in enumerate(rows, start=2):
        try:
            adm = (r.get("admission_number") or "").strip()
            if not adm or not (r.get("first_name") or "").strip():
                raise ValueError("admission_number and first_name are required")
            if db.scalar(select(Student.id).where(Student.admission_number == adm)):
                raise ValueError(f"admission_number {adm} already exists")
            sec = sec_map.get(((r.get("grade") or "").strip().lower(), (r.get("section") or "").strip().lower()))
            if (r.get("grade") or "").strip() and not sec:
                raise ValueError(f"grade/section '{r.get('grade')}-{r.get('section')}' not found in {year.name}")
            s = Student(admission_number=adm, first_name=r["first_name"].strip(), middle_name=(r.get("middle_name") or "").strip(),
                        last_name=(r.get("last_name") or "").strip(), dob=_parse_date(r.get("dob", "")), gender=(r.get("gender") or "").strip(),
                        blood_group=(r.get("blood_group") or "").strip(), address=r.get("address") or "", village=r.get("village") or "",
                        mandal=r.get("mandal") or "", district=r.get("district") or "Krishna", pincode=r.get("pincode") or "",
                        previous_school=r.get("previous_school") or "", admission_date=_parse_date(r.get("admission_date", "")) or date.today(),
                        section_id=sec.id if sec else None, academic_year_id=year.id,
                        roll_number=int(r["roll_number"]) if (r.get("roll_number") or "").strip() else None)
            s.student_code = next_number(db, Student, Student.student_code, "MHS", 5)
            db.add(s)
            db.flush()
            db.add(StudentHistory(student_id=s.id, event="admission", academic_year_id=year.id, to_section_id=s.section_id,
                                  notes="bulk import", performed_by=p.id))
            gphone = (r.get("guardian_phone") or "").strip()
            if gphone:
                g = db.scalar(select(Guardian).where(Guardian.phone == gphone))
                if not g:
                    g = Guardian(full_name=(r.get("guardian_name") or "Guardian").strip(), phone=gphone, email=r.get("guardian_email") or "",
                                 address=s.address)
                    _guardian_save(db, p, g, {}, True)
                    db.add(g)
                    db.flush()
                db.add(StudentGuardian(student_id=s.id, guardian_id=g.id, relationship_type=(r.get("guardian_relationship") or "father").lower(),
                                       is_primary=True, is_emergency_contact=True, verified=bool(g.user_id)))
            created += 1
        except (ValueError, KeyError) as e:
            errors.append({"row": i, "error": str(e)})
    if errors or dry_run:
        db.rollback()
        return {"ok": not errors, "created": 0 if errors else created, "would_create": created, "errors": errors, "dry_run": dry_run}
    audit(db, p, "import", "students", None, after={"count": created}, request=request)
    db.commit()
    return {"ok": True, "created": created, "errors": []}


@router.post("/{student_id}/documents", summary="Upload a student document")
async def upload_doc(student_id: int, request: Request, doc_type: str = Form(...), file: UploadFile = File(...),
                     db: Session = Depends(get_db), p: Principal = Depends(require("students:write", "admissions:write"))):
    if not db.get(Student, student_id):
        raise HTTPException(404, "Student not found")
    key, name = await save_upload(file, f"students/{student_id}")
    d = StudentDocument(student_id=student_id, doc_type=doc_type, file_key=key, original_name=name)
    db.add(d)
    db.flush()
    audit(db, p, "upload", "student_documents", d.id, request=request)
    db.commit()
    return to_dict(d)


@router.get("/{student_id}/documents")
def list_docs(student_id: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    assert_student_access(db, p, student_id)
    docs = db.scalars(select(StudentDocument).where(StudentDocument.student_id == student_id, StudentDocument.is_archived.is_(False)))
    return [to_dict(d, extra={"url": sign_key(d.file_key)}) for d in docs]


@router.post("/documents/{doc_id}/verify")
def verify_doc(doc_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("students:write", "admissions:write"))):
    d = db.get(StudentDocument, doc_id) or _404()
    d.verified, d.verified_by = True, p.id
    audit(db, p, "verify", "student_documents", d.id, request=request)
    db.commit()
    return to_dict(d)


@router.get("/id-cards.pdf", summary="ID cards for a section or chosen students")
def id_cards(request: Request, section_id: int | None = None, ids: str | None = None, db: Session = Depends(get_db),
             p: Principal = Depends(require("students:read"))):
    stmt = select(Student).where(Student.status == "active", Student.is_archived.is_(False))
    if section_id:
        stmt = stmt.where(Student.section_id == section_id)
    if ids:
        stmt = stmt.where(Student.id.in_([int(x) for x in ids.split(",") if x.strip().isdigit()]))
    rows = db.scalars(stmt.order_by(Student.roll_number, Student.first_name).limit(200)).all()
    from .extras import students_pdf
    buf = students_pdf(db, request, rows)
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="id_cards.pdf"'})


@router.get("/{student_id}/admission-form.pdf")
def admission_form(student_id: int, db: Session = Depends(get_db), p: Principal = Depends(require("students:read"))):
    s = db.get(Student, student_id) or _404()
    gs = db.execute(select(Guardian, StudentGuardian.relationship_type).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                    .where(StudentGuardian.student_id == s.id)).all()
    buf = admission_form_pdf(db.scalar(select(SchoolProfile)), s, [(g, r) for g, r in gs])
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="admission_{s.admission_number}.pdf"'})


# ───────────── Admissions ─────────────
admissions_router = APIRouter(prefix="/api/admissions", tags=["admissions"])


def _app_save(db, p, a: AdmissionApplication, data, is_new):
    if not a.application_no:
        a.application_no = next_number(db, AdmissionApplication, AdmissionApplication.application_no, f"APP{date.today().year}-", 4)


def _app_ser(db, a: AdmissionApplication):
    g = db.get(Grade, a.grade_applied_id) if a.grade_applied_id else None
    return {"grade_name": g.name if g else ""}


applications = crud_router(AdmissionApplication, "/api/admissions/applications", "admissions",
                           search=["student_name", "guardian_name", "guardian_phone", "application_no"],
                           before_save=_app_save, serializer=_app_ser, exclude_write={"student_id"})


class AdmitIn(BaseModel):
    section_id: int
    admission_number: str | None = None
    relationship_type: str = "father"


@admissions_router.post("/applications/{app_id}/admit", summary="Convert an approved application into a student + guardian")
def admit(app_id: int, body: AdmitIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("admissions:write"))):
    a = db.get(AdmissionApplication, app_id) or _404()
    if a.status not in ("approved",):
        raise HTTPException(409, "Only approved applications can be admitted")
    if a.student_id:
        raise HTTPException(409, "Already admitted")
    sec = db.get(Section, body.section_id) or _404()
    parts = a.student_name.split()
    adm = body.admission_number or next_number(db, Student, Student.admission_number, f"{date.today().year}/", 4)
    if db.scalar(select(Student.id).where(Student.admission_number == adm)):
        raise HTTPException(409, "Admission number already used")
    s = Student(admission_number=adm, first_name=parts[0], last_name=" ".join(parts[1:]), dob=a.dob, gender=a.gender,
                address=a.address, previous_school=a.previous_school, admission_date=date.today(), section_id=sec.id,
                academic_year_id=sec.academic_year_id)
    db.add(s)
    _student_save(db, p, s, {"section_id": sec.id}, True)
    g = db.scalar(select(Guardian).where(Guardian.phone == a.guardian_phone))
    if not g:
        g = Guardian(full_name=a.guardian_name, phone=a.guardian_phone, email=a.guardian_email, address=a.address)
        _guardian_save(db, p, g, {}, True)
        db.add(g)
        db.flush()
    db.add(StudentGuardian(student_id=s.id, guardian_id=g.id, relationship_type=body.relationship_type, is_primary=True,
                           is_emergency_contact=True, verified=bool(g.user_id)))
    a.status, a.student_id = "admitted", s.id
    audit(db, p, "admit", "admission_applications", a.id, after={"student_id": s.id}, request=request)
    db.commit()
    return {"ok": True, "student_id": s.id, "admission_number": s.admission_number, "guardian_code": g.guardian_code,
            "message": f"Give the parent admission number {s.admission_number} and guardian code {g.guardian_code} to register."}



@admissions_router.get("/pros", summary="Admissions PROs (for the “Admission given by” picker)")
def list_pros(db: Session = Depends(get_db), p: Principal = Depends(current)):
    from ..services.admission_pro import is_pro
    return [{"id": st.id, "name": st.full_name, "employee_id": st.employee_id}
            for st in db.scalars(select(Staff).where(Staff.is_archived.is_(False)).order_by(Staff.employee_id)) if is_pro(st)]


@admissions_router.get("/pro-summary", summary="Admissions brought by each PRO, the admission fee collected and the PRO / management shares")
def pro_summary(year_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    from ..models import AcademicYear
    from ..services.admission_pro import summary
    y = year_id or db.scalar(select(AcademicYear.id).where(AcademicYear.is_current.is_(True)))
    from ..services.admission_pro import is_pro
    me = staff_for(db, p)
    if me and is_pro(me) and not p.has_role("super_admin", "chairman", "director"):
        return summary(db, y, me.id)  # a PRO sees only their own admissions
    if p.can("fees:read") or p.can("discounts:write") or p.has_role("principal"):
        return summary(db, y)
    raise HTTPException(403, "Not allowed")



@admissions_router.get("/my-students", summary="Admissions PRO: the students I admitted, their parents and their current class teacher")
def my_students(year_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    from ..services.admission_pro import fee_status, is_pro
    me = staff_for(db, p)
    if not me or not is_pro(me):
        raise HTTPException(403, "Only admissions PROs have this list")
    stmt = select(Student).where(Student.admitted_by_staff_id == me.id, Student.is_archived.is_(False)).order_by(Student.admission_date.desc(), Student.first_name)
    if year_id:
        y = db.get(AcademicYear, year_id)
        if y:
            stmt = stmt.where(Student.admission_date.between(y.start_date, y.end_date))
    out = []
    for s in db.scalars(stmt):
        sec = s.section  # the student's current class: after promotion it is next year's class and class teacher
        from ..deps import class_teacher_for_student
        ct = class_teacher_for_student(db, s)
        gs = db.execute(select(Guardian, StudentGuardian.relationship_type).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                        .where(StudentGuardian.student_id == s.id, StudentGuardian.is_archived.is_(False))).all()
        out.append({"id": s.id, "name": s.full_name, "admission_number": s.admission_number, "admission_date": s.admission_date.isoformat() if s.admission_date else "",
                    "class": sec.label if sec else "", "status": s.status, "village": s.village,
                    "class_teacher": ct.full_name if ct else "", "class_teacher_phone": ct.phone if ct else "",
                    "parents": [{"name": g.full_name, "relation": rel, "phone": g.phone} for g, rel in gs],
                    "admission_fee": fee_status(db, s)})
    return out


class AdmFeeIn(BaseModel):
    method: str = Field(default="cash", pattern="^(cash|upi|bank_transfer|cheque|card)$")
    reference: str = Field(default="", max_length=60)


@admissions_router.post("/admission-fee/{student_id}/collect", summary="Admissions PRO collects the Rs. 2,000 admission fee of a student they admitted")
def collect_admission_fee(student_id: int, body: AdmFeeIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    from decimal import Decimal
    from ..models import Payment
    from ..services.admission_pro import add_admission_fee, fee_status, is_pro
    from ..services.fees import complete_payment
    s = db.get(Student, student_id) or _404()
    me = staff_for(db, p)
    if not ((me and is_pro(me) and s.admitted_by_staff_id == me.id) or p.can("fees:write")):
        raise HTTPException(403, "Only the PRO who admitted this student, or the accounts office, collects this fee")
    if body.method != "cash" and len(body.reference.strip()) < 4:
        raise HTTPException(422, "Enter the UPI / bank reference")
    st = fee_status(db, s)
    if not st:
        inv = add_admission_fee(db, s, s.academic_year_id)
        if not inv:
            raise HTTPException(409, "The admission fee applies only to students who joined this academic year")
        st = fee_status(db, s)
    if st["balance"] <= 0:
        raise HTTPException(409, "The admission fee is already paid")
    pro = db.get(Staff, s.admitted_by_staff_id) if s.admitted_by_staff_id else None
    pay = Payment(student_id=s.id, amount=Decimal(str(st["balance"])), method=body.method, reference=body.reference.strip(), status="pending",
                  paid_on=date.today(), collected_by=(pro.user_id if pro and pro.user_id else p.id), invoice_ids=[st["invoice_id"]],
                  reconciled=body.method == "cash", notes=f"{st['title']} collected at the office")
    db.add(pay)
    db.flush()
    r = complete_payment(db, pay, [st["invoice_id"]])
    audit(db, p, "collect", "admission_fee", s.id, after={"receipt": r.receipt_no, "amount": st["balance"]}, request=request)
    db.commit()
    return {"receipt_id": r.id, "receipt_no": r.receipt_no, "amount": st["balance"]}

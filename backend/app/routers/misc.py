"""Library, inventory, communication (notices, messages, notifications), files, public website, portals."""
import datetime as dt
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import Text, func, or_, select
from sqlalchemy.orm import Session

from ..crud import crud_router
from ..db import get_db
from ..deps import (Principal, accessible_student_ids, assert_student_access, audit, current, guardian_for, parent_student_ids,
                    require, staff_for, student_for, teacher_section_ids, to_dict, class_teacher_section_ids)
from ..models import (AcademicYear, AdmissionApplication, AssetMaintenance, Book, BookCopy, CalendarEvent, GalleryItem, Grade, Guardian,
                      InventoryItem, LibraryLoan, Message, MessageReply, Notification, SchoolNotice, SchoolProfile, Section,
                      Staff, StockMovement, Student, StudentGuardian, Subject, Supplier, SystemSetting, TeacherAssignment, User, Vehicle)
from ..services.infra import limiter, next_number, save_upload, sign_key, verify_signed
from ..services.notify import _send_whatsapp, channel_status, notify

# ───────────── Library ─────────────
library = APIRouter(prefix="/api/library", tags=["library"])
books = crud_router(Book, "/api/library/books", "library", search=["title", "author", "isbn", "publisher", "category"], default_sort="title")


def _loan_ser(db, l: LibraryLoan):
    b = db.get(Book, l.book_id)
    who = db.get(Student, l.student_id).full_name if l.student_id else (db.get(Staff, l.staff_id).full_name if l.staff_id else "")
    overdue = l.status == "issued" and l.due_date < date.today()
    cp = db.get(BookCopy, l.copy_id) if l.copy_id else None
    return {"book_title": b.title if b else "", "book_price": float(b.price or 0) if b else 0, "borrower": who, "overdue": overdue, "accession_no": cp.accession_no if cp else "",
            "overdue_days": (date.today() - l.due_date).days if overdue else 0}


FINE_PER_DAY = Decimal("1.00")


def _ensure_copies(db, b: Book) -> None:
    """Give a book one copy row per copy it counts, each with the next accession number."""
    have = db.scalar(select(func.count()).select_from(BookCopy).where(BookCopy.book_id == b.id)) or 0
    need = max(0, (b.total_copies or 0) - have)
    if not need:
        return
    nums = [int(a[4:]) for (a,) in db.execute(select(BookCopy.accession_no).where(BookCopy.accession_no.like("MHS-%"))) if a[4:].isdigit()]
    n = max(nums, default=0) + 1
    issued = db.scalar(select(func.count()).select_from(LibraryLoan).where(LibraryLoan.book_id == b.id, LibraryLoan.status == "issued",
                                                                         LibraryLoan.copy_id.is_(None))) or 0
    for i in range(need):
        db.add(BookCopy(book_id=b.id, accession_no=f"MHS-{n + i:05d}", status="issued" if i < issued else "available"))
    db.flush()


@library.get("/search", summary="Search books by title, author, category or accession number, with each copy and who has it")
def search_books(q: str = "", category: str = "", available_only: bool = False, limit: int = 50,
                 db: Session = Depends(get_db), p: Principal = Depends(current)):
    staff_view = p.can("library:read")
    stmt = select(Book).where(Book.is_archived.is_(False))
    q = q.strip()
    if q:
        like = f"%{q}%"
        acc = select(BookCopy.book_id).where(BookCopy.accession_no.ilike(like))
        stmt = stmt.where(or_(Book.title.ilike(like), Book.author.ilike(like), Book.category.ilike(like),
                              Book.publisher.ilike(like), Book.isbn.ilike(like), Book.id.in_(acc)))
    if category:
        stmt = stmt.where(Book.category == category)
    if available_only:
        stmt = stmt.where(Book.available_copies > 0)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Book.title).limit(max(1, min(limit, 200)))).all()
    ids = [b.id for b in rows]
    copies: dict[int, list] = {}
    if ids:
        open_loans = {l.copy_id: l for l in db.scalars(select(LibraryLoan).where(LibraryLoan.status == "issued", LibraryLoan.book_id.in_(ids)))}
        for c in db.scalars(select(BookCopy).where(BookCopy.book_id.in_(ids), BookCopy.is_archived.is_(False)).order_by(BookCopy.accession_no)):
            l = open_loans.get(c.id)
            row = {"id": c.id, "accession_no": c.accession_no, "status": c.status}
            if staff_view and l:
                who = db.get(Student, l.student_id) if l.student_id else None
                st = db.get(Staff, l.staff_id) if l.staff_id else None
                sec = db.get(Section, who.section_id) if who and who.section_id else None
                row.update({"borrower": who.full_name if who else (st.full_name if st else ""),
                            "borrower_class": (f"{db.get(Grade, sec.grade_id).name} {sec.name}" if sec else ("Staff" if st else "")),
                            "due_date": l.due_date.isoformat(), "overdue": l.due_date < date.today(), "loan_id": l.id})
            copies.setdefault(c.book_id, []).append(row)
    cats = [c for (c,) in db.execute(select(Book.category).where(Book.is_archived.is_(False)).distinct().order_by(Book.category))]
    return {"total": total, "categories": cats, "items": [
        {"id": b.id, "title": b.title, "author": b.author, "publisher": b.publisher, "category": b.category,
         "language": b.language, "shelf": b.shelf, "total_copies": b.total_copies, "available_copies": b.available_copies,
         "copies": copies.get(b.id, [])} for b in rows]}


class IssueIn(BaseModel):
    book_id: int | None = None
    accession_no: str | None = Field(default=None, max_length=20)
    student_id: int | None = None
    staff_id: int | None = None
    days: int = Field(default=14, ge=1, le=60)


@library.post("/issue")
def issue(body: IssueIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("library:write"))):
    cp = None
    if body.accession_no:
        cp = db.scalar(select(BookCopy).where(BookCopy.accession_no == body.accession_no.strip().upper(), BookCopy.is_archived.is_(False)))
        if not cp:
            raise HTTPException(404, "No copy has that accession number")
        if cp.status != "available":
            raise HTTPException(409, f"Copy {cp.accession_no} is already {cp.status}")
        body.book_id = cp.book_id
    if not body.book_id:
        raise HTTPException(422, "Choose a book or type its accession number")
    b = db.get(Book, body.book_id)
    if not b or b.is_archived:
        raise HTTPException(404, "Book not found")
    if (body.student_id is None) == (body.staff_id is None):
        raise HTTPException(422, "Choose either a student or a staff member")
    if not cp:
        _ensure_copies(db, b)
        cp = db.scalar(select(BookCopy).where(BookCopy.book_id == b.id, BookCopy.status == "available",
                                              BookCopy.is_archived.is_(False)).order_by(BookCopy.accession_no))
    if b.available_copies < 1 and not cp:
        raise HTTPException(409, "No copies available")
    open_loans = db.scalar(select(func.count()).select_from(LibraryLoan).where(
        LibraryLoan.status == "issued", LibraryLoan.student_id == body.student_id if body.student_id else LibraryLoan.staff_id == body.staff_id))
    if open_loans >= 3:
        raise HTTPException(409, "Borrower already has 3 books")
    l = LibraryLoan(book_id=b.id, student_id=body.student_id, staff_id=body.staff_id, issue_date=date.today(),
                    due_date=date.today() + timedelta(days=body.days), copy_id=cp.id if cp else None)
    if cp:
        cp.status = "issued"
    b.available_copies = max(0, b.available_copies - 1)
    db.add(l)
    db.flush()
    audit(db, p, "issue", "library_loans", l.id, request=request)
    db.commit()
    return to_dict(l, extra=_loan_ser(db, l))


def _fine_people(db, l: LibraryLoan) -> list[int]:
    """Who hears about a library fine: the student, their parents and class teacher; or the staff member."""
    from .attendance import guardian_user_ids
    ids: set[int] = set()
    if l.student_id:
        s = db.get(Student, l.student_id)
        if s and s.user_id:
            ids.add(s.user_id)
        ids.update(guardian_user_ids(db, l.student_id))
        from ..deps import class_teacher_for_student
        ct = class_teacher_for_student(db, s) if s else None
        if ct and ct.user_id:
            ids.add(ct.user_id)
    elif l.staff_id:
        st = db.get(Staff, l.staff_id)
        if st and st.user_id:
            ids.add(st.user_id)
    return sorted(ids)


@library.post("/loans/{lid}/return")
def return_book(lid: int, request: Request, lost: bool = False, lost_fine: float | None = None, db: Session = Depends(get_db),
                p: Principal = Depends(require("library:write"))):
    l = db.get(LibraryLoan, lid)
    if not l or l.status != "issued":
        raise HTTPException(404, "Open loan not found")
    b = db.get(Book, l.book_id)
    late = max(0, (date.today() - l.due_date).days)
    late_fine = FINE_PER_DAY * late
    price = Decimal(str(lost_fine)) if lost_fine is not None else Decimal(b.price or 0)
    if lost and price <= 0:
        raise HTTPException(422, "This book has no price yet. Enter the price to charge for the lost book.")
    if lost and lost_fine is not None and not b.price:
        b.price = price  # remember it for the next copy
    l.fine = late_fine + (price if lost else 0)
    parts = ([f"book lost ₹{price:g}"] if lost else []) + ([f"{late} days late ₹{late_fine:g}"] if late else [])
    l.fine_reason = ", ".join(parts)
    l.return_date, l.status = date.today(), "lost" if lost else "returned"
    cp = db.get(BookCopy, l.copy_id) if l.copy_id else None
    if cp:
        cp.status = "lost" if lost else "available"
    if lost:
        b.total_copies = max(0, b.total_copies - 1)
    else:
        b.available_copies = min(b.total_copies, b.available_copies + 1)
    audit(db, p, l.status, "library_loans", l.id, after={"fine": float(l.fine), "reason": l.fine_reason}, request=request)
    if l.fine and l.fine > 0:
        who = db.get(Student, l.student_id).full_name if l.student_id else (db.get(Staff, l.staff_id).full_name if l.staff_id else "")
        notify(db, _fine_people(db, l), f"Library fine ₹{l.fine:g}: {b.title}",
               f"{who}: {l.fine_reason}. Please pay at the library.", "library", link="/library/fines", channels=(),
               loop=getattr(request.app.state, "loop", None))
    db.commit()
    return to_dict(l, extra=_loan_ser(db, l))


@library.get("/fines", summary="Library fines: mine or my children's (families, staff), my class (class teacher), everyone (library)")
def fines(db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(LibraryLoan).where(LibraryLoan.fine > 0)
    if not p.can("library:read"):
        conds = []
        ids = set(accessible_student_ids(db, p) or set())
        st = staff_for(db, p)
        if st:
            conds.append(LibraryLoan.staff_id == st.id)
            from ..deps import my_half
            for sec_ in db.scalars(select(Section).where((Section.class_teacher_id == st.id) | (Section.class_teacher2_id == st.id))):
                h = my_half(db, st, sec_.id)
                ids |= h if h is not None else set(db.scalars(select(Student.id).where(Student.section_id == sec_.id)))
        if ids:
            conds.append(LibraryLoan.student_id.in_(ids))
        if not conds:
            return []
        from sqlalchemy import or_
        stmt = stmt.where(or_(*conds))
    out = []
    for l in db.scalars(stmt.order_by(LibraryLoan.fine_paid, LibraryLoan.id.desc()).limit(500)):
        s = db.get(Student, l.student_id) if l.student_id else None
        out.append({**to_dict(l, extra=_loan_ser(db, l)), "class": s.section.label if s and s.section else "",
                    "kind": "student" if l.student_id else "staff"})
    return out


@library.post("/loans/{lid}/renew")
def renew(lid: int, days: int = 14, db: Session = Depends(get_db), p: Principal = Depends(require("library:write"))):
    l = db.get(LibraryLoan, lid)
    if not l or l.status != "issued":
        raise HTTPException(404, "Open loan not found")
    if l.renewals >= 2:
        raise HTTPException(409, "Maximum renewals reached")
    if l.due_date < date.today():
        raise HTTPException(409, "Return the overdue book and pay the fine first")
    l.due_date += timedelta(days=days)
    l.renewals += 1
    db.commit()
    return to_dict(l, extra=_loan_ser(db, l))


@library.post("/loans/{lid}/fine-paid")
def fine_paid(lid: int, db: Session = Depends(get_db), p: Principal = Depends(require("library:write"))):
    l = db.get(LibraryLoan, lid) or _404()
    l.fine_paid = True
    db.commit()
    return {"ok": True}


def _404():
    raise HTTPException(404, "Not found")


@library.get("/loans")
def loans(status: str | None = None, overdue: bool = False, student_id: int | None = None, db: Session = Depends(get_db),
          p: Principal = Depends(current)):
    stmt = select(LibraryLoan)
    if not p.can("library:read"):
        ids = accessible_student_ids(db, p) or set()
        if p.has_role("teacher") and not (p.has_role("parent") or p.has_role("student")):
            st = staff_for(db, p)
            stmt = stmt.where(LibraryLoan.staff_id == (st.id if st else -1))
        else:
            stmt = stmt.where(LibraryLoan.student_id.in_(ids or [-1]))
    if student_id:
        stmt = stmt.where(LibraryLoan.student_id == student_id)
    if status:
        stmt = stmt.where(LibraryLoan.status == status)
    if overdue:
        stmt = stmt.where(LibraryLoan.status == "issued", LibraryLoan.due_date < date.today())
    return [to_dict(l, extra=_loan_ser(db, l)) for l in db.scalars(stmt.order_by(LibraryLoan.id.desc()).limit(500))]


@library.get("/summary")
def lib_summary(db: Session = Depends(get_db), p: Principal = Depends(require("library:read"))):
    return {"titles": db.scalar(select(func.count()).select_from(Book).where(Book.is_archived.is_(False))),
            "copies": db.scalar(select(func.coalesce(func.sum(Book.total_copies), 0)).where(Book.is_archived.is_(False))),
            "issued": db.scalar(select(func.count()).select_from(LibraryLoan).where(LibraryLoan.status == "issued")),
            "overdue": db.scalar(select(func.count()).select_from(LibraryLoan).where(LibraryLoan.status == "issued", LibraryLoan.due_date < date.today())),
            "fines_pending": float(db.scalar(select(func.coalesce(func.sum(LibraryLoan.fine), 0)).where(LibraryLoan.fine_paid.is_(False))) or 0)}


# ───────────── Inventory ─────────────
inventory = APIRouter(prefix="/api/inventory", tags=["inventory"])
items = crud_router(InventoryItem, "/api/inventory/items", "inventory", search=["name", "sku", "category", "asset_tag", "location"],
                    exclude_write={"quantity"}, default_sort="name")
suppliers = crud_router(Supplier, "/api/inventory/suppliers", "inventory", search=["name", "phone", "gstin"], default_sort="name")
asset_maint = crud_router(AssetMaintenance, "/api/inventory/asset-maintenance", "inventory", default_sort="-date")


class MoveIn(BaseModel):
    item_id: int
    kind: str = Field(pattern=r"^(in|out|adjust)$")
    quantity: float
    supplier_id: int | None = None
    unit_cost: Decimal = Decimal("0")
    reference: str = ""
    notes: str = ""
    date: dt.date | None = None


@inventory.post("/movements", summary="Stock in / out / adjustment (keeps item quantity in step)")
def move(body: MoveIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("inventory:write"))):
    it = db.get(InventoryItem, body.item_id) or _404()
    if body.kind in ("in", "out") and body.quantity <= 0:
        raise HTTPException(422, "Quantity must be positive")
    if body.kind == "out" and body.quantity > it.quantity:
        raise HTTPException(409, f"Only {it.quantity:g} {it.unit} in stock")
    if body.kind == "adjust" and not body.notes.strip():
        raise HTTPException(422, "Explain the adjustment in notes")
    delta = body.quantity if body.kind == "in" else (-body.quantity if body.kind == "out" else body.quantity)
    if it.quantity + delta < 0:
        raise HTTPException(409, "Stock cannot go negative")
    was_low = it.quantity <= (it.reorder_level or 0)
    it.quantity += delta
    if (not it.is_asset and it.reorder_level and not was_low and it.quantity <= it.reorder_level):
        from ..services.gps import staff_with_roles
        from ..services.notify import notify as _notify
        _notify(db, staff_with_roles(db, ["super_admin", "accountant"]) + [p.id],
                f"Low stock: {it.name}", f"Only {it.quantity:g} {it.unit} left (reorder level {it.reorder_level:g}).",
                "inventory", link="/inventory", channels=())
    if body.kind == "in" and body.unit_cost:
        it.unit_cost = body.unit_cost
    m = StockMovement(**body.model_dump(exclude={"date"}), date=body.date or date.today(), recorded_by=p.id)
    db.add(m)
    db.flush()
    audit(db, p, body.kind, "stock_movements", m.id, after={"item": it.name, "qty": body.quantity}, request=request)
    db.commit()
    return {"movement": to_dict(m), "item": to_dict(it)}


@inventory.get("/movements")
def movements(item_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("inventory:read"))):
    stmt = select(StockMovement)
    if item_id:
        stmt = stmt.where(StockMovement.item_id == item_id)
    names = dict(db.execute(select(InventoryItem.id, InventoryItem.name)).all())
    return [to_dict(m, extra={"item_name": names.get(m.item_id, "")}) for m in db.scalars(stmt.order_by(StockMovement.id.desc()).limit(500))]


@inventory.get("/low-stock")
def low_stock(db: Session = Depends(get_db), p: Principal = Depends(require("inventory:read"))):
    return [to_dict(i) for i in db.scalars(select(InventoryItem).where(InventoryItem.is_archived.is_(False), InventoryItem.is_asset.is_(False),
                                                                        InventoryItem.quantity <= InventoryItem.reorder_level))]


# ───────────── Communication ─────────────
comms = APIRouter(prefix="/api/comms", tags=["communication"])


def notice_audience_users(db: Session, n: SchoolNotice) -> list[int]:
    stmt = select(User.id).where(User.status == "active")
    ids = set(db.scalars(stmt))
    picked = {int(r[5:]) for r in (n.audience_roles or []) if isinstance(r, str) and r.startswith("user:") and r[5:].isdigit()}
    roles = [r for r in (n.audience_roles or []) if not (isinstance(r, str) and (r.startswith("user:") or r.startswith("group:")))]
    if picked:  # a message to chosen people (e.g. picked teachers)
        ids &= picked
    if roles:
        from ..models import Role, UserRoleAssignment
        ids &= set(db.scalars(select(UserRoleAssignment.user_id).join(Role).where(Role.code.in_(roles))))
    if n.grade_ids or n.section_ids:
        secs = set(n.section_ids or [])
        if n.grade_ids:
            secs |= set(db.scalars(select(Section.id).where(Section.grade_id.in_(n.grade_ids))))
        studs = list(db.scalars(select(Student).where(Student.section_id.in_(secs or [-1]))))
        scoped = {s.user_id for s in studs if s.user_id}
        scoped |= set(u for u in db.scalars(select(Guardian.user_id).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                                            .where(StudentGuardian.student_id.in_([s.id for s in studs] or [-1]))) if u)
        scoped |= set(u for u in db.scalars(select(Staff.user_id).join(TeacherAssignment, TeacherAssignment.staff_id == Staff.id)
                                            .where(TeacherAssignment.section_id.in_(secs or [-1]))) if u)
        ids &= scoped
    return list(ids)


def _audience_label(n) -> str:
    roles = n.audience_roles or []
    picked = [r for r in roles if isinstance(r, str) and r.startswith("user:")]
    group = next((r[6:] for r in roles if isinstance(r, str) and r.startswith("group:")), None)
    rest = [r for r in roles if r not in picked and not (isinstance(r, str) and r.startswith("group:"))]
    if group:
        rest.append(STAFF_GROUPS.get(group, "Staff"))
    parts = rest + ([f"{len(picked)} {'person' if len(picked) == 1 else 'people'}"] if picked else [])
    return ", ".join(parts) or "Everyone"


def _notice_ser(db, n):
    return {"read_count": len(n.read_by or []), "audience": _audience_label(n)}


def _notice_save(db, p, n: SchoolNotice, data, is_new):
    if is_new:
        n.published_by = p.id
        n.publish_at = n.publish_at or datetime.now(timezone.utc)


notices = crud_router(SchoolNotice, "/api/comms/notices", "notices", search=["title", "body"], serializer=_notice_ser,
                      before_save=_notice_save, exclude_write={"read_by", "published_by"})


@comms.post("/notices/{nid}/send", summary="Push a notice to its audience as notifications (emergency notices also go by SMS/WhatsApp)")
def send_notice(nid: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("notices:write"))):
    n = db.get(SchoolNotice, nid) or _404()
    users = notice_audience_users(db, n)
    ch = ("email", "sms", "whatsapp") if n.kind == "emergency" else ("email",)
    notify(db, users, n.title, n.body[:500], "notice", link="/notices", channels=ch, loop=getattr(request.app.state, "loop", None))
    audit(db, p, "send", "school_notices", nid, after={"recipients": len(users)}, request=request)
    db.commit()
    return {"ok": True, "recipients": len(users)}


# ── Messages to parents (admin, chairman, directors, headmaster; class teachers for their own class) ──
class BroadcastIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=1500)
    grade_ids: list[int] = []
    section_ids: list[int] = []
    send_whatsapp: bool = True


def _broadcast_scope(db: Session, p: Principal, grade_ids: list[int], section_ids: list[int]) -> set[int]:
    """Sections the message goes to. Leaders may message any class or the whole school; a class teacher only their own class."""
    secs = set(section_ids or [])
    if grade_ids:
        secs |= set(db.scalars(select(Section.id).where(Section.grade_id.in_(grade_ids), Section.is_archived.is_(False))))
    if p.can("notices:write"):
        return secs or set(db.scalars(select(Section.id).where(Section.is_archived.is_(False))))
    own = class_teacher_section_ids(db, p)
    if not own:
        raise HTTPException(403, "Only the admin, chairman, directors, headmaster or a class teacher can message parents")
    if not secs:
        return own
    if not secs <= own:
        raise HTTPException(403, "A class teacher can message only the parents of their own class")
    return secs


def _broadcast_targets(db: Session, secs: set[int], p: Principal | None = None) -> dict:
    studs = list(db.scalars(select(Student.id).where(Student.section_id.in_(secs or [-1]), Student.is_archived.is_(False))))
    if p is not None and not p.can("notices:write"):
        from ..deps import my_half
        st = staff_for(db, p)
        keep = set()
        for sid in secs:
            h = my_half(db, st, sid)
            keep |= h if h is not None else set(db.scalars(select(Student.id).where(Student.section_id == sid)))
        studs = [x for x in studs if x in keep]  # a class teacher messages the parents of their half
    gs = db.execute(select(Guardian.id, Guardian.user_id, Guardian.phone).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                    .where(StudentGuardian.student_id.in_(studs or [-1]), Guardian.is_archived.is_(False))).all()
    phones, seen = [], set()
    for _, _, ph in gs:
        digits = "".join(c for c in (ph or "") if c.isdigit())
        if len(digits) >= 10 and digits[-10:] not in seen:
            seen.add(digits[-10:])
            phones.append(digits[-10:])
    return {"students": len(studs), "user_ids": sorted({u for _, u, _ in gs if u}), "phones": phones}


def _section_labels(db: Session, secs: set[int]) -> str:
    rows = db.execute(select(Grade.name, Section.name, Grade.order).join(Grade, Grade.id == Section.grade_id)
                      .where(Section.id.in_(secs or [-1])).order_by(Grade.order, Section.name)).all()
    total = db.scalar(select(func.count(Section.id)).where(Section.is_archived.is_(False)))
    return "All classes" if len(rows) == total else ", ".join(f"{g} {s}" for g, s, _ in rows)


@comms.get("/broadcast/preview", summary="Who a message to parents would reach")
def broadcast_preview(grade_ids: str = "", section_ids: str = "", db: Session = Depends(get_db), p: Principal = Depends(current)):
    ints = lambda v: [int(x) for x in v.split(",") if x.strip().isdigit()]
    secs = _broadcast_scope(db, p, ints(grade_ids), ints(section_ids))
    t = _broadcast_targets(db, secs, p)
    return {"classes": _section_labels(db, secs), "students": t["students"], "families": len(t["phones"]),
            "parents_with_login": len(t["user_ids"]), "whatsapp": channel_status()["whatsapp"],
            "can_message_all": p.can("notices:write"),
            "my_class_sections": sorted(class_teacher_section_ids(db, p))}


def _whatsapp_batch(phones: list[str], text: str, notice_id: int, actor_id: int) -> None:
    """Runs after the reply is sent, so a long list of numbers doesn't hold up the page."""
    from ..db import SessionLocal
    from ..models import AuditLog
    results: dict[str, int] = {}
    for ph in phones:
        r = _send_whatsapp(ph, text)
        key = "sent" if r == "sent" else ("failed" if r.startswith("failed") else r)
        results[key] = results.get(key, 0) + 1
    with SessionLocal() as db:
        db.add(AuditLog(user_id=actor_id, action="whatsapp", entity="school_notices", entity_id=str(notice_id), after=results))
        db.commit()


@comms.post("/broadcast", summary="Message parents in the portal and on WhatsApp")
def broadcast(body: BroadcastIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
              p: Principal = Depends(current)):
    secs = _broadcast_scope(db, p, body.grade_ids, body.section_ids)
    t = _broadcast_targets(db, secs, p)
    grade_ids = sorted(set(db.scalars(select(Section.grade_id).where(Section.id.in_(secs)))))
    n = SchoolNotice(title=body.title, body=body.body, kind="announcement", audience_roles=["parent"], section_ids=sorted(secs),
                     grade_ids=[], published_by=p.id, publish_at=datetime.now(timezone.utc))
    db.add(n)
    db.flush()
    notify(db, t["user_ids"], body.title, body.body[:500], "notice", link="/notices", channels=(),
           loop=getattr(request.app.state, "loop", None))
    text = f"{body.title}\n\n{body.body}\n\n— Margadarsi High School, Bantumilli"
    wa = channel_status()["whatsapp"]
    if body.send_whatsapp and wa == "configured" and t["phones"]:
        background.add_task(_whatsapp_batch, t["phones"], text, n.id, p.id)
        wa_result = f"sending to {len(t['phones'])} families"
    elif not body.send_whatsapp:
        wa_result = "not requested"
    else:
        wa_result = "not set up yet"
    audit(db, p, "broadcast", "school_notices", n.id, after={"sections": sorted(secs), "grades": grade_ids, "portal": len(t["user_ids"]),
                                                            "whatsapp": wa_result}, request=request)
    db.commit()
    from urllib.parse import quote
    return {"ok": True, "notice_id": n.id, "classes": _section_labels(db, secs), "students": t["students"],
            "portal_notified": len(t["user_ids"]), "families": len(t["phones"]), "whatsapp": wa_result,
            "share_link": "https://wa.me/?text=" + quote(text)}


@comms.get("/broadcasts", summary="Messages already sent to parents")
def broadcasts(db: Session = Depends(get_db), p: Principal = Depends(current)):
    own = None if p.can("notices:write") else class_teacher_section_ids(db, p)
    if own is not None and not own:
        raise HTTPException(403, "Not allowed")
    out = []
    for n in db.scalars(select(SchoolNotice).where(SchoolNotice.is_archived.is_(False), SchoolNotice.audience_roles.cast(Text).like('%parent%'))
                        .order_by(SchoolNotice.id.desc()).limit(100)):
        secs = set(n.section_ids or [])
        if own is not None and not (secs and secs <= own):
            continue
        sender = db.get(User, n.published_by) if n.published_by else None
        out.append({"id": n.id, "title": n.title, "body": n.body, "sent_at": n.publish_at.isoformat() if n.publish_at else None,
                    "classes": _section_labels(db, secs), "sent_by": sender.full_name if sender else ""})
    return out


# ── Messages to staff (admin, chairman, directors, headmaster) ──
STAFF_GROUPS = {"all": "All staff", "teachers": "Teachers", "headmaster": "Headmaster", "office": "Office & support staff",
                "drivers": "Bus drivers", "attendants": "Bus attendants"}
LEADER_TITLES = ("director", "chairman", "founder")


def _staff_group(st: Staff) -> str | None:
    d = (st.designation or "").lower()
    if any(t in d for t in LEADER_TITLES):
        return None  # leaders send these messages; they are not on the staff list
    if st.staff_type == "teaching":
        return "headmaster" if ("headmaster" in d or "principal" in d) else "teachers"
    return {"driver": "drivers", "attendant": "attendants"}.get(st.staff_type, "office")


class StaffMessageIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=2000)
    group: str = "all"
    staff_ids: list[int] = []  # empty = everyone in the group


def _staff_in(db: Session, group: str) -> list[Staff]:
    if group not in STAFF_GROUPS:
        raise HTTPException(422, "Unknown staff group")
    out = []
    for st in db.scalars(select(Staff).where(Staff.is_archived.is_(False)).order_by(Staff.first_name, Staff.last_name)):
        g = _staff_group(st)
        if g and (group == "all" or g == group):
            out.append(st)
    return out


@comms.get("/staff", summary="Staff a message can go to, by group")
def message_staff_list(group: str = "all", db: Session = Depends(get_db), p: Principal = Depends(require("notices:write"))):
    people = [st for st in _staff_in(db, group) if st.user_id != p.id]
    return {"groups": [{"key": k, "label": v} for k, v in STAFF_GROUPS.items()],
            "staff": [{"id": st.id, "name": st.full_name, "designation": st.designation, "group": STAFF_GROUPS[_staff_group(st)],
                       "has_login": bool(st.user_id)} for st in people],
            "with_login": sum(1 for st in people if st.user_id), "without_login": sum(1 for st in people if not st.user_id)}


@comms.post("/staff-message", summary="Message a staff group, or people picked in it, in the staff portal")
def staff_message(body: StaffMessageIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("notices:write"))):
    people = [st for st in _staff_in(db, body.group) if st.user_id != p.id]
    if body.staff_ids:
        wanted = set(body.staff_ids)
        people = [st for st in people if st.id in wanted]
    reach = [st for st in people if st.user_id]
    if not reach:
        raise HTTPException(422, "None of these staff has a portal login yet, so the message can't reach anyone")
    user_ids = sorted({st.user_id for st in reach})
    label = ("Picked " if body.staff_ids else "") + STAFF_GROUPS[body.group].lower() if body.staff_ids else STAFF_GROUPS[body.group]
    audience = [f"group:{body.group}"] + [f"user:{u}" for u in user_ids]
    n = SchoolNotice(title=body.title, body=body.body, kind="announcement", audience_roles=audience, section_ids=[], grade_ids=[],
                     published_by=p.id, publish_at=datetime.now(timezone.utc))
    db.add(n)
    db.flush()
    # Portal only: no SMS, email or WhatsApp.
    notify(db, user_ids, body.title, body.body[:500], "notice", link="/notices", channels=(), loop=getattr(request.app.state, "loop", None))
    audit(db, p, "staff_message", "school_notices", n.id, after={"group": body.group, "staff": len(user_ids), "picked": bool(body.staff_ids)},
          request=request)
    db.commit()
    return {"ok": True, "notice_id": n.id, "to": label, "reached": len(user_ids), "names": [st.full_name for st in reach][:60],
            "no_login": [st.full_name for st in people if not st.user_id][:60]}


@comms.get("/staff-messages", summary="Messages already sent to staff")
def staff_messages(db: Session = Depends(get_db), p: Principal = Depends(require("notices:write"))):
    out = []
    for n in db.scalars(select(SchoolNotice).where(SchoolNotice.is_archived.is_(False)).order_by(SchoolNotice.id.desc()).limit(200)):
        roles = n.audience_roles or []
        picked = [r for r in roles if isinstance(r, str) and r.startswith("user:")]
        group = next((r[6:] for r in roles if isinstance(r, str) and r.startswith("group:")), None)
        if roles == ["teacher"]:
            to = "Teachers"
        elif group or (picked and len(picked) == len(roles)):
            to = f"{STAFF_GROUPS.get(group or 'teachers', 'Staff')} ({len(picked)} reached)"
        else:
            continue
        sender = db.get(User, n.published_by) if n.published_by else None
        out.append({"id": n.id, "title": n.title, "body": n.body, "sent_at": n.publish_at.isoformat() if n.publish_at else None,
                    "to": to, "read": len(n.read_by or []), "sent_by": sender.full_name if sender else ""})
        if len(out) >= 50:
            break
    return out


# ── Subject teachers update the class teacher ──
def _class_teacher_of(db: Session, sec: Section) -> Staff | None:
    if sec.class_teacher_id:
        return db.get(Staff, sec.class_teacher_id)
    sid = db.scalar(select(TeacherAssignment.staff_id).where(TeacherAssignment.section_id == sec.id, TeacherAssignment.is_class_teacher.is_(True),
                                                             TeacherAssignment.is_archived.is_(False)))
    return db.get(Staff, sid) if sid else None


class ClassUpdateIn(BaseModel):
    section_id: int
    student_id: int | None = None
    subject: str = Field(min_length=2, max_length=150)
    body: str = Field(min_length=2, max_length=2000)


@comms.get("/my-classes", summary="Sections the signed-in teacher teaches, and which one they are class teacher of")
def my_classes(db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    secs = teacher_section_ids(db, p) if st else set()
    if p.can("notices:write"):
        secs = set(db.scalars(select(Section.id).where(Section.is_archived.is_(False))))
    own = class_teacher_section_ids(db, p) if st else set()
    rows = db.execute(select(Section, Grade.name).join(Grade, Grade.id == Section.grade_id)
                      .where(Section.id.in_(secs or [-1])).order_by(Grade.order, Section.name)).all()
    out = []
    for sec, gname in rows:
        sid, sname = sec.id, sec.name
        ct_staff = _class_teacher_of(db, sec)
        out.append({"id": sid, "label": f"{gname} {sname}", "i_am_class_teacher": sid in own,
                    "class_teacher": ct_staff.full_name if ct_staff else ""})
    return out


@comms.post("/class-update", summary="A subject teacher sends an update to the class teacher")
def class_update(body: ClassUpdateIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    sec = db.get(Section, body.section_id) or _404()
    if not (p.can("notices:write") or body.section_id in teacher_section_ids(db, p)):
        raise HTTPException(403, "You can send updates only for classes you teach")
    if body.student_id:
        s = db.get(Student, body.student_id)
        if not s or s.section_id != sec.id:
            raise HTTPException(422, "That student is not in this class")
    ct = _class_teacher_of(db, sec)
    if not ct or not ct.user_id:
        raise HTTPException(422, "This class has no class teacher with a portal login yet")
    if ct.user_id == p.id:
        raise HTTPException(422, "You are the class teacher of this class")
    grade = db.get(Grade, sec.grade_id)
    subject = f"Class update, {grade.name if grade else ''} {sec.name}: {body.subject}".strip()
    m = Message(subject=subject[:200], student_id=body.student_id, created_by=p.id, participant_ids=sorted({p.id, ct.user_id}))
    db.add(m)
    db.flush()
    db.add(MessageReply(message_id=m.id, sender_id=p.id, body=body.body, read_by=[p.id]))
    notify(db, [ct.user_id], subject[:200], body.body[:200], "message", link=f"/messages/{m.id}", channels=(),
           loop=getattr(request.app.state, "loop", None))
    audit(db, p, "class_update", "messages", m.id, request=request)
    db.commit()
    return {"ok": True, "message_id": m.id, "class_teacher": ct.full_name}


@comms.get("/my-notices", summary="Notices addressed to the signed-in user")
def my_notices(db: Session = Depends(get_db), p: Principal = Depends(current)):
    out = []
    now = datetime.now(timezone.utc)
    for n in db.scalars(select(SchoolNotice).where(SchoolNotice.is_archived.is_(False)).order_by(SchoolNotice.id.desc()).limit(100)):
        if n.publish_at and (n.publish_at.replace(tzinfo=timezone.utc) if n.publish_at.tzinfo is None else n.publish_at) > now:
            continue
        if p.id in notice_audience_users(db, n) or (p.can("notices:read") and not n.audience_roles and not n.grade_ids and not n.section_ids):
            out.append(to_dict(n, exclude={"read_by"}, extra={"read": p.id in (n.read_by or []),
                                                               "attachment_url": sign_key(n.attachment_key) if n.attachment_key else ""}))
    return out


@comms.post("/notices/{nid}/read", summary="Read receipt")
def mark_notice_read(nid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    n = db.get(SchoolNotice, nid) or _404()
    if p.id not in (n.read_by or []):
        n.read_by = list(n.read_by or []) + [p.id]
        db.commit()
    return {"ok": True}


@comms.post("/notices/{nid}/attachment")
async def notice_attachment(nid: int, file: UploadFile = File(...), db: Session = Depends(get_db), p: Principal = Depends(require("notices:write"))):
    n = db.get(SchoolNotice, nid) or _404()
    n.attachment_key, _ = await save_upload(file, "notices")
    db.commit()
    return {"ok": True}


# messages: parent ↔ teacher threads
class ThreadIn(BaseModel):
    subject: str = Field(min_length=2)
    body: str = Field(min_length=1)
    student_id: int | None = None
    to_user_ids: list[int] = Field(min_length=1)


def _can_message(db: Session, p: Principal, to_uid: int, student_id: int | None) -> bool:
    if p.can("messages:read") or p.has_role("super_admin", "principal"):
        return True
    to = db.get(User, to_uid)
    if not to:
        return False
    if p.has_role("parent"):
        # parents can write to teachers of their own child's section and to the headmaster
        if student_id not in parent_student_ids(db, p):
            return False
        s = db.get(Student, student_id)
        st = db.scalar(select(Staff).where(Staff.user_id == to_uid))
        if st and db.scalar(select(TeacherAssignment.id).where(TeacherAssignment.staff_id == st.id, TeacherAssignment.section_id == s.section_id)):
            return True
        return "principal" in to.role_codes
    if p.has_role("teacher"):
        if not student_id:
            return False
        s = db.get(Student, student_id)
        if not s or s.section_id not in teacher_section_ids(db, p):
            return False
        g_users = set(db.scalars(select(Guardian.user_id).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                                 .where(StudentGuardian.student_id == s.id)))
        return to_uid in g_users or bool(set(to.role_codes) & {"principal", "teacher"})
    return False


@comms.post("/threads", summary="Start a parent–teacher conversation")
def new_thread(body: ThreadIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    for uid in body.to_user_ids:
        if not _can_message(db, p, uid, body.student_id):
            raise HTTPException(403, "You can message only your child's teachers / your students' parents")
    m = Message(subject=body.subject, student_id=body.student_id, created_by=p.id, participant_ids=sorted(set(body.to_user_ids + [p.id])))
    db.add(m)
    db.flush()
    db.add(MessageReply(message_id=m.id, sender_id=p.id, body=body.body, read_by=[p.id]))
    notify(db, body.to_user_ids, f"New message: {body.subject}", body.body[:200], "message", link=f"/messages/{m.id}", channels=(),
           loop=getattr(request.app.state, "loop", None))
    db.commit()
    return to_dict(m)


@comms.get("/threads")
def threads(db: Session = Depends(get_db), p: Principal = Depends(current)):
    out = []
    names = {}
    for m in db.scalars(select(Message).where(Message.is_archived.is_(False)).order_by(Message.updated_at.desc()).limit(200)):
        if p.id not in (m.participant_ids or []):
            continue
        last = db.scalar(select(MessageReply).where(MessageReply.message_id == m.id).order_by(MessageReply.id.desc()))
        unread = db.scalar(select(func.count()).select_from(MessageReply).where(MessageReply.message_id == m.id)) - sum(
            1 for r in db.scalars(select(MessageReply).where(MessageReply.message_id == m.id)) if p.id in (r.read_by or []))
        for uid in m.participant_ids:
            if uid not in names:
                u = db.get(User, uid)
                names[uid] = u.full_name if u else "?"
        s = db.get(Student, m.student_id) if m.student_id else None
        out.append(to_dict(m, extra={"participants": [names[u] for u in m.participant_ids if u != p.id], "last": last.body[:120] if last else "",
                                     "unread": unread, "student_name": s.full_name if s else ""}))
    return out


@comms.get("/threads/{mid}")
def thread(mid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    m = db.get(Message, mid) or _404()
    if p.id not in (m.participant_ids or []):
        raise HTTPException(403, "Not a participant")
    replies = db.scalars(select(MessageReply).where(MessageReply.message_id == mid).order_by(MessageReply.id)).all()
    for r in replies:
        if p.id not in (r.read_by or []):
            r.read_by = list(r.read_by or []) + [p.id]
    db.commit()
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(m.participant_ids)))}
    return {**to_dict(m), "replies": [to_dict(r, extra={"sender_name": names.get(r.sender_id, ""), "mine": r.sender_id == p.id,
                                                        "seen_by_others": len([x for x in r.read_by or [] if x != r.sender_id])}) for r in replies]}


class ReplyIn(BaseModel):
    body: str = Field(min_length=1)


@comms.post("/threads/{mid}/reply")
def reply(mid: int, body: ReplyIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    m = db.get(Message, mid) or _404()
    if p.id not in (m.participant_ids or []):
        raise HTTPException(403, "Not a participant")
    for prev in db.scalars(select(MessageReply).where(MessageReply.message_id == mid)):  # replying implies reading
        if p.id not in (prev.read_by or []):
            prev.read_by = list(prev.read_by or []) + [p.id]
    r = MessageReply(message_id=mid, sender_id=p.id, body=body.body, read_by=[p.id])
    db.add(r)
    m.updated_at = datetime.now(timezone.utc)
    notify(db, [u for u in m.participant_ids if u != p.id], f"Reply: {m.subject}", body.body[:200], "message", link=f"/messages/{mid}",
           channels=(), loop=getattr(request.app.state, "loop", None))
    db.commit()
    return to_dict(r)


@comms.get("/contacts", summary="People the signed-in user may message")
def contacts(student_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    out = []
    if p.has_role("parent") and student_id in parent_student_ids(db, p):
        s = db.get(Student, student_id)
        for a in db.scalars(select(TeacherAssignment).where(TeacherAssignment.section_id == s.section_id, TeacherAssignment.is_archived.is_(False))):
            st = db.get(Staff, a.staff_id)
            if st.user_id:
                sub = db.get(Subject, a.subject_id) if a.subject_id else None
                out.append({"user_id": st.user_id, "name": st.full_name, "role": sub.name if sub else "Class teacher"})
    elif p.has_role("teacher") and student_id:
        s = db.get(Student, student_id)
        if s and s.section_id in teacher_section_ids(db, p):
            for g in db.scalars(select(Guardian).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id).where(StudentGuardian.student_id == s.id)):
                if g.user_id:
                    out.append({"user_id": g.user_id, "name": g.full_name, "role": "Parent"})
    from ..models import Role, UserRoleAssignment
    for u in db.scalars(select(User).join(UserRoleAssignment, UserRoleAssignment.user_id == User.id).join(Role).where(Role.code == "principal")):
        out.append({"user_id": u.id, "name": u.full_name, "role": "Headmaster"})
    seen, uniq = set(), []
    for c in out:
        key = (c["user_id"], c["role"])
        if key not in seen and c["user_id"] != p.id:
            seen.add(key)
            uniq.append(c)
    return uniq


# notifications
@comms.get("/notifications")
def my_notifications(unread_only: bool = False, db: Session = Depends(get_db), p: Principal = Depends(current)):
    stmt = select(Notification).where(Notification.user_id == p.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = db.scalars(stmt.order_by(Notification.id.desc()).limit(100)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == p.id, Notification.read_at.is_(None)))
    return {"items": [to_dict(n) for n in rows], "unread": unread}


@comms.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db), p: Principal = Depends(current)):
    now = datetime.now(timezone.utc)
    for n in db.scalars(select(Notification).where(Notification.user_id == p.id, Notification.read_at.is_(None))):
        n.read_at = now
    db.commit()
    return {"ok": True}


@comms.post("/notifications/{nid}/read")
def read_one(nid: int, db: Session = Depends(get_db), p: Principal = Depends(current)):
    n = db.get(Notification, nid)
    if not n or n.user_id != p.id:
        raise HTTPException(404, "Not found")
    n.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


@comms.get("/delivery-log", summary="Delivery status of notifications across channels")
def delivery_log(db: Session = Depends(get_db), p: Principal = Depends(require("notices:read", "settings:read"))):
    rows = db.scalars(select(Notification).order_by(Notification.id.desc()).limit(200)).all()
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_({r.user_id for r in rows} or {-1})))}
    return [to_dict(r, extra={"user_name": names.get(r.user_id, "")}) for r in rows]


# ───────────── Files (signed URLs) ─────────────
files = APIRouter(prefix="/api/files", tags=["files"])


@files.get("/download", summary="Download a stored file through a short-lived signed URL")
def download(key: str, exp: int, sig: str):
    path = verify_signed(key, exp, sig)
    return FileResponse(path, filename=path.name)


# ───────────── Public website ─────────────
public = APIRouter(prefix="/api/public", tags=["public website"])


def _public_fees(db: Session) -> dict:
    """Class-wise fee structure for the website: the usual amount per student for each head, no collection figures."""
    from ..models import FeeInvoice
    from .finance import standard_fees_by_class
    y = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if not y:
        return {}
    heads, classes = standard_fees_by_class(db, y.id)
    lo, hi = db.execute(select(func.min(FeeInvoice.net_amount), func.max(FeeInvoice.net_amount))
                        .where(FeeInvoice.title.ilike("Transport%"), FeeInvoice.academic_year_id == y.id, FeeInvoice.is_archived.is_(False))).one()
    return {"year": y.name, "heads": heads,
            "classes": [{"grade": c["grade"], "amounts": c["per_student"], "total": c["per_student_total"]} for c in classes],
            "transport": {"min": float(lo), "max": float(hi)} if lo is not None else None}


@public.get("/site")
def site(db: Session = Depends(get_db)):
    sp = db.scalar(select(SchoolProfile))
    today = date.today()
    return {"school": to_dict(sp, exclude={"udise_code"}) if sp else {},
            "notices": [to_dict(n, exclude={"read_by", "audience_roles", "grade_ids", "section_ids", "published_by"})
                        for n in db.scalars(select(SchoolNotice).where(SchoolNotice.is_public.is_(True), SchoolNotice.is_archived.is_(False))
                                            .order_by(SchoolNotice.id.desc()).limit(10))],
            "events": [to_dict(e) for e in db.scalars(select(CalendarEvent).where(CalendarEvent.is_public.is_(True), CalendarEvent.end_date >= today,
                                                                                    CalendarEvent.is_archived.is_(False)).order_by(CalendarEvent.start_date).limit(10))],
            "holidays": [{"id": e.id, "title": e.title, "start_date": e.start_date.isoformat(), "end_date": e.end_date.isoformat() if e.end_date else None}
                         for e in db.scalars(select(CalendarEvent).where(CalendarEvent.is_public.is_(True), CalendarEvent.kind == "holiday",
                                                                          CalendarEvent.is_archived.is_(False)).order_by(CalendarEvent.start_date))],
            "fees": _public_fees(db),
            "iit": _iit.public_view(db),
            "gallery": _x.public_gallery(db),
            "achievements": _x.public_achievements(db),
            "grades": [{"id": g.id, "name": g.name} for g in db.scalars(select(Grade).where(Grade.is_archived.is_(False)).order_by(Grade.order))],
            "stats": {"students": db.scalar(select(func.count()).select_from(Student).where(Student.status == "active")),
                      "teachers": db.scalar(select(func.count()).select_from(Staff).where(Staff.staff_type == "teaching", Staff.employment_status == "active")),
                      "buses": db.scalar(select(func.count()).select_from(Vehicle))}}



@public.get("/routes")
def public_routes(db: Session = Depends(get_db)):
    """Bus routes for the website: route names, stops and times only (no vehicles, crew or students)."""
    from ..models.operations import TransportRoute

    def t(v):
        return v.strftime("%H:%M") if v else None

    out = []
    for r in db.scalars(select(TransportRoute).where(TransportRoute.status == "active", TransportRoute.is_archived.is_(False))):
        out.append({"route_number": r.route_number, "name": r.name, "start_location": r.start_location,
                    "morning_start": t(r.morning_start), "evening_start": t(r.evening_start),
                    "stops": [{"name": rs.stop.name, "pickup_time": t(rs.pickup_time), "drop_time": t(rs.drop_time)}
                              for rs in r.stops if rs.stop and not rs.is_archived]})
    out.sort(key=lambda x: (int(x["route_number"]) if str(x["route_number"]).isdigit() else 10**6, x["route_number"]))
    return out

from . import extras as _x  # noqa: E402
from . import iit as _iit  # noqa: E402

gallery = crud_router(GalleryItem, "/api/website/gallery", "website", search=["title", "album", "caption"],
                      serializer=_x.gallery_ser, after_change=_x.gallery_after)


@public.get("/verify/{kind}/{code}/{sig}", summary="Check a scanned ID card: name, class or role, and whether it is valid")
def verify_id(kind: str, code: str, sig: str, db: Session = Depends(get_db)):
    return _x.verify_card(db, kind, code, sig)


class EnquiryIn(BaseModel):
    kind: str = Field(default="application", pattern=r"^(enquiry|application)$")
    student_name: str = Field(min_length=2, max_length=200)
    dob: date | None = None
    gender: str = ""
    grade_applied_id: int | None = None
    guardian_name: str = Field(min_length=2, max_length=200)
    guardian_phone: str = Field(pattern=r"^[6-9]\d{9}$")
    guardian_email: str = ""
    address: str = ""
    previous_school: str = ""
    message: str = Field(default="", max_length=2000)
    website: str = ""  # honeypot – must stay empty


@public.post("/admissions", status_code=201, summary="Online admission enquiry / application")
def apply(body: EnquiryIn, request: Request, db: Session = Depends(get_db)):
    from ..deps import client_ip
    if body.website:
        raise HTTPException(400, "Rejected")
    if not limiter.check(f"apply:{client_ip(request)}", 5, 600):
        raise HTTPException(429, "Too many submissions. Please call the school office.")
    y = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    a = AdmissionApplication(**body.model_dump(exclude={"website"}), academic_year_id=y.id if y else None,
                             status="submitted")
    a.application_no = next_number(db, AdmissionApplication, AdmissionApplication.application_no, f"APP{date.today().year}-", 4)
    db.add(a)
    db.flush()
    # Lands in Admissions > Applications; the office and headmaster get a portal notification.
    from ..services.gps import staff_with_roles
    from ..services.notify import notify as _notify
    _notify(db, staff_with_roles(db, ["super_admin", "receptionist", "principal"]),
            f"New admission {body.kind}: {body.student_name[:60]}", f"Parent {body.guardian_name[:60]}, {body.guardian_phone}. {a.application_no}",
            "admissions", link="/admissions/applications", channels=())
    db.commit()
    return {"ok": True, "application_no": a.application_no,
            "message": "Thank you. Keep this application number. You can check the status with it and your phone number."}


class StatusIn(BaseModel):
    application_no: str
    guardian_phone: str


@public.post("/admissions/status", summary="Check application status (application number + registered phone)")
def app_status(body: StatusIn, request: Request, db: Session = Depends(get_db)):
    from ..deps import client_ip
    if not limiter.check(f"status:{client_ip(request)}", 10):
        raise HTTPException(429, "Too many attempts")
    a = db.scalar(select(AdmissionApplication).where(AdmissionApplication.application_no == body.application_no.strip().upper(),
                                                     AdmissionApplication.guardian_phone == body.guardian_phone.strip()))
    if not a:
        raise HTTPException(404, "No application matches these details")
    labels = {"submitted": "Received", "under_review": "Under review", "test_scheduled": "Admission test scheduled",
              "approved": "Approved — please visit the office to complete admission", "rejected": "Not approved",
              "waitlisted": "Waiting list", "admitted": "Admitted"}
    return {"application_no": a.application_no, "student_name": a.student_name, "status": a.status, "label": labels.get(a.status, a.status),
            "test_date": a.test_date.isoformat() if a.test_date else None}


# ───────────── Live staff meetings (video) ─────────────
# Only the admin starts a meeting; every signed-in staff member and leader can join; parents and students never see it.
# The call itself runs on Jitsi Meet (free, no account for the school): the portal only hands out an unguessable room link.
meetings = APIRouter(prefix="/api/meetings", tags=["communication"])
MEETING_KEY = "staff_meeting"
NOT_STAFF = {"parent", "student"}


def _meeting_eligible(p: Principal) -> bool:
    return any(r not in NOT_STAFF for r in p.roles)


def _meeting_row(db: Session) -> SystemSetting | None:
    return db.scalar(select(SystemSetting).where(SystemSetting.key == MEETING_KEY))


def _meeting_out(m: dict | None, p: Principal) -> dict:
    live = bool(m and m.get("active"))
    out = {"live": live, "can_start": "super_admin" in p.roles}
    if live:
        out.update({k: m.get(k) for k in ("title", "started_at", "started_by")})
        out["join_url"] = f"https://meet.jit.si/{m['room']}"
    return out


@meetings.get("/current", summary="The staff meeting running now, if any")
def current_meeting(db: Session = Depends(get_db), p: Principal = Depends(current)):
    if not _meeting_eligible(p):
        raise HTTPException(403, "Staff meetings are for school staff only")
    row = _meeting_row(db)
    return _meeting_out(row.value if row and isinstance(row.value, dict) else None, p)


class MeetingIn(BaseModel):
    title: str = Field(default="Staff meeting", min_length=2, max_length=120)


@meetings.post("/start", summary="Start a staff meeting (admin only)")
def start_meeting(body: MeetingIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if "super_admin" not in p.roles:
        raise HTTPException(403, "Only the admin can start a staff meeting")
    import secrets
    row = _meeting_row(db)
    if row and isinstance(row.value, dict) and row.value.get("active"):
        raise HTTPException(409, "A meeting is already running. End it before starting another.")
    m = {"active": True, "title": body.title.strip(), "room": "MargadarsiStaff" + secrets.token_hex(10),
         "started_at": datetime.now(timezone.utc).isoformat(), "started_by": p.user.full_name}
    if row:
        row.value = m
    else:
        db.add(SystemSetting(key=MEETING_KEY, value=m, description="Live staff meeting (video)"))
    # Tell every staff member with a login, in the portal only.
    staff_ids = [u for u in db.scalars(select(Staff.user_id).where(Staff.is_archived.is_(False), Staff.user_id.is_not(None))) if u != p.id]
    from ..models import Role, UserRoleAssignment
    leaders = set(db.scalars(select(UserRoleAssignment.user_id).join(Role).join(User, User.id == UserRoleAssignment.user_id)
                             .where(Role.code.in_(["chairman", "director", "principal"]), User.status == "active")))
    notify(db, sorted(set(staff_ids) | leaders - {p.id}), f"Meeting live: {m['title']}", "The admin has started a staff meeting. Open the portal and tap Join.",
           "meeting", link="/meeting", channels=(), loop=getattr(request.app.state, "loop", None))
    audit(db, p, "start_meeting", "system_settings", MEETING_KEY, after={"title": m["title"]}, request=request)
    db.commit()
    return _meeting_out(m, p)


@meetings.post("/end", summary="End the staff meeting (admin only)")
def end_meeting(request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if "super_admin" not in p.roles:
        raise HTTPException(403, "Only the admin can end a staff meeting")
    row = _meeting_row(db)
    if row and isinstance(row.value, dict) and row.value.get("active"):
        row.value = {**row.value, "active": False, "ended_at": datetime.now(timezone.utc).isoformat()}
        audit(db, p, "end_meeting", "system_settings", MEETING_KEY, request=request)
        db.commit()
    return {"live": False, "can_start": True}

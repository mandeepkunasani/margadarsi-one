"""Generic, audited CRUD router factory.

Each resource gets: list (search, filters, sort, pagination, archived toggle), get, create, update,
archive (soft delete with confirmation on the client), restore, history (audit trail) and CSV/Excel export.
Pydantic schemas are generated from the SQLAlchemy columns so every field is validated and documented.
"""
import csv
import io
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, create_model
from sqlalchemy import JSON, Boolean, Date, DateTime, Float, Integer, Numeric, String, Text, Time, func, inspect, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .deps import Principal, audit, require, to_dict
from .models import AuditLog

AUTO = {"id", "created_at", "updated_at", "is_archived"}


def _py_type(col) -> Any:
    t = col.type
    if isinstance(t, Boolean):
        return bool
    if isinstance(t, Integer):
        return int
    if isinstance(t, Numeric) and not isinstance(t, Float):
        return Decimal
    if isinstance(t, Float):
        return float
    if isinstance(t, DateTime):
        return datetime
    if isinstance(t, Date):
        return date
    if isinstance(t, Time):
        return time
    if isinstance(t, JSON):
        return Any
    return str


def schemas_for(model, exclude: set[str] = frozenset()):
    fields_create, fields_update = {}, {}
    for col in inspect(model).columns:
        if col.key in AUTO or col.key in exclude:
            continue
        pt = _py_type(col)
        has_default = col.default is not None or col.nullable
        if has_default:
            fields_create[col.key] = (Optional[pt], None)
        else:
            fields_create[col.key] = (pt, ...)
        fields_update[col.key] = (Optional[pt], None)
    cfg = ConfigDict(extra="forbid")
    Create = create_model(f"{model.__name__}Create", __config__=cfg, **fields_create)
    Update = create_model(f"{model.__name__}Update", __config__=cfg, **fields_update)
    return Create, Update


def crud_router(model, prefix: str, module: str, *, search: list[str] = (), tag: str | None = None,
                exclude_write: set[str] = frozenset(), hidden_fields: set[str] = frozenset(),
                default_sort: str = "-id", serializer: Callable | None = None,
                before_save: Callable | None = None, scope: Callable | None = None,
                after_change: Callable | None = None, extra_filters: dict[str, Callable] | None = None,
                read_perm: str | None = None, write_perm: str | None = None) -> APIRouter:
    """
    module      – permission module, e.g. 'students' → students:read / students:write
    scope       – fn(db, principal, stmt) -> stmt for row-level filtering
    before_save – fn(db, principal, obj, data, is_new) for extra validation
    after_change – fn(db, obj) run after a create, update, archive or restore, before commit
    """
    router = APIRouter(prefix=prefix, tags=[tag or module])
    Create, Update = schemas_for(model, exclude_write)
    rp, wp = read_perm or f"{module}:read", write_perm or f"{module}:write"
    name = model.__tablename__
    cols = {c.key: c for c in inspect(model).columns}

    def ser(db, obj):
        d = to_dict(obj, exclude=hidden_fields)
        if serializer:
            d.update(serializer(db, obj) or {})
        return d

    def base_stmt(db, p, include_archived: bool):
        stmt = select(model)
        if not include_archived:
            stmt = stmt.where(model.is_archived.is_(False))
        if scope:
            stmt = scope(db, p, stmt)
        return stmt

    def related_conds(like: str) -> list:
        """Search also by the people a row belongs to: a student's name or admission number, a staff member's name or
        employee ID, a parent's name or phone, a bus code — so a name typed in any search box finds their records."""
        from .models import Guardian, Staff, Student, Subject, Vehicle
        out = []
        for col in ("student_id",):
            if col in cols:
                out.append(getattr(model, col).in_(select(Student.id).where(or_(
                    func.lower(Student.first_name).like(like), func.lower(Student.last_name).like(like),
                    func.lower(Student.admission_number).like(like), func.lower(Student.student_code).like(like)))))
        for col in ("staff_id", "absent_staff_id", "substitute_staff_id", "driver_id", "attendant_id"):
            if col in cols:
                out.append(getattr(model, col).in_(select(Staff.id).where(or_(
                    func.lower(Staff.first_name).like(like), func.lower(Staff.last_name).like(like), func.lower(Staff.employee_id).like(like)))))
        if "guardian_id" in cols:
            out.append(model.guardian_id.in_(select(Guardian.id).where(or_(func.lower(Guardian.full_name).like(like), Guardian.phone.like(like)))))
        if "vehicle_id" in cols:
            out.append(model.vehicle_id.in_(select(Vehicle.id).where(or_(func.lower(Vehicle.bus_code).like(like),
                                                                           func.lower(Vehicle.registration_number).like(like)))))
        if "subject_id" in cols:
            out.append(model.subject_id.in_(select(Subject.id).where(func.lower(Subject.name).like(like))))
        return out

    def apply_filters(stmt, request: Request, q: str | None):
        if q and q.strip():
            # every word typed must match some field, so "Gopi Tummala" finds first name Gopi + last name Tummala
            for word in q.split()[:6]:
                like = f"%{word.lower()}%"
                conds = [func.lower(getattr(model, f)).like(like) for f in search] + related_conds(like)
                if conds:
                    stmt = stmt.where(or_(*conds))
        for key, val in request.query_params.items():
            if key == "academic_year_id" and val == "current" and key in cols:
                from .models import AcademicYear
                stmt = stmt.where(getattr(model, key) == select(AcademicYear.id).where(AcademicYear.is_current.is_(True)).limit(1).scalar_subquery())
            elif key in cols and val != "":
                col = cols[key]
                pt = _py_type(col)
                try:
                    if pt is bool:
                        v = val.lower() in ("1", "true", "yes")
                    elif pt is int:
                        v = int(val)
                    elif pt is date:
                        v = date.fromisoformat(val)
                    else:
                        v = val
                except ValueError:
                    raise HTTPException(422, f"Invalid filter value for {key}")
                stmt = stmt.where(getattr(model, key) == v)
            elif extra_filters and key in extra_filters and val != "":
                stmt = extra_filters[key](stmt, val)
            elif key.endswith("__gte") and key[:-5] in cols:
                stmt = stmt.where(getattr(model, key[:-5]) >= val)
            elif key.endswith("__lte") and key[:-5] in cols:
                stmt = stmt.where(getattr(model, key[:-5]) <= val)
        return stmt

    def apply_sort(stmt, sort: str):
        desc = sort.startswith("-")
        key = sort.lstrip("-")
        if key not in cols:
            key = "id"
        col = getattr(model, key)
        order = [col.desc() if desc else col.asc()]
        if key != "id":  # same date or value: newest record first, so fresh entries show on page one
            order.append(model.id.desc() if desc else model.id.asc())
        return stmt.order_by(*order)

    @router.get("", summary=f"List {name}")
    def list_items(request: Request, q: str | None = None, page: int = Query(1, ge=1),
                   page_size: int = Query(25, ge=1, le=2000), sort: str = default_sort,
                   include_archived: bool = False, db: Session = Depends(get_db), p: Principal = Depends(require(rp))):
        stmt = apply_filters(base_stmt(db, p, include_archived), request, q)
        total = db.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = db.scalars(apply_sort(stmt, sort).offset((page - 1) * page_size).limit(page_size)).all()
        return {"items": [ser(db, r) for r in rows], "total": total, "page": page, "page_size": page_size}

    @router.get("/export", summary=f"Export {name} as CSV or Excel")
    def export(request: Request, q: str | None = None, fmt: str = "csv", include_archived: bool = False,
               db: Session = Depends(get_db), p: Principal = Depends(require(rp))):
        stmt = apply_sort(apply_filters(base_stmt(db, p, include_archived), request, q), default_sort)
        rows = [ser(db, r) for r in db.scalars(stmt.limit(20000))]
        headers = list(rows[0].keys()) if rows else [c for c in cols if c not in hidden_fields]
        audit(db, p, "export", name, None, after={"rows": len(rows), "fmt": fmt}, request=request)
        db.commit()
        return export_rows(rows, headers, name, fmt)

    @router.get("/{item_id}", summary=f"Get one {name}")
    def get_item(item_id: int, db: Session = Depends(get_db), p: Principal = Depends(require(rp))):
        obj = db.scalar(base_stmt(db, p, True).where(model.id == item_id))
        if not obj:
            raise HTTPException(404, "Not found")
        return ser(db, obj)

    @router.get("/{item_id}/history", summary=f"Change history of a {name} record")
    def history(item_id: int, db: Session = Depends(get_db), p: Principal = Depends(require(rp))):
        if not db.scalar(base_stmt(db, p, True).where(model.id == item_id)):
            raise HTTPException(404, "Not found")
        logs = db.scalars(select(AuditLog).where(AuditLog.entity == name, AuditLog.entity_id == str(item_id))
                          .order_by(AuditLog.id.desc()).limit(200))
        return [to_dict(x) for x in logs]

    def save(db, p, obj, data: dict, is_new: bool, request: Request, reason: str = ""):
        before = None if is_new else ser(db, obj)
        for k, v in data.items():
            col = cols.get(k)
            if v is None and col is not None and not col.nullable:
                # A cleared field on a required column: fall back to its default ("" / 0 / False) instead of failing
                default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                if default is None:
                    raise HTTPException(422, f"{k.replace('_', ' ').capitalize()} is required")
                v = default
            setattr(obj, k, v)
        if is_new:
            db.add(obj)
        if before_save:
            before_save(db, p, obj, data, is_new)
        try:
            db.flush()
        except IntegrityError as e:
            db.rollback()
            msg = str(e.orig).lower()
            if "unique" in msg or "duplicate" in msg:
                raise HTTPException(409, "A record with the same unique value already exists")
            raise HTTPException(422, "Related record not found or constraint violated")
        if after_change:
            after_change(db, obj)
        audit(db, p, "create" if is_new else "update", name, obj.id, before=before, after=ser(db, obj),
              reason=reason, request=request)
        db.commit()
        db.refresh(obj)
        return ser(db, obj)

    @router.post("", status_code=201, summary=f"Create {name}")
    def create(payload: Create, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require(wp))):  # type: ignore[valid-type]
        data = {k: v for k, v in payload.model_dump().items() if v is not None}
        return save(db, p, model(), data, True, request)

    @router.patch("/{item_id}", summary=f"Update {name}")
    def update(item_id: int, payload: Update, request: Request, reason: str = "",  # type: ignore[valid-type]
               db: Session = Depends(get_db), p: Principal = Depends(require(wp))):
        obj = db.scalar(base_stmt(db, p, True).where(model.id == item_id))
        if not obj:
            raise HTTPException(404, "Not found")
        data = payload.model_dump(exclude_unset=True)
        return save(db, p, obj, data, False, request, reason)

    @router.delete("/{item_id}", summary=f"Archive {name} (soft delete, kept for records)")
    def archive(item_id: int, request: Request, reason: str = "", db: Session = Depends(get_db),
                p: Principal = Depends(require(wp))):
        obj = db.scalar(base_stmt(db, p, True).where(model.id == item_id))
        if not obj:
            raise HTTPException(404, "Not found")
        obj.is_archived = True
        if after_change:
            db.flush()
            after_change(db, obj)
        audit(db, p, "archive", name, obj.id, reason=reason, request=request)
        db.commit()
        return {"ok": True, "archived": item_id}

    @router.post("/{item_id}/restore", summary=f"Restore archived {name}")
    def restore(item_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require(wp))):
        obj = db.scalar(base_stmt(db, p, True).where(model.id == item_id))
        if not obj:
            raise HTTPException(404, "Not found")
        obj.is_archived = False
        if after_change:
            db.flush()
            after_change(db, obj)
        audit(db, p, "restore", name, obj.id, request=request)
        db.commit()
        return {"ok": True}

    return router


def export_rows(rows: list[dict], headers: list[str], name: str, fmt: str = "csv") -> StreamingResponse:
    if fmt == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = name[:30]
        ws.append(headers)
        for r in rows:
            ws.append([_cell(r.get(h)) for h in headers])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                 headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
    if fmt == "pdf":
        from .services.pdf import table_pdf
        buf = table_pdf(name.replace("_", " ").title(), headers, [[_cell(r.get(h)) for h in headers] for r in rows])
        return StreamingResponse(buf, media_type="application/pdf",
                                 headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    sio = io.StringIO()
    w = csv.writer(sio)
    w.writerow(headers)
    for r in rows:
        w.writerow([_cell(r.get(h)) for h in headers])
    return StreamingResponse(iter([sio.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


def _cell(v):
    if isinstance(v, (list, dict)):
        import json
        return json.dumps(v, ensure_ascii=False)
    return v

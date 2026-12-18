"""The app's own daily database copy. Every table is written as gzip-compressed JSON lines into the db_backups table,
the newest 7 copies are kept, and the admin can download any copy to keep it somewhere else.
scripts/restore_backup.py loads a downloaded copy into an empty database."""
import base64
import gzip
import io
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db import Base

KEEP = 7
SKIP = {"db_backups", "spatial_ref_sys", "alembic_version"}
IST = timezone(timedelta(hours=5, minutes=30))


def _enc(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"$b64": base64.b64encode(bytes(v)).decode()}
    return str(v)


def make_backup(db: Session, kind: str = "nightly", user_id: int | None = None):
    from ..models import DbBackup
    buf = io.BytesIO()
    tables = rows = 0
    conn = db.connection()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6) as gz:
        gz.write((json.dumps({"$format": "margadarsi-one-backup", "version": 1,
                              "taken_at": datetime.now(timezone.utc).isoformat()}) + "\n").encode())
        for t in Base.metadata.sorted_tables:
            if t.name in SKIP:
                continue
            tables += 1
            cols = [c.name for c in t.columns]
            gz.write((json.dumps({"$table": t.name, "columns": cols}) + "\n").encode())
            res = conn.execution_options(stream_results=True).execute(t.select())
            for chunk in res.partitions(2000):
                for r in chunk:
                    gz.write((json.dumps(list(r), default=_enc, separators=(",", ":")) + "\n").encode())
                    rows += 1
    data = buf.getvalue()
    now = datetime.now(timezone.utc)
    b = DbBackup(taken_at=now, for_date=now.astimezone(IST).date(), kind=kind, tables=tables, rows=rows,
                 size_bytes=len(data), data=data, taken_by=user_id)
    db.add(b)
    db.flush()
    keep = list(db.scalars(select(DbBackup.id).order_by(DbBackup.taken_at.desc()).limit(KEEP)))
    db.execute(delete(DbBackup).where(DbBackup.id.not_in(keep)))
    db.commit()
    return b


def nightly_due(db: Session) -> bool:
    """True once a day, the first time the app is awake after 1 AM India time."""
    from ..models import DbBackup
    now = datetime.now(IST)
    if now.hour < 1:
        return False
    return db.scalar(select(DbBackup.id).where(DbBackup.for_date == now.date(), DbBackup.kind == "nightly")) is None

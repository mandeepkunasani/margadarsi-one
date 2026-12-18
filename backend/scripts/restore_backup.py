"""Load a copy downloaded from Admin → Database copies into an EMPTY database that already has the app's tables.

    DATABASE_URL=postgresql://…/margadarsi_restore alembic upgrade head
    DATABASE_URL=postgresql://…/margadarsi_restore python3 scripts/restore_backup.py margadarsi-one-2026-12-18-0100.jsonl.gz

It refuses to run if the target already has users, so it can't overwrite the live school by mistake."""
import base64
from datetime import date, datetime, time
import gzip
import json
import os
import sys

from sqlalchemy import MetaData, create_engine, func, select, text


def dec(v, col=None):
    if isinstance(v, dict) and "$b64" in v:
        return base64.b64decode(v["$b64"])
    if isinstance(v, str) and col is not None:
        try:
            py = col.type.python_type
        except NotImplementedError:
            py = None
        if py is datetime:
            return datetime.fromisoformat(v)
        if py is date:
            return date.fromisoformat(v)
        if py is time:
            return time.fromisoformat(v)
    return v


def main(path: str):
    eng = create_engine(os.environ["DATABASE_URL"])
    md = MetaData()
    md.reflect(eng)
    with eng.begin() as c:
        if c.scalar(select(func.count()).select_from(md.tables["users"])):
            sys.exit("The target database already has users. Restore only into an empty database.")
        if eng.dialect.name == "postgresql":
            c.execute(text("SET session_replication_role = replica"))  # load in any order
        table, cols, batch, n = None, [], [], 0

        def flush():
            nonlocal batch
            if table is not None and batch:
                c.execute(table.insert(), batch)
            batch = []
        with gzip.open(path, "rt") as f:
            for line in f:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    if "$table" in obj:
                        flush()
                        table, cols = md.tables.get(obj["$table"]), obj["columns"]
                    continue
                if table is None:
                    continue
                batch.append({k: dec(v, table.c[k]) for k, v in zip(cols, obj) if k in table.c})
                n += 1
                if len(batch) >= 2000:
                    flush()
        flush()
        if eng.dialect.name == "postgresql":
            for t in md.sorted_tables:
                if "id" in t.c:
                    c.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}', 'id'), COALESCE(MAX(id), 1)) FROM {t.name}"))
    print(f"Restored {n} rows.")


if __name__ == "__main__":
    main(sys.argv[1])

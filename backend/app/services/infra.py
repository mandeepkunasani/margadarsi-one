"""Cache (Redis or in-process), rate limiting, realtime hub, file storage, numbering."""
import asyncio
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings


# ── cache for latest vehicle positions ──
class Cache:
    def __init__(self):
        self._mem: dict[str, str] = {}
        self._r = None
        if settings.REDIS_URL:
            try:
                import redis
                self._r = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_timeout=2)
                self._r.ping()
            except Exception:
                self._r = None

    @property
    def backend(self) -> str:
        return "redis" if self._r else "memory"

    def set_json(self, key: str, value: dict):
        s = json.dumps(value)
        if self._r:
            self._r.set(key, s)
        else:
            self._mem[key] = s

    def get_json(self, key: str) -> dict | None:
        s = self._r.get(key) if self._r else self._mem.get(key)
        return json.loads(s) if s else None

    def delete(self, key: str):
        if self._r:
            self._r.delete(key)
        else:
            self._mem.pop(key, None)


cache = Cache()


# ── rate limiting (sliding window, per key) ──
class RateLimiter:
    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def reset(self):
        self.hits.clear()


limiter = RateLimiter()


# ── realtime hub (WebSocket fan-out with per-connection filters) ──
class Hub:
    def __init__(self):
        self.conns: dict[int, tuple] = {}  # id -> (websocket, filter_fn)
        self._n = 0

    def add(self, ws, allow) -> int:
        self._n += 1
        self.conns[self._n] = (ws, allow)
        return self._n

    def remove(self, cid: int):
        self.conns.pop(cid, None)

    async def publish(self, event: dict):
        dead = []
        for cid, (ws, allow) in list(self.conns.items()):
            try:
                if allow(event):
                    await ws.send_json(event)
            except Exception:
                dead.append(cid)
        for cid in dead:
            self.remove(cid)

    def publish_threadsafe(self, event: dict, loop: asyncio.AbstractEventLoop | None):
        if loop and loop.is_running():
            asyncio.run_coroutine_threadsafe(self.publish(event), loop)


hub = Hub()


# ── file storage (local disk; swap for S3-compatible storage in production) ──
SAFE = re.compile(r"[^A-Za-z0-9._-]+")
MAGIC = {".pdf": [b"%PDF"], ".png": [b"\x89PNG"], ".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"],
         ".webp": [b"RIFF"], ".docx": [b"PK"], ".xlsx": [b"PK"]}


async def save_upload(file: UploadFile, folder: str) -> tuple[str, str]:
    ext = Path(file.filename or "").suffix.lower()
    allowed = {e.strip() for e in settings.ALLOWED_UPLOAD_EXT.split(",")}
    if ext not in allowed:
        raise HTTPException(422, f"File type {ext or '(none)'} not allowed")
    data = await file.read()
    if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File larger than {settings.MAX_UPLOAD_MB} MB")
    if ext in MAGIC and not any(data.startswith(m) for m in MAGIC[ext]):
        raise HTTPException(422, "File content does not match its extension")
    # NOTE: plug a malware scanner (e.g. ClamAV) in here before production use.
    key = f"{folder}/{uuid.uuid4().hex}{ext}"
    path = Path(settings.STORAGE_DIR) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return key, SAFE.sub("_", file.filename or "file")[:200]


def sign_key(key: str, expires_in: int = 900) -> str:
    exp = int(time.time()) + expires_in
    sig = hmac.new(settings.SECRET_KEY.encode(), f"{key}:{exp}".encode(), hashlib.sha256).hexdigest()
    return f"/api/files/download?key={key}&exp={exp}&sig={sig}"


def verify_signed(key: str, exp: int, sig: str) -> Path:
    good = hmac.new(settings.SECRET_KEY.encode(), f"{key}:{exp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, sig) or exp < time.time():
        raise HTTPException(403, "Link expired or invalid")
    base = Path(settings.STORAGE_DIR).resolve()
    path = (base / key).resolve()
    if base not in path.parents or not path.exists():
        raise HTTPException(404, "File not found")
    return path


# ── document numbering ──
def next_number(db: Session, model, column, prefix: str, width: int = 5) -> str:
    count = db.scalar(select(func.count()).select_from(model)) or 0
    n = count + 1
    while True:
        candidate = f"{prefix}{n:0{width}d}"
        if not db.scalar(select(column).where(column == candidate)):
            return candidate
        n += 1


def ensure_storage():
    os.makedirs(settings.STORAGE_DIR, exist_ok=True)

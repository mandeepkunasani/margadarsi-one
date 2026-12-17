"""Password hashing, JWT tokens, TOTP (MFA), OTP codes, permission matching."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import settings

ALGO = "HS256"


# ── passwords ──
def hash_password(raw: str) -> str:
    return bcrypt.hashpw(raw.encode()[:72], bcrypt.gensalt(rounds=12 if settings.ENV == "production" else 8)).decode()


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(raw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def password_problems(raw: str) -> list[str]:
    problems = []
    if len(raw) < 8:
        problems.append("at least 8 characters")
    if not any(c.isdigit() for c in raw):
        problems.append("a digit")
    if not any(c.isalpha() for c in raw):
        problems.append("a letter")
    return problems


# ── tokens ──
def create_access_token(user_id: int, roles: list[str], token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "roles": roles, "tv": token_version, "type": "access",
               "iat": now, "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGO)


def create_refresh_token(user_id: int, token_version: int) -> tuple[str, str, datetime]:
    now = datetime.now(timezone.utc)
    jti = uuid.uuid4().hex
    exp = now + timedelta(days=settings.REFRESH_TOKEN_DAYS)
    token = jwt.encode({"sub": str(user_id), "jti": jti, "tv": token_version, "type": "refresh", "iat": now, "exp": exp},
                       settings.SECRET_KEY, algorithm=ALGO)
    return token, jti, exp


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGO])


# ── one-time codes ──
def new_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_secret(value: str) -> str:
    return hashlib.sha256((settings.SECRET_KEY + value).encode()).hexdigest()


def new_api_key() -> str:
    return "gps_" + secrets.token_urlsafe(32)


# ── TOTP (RFC 6238) for optional MFA ──
def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def totp(secret: str, at: float | None = None, step: int = 30) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    counter = int((at or time.time()) // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def verify_totp(secret: str, code: str) -> bool:
    now = time.time()
    return any(hmac.compare_digest(totp(secret, now + d * 30), code) for d in (-1, 0, 1))


# ── permissions ──
def has_permission(granted: set[str], needed: str) -> bool:
    """granted holds codes like 'students:read', 'fees:*', '*:read', '*'."""
    if "*" in granted or needed in granted:
        return True
    module, _, action = needed.partition(":")
    return f"{module}:*" in granted or f"*:{action}" in granted

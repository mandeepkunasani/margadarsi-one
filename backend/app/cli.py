"""Command line: python -m app.cli <command>

  init                         create tables (SQLite) + reference data (roles, grades LKG–10, fee categories, grading)
                               and, on an empty database, the five starting accounts listed below
  create-superadmin            add another Super Administrator (prompts for details)
"""
import getpass
import sys

from sqlalchemy import func, select

from .bootstrap import bootstrap
from .config import settings
from .db import Base, SessionLocal, engine
from .models import *  # noqa: F401,F403
from .models import Role, User, UserRoleAssignment
from .security import hash_password, password_problems

INITIAL_PASSWORD = "Margadarsi@2026"
INITIAL_ACCOUNTS = [  # username, email, full name, role
    ("admin", "admin@margadarsi.com", "Administrator", "super_admin"),
    ("chairman", "chairman@margadarsi.com", "Chairman", "chairman"),
    ("director", "director@margadarsi.com", "Director", "director"),
    ("headmaster", "headmaster@margadarsi.com", "Headmaster", "principal"),
    ("transport", "transport@margadarsi.com", "Transport Manager", "transport_manager"),
]


def _add_user(db, username, email, full_name, role, password):
    u = User(username=username, email=email, full_name=full_name, password_hash=hash_password(password), status="active",
             email_verified=True)
    db.add(u)
    db.flush()
    u.roles.append(UserRoleAssignment(user_id=u.id, role_id=db.scalar(select(Role.id).where(Role.code == role))))
    return u


def create_initial_accounts(db) -> bool:
    """Only on a brand-new database (no users yet)."""
    if db.scalar(select(func.count()).select_from(User)):
        return False
    for username, email, name, role in INITIAL_ACCOUNTS:
        _add_user(db, username, email, name, role, INITIAL_PASSWORD)
    db.commit()
    print("\nStarting accounts created (password for all: %s — change it after the first sign-in):" % INITIAL_PASSWORD)
    for username, email, name, _ in INITIAL_ACCOUNTS:
        print(f"   {name:<18} {email}")
    print()
    return True


def init():
    if settings.is_sqlite:
        Base.metadata.create_all(engine)  # PostgreSQL uses Alembic migrations: `alembic upgrade head`
    db = SessionLocal()
    bootstrap(db)
    create_initial_accounts(db)
    try:
        from .services.hires_2027 import run as hires_2027
        if (done := hires_2027(db)):
            print("One-time 2027-28 hires:", done)
    except Exception as e:  # never block start-up; it retries on the next start
        db.rollback()
        print("2027-28 hires setup skipped:", repr(e))
    try:
        from .services.setup_20261225b import run as setup_b
        if (done := setup_b(db)):
            print("One-time setup:", done)
    except Exception as e:
        db.rollback()
        print("IIT tests / expenses / library fee setup skipped:", repr(e))
    try:
        from .services.setup_20261225c import run as setup_c
        if (done := setup_c(db)):
            print("One-time setup:", done)
    except Exception as e:
        db.rollback()
        print("Class-wise online tests setup skipped:", repr(e))
    try:
        from .services.setup_20261226 import run as setup_d
        if (done := setup_d(db)):
            print("One-time setup:", done)
    except Exception as e:
        db.rollback()
        print("Balanced timetable setup skipped:", repr(e))
    try:
        from .services.setup_20261226b import run as setup_e
        if (done := setup_e(db)):
            print("One-time setup:", done)
    except Exception as e:
        db.rollback()
        print("Three teachers setup skipped:", repr(e))
    db.close()
    print("Database ready.")


def create_superadmin(username: str | None = None, password: str | None = None, full_name: str | None = None):
    db = SessionLocal()
    bootstrap(db)
    username = username or input("Username: ").strip().lower()
    full_name = full_name or input("Full name: ").strip()
    email = input("Email (optional): ").strip().lower() or None
    password = password or getpass.getpass("Password: ")
    if probs := password_problems(password):
        sys.exit("Password needs " + ", ".join(probs))
    if db.scalar(select(User).where(User.username == username)):
        sys.exit("Username exists")
    _add_user(db, username, email, full_name, "super_admin", password)
    db.commit()
    print(f"Super Administrator '{username}' created.")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "init":
        init()
    elif cmd == "create-superadmin":
        args = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
        create_superadmin(args.get("username"), args.get("password"), args.get("name"))
    else:
        print(__doc__)

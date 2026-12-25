import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["ENV"] = "test"
os.environ["STORAGE_DIR"] = f"{_tmp}/storage"
os.environ["REDIS_URL"] = ""
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-1234567890"

from datetime import date, time  # noqa: E402
from decimal import Decimal  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.bootstrap import bootstrap  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (AcademicYear, FeeCategory, FeeStructure, GPSDevice, Grade, Guardian, Role, RouteStop, Section, Staff,  # noqa: E402
                        Student, StudentGuardian, StudentTransportAssignment, Subject, TeacherAssignment, TransportRoute,
                        TransportStop, User, UserRoleAssignment, Vehicle, Geofence)
from app.security import hash_password, hash_secret  # noqa: E402
from app.services.infra import cache, limiter  # noqa: E402

PW = "Passw0rd!"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    bootstrap(db)
    db.close()
    limiter.reset()
    cache._mem.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


def make_user(db, username, role, *, status="active", phone=None, name=None):
    u = User(username=username, full_name=name or username.title(), password_hash=hash_password(PW), status=status, phone=phone)
    db.add(u)
    db.flush()
    if role:
        u.roles.append(UserRoleAssignment(user_id=u.id, role_id=db.scalar(select(Role.id).where(Role.code == role))))
    db.commit()
    return u


def login(client, username, password=PW):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def school(db):
    """A small but complete school: year, 2 sections, subjects, a teacher, 3 students, a verified parent of 2 kids,
    another parent, a bus with route/stops/device, fee structures."""
    y = AcademicYear(name="2026-27", start_date=date(2026, 6, 12), end_date=date(2027, 4, 23), is_current=True)
    db.add(y)
    db.flush()
    g9 = db.scalar(select(Grade).where(Grade.name == "Class 9"))
    g10 = db.scalar(select(Grade).where(Grade.name == "Class 10"))
    s9 = Section(grade_id=g9.id, academic_year_id=y.id, name="A")
    s10 = Section(grade_id=g10.id, academic_year_id=y.id, name="A")
    db.add_all([s9, s10])
    math = Subject(name="Mathematics", code="MAT", grade_ids=[g9.id, g10.id])
    sci = Subject(name="Science", code="SCI", grade_ids=[g9.id, g10.id])
    db.add_all([math, sci])
    db.flush()
    tu = make_user(db, "teacher", "teacher")
    t = Staff(user_id=tu.id, employee_id="E1", first_name="Lakshmi", staff_type="teaching")
    tu2 = make_user(db, "teacher2", "teacher")
    t2 = Staff(user_id=tu2.id, employee_id="E2", first_name="Ravi", staff_type="teaching")
    du = make_user(db, "driver", "driver")
    d = Staff(user_id=du.id, employee_id="D1", first_name="Suresh", staff_type="driver", phone="9000000101")
    au = make_user(db, "attendant", "attendant")
    a = Staff(user_id=au.id, employee_id="A1", first_name="Rani", staff_type="attendant")
    du2 = make_user(db, "driver2", "driver")
    d2 = Staff(user_id=du2.id, employee_id="D2", first_name="Other", staff_type="driver")
    db.add_all([t, t2, d, a, d2])
    db.flush()
    db.add(TeacherAssignment(staff_id=t.id, section_id=s10.id, subject_id=math.id))
    db.add(TeacherAssignment(staff_id=t.id, section_id=s10.id, is_class_teacher=True))
    db.add(TeacherAssignment(staff_id=t2.id, section_id=s9.id, subject_id=sci.id))
    st1 = Student(student_code="S1", admission_number="A001", first_name="Arjun", gender="Male", section_id=s10.id, academic_year_id=y.id, roll_number=1)
    st2 = Student(student_code="S2", admission_number="A002", first_name="Bhavya", gender="Female", section_id=s9.id, academic_year_id=y.id, roll_number=1)
    st3 = Student(student_code="S3", admission_number="A003", first_name="Charan", gender="Male", section_id=s10.id, academic_year_id=y.id, roll_number=2)
    db.add_all([st1, st2, st3])
    db.flush()
    pu = make_user(db, "9000000201", "parent", phone="9000000201")
    g1 = Guardian(user_id=pu.id, guardian_code="G-AAA111", full_name="Venkata", phone="9000000201")
    pu2 = make_user(db, "9000000202", "parent", phone="9000000202")
    g2 = Guardian(user_id=pu2.id, guardian_code="G-BBB222", full_name="Other Parent", phone="9000000202")
    g3 = Guardian(guardian_code="G-CCC333", full_name="Unregistered", phone="9000000203")
    db.add_all([g1, g2, g3])
    db.flush()
    db.add_all([StudentGuardian(student_id=st1.id, guardian_id=g1.id, verified=True, is_emergency_contact=True),
                StudentGuardian(student_id=st2.id, guardian_id=g1.id, verified=True),
                StudentGuardian(student_id=st3.id, guardian_id=g2.id, verified=True),
                StudentGuardian(student_id=st3.id, guardian_id=g3.id)])
    db.add(Geofence(name="School", kind="school", latitude=16.40, longitude=81.28, radius_m=150))
    stop1 = TransportStop(name="North", latitude=16.43, longitude=81.27)
    stop2 = TransportStop(name="Temple", latitude=16.42, longitude=81.276)
    stop3 = TransportStop(name="East", latitude=16.40, longitude=81.32)
    db.add_all([stop1, stop2, stop3])
    bus = Vehicle(bus_code="BUS-01", registration_number="AP16-1", capacity=40, driver_staff_id=d.id, attendant_staff_id=a.id)
    bus2 = Vehicle(bus_code="BUS-02", registration_number="AP16-2", capacity=40, driver_staff_id=d2.id)
    db.add_all([bus, bus2])
    db.flush()
    r1 = TransportRoute(route_number="R1", name="North", vehicle_id=bus.id)
    r2 = TransportRoute(route_number="R2", name="East", vehicle_id=bus2.id)
    db.add_all([r1, r2])
    db.flush()
    db.add_all([RouteStop(route_id=r1.id, stop_id=stop1.id, sequence=1, pickup_time=time(7, 50)),
                RouteStop(route_id=r1.id, stop_id=stop2.id, sequence=2, pickup_time=time(8, 0)),
                RouteStop(route_id=r2.id, stop_id=stop3.id, sequence=1)])
    db.add(StudentTransportAssignment(student_id=st1.id, route_id=r1.id, pickup_stop_id=stop1.id, drop_stop_id=stop1.id))
    db.add(StudentTransportAssignment(student_id=st3.id, route_id=r2.id, pickup_stop_id=stop3.id, drop_stop_id=stop3.id))
    db.add(GPSDevice(device_uid="DEV-1", vehicle_id=bus.id, api_key_hash=hash_secret("key-1")))
    cats = {c.code: c for c in db.scalars(select(FeeCategory))}
    for g in (g9, g10):
        db.add(FeeStructure(academic_year_id=y.id, grade_id=g.id, category_id=cats["TUITION"].id, amount=Decimal("10000")))
        db.add(FeeStructure(academic_year_id=y.id, grade_id=g.id, category_id=cats["TRANSPORT"].id, amount=Decimal("6000")))
    db.commit()
    for name, role in [("admin", "super_admin"), ("director", "director"), ("principal", "principal"), ("accounts", "accountant"),
                       ("admissions", "receptionist"), ("transport", "transport_manager"), ("librarian", "librarian"), ("hr", "hr"),
                       ("itadmin", "iit_admin")]:
        make_user(db, name, role)
    make_user(db, "student1", "student")
    st1.user_id = db.scalar(select(User.id).where(User.username == "student1"))
    db.commit()
    return {"year": y, "s9": s9, "s10": s10, "math": math, "sci": sci, "teacher": t, "teacher2": t2, "driver": d, "driver2": d2,
            "attendant": a, "st1": st1, "st2": st2, "st3": st3, "g1": g1, "g2": g2, "g3": g3, "bus": bus, "bus2": bus2, "r1": r1, "r2": r2,
            "stops": [stop1, stop2, stop3], "g9": g9, "g10": g10}

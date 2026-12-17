"""Reference data every installation needs (roles, grades LKG–10, fee categories, grading scale, school profile).
Safe to run repeatedly."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import FeeCategory, Grade, GradeScale, Role, SchoolProfile, SystemSetting
from .roles import ROLES

GRADES = ["LKG", "UKG"] + [f"Class {i}" for i in range(1, 11)]
FEE_CATEGORIES = [("Admission Fee", "ADMISSION"), ("Tuition Fee", "TUITION"), ("Term Fee", "TERM"), ("Examination Fee", "EXAM"),
                  ("Transport Fee", "TRANSPORT"), ("Library Fee", "LIBRARY"), ("Laboratory Fee", "LAB")]
# AP SSC-style grading bands; edit in Exams → Grading scale if the school uses different bands.
SCALE = [("A1", 91, 100, 10, "Outstanding"), ("A2", 81, 90.99, 9, "Excellent"), ("B1", 71, 80.99, 8, "Very good"),
         ("B2", 61, 70.99, 7, "Good"), ("C1", 51, 60.99, 6, "Above average"), ("C2", 41, 50.99, 5, "Average"),
         ("D1", 35, 40.99, 4, "Pass"), ("E", 0, 34.99, 0, "Needs improvement")]


def bootstrap(db: Session):
    for code, spec in ROLES.items():
        r = db.scalar(select(Role).where(Role.code == code))
        if not r:
            db.add(Role(code=code, name=spec["name"], permissions=spec["permissions"], is_system=True))
        elif r.is_system:  # add new default permissions after an upgrade; never remove ones the school customised
            missing = [x for x in spec["permissions"] if x not in (r.permissions or [])]
            if missing:
                r.permissions = list(r.permissions or []) + missing
    for i, g in enumerate(GRADES):
        if not db.scalar(select(Grade).where(Grade.name == g)):
            db.add(Grade(name=g, order=i))
    for name, code in FEE_CATEGORIES:
        if not db.scalar(select(FeeCategory).where(FeeCategory.code == code)):
            db.add(FeeCategory(name=name, code=code, is_refundable=code in ("LIBRARY", "LAB")))
    if not db.scalar(select(GradeScale)):
        for g, lo, hi, gp, rm in SCALE:
            db.add(GradeScale(grade=g, min_percent=lo, max_percent=hi, grade_point=gp, remark=rm))
    if not db.scalar(select(SchoolProfile)):
        db.add(SchoolProfile(name=settings.SCHOOL_NAME, village="Bantumilli", mandal="Bantumilli", district="Krishna",
                             state="Andhra Pradesh", pincode="521324", board="Andhra Pradesh State Board",
                             address="Bantumilli, Krishna District, Andhra Pradesh - 521324",
                             about="Margadarsi High School serves families of Bantumilli and nearby villages from LKG to Class 10 under the Andhra Pradesh State Board.",
                             facilities=["Spacious classrooms", "School transport with live GPS tracking", "Library", "Science laboratory",
                                         "Computer lab", "Playground"],
                             latitude=settings.SCHOOL_LAT, longitude=settings.SCHOOL_LNG))
    for key, val, desc in [("overspeed_kmph", 60, "Raise an alert above this speed"),
                           ("teacher_attendance_edit_days", 2, "Days teachers may edit past attendance"),
                           ("student_bus_tracking", True, "Allow students to see their assigned bus")]:
        if not db.scalar(select(SystemSetting).where(SystemSetting.key == key)):
            db.add(SystemSetting(key=key, value=val, description=desc))
    db.commit()

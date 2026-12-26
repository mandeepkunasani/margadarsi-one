"""One-time (26 Dec 2026): the balanced 2027-28 timetable.
• Two more Computer Teachers.
• Every period re-planned (OR-Tools): teachers of a subject share the periods equally, related subjects shared
  (IIT Physics/Chemistry ↔ Physical Science, IIT Chemistry ↔ Biology, IIT Maths ↔ Mathematics, Computer ↔ Coding),
  each teacher's periods spread evenly over the six days, no teacher or room in two places at once. Assembly unchanged.
• Teacher–class links rebuilt from the new timetable (old ones archived).
• A second class teacher for every class: the teacher with most periods there; each looks after half the class by roll number."""
import json
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from ..models import (PayrollItem, PayrollRun, Role, SalaryStructure, Section, Staff, SystemSetting, TeacherAssignment, TimetableEntry)

FLAG = "setup_20261226_balanced_timetable"
NEW = {-1: ("Lakshmi Prasanna", "Gadde", "Female", "8711000217", date(1996, 2, 11), "Bantumilli", "MCA"),
       -2: ("Mahesh Babu", "Kakani", "Male", "8711000218", date(1994, 8, 23), "Pedana", "B.Tech (CSE)")}


def run(db) -> str | None:
    if db.scalar(select(SystemSetting.id).where(SystemSetting.key == FLAG)):
        return None
    plan = json.loads((Path(__file__).parent / "data" / "timetable_2027_28.json").read_text())
    secs = {s.id for s in db.scalars(select(Section).where(Section.id.in_({e["s"] for e in plan})))}
    if not plan or len(secs) < 40:
        return None  # not the school's database (tests, empty)
    from ..routers.admin import _free_username, _new_login, staff_role_code
    from .fees import compute_payslip
    from .infra import next_number
    role_ids = {r.code: r.id for r in db.scalars(select(Role))}
    ids = {}
    for k, (first, last, gender, phone, dob, village, qual) in NEW.items():
        st = db.scalar(select(Staff).where(Staff.first_name == first, Staff.last_name == last))
        if not st:
            st = Staff(employee_id=next_number(db, Staff, Staff.employee_id, "EMP", 4), first_name=first, last_name=last, gender=gender, dob=dob,
                       phone=phone, address=village, designation="Computer Teacher", department="Academics", staff_type="teaching",
                       qualification=qual, joining_date=date(2027, 6, 1), employment_status="active")
            db.add(st)
            db.flush()
            db.add(SalaryStructure(staff_id=st.id, effective_from=date(2027, 6, 1), basic=Decimal(20000), allowances=[], deductions=[], is_active=True))
        if not st.user_id:
            u, _ = _new_login(db, _free_username(db, st.employee_id.lower()), st.full_name, staff_role_code(st), role_ids)
            st.user_id = u.id
        ids[k] = st.id
    db.flush()
    tid = lambda t: ids.get(t, t)
    # 1. timetable: same slots, new subject/teacher
    rows = {(e.section_id, e.day_of_week, e.period_id): e for e in db.scalars(select(TimetableEntry).where(
        TimetableEntry.section_id.in_(secs), TimetableEntry.is_archived.is_(False)))}
    changed = 0
    for x in plan:
        e = rows.get((x["s"], x["d"], x["p"]))
        t = tid(x["t"])
        if e is None:
            db.add(TimetableEntry(section_id=x["s"], day_of_week=x["d"], period_id=x["p"], subject_id=x["u"], staff_id=t, room=x["room"] or None))
            changed += 1
        elif (e.subject_id, e.staff_id) != (x["u"], t):
            e.subject_id, e.staff_id, e.room = x["u"], t, (x["room"] or e.room)
            changed += 1
    db.flush()
    # 2. teacher–class links from the timetable
    want = {(x["s"], x["u"], tid(x["t"])) for x in plan}
    have = {}
    for a in db.scalars(select(TeacherAssignment).where(TeacherAssignment.section_id.in_(secs), TeacherAssignment.is_archived.is_(False),
                                                        TeacherAssignment.subject_id.is_not(None))):
        if (a.section_id, a.subject_id, a.staff_id) in want and (a.section_id, a.subject_id, a.staff_id) not in have:
            have[(a.section_id, a.subject_id, a.staff_id)] = a
        elif not a.is_class_teacher:
            a.is_archived = True
    for k in want - set(have):
        db.add(TeacherAssignment(section_id=k[0], subject_id=k[1], staff_id=k[2], is_class_teacher=False))
    # 3. second class teacher: most periods in the class, at most one second-class-teacher role each
    per = defaultdict(Counter)
    for x in plan:
        per[x["s"]][tid(x["t"])] += 1
    taken = set()
    for sec in db.scalars(select(Section).where(Section.id.in_(secs)).order_by(Section.id)):
        taken.add(sec.class_teacher_id)
    second = 0
    for sec in db.scalars(select(Section).where(Section.id.in_(secs)).order_by(Section.id)):
        for t, _n in per[sec.id].most_common():
            if t != sec.class_teacher_id and t not in taken:
                sec.class_teacher2_id = t
                taken.add(t)
                second += 1
                break
    # 4. the two new teachers' salaries for payroll months already run (paid like everyone else's)
    for run_ in db.scalars(select(PayrollRun).where(PayrollRun.is_archived.is_(False), (PayrollRun.year * 100 + PayrollRun.month) >= 202706)):
        paid_on = db.scalar(select(PayrollItem.paid_on).where(PayrollItem.run_id == run_.id, PayrollItem.paid_on.is_not(None)).limit(1))
        for sid in ids.values():
            if db.scalar(select(PayrollItem.id).where(PayrollItem.run_id == run_.id, PayrollItem.staff_id == sid)):
                continue
            c = compute_payslip(db, db.get(Staff, sid), run_.year, run_.month, run_.working_days)
            if not c:
                continue
            status = "paid" if run_.status == "paid" else "pending"
            db.add(PayrollItem(run_id=run_.id, staff_id=sid, payment_status=status, paid_on=paid_on if status == "paid" else None, **c))
            run_.total_gross = Decimal(str(run_.total_gross or 0)) + c["gross"]
            run_.total_net = Decimal(str(run_.total_net or 0)) + c["net"]
    db.add(SystemSetting(key=FLAG, value={"periods_changed": changed, "second_class_teachers": second, "new_staff": list(ids.values())},
                         description="Balanced 2027-28 timetable, two class teachers per class (done)"))
    db.commit()
    return f"{changed} periods re-planned, {second} second class teachers"

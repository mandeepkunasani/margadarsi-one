"""One-time (26 Dec 2026): three more teachers for the subjects short of staff (English, PET, Pre-primary).
Each takes whole class-subjects from the busiest teachers of the same subject, only where it causes no clash,
until the subject's periods are shared equally. Where they teach a class whose second class teacher already had
two classes, they become that class's second class teacher."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from ..models import (PayrollItem, PayrollRun, Role, SalaryStructure, Section, Staff, SystemSetting, TeacherAssignment, TimetableEntry)

FLAG = "setup_20261226b_three_teachers"
NEW = [("School Assistant (English)", "Sowmya", "Ravuri", "Female", "8711000219", date(1995, 5, 14), "Machilipatnam", "M.A. English, B.Ed", 22000),
       ("Physical Education Teacher", "Naveen", "Yarlagadda", "Male", "8711000220", date(1993, 9, 2), "Gudivada", "B.P.Ed", 19000),
       ("Pre-primary Teacher", "Anusha", "Vemuri", "Female", "8711000221", date(1998, 1, 27), "Bantumilli", "B.A., Montessori Training", 12000)]
ASSEMBLY = 15


def _year2_sections(db):
    from ..models import AcademicYear
    yr = db.scalar(select(AcademicYear).where(AcademicYear.name.like("2027%")))
    return {s.id for s in db.scalars(select(Section).where(Section.academic_year_id == yr.id))} if yr else set()


def run(db) -> str | None:
    if db.scalar(select(SystemSetting.id).where(SystemSetting.key == FLAG)):
        return None
    if not db.scalar(select(SystemSetting.id).where(SystemSetting.key == "setup_20261226_balanced_timetable")):
        return None
    secs = _year2_sections(db)
    if len(secs) < 40:
        return None
    from ..routers.admin import _free_username, _new_login, staff_role_code
    from .fees import compute_payslip
    from .infra import next_number
    role_ids = {r.code: r.id for r in db.scalars(select(Role))}
    entries = list(db.scalars(select(TimetableEntry).where(TimetableEntry.section_id.in_(secs), TimetableEntry.is_archived.is_(False),
                                                           TimetableEntry.subject_id != ASSEMBLY, TimetableEntry.staff_id.is_not(None))))
    busy = defaultdict(set)
    for e in entries:
        busy[e.staff_id].add((e.day_of_week, e.period_id))
    report, new_ids = [], []
    for desig, first, last, gender, phone, dob, village, qual, basic in NEW:
        st = db.scalar(select(Staff).where(Staff.first_name == first, Staff.last_name == last))
        if not st:
            st = Staff(employee_id=next_number(db, Staff, Staff.employee_id, "EMP", 4), first_name=first, last_name=last, gender=gender, dob=dob,
                       phone=phone, address=village, designation=desig, department="Academics", staff_type="teaching",
                       qualification=qual, joining_date=date(2027, 6, 1), employment_status="active")
            db.add(st)
            db.flush()
            db.add(SalaryStructure(staff_id=st.id, effective_from=date(2027, 6, 1), basic=Decimal(basic), allowances=[], deductions=[], is_active=True))
        if not st.user_id:
            u, _ = _new_login(db, _free_username(db, st.employee_id.lower()), st.full_name, staff_role_code(st), role_ids)
            st.user_id = u.id
        new_ids.append(st.id)
        group = {s.id for s in db.scalars(select(Staff).where(Staff.designation == desig, Staff.employment_status == "active", Staff.id != st.id))}
        pairs = defaultdict(list)
        for e in entries:
            if e.staff_id in group:
                pairs[(e.section_id, e.subject_id, e.staff_id)].append(e)
        load = Counter({t: len(busy[t]) for t in group})
        target = round(sum(load.values()) / (len(group) + 1))
        mine, days = 0, Counter()
        moved = []
        while mine < target - 1:
            best = None
            for (sec, sub, t), es in pairs.items():
                slots = {(e.day_of_week, e.period_id) for e in es}
                if slots & busy[st.id] or load[t] - len(es) < target - 1 or mine + len(es) > target + 2:
                    continue
                spread = max((days + Counter(d for d, _ in slots)).values())
                key = (-load[t], spread, -len(es))
                if best is None or key < best[0]:
                    best = (key, (sec, sub, t), es, slots)
            if not best:
                break
            _, (sec, sub, t), es, slots = best
            for e in es:
                e.staff_id = st.id
            busy[t] -= slots
            busy[st.id] |= slots
            load[t] -= len(es)
            mine += len(es)
            days.update(d for d, _ in slots)
            moved.append((sec, sub, t))
            del pairs[(sec, sub, t)]
        for sec, sub, t in moved:
            for a in db.scalars(select(TeacherAssignment).where(TeacherAssignment.section_id == sec, TeacherAssignment.subject_id == sub,
                                                                TeacherAssignment.staff_id == t, TeacherAssignment.is_archived.is_(False))):
                if not a.is_class_teacher:
                    a.is_archived = True
            db.add(TeacherAssignment(section_id=sec, subject_id=sub, staff_id=st.id, is_class_teacher=False))
        # second class teacher where the current one already looks after two classes
        roles = Counter()
        for s in db.scalars(select(Section).where(Section.id.in_(secs))):
            roles[s.class_teacher_id] += 1
            roles[s.class_teacher2_id] += 1
        if not roles[st.id]:
            for sec_id in sorted({m[0] for m in moved}):
                s = db.get(Section, sec_id)
                if roles[s.class_teacher2_id] > 1:
                    roles[s.class_teacher2_id] -= 1
                    s.class_teacher2_id = st.id
                    break
        report.append(f"{st.full_name} {mine}")
    db.flush()
    for run_ in db.scalars(select(PayrollRun).where(PayrollRun.is_archived.is_(False), (PayrollRun.year * 100 + PayrollRun.month) >= 202706)):
        paid_on = db.scalar(select(PayrollItem.paid_on).where(PayrollItem.run_id == run_.id, PayrollItem.paid_on.is_not(None)).limit(1))
        for sid in new_ids:
            if db.scalar(select(PayrollItem.id).where(PayrollItem.run_id == run_.id, PayrollItem.staff_id == sid)):
                continue
            c = compute_payslip(db, db.get(Staff, sid), run_.year, run_.month, run_.working_days)
            if not c:
                continue
            status = "paid" if run_.status == "paid" else "pending"
            db.add(PayrollItem(run_id=run_.id, staff_id=sid, payment_status=status, paid_on=paid_on if status == "paid" else None, **c))
            run_.total_gross = Decimal(str(run_.total_gross or 0)) + c["gross"]
            run_.total_net = Decimal(str(run_.total_net or 0)) + c["net"]
    db.add(SystemSetting(key=FLAG, value={"new_staff": new_ids, "periods": report}, description="Three more teachers (English, PET, Pre-primary) (done)"))
    db.commit()
    return "; ".join(report)

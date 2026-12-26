from datetime import date, time, timedelta

from tests.conftest import login


def _monday(after: date) -> date:
    d = after
    while d.weekday() != 0:
        d += timedelta(days=1)
    return d


def test_earned_leave_once_and_pay_moves_to_substitute(client, school, db):
    from app.models import LeaveRequest, Period, SalaryStructure, SubstituteAssignment, TimetableEntry
    from app.services.fees import compute_payslip
    y = school["year"]; y.is_current = True
    t, t2, s10, math = school["teacher"], school["teacher2"], school["s10"], school["math"]
    ps = [Period(number=i, start_time=time(9 + i), end_time=time(9 + i, 45)) for i in range(1, 5)]
    db.add_all(ps); db.flush()
    for p in ps:
        db.add(TimetableEntry(section_id=s10.id, day_of_week=0, period_id=p.id, subject_id=math.id, staff_id=t.id))
    db.add(SalaryStructure(staff_id=t.id, effective_from=date(2000, 1, 1), basic=26000, allowances=[], deductions=[], is_active=True))
    db.add(SalaryStructure(staff_id=t2.id, effective_from=date(2000, 1, 1), basic=20000, allowances=[], deductions=[], is_active=True))
    db.commit()
    h = login(client, "teacher")
    mon = _monday(date(2031, 3, 1))
    # earned leave: one day, once a month
    assert client.post("/api/leave", headers=h, json={"leave_type": "earned", "from_date": str(mon), "to_date": str(mon + timedelta(days=1)), "reason": "family"}).status_code == 422
    assert client.post("/api/leave", headers=h, json={"leave_type": "earned", "from_date": str(mon + timedelta(days=8)), "to_date": str(mon + timedelta(days=8)), "reason": "family"}).status_code == 200
    assert client.post("/api/leave", headers=h, json={"leave_type": "earned", "from_date": str(mon), "to_date": str(mon), "reason": "again"}).status_code == 409
    # a casual leave on Monday; two of her four periods are covered by teacher2
    lr = client.post("/api/leave", headers=h, json={"leave_type": "casual", "from_date": str(mon), "to_date": str(mon), "reason": "fever"}).json()
    assert client.post(f"/api/leave/{lr['id']}/decide", headers=login(client, "admin"), json={"status": "approved"}).status_code == 200
    for p in ps[:2]:
        db.add(SubstituteAssignment(on_date=mon, period_id=p.id, section_id=s10.id, subject_id=math.id, absent_staff_id=t.id, substitute_staff_id=t2.id))
    db.commit()
    mine = compute_payslip(db, db.get(type(t), t.id), mon.year, mon.month, 26)
    other = compute_payslip(db, db.get(type(t2), t2.id), mon.year, mon.month, 26)
    cut = next(d for d in mine["deductions"] if d["name"].startswith("Leave beyond earned"))["amount"]
    got = next(a for a in other["allowances"] if a["name"].startswith("Substitution pay"))["amount"]
    assert cut == 500.0 and got == 500.0  # 26,000 ÷ 26 days ÷ 4 periods × 2 covered
    info = client.get(f"/api/leave/my-pay?month={mon:%Y-%m}", headers=h).json()
    assert info["earned_leave_used"] and info["cut"] == 500.0


def test_substitute_periods_show_in_the_timetable_of_that_week(client, school, db):
    from app.models import Period, SubstituteAssignment
    y = school["year"]; y.is_current = True
    p = Period(number=9, start_time=time(15), end_time=time(15, 45)); db.add(p); db.flush()
    d = _monday(date(2031, 5, 1)) + timedelta(days=2)
    db.add(SubstituteAssignment(on_date=d, period_id=p.id, section_id=school["s10"].id, subject_id=school["math"].id,
                                absent_staff_id=school["teacher"].id, substitute_staff_id=school["teacher2"].id))
    db.commit()
    g = client.get(f"/api/academics/timetable-grid?mine=true&week_of={d}", headers=login(client, "teacher2")).json()
    assert [x["kind"] for x in g["subs"]] == ["taking"] and g["subs"][0]["day_of_week"] == 2 and len(g["week"]) == 6
    other = client.get(f"/api/academics/timetable-grid?mine=true&week_of={d + timedelta(days=7)}", headers=login(client, "teacher2")).json()
    assert other["subs"] == []
    mine = client.get(f"/api/academics/timetable-grid?mine=true&week_of={d}", headers=login(client, "teacher")).json()
    assert mine["subs"][0]["kind"] == "covered"


def test_two_class_teachers_each_get_half(client, school, db):
    from datetime import date as _d
    from app.models import Section, Student
    s10 = db.get(Section, school["s10"].id)
    for i in range(3):
        db.add(Student(admission_number=f"H-{i}", student_code=f"SC-H{i}", first_name=f"Kid{i}", last_name="H", section_id=s10.id, academic_year_id=s10.academic_year_id,
                       status="active", roll_number=10 + i))
    db.commit()
    s10.class_teacher_id, s10.class_teacher2_id = school["teacher"].id, school["teacher2"].id
    db.commit()
    from app.deps import section_halves
    a, b = section_halves(db, s10.id)
    r1 = client.get(f"/api/attendance/register?section_id={s10.id}&on={_d.today()}", headers=login(client, "teacher")).json()["rows"]
    r2 = client.get(f"/api/attendance/register?section_id={s10.id}&on={_d.today()}", headers=login(client, "teacher2")).json()["rows"]
    assert {r["student_id"] for r in r1} == set(a) and {r["student_id"] for r in r2} == set(b) and not set(a) & set(b)
    bad = client.post("/api/attendance/mark", headers=login(client, "teacher2"), json={"section_id": s10.id, "date": str(_d.today()),
                                                                                        "records": [{"student_id": a[0], "status": "present"}]})
    assert bad.status_code == 422

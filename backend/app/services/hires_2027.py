"""One-time setup (Dec 2026): five admissions PROs, an Accounts Head (Revathi), three more watchmen, a nurse, an IIT Foundation
admin, a receptionist, an HR manager and three library assistants for 2027-28,
each with a login; this year's new admissions credited to the PROs with the Rs. 2,000 admission fee recorded as paid
(Rs. 1,000 PRO, Rs. 1,000 management); salaries for the payroll months already run. Runs once, guarded by a setting."""
import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from ..models import (AcademicYear, Payment, PayrollItem, PayrollRun, Role, SalaryStructure, Staff, Student, SystemSetting)

FLAG = "hires_2027_pros_accounts_watchmen"
JOIN_OFFICE = date(2027, 4, 1)
JOIN_GATE = date(2027, 6, 1)
PEOPLE = [  # first, last, gender, designation, department, joining, basic, phone, dob, village, qualification, weight
    ("Ravi Teja", "Bandaru", "Male", "Admissions PRO", "Admissions", JOIN_OFFICE, 25000, "8711000201", date(1994, 3, 11), "Bantumilli", "B.Com", 24),
    ("Swathi", "Kolli", "Female", "Admissions PRO", "Admissions", JOIN_OFFICE, 25000, "8711000202", date(1996, 7, 2), "Kruthivennu", "B.Sc", 21),
    ("Naveen", "Gorantla", "Male", "Admissions PRO", "Admissions", JOIN_OFFICE, 25000, "8711000203", date(1992, 11, 23), "Pedana", "MBA", 20),
    ("Lavanya", "Pinnamaneni", "Female", "Admissions PRO", "Admissions", JOIN_OFFICE, 25000, "8711000204", date(1997, 1, 15), "Machilipatnam", "B.A", 18),
    ("Srikanth", "Yarlagadda", "Male", "Admissions PRO", "Admissions", JOIN_OFFICE, 25000, "8711000205", date(1995, 5, 30), "Kaikaluru", "B.Com", 17),
    ("Revathi", "Kommineni", "Female", "Accounts Head", "Accounts", JOIN_OFFICE, 30000, "8711000206", date(1988, 9, 8), "Bantumilli", "M.Com, Tally", 0),
    ("Venkatesh", "Majji", "Male", "Watchman", "Administration", JOIN_GATE, 9000, "8711000207", date(1979, 4, 19), "Bantumilli", "", 0),
    ("Suryanarayana", "Kada", "Male", "Watchman", "Administration", JOIN_GATE, 9000, "8711000208", date(1975, 12, 1), "Pedana", "", 0),
    ("Ramesh", "Tirumalasetti", "Male", "Watchman", "Administration", JOIN_GATE, 9000, "8711000209", date(1982, 8, 27), "Kruthivennu", "", 0),
    ("Sravani", "Nekkanti", "Female", "School Nurse", "Health", JOIN_GATE, 18000, "8711000210", date(1995, 2, 14), "Bantumilli", "GNM Nursing", 0),
    ("Kiran Kumar", "Vallabhaneni", "Male", "IIT Foundation Admin", "IIT Foundation", JOIN_OFFICE, 28000, "8711000211", date(1989, 6, 5), "Machilipatnam", "M.Sc Physics", 0),
    ("Divya", "Atluri", "Female", "Receptionist", "Front Office", JOIN_GATE, 15000, "8711000212", date(1998, 10, 21), "Bantumilli", "B.A", 0),
    ("Prasanna", "Talluri", "Female", "HR Manager", "HR", JOIN_OFFICE, 25000, "8711000213", date(1990, 1, 9), "Gudivada", "MBA (HR)", 0),
    ("Sunitha", "Mandava", "Female", "Library Assistant", "Library", JOIN_GATE, 12000, "8711000214", date(1996, 4, 3), "Pedana", "B.Lib.I.Sc", 0),
    ("Rajesh", "Koneru", "Male", "Library Assistant", "Library", JOIN_GATE, 12000, "8711000215", date(1994, 9, 17), "Kruthivennu", "B.A, B.Lib", 0),
    ("Bhavani", "Chalasani", "Female", "Library Assistant", "Library", JOIN_GATE, 12000, "8711000216", date(1999, 12, 12), "Bantumilli", "B.Lib.I.Sc", 0),
]


def run(db) -> str | None:
    if db.scalar(select(SystemSetting.id).where(SystemSetting.key == FLAG)):
        return None
    y = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if not y or not db.scalar(select(Student.id).limit(1)):
        return None  # nothing to do on an empty or test database
    from ..routers.admin import _free_username, _new_login, staff_role_code
    from .admission_pro import add_admission_fee, rates
    from .fee_desks import desk_user_for
    from .fees import compute_payslip, complete_payment
    from .infra import next_number

    role_ids = {r.code: r.id for r in db.scalars(select(Role))}
    made = []
    for first, last, gender, desig, dept, joined, basic, phone, dob, village, qual, weight in PEOPLE:
        st = db.scalar(select(Staff).where(Staff.first_name == first, Staff.last_name == last, Staff.designation == desig))
        if not st:
            st = Staff(employee_id=next_number(db, Staff, Staff.employee_id, "EMP", 4), first_name=first, last_name=last, gender=gender,
                       dob=dob, phone=phone, address=village, designation=desig, department=dept, staff_type="non_teaching",
                       qualification=qual, joining_date=joined, employment_status="active")
            db.add(st)
            db.flush()
            db.add(SalaryStructure(staff_id=st.id, effective_from=joined, basic=Decimal(basic), allowances=[], deductions=[], is_active=True))
        if not st.user_id:
            u, _ = _new_login(db, _free_username(db, st.employee_id.lower()), st.full_name, staff_role_code(st), role_ids)
            st.user_id = u.id
        made.append((st, weight))
    db.flush()
    pros = [(st, w) for st, w in made if w]
    head = next(st for st, _ in made if st.designation == "Accounts Head")

    # this year's new admissions, credited to the PROs, with the admission fee paid at the office
    rnd = random.Random(2027)
    new = db.scalars(select(Student).where(Student.is_archived.is_(False), Student.status == "active",
                                           Student.admission_date.between(y.start_date - timedelta(days=60), y.end_date))
                     .order_by(Student.id)).all()
    fee, share = rates(db)
    n_paid = 0
    for s in new:
        if not s.admitted_by_staff_id:
            s.admitted_by_staff_id = rnd.choices([p for p, _ in pros], [w for _, w in pros])[0].id
        inv = add_admission_fee(db, s, y.id)
        if inv:
            upi = rnd.random() < 0.35
            pay = Payment(student_id=s.id, amount=inv.net_amount, method="upi" if upi else "cash",
                          reference=str(rnd.randint(10 ** 11, 10 ** 12 - 1)) if upi else "", status="pending",
                          paid_on=s.admission_date or y.start_date, collected_by=desk_user_for(db, s) or head.user_id, invoice_ids=[inv.id], reconciled=True,
                          notes=f"Admission fee {inv.title[-7:]} (Rs. {share:,.0f} PRO, Rs. {fee - share:,.0f} management) collected at the office")
            db.add(pay)
            db.flush()
            complete_payment(db, pay, [inv.id])
            n_paid += 1
    db.flush()

    # salaries for payroll months already run (paid like everyone else's), with the PRO admission incentive
    for run_ in db.scalars(select(PayrollRun).where(PayrollRun.is_archived.is_(False)).order_by(PayrollRun.year, PayrollRun.month)):
        month_end = date(run_.year + (run_.month == 12), run_.month % 12 + 1, 1) - timedelta(days=1)
        paid_on = db.scalar(select(PayrollItem.paid_on).where(PayrollItem.run_id == run_.id, PayrollItem.paid_on.is_not(None)).limit(1))
        for st, _ in made:
            if st.joining_date > month_end or db.scalar(select(PayrollItem.id).where(PayrollItem.run_id == run_.id, PayrollItem.staff_id == st.id)):
                continue
            c = compute_payslip(db, st, run_.year, run_.month, run_.working_days)
            if not c:
                continue
            status = "paid" if run_.status == "paid" else "pending"
            db.add(PayrollItem(run_id=run_.id, staff_id=st.id, payment_status=status, paid_on=paid_on if status == "paid" else None, **c))
            run_.total_gross = Decimal(str(run_.total_gross or 0)) + c["gross"]
            run_.total_net = Decimal(str(run_.total_net or 0)) + c["net"]
    db.add(SystemSetting(key=FLAG, value={"staff": [st.employee_id for st, _ in made], "admission_fees_paid": n_paid},
                         description="One-time setup of PROs, Accounts Head and watchmen for 2027-28 (done)"))
    db.commit()
    return f"{len(made)} staff, {n_paid} admission fees"

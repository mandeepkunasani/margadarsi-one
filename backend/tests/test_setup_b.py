from datetime import date

from tests.conftest import login


def test_one_time_setup_expenses_library_iit_tests(client, school, db):
    from app.models import Expense, FeeCategory, FeeInvoice, Quiz, Section, Student
    from app.services import setup_20261225b as sb
    y = school["year"]; y.is_current = True
    uni = db.query(FeeCategory).filter_by(code="UNIFORM").first() or FeeCategory(name="Uniform Fee", code="UNIFORM")
    db.add(uni); db.flush()
    st1 = db.get(Student, school["st1"].id)
    db.add(FeeInvoice(invoice_no="U1", student_id=st1.id, academic_year_id=y.id, title="Uniform", issue_date=y.start_date, due_date=y.start_date,
                      items=[{"category_id": uni.id, "name": "Uniform", "amount": 2500, "discount": 0}], gross_amount=2500, discount_amount=0,
                      net_amount=2500, paid_amount=2500, status="paid"))
    db.add(Expense(date=y.start_date, category="Uniforms", description="rough", amount=6000))
    db.commit()
    assert sb.run(db)
    assert sb.run(db) is None
    ex = db.query(Expense).filter(Expense.category == "Uniforms", Expense.is_archived.is_(False)).all()
    assert [float(e.amount) for e in ex] == [500.0]  # 20% of 2,500; the rough entry is archived
    assert db.query(Expense).filter(Expense.category == "Electricity", Expense.is_archived.is_(False)).count() >= 10
    sec = db.get(Section, st1.section_id)
    lib = db.query(FeeInvoice).filter(FeeInvoice.title.like("Library maintenance fee%")).all()
    assert all(i.status == "paid" for i in lib)

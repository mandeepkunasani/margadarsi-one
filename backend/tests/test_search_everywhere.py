from tests.conftest import login


def test_search_boxes_find_by_name(client, school, db):
    from datetime import date
    from app.models import FeeInvoice, Payment, Student
    st = db.get(Student, school["st1"].id)
    db.add(FeeInvoice(invoice_no="INV-S1", student_id=st.id, academic_year_id=school["year"].id, title="Term 1", issue_date=date(2030, 6, 1),
                      due_date=date(2030, 6, 30), items=[], gross_amount=100, discount_amount=0, net_amount=100, paid_amount=0, status="unpaid"))
    db.add(Payment(student_id=st.id, amount=100, method="cash", status="success", paid_on=date(2030, 6, 2)))
    db.commit()
    h = login(client, "admin")
    first, last = st.first_name, st.last_name or st.first_name
    t = school["teacher"]
    checks = {
        f"/api/students/records?q={first}": 1, f"/api/students/records?q={first}%20{last}": 1, f"/api/students/records?q={st.admission_number}": 1,
        f"/api/fees/invoices?q={first}": 1, f"/api/fees/payments?q={first}": 1, f"/api/hr/staff?q={t.first_name}": 1,
        f"/api/students/guardians?q=Venkata": 1, f"/api/admin/users?q={t.first_name}": 1,
    }
    bad = {}
    for url, want in checks.items():
        r = client.get(url, headers=h)
        j = r.json()
        items = j.get("items", j) if isinstance(j, dict) else j
        if r.status_code != 200 or len(items) < want:
            bad[url] = (r.status_code, len(items) if isinstance(items, list) else items)
    assert not bad, bad

from datetime import date, timedelta

from tests.conftest import login


def test_library_issue_return_fine(client, school, db):
    h = login(client, "librarian")
    b = client.post("/api/library/books", headers=h, json={"title": "Wings of Fire", "author": "Kalam", "total_copies": 1, "available_copies": 1}).json()
    loan = client.post("/api/library/issue", headers=h, json={"book_id": b["id"], "student_id": school["st1"].id}).json()
    assert client.post("/api/library/issue", headers=h, json={"book_id": b["id"], "student_id": school["st2"].id}).status_code == 409
    from app.models import LibraryLoan
    l = db.get(LibraryLoan, loan["id"])
    l.due_date = date.today() - timedelta(days=4)
    db.commit()
    assert client.post(f"/api/library/loans/{loan['id']}/renew", headers=h).status_code == 409
    ret = client.post(f"/api/library/loans/{loan['id']}/return", headers=h).json()
    assert ret["fine"] == 4.0 and ret["status"] == "returned"
    # parent sees their child's borrowing history only
    ph = login(client, "9000000201")
    assert len(client.get("/api/library/loans", headers=ph).json()) == 1
    assert client.get("/api/library/loans", headers=login(client, "9000000202")).json() == []


def test_inventory_stock_movements(client, school):
    h = login(client, "admin")
    it = client.post("/api/inventory/items", headers=h, json={"name": "Chalk", "sku": "CHK", "reorder_level": 10}).json()
    client.post("/api/inventory/movements", headers=h, json={"item_id": it["id"], "kind": "in", "quantity": 15})
    assert client.post("/api/inventory/movements", headers=h, json={"item_id": it["id"], "kind": "out", "quantity": 20}).status_code == 409
    client.post("/api/inventory/movements", headers=h, json={"item_id": it["id"], "kind": "out", "quantity": 8})
    assert client.post("/api/inventory/movements", headers=h, json={"item_id": it["id"], "kind": "adjust", "quantity": -1}).status_code == 422
    low = client.get("/api/inventory/low-stock", headers=h).json()
    assert low[0]["quantity"] == 7


def test_notice_targeting_and_read_receipts(client, school):
    h = login(client, "principal")
    n = client.post("/api/comms/notices", headers=h, json={"title": "Class 10 special class", "body": "Saturday 9 AM",
                                                           "grade_ids": [school["g10"].id], "audience_roles": ["parent"]}).json()
    sent = client.post(f"/api/comms/notices/{n['id']}/send", headers=h).json()
    assert sent["recipients"] == 2  # parents of st1 (g1) and st3 (g2)
    p1 = login(client, "9000000201")
    mine = client.get("/api/comms/my-notices", headers=p1).json()
    assert [x["title"] for x in mine] == ["Class 10 special class"]
    client.post(f"/api/comms/notices/{n['id']}/read", headers=p1)
    assert client.get(f"/api/comms/notices/{n['id']}", headers=h).json()["read_count"] == 1
    assert client.get("/api/comms/my-notices", headers=login(client, "driver")).json() == []


def test_parent_teacher_messaging_rules(client, school, db):
    from app.models import User
    p1 = login(client, "9000000201")
    teacher_uid = db.query(User).filter_by(username="teacher").one().id
    teacher2_uid = db.query(User).filter_by(username="teacher2").one().id
    contacts = client.get(f"/api/comms/contacts?student_id={school['st1'].id}", headers=p1).json()
    assert teacher_uid in [c["user_id"] for c in contacts]
    # teacher2 doesn't teach Arjun's section
    assert client.post("/api/comms/threads", headers=p1, json={"subject": "Hi", "body": "x", "student_id": school["st1"].id,
                                                               "to_user_ids": [teacher2_uid]}).status_code == 403
    t = client.post("/api/comms/threads", headers=p1, json={"subject": "Maths doubt", "body": "Please help", "student_id": school["st1"].id,
                                                            "to_user_ids": [teacher_uid]}).json()
    th = login(client, "teacher")
    assert client.get("/api/comms/threads", headers=th).json()[0]["unread"] == 1
    client.post(f"/api/comms/threads/{t['id']}/reply", headers=th, json={"body": "Sure, see me Monday"})
    thread = client.get(f"/api/comms/threads/{t['id']}", headers=p1).json()
    assert [r["body"] for r in thread["replies"]] == ["Please help", "Sure, see me Monday"]
    assert thread["replies"][0]["seen_by_others"] == 1
    assert client.get(f"/api/comms/threads/{t['id']}", headers=login(client, "9000000202")).status_code == 403


def test_public_site_and_rate_limited_applications(client, school):
    s = client.get("/api/public/site").json()
    assert s["school"]["pincode"] == "521324" and s["stats"]["students"] == 3
    body = {"student_name": "Test Kid", "guardian_name": "Guard Ian", "guardian_phone": "9876501234"}
    for _ in range(5):
        assert client.post("/api/public/admissions", json=body).status_code == 201
    assert client.post("/api/public/admissions", json=body).status_code == 429
    assert client.post("/api/public/admissions/status", json={"application_no": "APP2026-0001", "guardian_phone": "9999999999"}).status_code == 404


def test_integrations_report_is_honest(client, school):
    r = client.get("/api/admin/integrations", headers=login(client, "admin")).json()
    assert r["payment_gateway"] == "not_configured"
    assert r["notifications"]["sms"] == "not_configured" and r["notifications"]["in_app"] == "active"


def test_every_dashboard_loads_for_its_role(client, school):
    for user, url in [("admin", "/api/dashboard/admin"), ("director", "/api/dashboard/director"), ("principal", "/api/dashboard/principal"),
                      ("accounts", "/api/dashboard/accounts"), ("transport", "/api/dashboard/transport"), ("admissions", "/api/dashboard/admissions"),
                      ("teacher", "/api/dashboard/teacher"), ("student1", "/api/dashboard/student"), ("9000000201", "/api/dashboard/parent"),
                      ("driver", "/api/transport/driver/today"), ("attendant", "/api/transport/driver/today"), ("librarian", "/api/library/summary")]:
        r = client.get(url, headers=login(client, user))
        assert r.status_code == 200, (user, r.text)


def test_bulk_staff_import(client, school, db):
    h = login(client, "admin")
    heads = "employee_id,first_name,last_name,gender,dob,phone,email,designation,department,staff_type,qualification,joining_date,employment_status,license_number,license_expiry,address,basic_salary\n"
    good = (heads + ",Ravi,Kumar,Male,01-02-1985,9811100001,,School Assistant,Academics,teaching,B.Ed,01-06-2019,active,,,Bantumilli,24000\n"
            ",Suresh,Babu,Male,03-04-1980,9811100002,,Driver,,driver,,01-06-2021,,AP16-2021-001,31-12-2030,Pedana,15000\n"
            "OFF01,Rani,,Female,,9811100003,,Office Assistant,,non_teaching,,,,,,,\n")
    bad = good.replace("9811100002", "12345").replace("non_teaching", "cook")
    r = client.post("/api/hr/staff/import", headers=h, files={"file": ("s.csv", bad, "text/csv")}).json()
    assert r["ok"] is False and [e["row"] for e in r["errors"]] == [3, 4]
    dry = client.post("/api/hr/staff/import", headers=h, files={"file": ("s.csv", good, "text/csv")}, data={"dry_run": "true"}).json()
    assert dry["ok"] and dry["would_create"] == 3
    r = client.post("/api/hr/staff/import", headers=h, files={"file": ("s.csv", good, "text/csv")}, data={"create_logins": "true"}).json()
    assert r == {"ok": True, "created": 3, "logins": 2, "errors": []}  # no login for non-teaching (no role) — teacher + driver
    assert client.post("/api/auth/login", json={"username": "9811100001", "password": "Margadarsi@2026"}).json()["user"]["home"] == "/teacher"
    assert client.post("/api/auth/login", json={"username": "9811100002", "password": "Margadarsi@2026"}).json()["user"]["home"] == "/driver"
    staff = client.get("/api/hr/staff?q=Kumar", headers=h).json()["items"][0]
    assert staff["employee_id"].startswith("EMP") and staff["has_account"]
    assert client.get(f"/api/hr/salary-structures?staff_id={staff['id']}", headers=h).json()["items"][0]["basic"] == 24000
    again = client.post("/api/hr/staff/import", headers=h, files={"file": ("s.csv", good, "text/csv")}).json()
    assert again["ok"] is False  # duplicates rejected
    # HR can import staff but cannot bulk-create logins
    hr = login(client, "hr")
    assert client.post("/api/hr/staff/import", headers=hr, files={"file": ("s.csv", good, "text/csv")}, data={"create_logins": "true"}).status_code == 403
    assert client.get("/api/hr/staff/import/template", headers=hr).text.startswith("employee_id,")


def test_library_copies_and_search(client, school, db):
    from app.seeddata.library import _catalogue, seed_library
    assert len(_catalogue()) >= 2000
    from tests.conftest import login
    h = login(client, "admin")
    b = client.post("/api/library/books", headers=h, json={"title": "Concepts of Physics, Part 1", "author": "H. C. Verma", "total_copies": 2, "available_copies": 2}).json()
    l1 = client.post("/api/library/issue", headers=h, json={"book_id": b["id"], "student_id": school["st1"].id}).json()
    assert l1["accession_no"].startswith("MHS-")
    r = client.get("/api/library/search", headers=h, params={"q": l1["accession_no"]}).json()
    assert r["total"] == 1
    cps = r["items"][0]["copies"]
    assert len(cps) == 2 and sum(1 for c in cps if c["status"] == "issued") == 1
    assert any(c.get("borrower") for c in cps)
    other = next(c for c in cps if c["status"] == "available")
    l2 = client.post("/api/library/issue", headers=h, json={"accession_no": other["accession_no"], "staff_id": None, "student_id": school["st1"].id})
    assert l2.status_code == 200, l2.text
    assert client.post("/api/library/issue", headers=h, json={"accession_no": other["accession_no"], "student_id": school["st1"].id}).status_code == 409
    client.post(f"/api/library/loans/{l2.json()['id']}/return", headers=h)
    r = client.get("/api/library/search", headers=h, params={"q": "Verma"}).json()
    assert r["items"][0]["available_copies"] == 1


def test_starter_library_bulk(db):
    from app.models import Book, BookCopy
    from app.seeddata.library import seed_library
    r = seed_library(db)
    assert r["books"] >= 2000 and r["copies"] == r["books"] * 2
    assert db.query(BookCopy).filter(BookCopy.accession_no == "MHS-00001").count() == 1
    assert seed_library(db) == {"skipped": True}
    assert db.query(Book).count() == r["books"]


def test_lost_book_charges_its_price_and_tells_the_family(client, school, db):
    from app.models import Notification
    h = login(client, "librarian")
    b = client.post("/api/library/books", headers=h, json={"title": "Panchatantra", "author": "Vishnu Sharma", "total_copies": 1,
                                                          "available_copies": 1, "price": 250}).json()
    loan = client.post("/api/library/issue", headers=h, json={"book_id": b["id"], "student_id": school["st1"].id}).json()
    r = client.post(f"/api/library/loans/{loan['id']}/return?lost=true", headers=h).json()
    assert float(r["fine"]) == 250 and r["status"] == "lost" and "lost" in r["fine_reason"]
    assert db.query(Notification).filter(Notification.title.like("Library fine%")).count() >= 1
    parent_fines = client.get("/api/library/fines", headers=login(client, "9000000201")).json()
    assert len(parent_fines) == 1 and parent_fines[0]["book_title"] == "Panchatantra"
    # a book with no price asks for one
    b2 = client.post("/api/library/books", headers=h, json={"title": "No price", "total_copies": 1, "available_copies": 1}).json()
    l2 = client.post("/api/library/issue", headers=h, json={"book_id": b2["id"], "student_id": school["st2"].id}).json()
    assert client.post(f"/api/library/loans/{l2['id']}/return?lost=true", headers=h).status_code == 422
    assert float(client.post(f"/api/library/loans/{l2['id']}/return?lost=true&lost_fine=180", headers=h).json()["fine"]) == 180

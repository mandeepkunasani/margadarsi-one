from sqlalchemy import select

from app.models import LoginHistory, User
from app.security import totp
from tests.conftest import PW, login, make_user


def test_login_lands_on_role_dashboard(client, school):
    for user, home in [("admin", "/admin"), ("director", "/director"), ("principal", "/principal"), ("accounts", "/accounts"),
                       ("admissions", "/admissions"), ("transport", "/transport"), ("teacher", "/teacher"), ("driver", "/driver"),
                       ("attendant", "/attendant"), ("9000000201", "/parent"), ("student1", "/student"), ("librarian", "/library"),
                       ("hr", "/hr")]:
        r = client.post("/api/auth/login", json={"username": user, "password": PW})
        assert r.status_code == 200, (user, r.text)
        assert r.json()["user"]["home"] == home


def test_bad_password_and_lockout(client, db):
    make_user(db, "lockme", "teacher")
    for _ in range(5):
        assert client.post("/api/auth/login", json={"username": "lockme", "password": "wrong"}).status_code == 401
    r = client.post("/api/auth/login", json={"username": "lockme", "password": PW})
    assert r.status_code == 423
    assert db.scalar(select(LoginHistory).where(LoginHistory.reason == "locked")) is not None


def test_pending_and_deactivated_cannot_login(client, db):
    make_user(db, "pend", "teacher", status="pending")
    make_user(db, "gone", "teacher", status="deactivated")
    assert client.post("/api/auth/login", json={"username": "pend", "password": PW}).status_code == 403
    assert client.post("/api/auth/login", json={"username": "gone", "password": PW}).status_code == 403


def test_refresh_rotation_and_logout_all(client, db):
    make_user(db, "u1", "teacher")
    r = client.post("/api/auth/login", json={"username": "u1", "password": PW}).json()
    r2 = client.post("/api/auth/refresh", json={"refresh_token": r["refresh_token"]})
    assert r2.status_code == 200
    # old refresh token was rotated out
    assert client.post("/api/auth/refresh", json={"refresh_token": r["refresh_token"]}).status_code == 401
    h = {"Authorization": f"Bearer {r2.json()['access_token']}"}
    assert client.post("/api/auth/logout-all", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_password_reset_flow(client, db):
    u = make_user(db, "reset", "teacher", phone="9123456789")
    r = client.post("/api/auth/forgot-password", json={"identifier": "9123456789"}).json()
    assert r["delivery"] == "not_configured" and "dev_code" in r  # only in non-production without a provider
    assert client.post("/api/auth/reset-password", json={"identifier": "9123456789", "code": "000000", "new_password": "NewPass123"}).status_code == 400
    ok = client.post("/api/auth/reset-password", json={"identifier": "9123456789", "code": r["dev_code"], "new_password": "NewPass123"})
    assert ok.status_code == 200
    assert client.post("/api/auth/login", json={"username": "reset", "password": "NewPass123"}).status_code == 200


def test_mfa(client, db):
    make_user(db, "boss", "super_admin")
    h = login(client, "boss")
    secret = client.post("/api/auth/mfa/setup", headers=h).json()["secret"]
    assert client.post("/api/auth/mfa/enable", headers=h, json={"code": totp(secret)}).status_code == 200
    r = client.post("/api/auth/login", json={"username": "boss", "password": PW})
    assert r.status_code == 401 and r.json()["detail"]["mfa_required"]
    r = client.post("/api/auth/login", json={"username": "boss", "password": PW, "mfa_code": totp(secret)})
    assert r.status_code == 200


def test_parent_registration_requires_school_codes(client, school, db):
    bad = client.post("/api/auth/register/parent", json={"full_name": "Xy", "phone": "9000000203", "password": "Abcdefg1",
                                                         "admission_number": "A003", "guardian_code": "G-WRONG"})
    assert bad.status_code == 400
    wrong_phone = client.post("/api/auth/register/parent", json={"full_name": "Xy", "phone": "9999999999", "password": "Abcdefg1",
                                                                 "admission_number": "A003", "guardian_code": "G-CCC333"})
    assert wrong_phone.status_code == 400
    ok = client.post("/api/auth/register/parent", json={"full_name": "Unregistered", "phone": "9000000203", "password": "Abcdefg1",
                                                        "admission_number": "A003", "guardian_code": "G-CCC333"})
    assert ok.status_code == 200, ok.text
    h = login(client, "9000000203", "Abcdefg1")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["roles"] == ["parent"]
    kids = client.get("/api/dashboard/parent", headers=h).json()["children"]
    assert [k["name"] for k in kids] == ["Charan"]


def test_public_staff_signup_is_pending_and_never_admin(client, db):
    r = client.post("/api/auth/register/staff", json={"full_name": "New T", "phone": "9876543210", "password": "Abcdefg1", "requested_role": "teacher"})
    assert r.status_code == 200
    u = db.scalar(select(User).where(User.phone == "9876543210"))
    assert u.status == "pending" and u.role_codes == []
    # cannot request an admin role
    assert client.post("/api/auth/register/staff", json={"full_name": "Bad", "phone": "9876543211", "password": "Abcdefg1",
                                                         "requested_role": "super_admin"}).status_code == 422
    assert client.post("/api/auth/login", json={"username": "9876543210", "password": "Abcdefg1"}).status_code == 403


def test_driver_approval_by_transport_manager_only_for_transport_roles(client, school, db):
    client.post("/api/auth/register/staff", json={"full_name": "Drv", "phone": "9876500001", "password": "Abcdefg1", "requested_role": "driver"})
    client.post("/api/auth/register/staff", json={"full_name": "Tch", "phone": "9876500002", "password": "Abcdefg1", "requested_role": "teacher"})
    h = login(client, "transport")
    pend = client.get("/api/admin/pending", headers=h).json()
    assert [p["phone"] for p in pend] == ["9876500001"]
    tid = db.scalar(select(User.id).where(User.phone == "9876500002"))
    assert client.post(f"/api/admin/users/{tid}/approve", headers=h, json={}).status_code == 403
    did = db.scalar(select(User.id).where(User.phone == "9876500001"))
    assert client.post(f"/api/admin/users/{did}/approve", headers=h, json={}).status_code == 200
    assert client.post("/api/auth/login", json={"username": "9876500001", "password": "Abcdefg1"}).json()["user"]["home"] == "/driver"


def test_only_super_admin_grants_privileged_roles(client, school):
    h = login(client, "itadmin")
    r = client.post("/api/admin/users", headers=h, json={"full_name": "X Y", "username": "xyz1", "password": "Abcdefg1", "roles": ["director"]})
    assert r.status_code == 403
    h = login(client, "admin")
    r = client.post("/api/admin/users", headers=h, json={"full_name": "X Y", "username": "xyz1", "password": "Abcdefg1", "roles": ["director"]})
    assert r.status_code == 201


def test_student_activation_with_invite(client, school, db):
    h = login(client, "admin")
    inv = client.post("/api/admin/invitations", headers=h, json={"kind": "student", "target_id": school["st2"].id}).json()
    bad = client.post("/api/auth/activate", json={"admission_number": "A002", "invite_code": "11111111", "username": "bhavya", "password": "Abcdefg1"})
    assert bad.status_code == 400
    ok = client.post("/api/auth/activate", json={"admission_number": "A002", "invite_code": inv["code"], "username": "bhavya", "password": "Abcdefg1"})
    assert ok.status_code == 200 and ok.json()["role"] == "student"
    again = client.post("/api/auth/activate", json={"admission_number": "A002", "invite_code": inv["code"], "username": "bhavya2", "password": "Abcdefg1"})
    assert again.status_code == 400  # one-time code
    assert login(client, "bhavya", "Abcdefg1")


def test_deactivation_revokes_existing_tokens(client, school, db):
    th = login(client, "teacher")
    ah = login(client, "admin")
    uid = db.scalar(select(User.id).where(User.username == "teacher"))
    assert client.post(f"/api/admin/users/{uid}/deactivate", headers=ah).status_code == 200
    assert client.get("/api/auth/me", headers=th).status_code == 401


def test_initial_accounts_chairman_and_profile_edit(client, db):
    from app.cli import INITIAL_PASSWORD, create_initial_accounts
    assert create_initial_accounts(db) is True
    assert create_initial_accounts(db) is False  # never recreated once users exist
    homes = {"admin@margadarsi.com": "/admin", "chairman@margadarsi.com": "/director", "director@margadarsi.com": "/director",
             "headmaster@margadarsi.com": "/principal", "transport@margadarsi.com": "/transport"}
    for email, home in homes.items():
        r = client.post("/api/auth/login", json={"username": email, "password": INITIAL_PASSWORD})
        assert r.status_code == 200 and r.json()["user"]["home"] == home, email
    h = login(client, "admin@margadarsi.com", INITIAL_PASSWORD)
    # admin creates a second director profile; the chairman cannot grant roles
    assert client.post("/api/admin/users", headers=h, json={"full_name": "Second Director", "username": "director2", "email": "director2@margadarsi.com",
                                                            "password": "Margadarsi@2026", "roles": ["director"]}).status_code == 201
    ch = login(client, "chairman", INITIAL_PASSWORD)
    assert client.get("/api/dashboard/director", headers=ch).status_code == 200
    assert client.get("/api/transport/live", headers=ch).status_code == 200
    assert client.post("/api/admin/users", headers=ch, json={"full_name": "X Y", "username": "xyz9", "password": "Abcdefg1", "roles": ["teacher"]}).status_code == 403
    # everyone edits their own details and password
    r = client.patch("/api/auth/me", headers=ch, json={"full_name": "Sri Chairman", "phone": "9876500099", "email": "chairman@margadarsi.com"})
    assert r.status_code == 200 and r.json()["full_name"] == "Sri Chairman"
    assert client.patch("/api/auth/me", headers=ch, json={"email": "admin@margadarsi.com"}).status_code == 409
    assert client.post("/api/auth/change-password", headers=ch, json={"current_password": INITIAL_PASSWORD, "new_password": "NewPass2027"}).status_code == 200
    assert client.post("/api/auth/login", json={"username": "chairman@margadarsi.com", "password": "NewPass2027"}).status_code == 200

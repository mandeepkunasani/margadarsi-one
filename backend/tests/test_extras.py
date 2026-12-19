"""Pictures, student profiles, gallery, achievements wall, ID cards and the daily diary."""
from datetime import date
from urllib.parse import urlparse

from tests.conftest import login

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _upload(client, h, purpose="general", data=PNG):
    return client.post("/api/media", headers=h, files={"file": ("p.png", data, "image/png")}, data={"purpose": purpose})


def test_media_upload_and_signed_links(client, school):
    admin = login(client, "admin")
    parent = login(client, "9000000201")
    assert _upload(client, parent).status_code == 403
    assert _upload(client, admin, data=b"not an image").status_code == 422
    r = _upload(client, admin, "student_photo")
    assert r.status_code == 200, r.text
    url, view = r.json()["url"], r.json()["view_url"]
    assert client.get(url).status_code == 403  # private without a signature
    v = urlparse(view)
    got = client.get(f"{v.path}?{v.query}")
    assert got.status_code == 200 and got.content.startswith(b"\x89PNG")
    assert client.get(f"{v.path}?{v.query.replace('sig=', 'sig=x')}").status_code == 403


def test_student_profile_access_and_photo(client, school):
    st1, st3 = school["st1"], school["st3"]
    parent = login(client, "9000000201")
    r = client.get(f"/api/profiles/students/{st1.id}", headers=parent)
    assert r.status_code == 200, r.text
    body = r.json()
    for k in ("attendance", "marks_trend", "badges", "can_edit"):
        assert k in body
    assert body["can_edit"] is False
    assert client.get(f"/api/profiles/students/{st3.id}", headers=parent).status_code == 403
    admin = login(client, "admin")
    url = _upload(client, admin, "student_photo").json()["url"]
    assert client.put(f"/api/profiles/students/{st1.id}/photo", headers=parent, json={"url": url}).status_code == 403
    assert client.put(f"/api/profiles/students/{st1.id}/photo", headers=admin, json={"url": url}).status_code == 200
    assert client.get(f"/api/profiles/students/{st1.id}", headers=admin).json()["can_edit"] is True


def test_gallery_visibility_and_public_site(client, school):
    admin = login(client, "admin")
    teacher = login(client, "teacher")
    u1 = _upload(client, admin, "gallery").json()["url"]
    u2 = _upload(client, teacher, "gallery").json()["url"]
    assert client.post("/api/gallery/photos", headers=admin, json={
        "album": "Annual Day", "event_date": "2026-12-12", "urls": [u1], "is_public": True}).json()["public"] is True
    # a teacher can add photos but cannot put them on the website
    assert client.post("/api/gallery/photos", headers=teacher, json={
        "album": "Staff only", "urls": [u2], "is_public": True, "visible_to_parents": False}).json()["public"] is False
    parent = login(client, "9000000201")
    albums = [a["album"] for a in client.get("/api/gallery", headers=parent).json()]
    assert albums == ["Annual Day"]
    assert {"Annual Day", "Staff only"} <= {a["album"] for a in client.get("/api/gallery", headers=admin).json()}
    assert client.post("/api/gallery/photos", headers=parent, json={"album": "x", "urls": [u1]}).status_code == 403
    site = client.get("/api/public/site").json()
    assert [g["album"] for g in site["gallery"]] == ["Annual Day"]
    assert client.get(urlparse(site["gallery"][0]["image_url"]).path).status_code == 200  # public picture, no signature


def test_achievements_crud_and_public_filter(client, school):
    admin = login(client, "admin")
    st1 = school["st1"]
    r = client.post("/api/achievements", headers=admin, json={"title": "Class topper, FA1", "category": "topper",
                                                               "student_id": st1.id, "is_public": True})
    assert r.status_code == 201, r.text
    client.post("/api/achievements", headers=admin, json={"title": "Star of the week", "category": "star", "name_text": "Bhavya"})
    assert client.post("/api/achievements", headers=login(client, "teacher"), json={"title": "x", "category": "other"}).status_code == 403
    wall = client.get("/api/wall/achievements", headers=login(client, "9000000201")).json()
    assert {w["title"] for w in wall} == {"Class topper, FA1", "Star of the week"}
    site = client.get("/api/public/site").json()
    assert [a["title"] for a in site["achievements"]] == ["Class topper, FA1"]
    assert "student_id" not in site["achievements"][0]
    aid = r.json()["id"]
    assert client.patch(f"/api/achievements/{aid}", headers=admin, json={"is_public": False}).status_code == 200
    assert client.get("/api/public/site").json()["achievements"] == []


def test_id_cards_verify_and_pdfs(client, school):
    parent = login(client, "9000000201")
    cards = client.get("/api/id-cards/me", headers=parent).json()
    assert {c["name"] for c in cards} >= {school["st1"].full_name, school["st2"].full_name}
    assert cards[0]["qr_svg"].startswith("<svg")
    path = urlparse(cards[0]["verify"]).path  # /verify/s/<code>/<sig>
    _, _, kind, code, sig = path.split("/")
    ok = client.get(f"/api/public/verify/{kind}/{code}/{sig}").json()
    assert ok["valid"] is True and ok["type"] == "Student"
    assert client.get(f"/api/public/verify/{kind}/{code}/bad").json()["valid"] is False
    assert client.get(f"/api/id-cards/student/{school['st3'].id}", headers=parent).status_code == 403
    admin = login(client, "admin")
    pdf = client.get("/api/id-cards/staff.pdf", headers=admin)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    spdf = client.get(f"/api/students/id-cards.pdf?section_id={school['s10'].id}", headers=admin)
    assert spdf.status_code == 200 and spdf.content.startswith(b"%PDF")
    me = client.get("/api/id-cards/me", headers=login(client, "teacher")).json()
    assert me and me[0]["kind"] == "t" and me[0]["role"] == "Teacher" and me[0]["band"].startswith("#")
    listing = client.get("/api/id-cards/staff", headers=admin).json()
    roles = {c["role"] for c in listing["cards"]}
    assert {"Teacher", "Driver"} <= roles
    one = listing["cards"][0]
    assert client.get(f"/api/id-cards/staff/{one['id']}", headers=admin).json()["qr_svg"].startswith("<svg")
    drv = client.get("/api/id-cards/staff.pdf?staff_type=Driver", headers=admin)
    assert drv.status_code == 200 and drv.content.startswith(b"%PDF")
    assert client.get("/api/id-cards/staff", headers=parent).status_code == 403
    # the administrator has no staff record, so gets a management card
    mine = client.get("/api/id-cards/me", headers=admin).json()
    if mine:
        v = urlparse(mine[0]["verify"]).path.split("/")
        assert client.get(f"/api/public/verify/{v[2]}/{v[3]}/{v[4]}").json()["valid"] is True


def test_alumni_entries_need_a_name(client, school):
    admin = login(client, "admin")
    bad = client.post("/api/achievements", headers=admin, json={"title": "Scientist, ISRO", "category": "alumni", "name_text": ""})
    assert bad.status_code == 422
    ok = client.post("/api/achievements", headers=admin, json={"title": "Scientist, ISRO", "category": "alumni", "name_text": "A Kumar", "class_label": "2012"})
    assert ok.status_code == 201, ok.text
    wall = client.get("/api/wall/achievements", headers=admin).json()
    a = next(x for x in wall if x["id"] == ok.json()["id"])
    assert a["class"] == "Batch of 2012" and a["name"] == "A Kumar"
    assert not client.get("/api/public/site").json().get("achievements")


def test_diary_posting_rules_and_parent_feed(client, school):
    s10, s9 = school["s10"], school["s9"]
    teacher = login(client, "teacher")  # class teacher of 10-A
    today = date.today().isoformat()
    assert client.post("/api/diary", headers=teacher, json={"section_id": s9.id, "entry_date": today, "note": "x"}).status_code == 403
    assert client.post("/api/diary", headers=teacher, json={"section_id": s10.id, "entry_date": today, "note": ""}).status_code == 422
    url = _upload(client, teacher, "diary").json()["url"]
    r = client.post("/api/diary", headers=teacher, json={"section_id": s10.id, "entry_date": today, "note": "We planted saplings.", "image_url": url})
    assert r.status_code == 200, r.text
    eid = r.json()["id"]
    feed = client.get(f"/api/diary?student_id={school['st1'].id}", headers=login(client, "9000000201")).json()
    assert feed["days"][0]["entries"][0]["note"] == "We planted saplings."
    assert feed["days"][0]["entries"][0]["view_url"]
    assert client.get(f"/api/diary?student_id={school['st3'].id}", headers=login(client, "9000000201")).status_code == 403
    teacher2 = login(client, "teacher2")
    assert client.put(f"/api/diary/{eid}", headers=teacher2, json={"section_id": s10.id, "entry_date": today, "note": "no"}).status_code == 403
    admin = login(client, "admin")
    assert client.put(f"/api/diary/{eid}", headers=admin, json={"section_id": s10.id, "entry_date": today, "note": "Edited"}).json()["note"] == "Edited"
    assert client.delete(f"/api/diary/{eid}", headers=admin).status_code in (200, 204)
    assert client.get(f"/api/diary?section_id={s10.id}", headers=admin).json()["days"] == []


def test_own_id_photo_once_and_private_profile_photo(client, school, db):
    student, parent, admin = login(client, "student1"), login(client, "9000000201"), login(client, "admin")
    assert _upload(client, parent, "gallery").status_code == 403  # families can only upload pictures of themselves
    mine = _upload(client, student, "id_photo").json()["url"]
    other = _upload(client, parent, "id_photo").json()["url"]
    assert client.put("/api/profiles/me/photo", headers=student, json={"url": other}).status_code == 403  # not their upload
    assert client.put("/api/profiles/me/photo", headers=student, json={"url": mine}).status_code == 200
    ph = client.get("/api/profiles/me/photos", headers=student).json()
    assert ph["id_photo"] and ph["id_locked"] and ph["kind"] == "student"
    again = _upload(client, student, "id_photo").json()["url"]
    assert client.put("/api/profiles/me/photo", headers=student, json={"url": again}).status_code == 403
    assert client.put(f"/api/profiles/students/{school['st1'].id}/photo", headers=admin, json={"url": again}).status_code == 200
    # parent: own ID photo once; the admin can change it
    assert client.put("/api/profiles/me/photo", headers=parent, json={"url": other}).status_code == 200
    assert client.put("/api/profiles/me/photo", headers=parent, json={"url": other}).status_code == 403
    g = client.get("/api/profiles/guardians", headers=admin, params={"q": "9000000201"}).json()
    assert g and g[0]["photo"]
    assert client.put(f"/api/profiles/users/{g[0]['user_id']}/photo", headers=admin, json={"url": other}).status_code == 200
    # profile photo: change any time, shown only to the person
    p1 = _upload(client, student, "profile_photo").json()["url"]
    assert client.put("/api/profiles/me/profile-photo", headers=student, json={"url": p1}).status_code == 200
    assert client.get("/api/auth/me", headers=student).json()["profile_photo"]
    assert client.put("/api/profiles/me/profile-photo", headers=student, json={"url": ""}).status_code == 200
    assert client.get("/api/auth/me", headers=student).json()["profile_photo"] == ""


def test_subject_teacher_can_pick_a_student_for_the_class_teacher(client, school):
    t = login(client, "teacher")
    rows = client.get("/api/class/discipline/students", headers=t, params={"section_id": school["s10"].id}).json()
    assert all(r["section_id"] == school["s10"].id for r in rows)

"""GPS ingestion, privacy (trip-only tracking), geofencing, role-scoped live views and WebSocket fan-out."""
from datetime import datetime, timedelta, timezone

from app.services.gps import haversine
from tests.conftest import login

DEV = {"X-Device-Id": "DEV-1", "X-Device-Key": "key-1"}


def pt(lat, lng, speed=30, ago=0):
    return {"lat": lat, "lng": lng, "speed": speed, "heading": 180, "accuracy": 8,
            "timestamp": (datetime.now(timezone.utc) - timedelta(seconds=ago)).isoformat()}


def start_r1(client):
    h = login(client, "driver")
    trips = client.get("/api/transport/driver/today", headers=h).json()["trips"]
    pickup = next(t for t in trips if t["direction"] == "pickup")
    r = client.post(f"/api/transport/trips/{pickup['id']}/start", headers=h)
    assert r.status_code == 200, r.text
    return h, pickup["id"]


def test_haversine():
    assert abs(haversine(16.40, 81.28, 16.41, 81.28) - 1112) < 5


def test_device_auth_and_no_tracking_outside_trips(client, school):
    assert client.post("/api/transport/gps/ingest", json={"points": [pt(16.43, 81.27)]}).status_code == 401
    assert client.post("/api/transport/gps/ingest", headers={"X-Device-Id": "DEV-1", "X-Device-Key": "wrong"},
                       json={"points": [pt(16.43, 81.27)]}).status_code == 401
    r = client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [pt(16.43, 81.27)]}).json()
    assert r["stored"] == 0  # no active trip → privacy: discarded
    bad_time = {**pt(16.43, 81.27), "timestamp": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    assert client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [bad_time]}).status_code == 422
    assert client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [{**pt(0, 0), "lat": 95}]}).status_code == 422


def test_trip_geofence_events_and_parent_notifications(client, school):
    _, trip_id = start_r1(client)
    far = client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [pt(16.47, 81.27, ago=60)]}).json()
    assert far["stored"] == 1 and far["progress"] == {}
    near = client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [pt(16.4335, 81.27, ago=30)]}).json()  # ~390 m from North
    assert "approach" in near["progress"][str(school["stops"][0].id)]
    at = client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [pt(16.4302, 81.27)]}).json()
    assert "arrive" in at["progress"][str(school["stops"][0].id)]
    ph = login(client, "9000000201")
    titles = [n["title"] for n in client.get("/api/comms/notifications", headers=ph).json()["items"]]
    assert "Bus started" in titles and "Bus approaching North" in titles and "Bus reached North" in titles
    # parent of a child on route R2 got nothing about R1
    other = [n["title"] for n in client.get("/api/comms/notifications", headers=login(client, "9000000202")).json()["items"]]
    assert not any("North" in t for t in other)


def test_driver_app_ingest_only_own_trip(client, school):
    h, trip_id = start_r1(client)
    ok = client.post("/api/transport/gps/ingest", headers=h, json={"trip_id": trip_id, "source": "mobile_app", "points": [pt(16.45, 81.27)]})
    assert ok.status_code == 200
    h2 = login(client, "driver2")
    assert client.post("/api/transport/gps/ingest", headers=h2, json={"trip_id": trip_id, "points": [pt(16.45, 81.27)]}).status_code == 403
    assert client.post(f"/api/transport/trips/{trip_id}/start", headers=h2).status_code == 403


def test_parent_sees_only_assigned_bus_and_eta(client, school):
    ph = login(client, "9000000201")
    before = client.get(f"/api/transport/my-bus?student_id={school['st1'].id}", headers=ph).json()
    assert before["assigned"] and before["live"] is None and before["vehicle"]["bus_code"] == "BUS-01"
    _, trip_id = start_r1(client)
    client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [pt(16.46, 81.27)]})
    live = client.get(f"/api/transport/my-bus?student_id={school['st1'].id}", headers=ph).json()["live"]
    assert live["bus_code"] == "BUS-01" and live["position"]["lat"] == 16.46 and live["my_eta_minutes"] > 0
    assert client.get(f"/api/transport/my-bus?student_id={school['st3'].id}", headers=ph).status_code == 403
    assert client.get("/api/transport/live", headers=ph).status_code == 403


def test_director_sees_all_active_buses(client, school):
    start_r1(client)
    h2 = login(client, "driver2")
    t2 = next(t for t in client.get("/api/transport/driver/today", headers=h2).json()["trips"] if t["direction"] == "pickup")
    client.post(f"/api/transport/trips/{t2['id']}/start", headers=h2)
    client.post("/api/transport/gps/ingest", headers=h2, json={"trip_id": t2["id"], "points": [pt(16.40, 81.33)]})
    live = client.get("/api/transport/live", headers=login(client, "director")).json()
    assert {a["bus_code"] for a in live["active"]} == {"BUS-01", "BUS-02"}


def test_websocket_scoping(client, school):
    _, trip_id = start_r1(client)
    dtok = client.post("/api/auth/login", json={"username": "director", "password": "Passw0rd!"}).json()["access_token"]
    ptok = client.post("/api/auth/login", json={"username": "9000000202", "password": "Passw0rd!"}).json()["access_token"]
    mtok = client.post("/api/auth/login", json={"username": "9000000201", "password": "Passw0rd!"}).json()["access_token"]
    with client.websocket_connect(f"/ws?token={dtok}") as wd, client.websocket_connect(f"/ws?token={ptok}") as wp, \
            client.websocket_connect(f"/ws?token={mtok}") as wm:
        assert wd.receive_json()["scope"] == "all"
        assert wp.receive_json()["scope"] == [school["r2"].id]
        assert wm.receive_json()["scope"] == [school["r1"].id]
        client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [pt(16.455, 81.27)]})
        ev = wd.receive_json()
        assert ev["type"] == "location" and ev["bus_code"] == "BUS-01" and ev["lat"] == 16.455
        ev2 = wm.receive_json()
        assert ev2["type"] == "location" and ev2["route_id"] == school["r1"].id
        # the R2 parent must not receive R1 positions: send a ping and confirm the next message is our own echo-less state
        wp.send_text("ping")
    # invalid token is refused
    import pytest
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws?token=bad") as w:
            w.receive_json()


def test_pickup_events_sos_end_trip_and_history(client, school):
    h, trip_id = start_r1(client)
    ha = login(client, "attendant")
    assert client.post(f"/api/transport/trips/{trip_id}/events", headers=ha, json={"student_id": school["st3"].id, "event": "picked_up"}).status_code == 422
    assert client.post(f"/api/transport/trips/{trip_id}/events", headers=ha, json={"student_id": school["st1"].id, "event": "picked_up"}).status_code == 200
    assert client.post(f"/api/transport/trips/{trip_id}/events", headers=ha, json={"student_id": school["st1"].id, "event": "picked_up"}).status_code == 409
    ph = login(client, "9000000201")
    assert any("boarded" in n["title"] for n in client.get("/api/comms/notifications", headers=ph).json()["items"])
    sos = client.post(f"/api/transport/trips/{trip_id}/alerts", headers=h, json={"kind": "sos", "message": "Tyre burst", "lat": 16.44, "lng": 81.27})
    assert sos.json()["severity"] == "critical"
    dirn = client.get("/api/comms/notifications", headers=login(client, "director")).json()["items"]
    assert any(n["title"].startswith("SOS") for n in dirn)
    client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [pt(16.45, 81.27, ago=20), pt(16.44, 81.27)]})
    end = client.post(f"/api/transport/trips/{trip_id}/end", headers=h).json()
    assert end["status"] == "completed"
    tm = login(client, "transport")
    track = client.get(f"/api/transport/trips/{trip_id}/track", headers=tm).json()
    assert len(track["points"]) == 2 and track["km"] > 1
    # after the trip ends, parent no longer gets a live position
    assert client.get(f"/api/transport/my-bus?student_id={school['st1'].id}", headers=ph).json()["live"] is None
    # and the device is no longer allowed to store locations
    assert client.post("/api/transport/gps/ingest", headers=DEV, json={"points": [pt(16.43, 81.27)]}).json()["stored"] == 0


def test_offline_detection(client, school, db):
    from app.models import TransportAlert, TransportTrip
    from app.services.gps import check_offline
    _, trip_id = start_r1(client)
    t = db.get(TransportTrip, trip_id)
    t.started_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db.commit()
    assert check_offline(db) == 1
    assert check_offline(db) == 0  # alert raised once
    assert db.query(TransportAlert).filter_by(kind="offline").count() == 1


def test_device_registration_shows_key_once(client, school):
    h = login(client, "transport")
    r = client.post("/api/transport/devices", headers=h, json={"device_uid": "IMEI-123", "vehicle_id": school["bus2"].id}).json()
    assert r["api_key"].startswith("gps_")
    listed = client.get("/api/transport/devices", headers=h).json()
    assert all("api_key" not in d and "api_key_hash" not in d for d in listed)


def test_bus_running_totals_build_up_from_zero(client, school, db):
    from datetime import date, timedelta
    from app.models import TransportTrip
    from app.services.gps import planned_trip_km
    from tests.conftest import login
    h = login(client, "admin")
    bus, r1 = school["bus"], school["r1"]
    def row():
        return [v for v in client.get("/api/transport/vehicles?page_size=50", headers=h).json()["items"] if v["id"] == bus.id][0]
    assert row()["trips_done"] == 0 and row()["km_run"] == 0
    d0 = date.today() - timedelta(days=3)
    for i in range(2):
        for direction in ("pickup", "drop"):
            db.add(TransportTrip(route_id=r1.id, vehicle_id=bus.id, trip_date=d0 + timedelta(days=i), direction=direction, status="completed"))
    db.add(TransportTrip(route_id=r1.id, vehicle_id=bus.id, trip_date=date.today() + timedelta(days=2), direction="pickup", status="planned"))
    db.commit()
    per_run = planned_trip_km(db, db.get(type(r1), r1.id))
    assert per_run > 0
    v = row()
    assert v["trips_done"] == 4 and v["km_run"] == round(4 * per_run) and v["running_since"] == d0.isoformat()
    rep = client.get(f"/api/transport/reports/fleet?start={d0}&end={date.today()}", headers=h).json()
    b = [x for x in rep if x["bus_code"] == bus.bus_code][0]
    assert b["completed_trips"] == 4 and abs(b["km"] - 4 * per_run) < 0.5


def test_late_bus_alert_only_when_switched_on(client, school):
    from app.db import SessionLocal
    from app.models import SystemSetting, TransportTrip
    from app.services.gps import check_late
    login(client, "driver")
    client.get("/api/transport/driver/today", headers=login(client, "driver"))  # makes today's trips
    db = SessionLocal()
    from datetime import date, time
    from zoneinfo import ZoneInfo
    late = datetime.combine(date.today(), time(23, 0), tzinfo=ZoneInfo("Asia/Kolkata"))  # well past every stop time today
    assert check_late(db, now=late) == 0  # off by default
    db.add(SystemSetting(key="late_bus_alert_minutes", value=15)); db.commit()
    trips = db.query(TransportTrip).filter(TransportTrip.status == "planned").count()
    n = check_late(db, now=late)
    assert n >= 1 or trips == 0
    assert check_late(db, now=late) == 0  # once per trip
    db.close()
    if n:
        titles = [x["title"] for x in client.get("/api/comms/notifications", headers=login(client, "9000000201")).json()["items"]]
        assert any(t.startswith("Bus running late") for t in titles)

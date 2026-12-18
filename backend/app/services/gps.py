"""GPS ingestion, geofencing, stop arrival detection, ETA, offline detection. Locations come only from real
devices (hardware tracker or the driver's phone) — or from the clearly-labelled test client in development."""
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (Geofence, Guardian, Role, StudentGuardian, StudentTransportAssignment, TransportAlert, TransportRoute,
                      TransportTrip, User, UserRoleAssignment, Vehicle, VehicleLocation)
from .infra import cache, hub
from .notify import notify

EARTH_M = 6_371_000


def haversine(lat1, lng1, lat2, lng2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


def utc(d: datetime) -> datetime:
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def school_point(db: Session) -> tuple[float, float, int]:
    g = db.scalar(select(Geofence).where(Geofence.kind == "school", Geofence.is_archived.is_(False)))
    if g:
        return g.latitude, g.longitude, g.radius_m
    return settings.SCHOOL_LAT, settings.SCHOOL_LNG, 150


def guardians_for_stop(db: Session, route_id: int, stop_id: int | None, direction: str) -> list[int]:
    stmt = select(StudentTransportAssignment).where(StudentTransportAssignment.route_id == route_id,
                                                    StudentTransportAssignment.is_active.is_(True))
    if stop_id is not None:
        col = StudentTransportAssignment.pickup_stop_id if direction == "pickup" else StudentTransportAssignment.drop_stop_id
        stmt = stmt.where(col == stop_id)
    sids = [a.student_id for a in db.scalars(stmt)]
    if not sids:
        return []
    return [u for u in db.scalars(select(Guardian.user_id).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
                                  .where(StudentGuardian.student_id.in_(sids), StudentGuardian.verified.is_(True))) if u]


def staff_with_roles(db: Session, roles: list[str]) -> list[int]:
    from ..models import User
    return list(db.scalars(select(UserRoleAssignment.user_id).join(Role).join(User, User.id == UserRoleAssignment.user_id)
                           .where(Role.code.in_(roles), User.status == "active")))


def ordered_stops(route: TransportRoute, direction: str):
    stops = [rs for rs in route.stops if not rs.is_archived]
    return stops if direction == "pickup" else list(reversed(stops))


def eta_minutes(db: Session, trip: TransportTrip, lat: float, lng: float, speed_kmph: float | None) -> dict[int, float]:
    """Remaining stops → minutes, following stop order. Uses live speed when moving, else a 25 km/h rural average."""
    route = db.get(TransportRoute, trip.route_id)
    progress = trip.stop_progress or {}
    v = (speed_kmph if speed_kmph and speed_kmph > 8 else 25) * 1000 / 60  # m/min
    out, dist, plat, plng = {}, 0.0, lat, lng
    for rs in ordered_stops(route, trip.direction):
        if progress.get(str(rs.stop_id), {}).get("arrive"):
            continue
        dist += haversine(plat, plng, rs.stop.latitude, rs.stop.longitude) * 1.25  # road-factor
        plat, plng = rs.stop.latitude, rs.stop.longitude
        out[rs.stop_id] = round(dist / v, 1)
    if trip.direction == "pickup":
        sl, sg, _ = school_point(db)
        dist += haversine(plat, plng, sl, sg) * 1.25
        out[0] = round(dist / v, 1)  # 0 = school
    return out


def _event(db: Session, trip: TransportTrip, key: str, kind: str, when: str) -> bool:
    prog = dict(trip.stop_progress or {})
    entry = dict(prog.get(key, {}))
    if entry.get(kind):
        return False
    entry[kind] = when
    prog[key] = entry
    trip.stop_progress = prog
    return True


def process_geofences(db: Session, trip: TransportTrip, lat: float, lng: float, when: datetime, loop=None):
    route = db.get(TransportRoute, trip.route_id)
    iso = when.isoformat()
    for rs in ordered_stops(route, trip.direction):
        d = haversine(lat, lng, rs.stop.latitude, rs.stop.longitude)
        radius = rs.stop.geofence_radius_m or settings.GPS_ARRIVE_METERS
        key = str(rs.stop_id)
        if d <= settings.GPS_APPROACH_METERS and _event(db, trip, key, "approach", iso):
            notify(db, guardians_for_stop(db, route.id, rs.stop_id, trip.direction),
                   f"Bus approaching {rs.stop.name}", f"Route {route.route_number} is about {int(d)} m away.", "transport",
                   channels=("whatsapp", "sms"), loop=loop)
        if d <= radius and _event(db, trip, key, "arrive", iso):
            notify(db, guardians_for_stop(db, route.id, rs.stop_id, trip.direction),
                   f"Bus reached {rs.stop.name}", f"Route {route.route_number} has reached your stop.", "transport",
                   channels=("whatsapp", "sms"), loop=loop)
    sl, sg, sr = school_point(db)
    ds = haversine(lat, lng, sl, sg)
    if trip.direction == "pickup":
        if ds <= settings.GPS_APPROACH_METERS * 2 and _event(db, trip, "school", "approach", iso):
            notify(db, guardians_for_stop(db, route.id, None, "pickup"), "Bus approaching school",
                   f"Route {route.route_number} is nearly at school.", "transport", channels=(), loop=loop)
        if ds <= sr and _event(db, trip, "school", "arrive", iso):
            notify(db, guardians_for_stop(db, route.id, None, "pickup"), "Bus reached school",
                   f"Route {route.route_number} has arrived at school.", "transport", channels=("whatsapp",), loop=loop)
    else:
        if ds > sr and _event(db, trip, "school", "depart", iso):
            notify(db, guardians_for_stop(db, route.id, None, "drop"), "Bus left school",
                   f"Route {route.route_number} has started the return trip.", "transport", channels=(), loop=loop)


def ingest_point(db: Session, *, vehicle: Vehicle, trip: TransportTrip, lat: float, lng: float, speed: float | None,
                 heading: float | None, accuracy: float | None, recorded_at: datetime, device_status: str, source: str,
                 device_id: int | None = None, loop=None) -> dict:
    loc = VehicleLocation(vehicle_id=vehicle.id, trip_id=trip.id, device_id=device_id, latitude=lat, longitude=lng,
                          speed_kmph=speed, heading=heading, accuracy_m=accuracy, recorded_at=utc(recorded_at),
                          device_status=device_status or "ok", source=source)
    db.add(loc)
    latest = cache.get_json(f"veh:{vehicle.id}")
    is_newest = not latest or latest.get("recorded_at", "") <= loc.recorded_at.isoformat()
    if is_newest:
        process_geofences(db, trip, lat, lng, loc.recorded_at, loop)
        if speed and speed > float(_setting(db, "overspeed_kmph", 60)):
            last = cache.get_json(f"overspeed:{trip.id}")
            if not last or (utc(datetime.fromisoformat(last["at"])) < loc.recorded_at - timedelta(minutes=5)):
                db.add(TransportAlert(vehicle_id=vehicle.id, trip_id=trip.id, kind="overspeed", severity="medium",
                                      message=f"{speed:.0f} km/h", latitude=lat, longitude=lng))
                cache.set_json(f"overspeed:{trip.id}", {"at": loc.recorded_at.isoformat()})
    db.flush()
    state = {"type": "location", "vehicle_id": vehicle.id, "bus_code": vehicle.bus_code, "registration_number": vehicle.registration_number,
             "trip_id": trip.id, "route_id": trip.route_id, "direction": trip.direction, "lat": lat, "lng": lng, "speed": speed,
             "heading": heading, "accuracy": accuracy, "recorded_at": loc.recorded_at.isoformat(), "source": source,
             "device_status": loc.device_status, "eta": eta_minutes(db, trip, lat, lng, speed), "progress": trip.stop_progress}
    if is_newest:
        cache.set_json(f"veh:{vehicle.id}", state)
        cache.delete(f"offline:{trip.id}")
        hub.publish_threadsafe(state, loop)
    return state


def _setting(db: Session, key: str, default):
    from ..models import SystemSetting
    s = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
    return s.value if s and s.value is not None else default


def check_offline(db: Session, loop=None) -> int:
    """Raise one 'offline' alert per active trip whose device stopped reporting."""
    n = 0
    now = datetime.now(timezone.utc)
    for trip in db.scalars(select(TransportTrip).where(TransportTrip.status == "started")):
        latest = cache.get_json(f"veh:{trip.vehicle_id}")
        last_at = utc(datetime.fromisoformat(latest["recorded_at"])) if latest and latest.get("trip_id") == trip.id else utc(trip.started_at or now)
        if (now - last_at).total_seconds() > settings.GPS_OFFLINE_SECONDS and not cache.get_json(f"offline:{trip.id}"):
            v = db.get(Vehicle, trip.vehicle_id)
            db.add(TransportAlert(vehicle_id=trip.vehicle_id, trip_id=trip.id, kind="offline", severity="high",
                                  message=f"No GPS update from {v.bus_code} for {int((now - last_at).total_seconds() // 60)} min"))
            notify(db, staff_with_roles(db, ["transport_manager"]), f"GPS offline: {v.bus_code}",
                   "The tracker or driver app has stopped sending location.", "transport", channels=("sms",), loop=loop)
            cache.set_json(f"offline:{trip.id}", {"at": now.isoformat()})
            hub.publish_threadsafe({"type": "alert", "kind": "offline", "vehicle_id": v.id, "route_id": trip.route_id,
                                    "message": f"GPS offline: {v.bus_code}"}, loop)
            n += 1
    db.commit()
    return n


def purge_old_locations(db: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.GPS_RETENTION_DAYS)
    rows = db.scalars(select(VehicleLocation).where(VehicleLocation.recorded_at < cutoff)).all()
    for r in rows:
        db.delete(r)
    db.commit()
    return len(rows)


def planned_trip_km(db: Session, route: TransportRoute) -> float:
    """Road distance of one run on a route without GPS: school to each stop in order, out and back, with a 1.3 road factor."""
    sl, sg, _ = school_point(db)
    pts = [(sl, sg)] + [(rs.stop.latitude, rs.stop.longitude) for rs in route.stops]
    one_way = sum(haversine(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])) / 1000
    return round(one_way * 1.3 * 2, 1)


def route_km(points: list[VehicleLocation]) -> float:
    return round(sum(haversine(a.latitude, a.longitude, b.latitude, b.longitude) for a, b in zip(points, points[1:])) / 1000, 2)


def check_late(db: Session, loop=None, now: datetime | None = None) -> int:
    """Late-bus alert: a planned trip that hasn't started N minutes after its first stop time tells the route's parents
    and the transport manager once. Off until the 'late_bus_alert_minutes' setting is above 0."""
    from zoneinfo import ZoneInfo
    mins = int(_setting(db, "late_bus_alert_minutes", 0) or 0)
    if mins <= 0:
        return 0
    local = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("Asia/Kolkata"))
    n = 0
    for trip in db.scalars(select(TransportTrip).where(TransportTrip.trip_date == local.date(), TransportTrip.status == "planned")):
        if db.scalar(select(TransportAlert.id).where(TransportAlert.trip_id == trip.id, TransportAlert.kind == "delay")):
            continue
        route = db.get(TransportRoute, trip.route_id)
        times = [(rs.pickup_time if trip.direction == "pickup" else rs.drop_time) for rs in route.stops]
        times = [t for t in times if t]
        if not times:
            continue
        due = datetime.combine(local.date(), min(times), tzinfo=local.tzinfo) + timedelta(minutes=mins)
        if local < due:
            continue
        v = db.get(Vehicle, trip.vehicle_id)
        msg = f"Route {route.route_number} {'pickup' if trip.direction == 'pickup' else 'drop'} has not started yet. We will update you when it moves."
        db.add(TransportAlert(vehicle_id=trip.vehicle_id, trip_id=trip.id, kind="delay", severity="medium", message=msg))
        notify(db, guardians_for_stop(db, route.id, None, trip.direction), f"Bus running late: Route {route.route_number}", msg, "transport",
               channels=("whatsapp",), loop=loop)
        notify(db, staff_with_roles(db, ["transport_manager"]), f"Late: {v.bus_code if v else ''} (Route {route.route_number})", msg,
               "transport_alert", channels=(), loop=loop)
        db.flush()
        n += 1
    db.commit()
    return n

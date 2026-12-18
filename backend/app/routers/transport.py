"""Transport: fleet, routes, stops, assignments, trips, GPS ingestion, live tracking (role-scoped), alerts, driver/attendant apps."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..crud import crud_router, export_rows
from ..db import SessionLocal, get_db
from ..deps import (Principal, accessible_student_ids, audit, current, parent_student_ids, principal_from_token, require,
                    staff_for, student_for, to_dict)
from ..models import (FuelRecord, GPSDevice, Geofence, Guardian, PickupDropEvent, RouteStop, Staff, Student, StudentGuardian,
                      StudentTransportAssignment, TransportAlert, TransportRoute, TransportStop, TransportTrip, Vehicle,
                      VehicleLocation, VehicleMaintenance)
from ..security import hash_secret, new_api_key
from ..services.gps import eta_minutes, guardians_for_stop, ingest_point, planned_trip_km, route_km, staff_with_roles
from ..services.infra import cache, hub
from ..services.notify import notify

router = APIRouter(prefix="/api/transport", tags=["transport"])


def _veh_ser(db, v: Vehicle):
    d, a = db.get(Staff, v.driver_staff_id) if v.driver_staff_id else None, db.get(Staff, v.attendant_staff_id) if v.attendant_staff_id else None
    today = date.today()
    soon = [k for k in ("insurance_expiry", "fitness_expiry", "permit_expiry", "pollution_expiry")
            if getattr(v, k) and getattr(v, k) <= today + timedelta(days=30)]
    dev = db.scalar(select(GPSDevice).where(GPSDevice.vehicle_id == v.id, GPSDevice.status == "active"))
    run = _vehicle_running(db, v.id)
    return {"driver_name": d.full_name if d else "", "attendant_name": a.full_name if a else "", "expiring_soon": soon,
            "gps_device_uid": dev.device_uid if dev else "", **run}


def _year_start(db) -> date:
    """Running totals count from the school's reopening day: the first trip on record this year, else 1 June."""
    first = db.scalar(select(func.min(TransportTrip.trip_date)).where(TransportTrip.is_archived.is_(False)))
    return first or date(date.today().year if date.today().month >= 6 else date.today().year - 1, 6, 1)


def _vehicle_running(db, vehicle_id: int, end: date | None = None) -> dict:
    """Trips run and km covered by a bus since reopening, starting from 0. GPS distance where recorded, else the route's planned distance."""
    end = end or date.today()
    start = _year_start(db)
    km, done = 0.0, 0
    rows = db.execute(select(TransportTrip.route_id, func.count(TransportTrip.id)).where(
        TransportTrip.vehicle_id == vehicle_id, TransportTrip.status == "completed", TransportTrip.is_archived.is_(False),
        TransportTrip.trip_date.between(start, end)).group_by(TransportTrip.route_id)).all()
    for route_id, n in rows:
        r = db.get(TransportRoute, route_id)
        done += n
        km += n * (planned_trip_km(db, r) if r else 0)
    fuel = db.execute(select(func.coalesce(func.sum(FuelRecord.litres), 0), func.coalesce(func.sum(FuelRecord.cost), 0)).where(
        FuelRecord.vehicle_id == vehicle_id, FuelRecord.is_archived.is_(False), FuelRecord.date.between(start, end))).one()
    mc = db.scalar(select(func.coalesce(func.sum(VehicleMaintenance.cost), 0)).where(
        VehicleMaintenance.vehicle_id == vehicle_id, VehicleMaintenance.is_archived.is_(False), VehicleMaintenance.date.between(start, end)))
    return {"running_since": start.isoformat(), "trips_done": done, "km_run": round(km),
            "fuel_litres_to_date": round(float(fuel[0])), "fuel_cost_to_date": float(fuel[1]), "maintenance_cost_to_date": float(mc)}


def _route_ser(db, r: TransportRoute):
    v = db.get(Vehicle, r.vehicle_id) if r.vehicle_id else None
    n = db.scalar(select(func.count()).select_from(StudentTransportAssignment).where(
        StudentTransportAssignment.route_id == r.id, StudentTransportAssignment.is_active.is_(True)))
    return {"vehicle": v.bus_code if v else "", "students": n,
            "stops": [{"id": rs.id, "stop_id": rs.stop_id, "sequence": rs.sequence, "name": rs.stop.name, "lat": rs.stop.latitude,
                       "lng": rs.stop.longitude, "pickup_time": rs.pickup_time.strftime("%H:%M") if rs.pickup_time else "",
                       "drop_time": rs.drop_time.strftime("%H:%M") if rs.drop_time else ""} for rs in r.stops if not rs.is_archived]}


def _assign_ser(db, a):
    s, r = db.get(Student, a.student_id), db.get(TransportRoute, a.route_id)
    ps, ds = db.get(TransportStop, a.pickup_stop_id), db.get(TransportStop, a.drop_stop_id)
    return {"student_name": s.full_name if s else "", "section_label": s.section.label if s and s.section else "",
            "route_name": f"{r.route_number} {r.name}" if r else "", "pickup_stop": ps.name if ps else "", "drop_stop": ds.name if ds else ""}


def _assign_save(db, p, a: StudentTransportAssignment, data, is_new):
    stop_ids = set(db.scalars(select(RouteStop.stop_id).where(RouteStop.route_id == a.route_id, RouteStop.is_archived.is_(False))))
    if a.pickup_stop_id not in stop_ids or a.drop_stop_id not in stop_ids:
        raise HTTPException(422, "Pickup and drop stops must be stops on the selected route")
    if a.is_active:
        other = db.scalar(select(StudentTransportAssignment).where(StudentTransportAssignment.student_id == a.student_id,
                                                                   StudentTransportAssignment.is_active.is_(True),
                                                                   StudentTransportAssignment.id != (a.id or 0)))
        if other:
            other.is_active = False
        r = db.get(TransportRoute, a.route_id)
        v = db.get(Vehicle, r.vehicle_id) if r.vehicle_id else None
        if v:
            n = db.scalar(select(func.count()).select_from(StudentTransportAssignment).where(
                StudentTransportAssignment.route_id == r.id, StudentTransportAssignment.is_active.is_(True),
                StudentTransportAssignment.id != (a.id or 0)))
            if n >= v.capacity:
                raise HTTPException(409, f"{v.bus_code} is full ({v.capacity} seats)")


def _rs_save(db, p, rs: RouteStop, data, is_new):
    if not db.get(TransportStop, rs.stop_id) or not db.get(TransportRoute, rs.route_id):
        raise HTTPException(422, "Route or stop not found")


def _alert_ser(db, a):
    v = db.get(Vehicle, a.vehicle_id) if a.vehicle_id else None
    return {"bus_code": v.bus_code if v else ""}


vehicles = crud_router(Vehicle, "/api/transport/vehicles", "transport", search=["bus_code", "registration_number", "model"], serializer=_veh_ser, default_sort="bus_code")
stops = crud_router(TransportStop, "/api/transport/stops", "transport", search=["name", "landmark"], default_sort="name")
routes = crud_router(TransportRoute, "/api/transport/routes", "transport", search=["route_number", "name"], serializer=_route_ser, default_sort="route_number")
route_stops = crud_router(RouteStop, "/api/transport/route-stops", "transport", before_save=_rs_save, default_sort="sequence")
assignments = crud_router(StudentTransportAssignment, "/api/transport/assignments", "transport", serializer=_assign_ser, before_save=_assign_save)
maintenance = crud_router(VehicleMaintenance, "/api/transport/maintenance", "transport", search=["kind", "description"], default_sort="-date")
fuel = crud_router(FuelRecord, "/api/transport/fuel", "transport", default_sort="-date")
geofences = crud_router(Geofence, "/api/transport/geofences", "transport", search=["name"])
alerts_crud = crud_router(TransportAlert, "/api/transport/alerts", "transport", serializer=_alert_ser, default_sort="-id")


def _404(what="Not found"):
    raise HTTPException(404, what)


# ── GPS devices ──
class DeviceIn(BaseModel):
    device_uid: str = Field(min_length=3, max_length=64)
    kind: str = Field(default="hardware", pattern=r"^(hardware|mobile_app)$")
    vehicle_id: int | None = None


@router.get("/devices")
def list_devices(db: Session = Depends(get_db), p: Principal = Depends(require("gps:read"))):
    out = []
    for d in db.scalars(select(GPSDevice).where(GPSDevice.is_archived.is_(False))):
        v = db.get(Vehicle, d.vehicle_id) if d.vehicle_id else None
        online = bool(d.last_seen_at and (datetime.now(timezone.utc) - _utc(d.last_seen_at)).total_seconds() < settings.GPS_OFFLINE_SECONDS)
        out.append(to_dict(d, extra={"bus_code": v.bus_code if v else "", "online": online}))
    return out


def _utc(d):
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d


@router.post("/devices", status_code=201, summary="Register a GPS tracker; the API key is shown ONCE — configure it in the device")
def add_device(body: DeviceIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("gps:write"))):
    if db.scalar(select(GPSDevice.id).where(GPSDevice.device_uid == body.device_uid)):
        raise HTTPException(409, "Device already registered")
    key = new_api_key()
    d = GPSDevice(device_uid=body.device_uid, kind=body.kind, vehicle_id=body.vehicle_id, api_key_hash=hash_secret(key))
    db.add(d)
    db.flush()
    audit(db, p, "create", "gps_devices", d.id, request=request)
    db.commit()
    return {**to_dict(d), "api_key": key, "ingest_url": "/api/transport/gps/ingest",
            "headers": {"X-Device-Id": d.device_uid, "X-Device-Key": "<api_key>"}}


@router.post("/devices/{did}/rotate-key")
def rotate(did: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("gps:write"))):
    d = db.get(GPSDevice, did) or _404()
    key = new_api_key()
    d.api_key_hash = hash_secret(key)
    audit(db, p, "rotate_key", "gps_devices", did, request=request)
    db.commit()
    return {"api_key": key}


@router.patch("/devices/{did}")
def update_device(did: int, body: dict, db: Session = Depends(get_db), p: Principal = Depends(require("gps:write"))):
    d = db.get(GPSDevice, did) or _404()
    for k in ("vehicle_id", "status", "kind"):
        if k in body:
            setattr(d, k, body[k])
    db.commit()
    return to_dict(d)


# ── trips ──
def _trip_ser(db, t: TransportTrip):
    r, v = db.get(TransportRoute, t.route_id), db.get(Vehicle, t.vehicle_id)
    d = db.get(Staff, t.driver_staff_id) if t.driver_staff_id else None
    return {"route_number": r.route_number if r else "", "route_name": r.name if r else "", "bus_code": v.bus_code if v else "",
            "registration_number": v.registration_number if v else "", "driver_name": d.full_name if d else ""}


@router.get("/trips")
def list_trips(on: date | None = None, status: str | None = None, route_id: int | None = None, db: Session = Depends(get_db),
               p: Principal = Depends(require("transport:read"))):
    stmt = select(TransportTrip)
    if on:
        stmt = stmt.where(TransportTrip.trip_date == on)
    if status:
        stmt = stmt.where(TransportTrip.status == status)
    if route_id:
        stmt = stmt.where(TransportTrip.route_id == route_id)
    return [to_dict(t, extra=_trip_ser(db, t)) for t in db.scalars(stmt.order_by(TransportTrip.trip_date.desc(), TransportTrip.id.desc()).limit(300))]


def ensure_trips(db: Session, on: date, route_ids: list[int] | None = None) -> int:
    n = 0
    stmt = select(TransportRoute).where(TransportRoute.status == "active", TransportRoute.is_archived.is_(False), TransportRoute.vehicle_id.is_not(None))
    if route_ids:
        stmt = stmt.where(TransportRoute.id.in_(route_ids))
    for r in db.scalars(stmt):
        v = db.get(Vehicle, r.vehicle_id)
        if v.status != "active":
            continue
        for direction in ("pickup", "drop"):
            if not db.scalar(select(TransportTrip.id).where(TransportTrip.route_id == r.id, TransportTrip.trip_date == on,
                                                            TransportTrip.direction == direction)):
                db.add(TransportTrip(route_id=r.id, vehicle_id=v.id, driver_staff_id=v.driver_staff_id, attendant_staff_id=v.attendant_staff_id,
                                     trip_date=on, direction=direction))
                n += 1
    db.flush()
    return n


class ScheduleIn(BaseModel):
    on: date
    route_ids: list[int] | None = None


@router.post("/trips/schedule", summary="Create the day's planned pickup & drop trips for every active route")
def schedule(body: ScheduleIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("transport:write"))):
    n = ensure_trips(db, body.on, body.route_ids)
    audit(db, p, "schedule", "transport_trips", None, after={"date": body.on.isoformat(), "created": n}, request=request)
    db.commit()
    return {"ok": True, "created": n}


def _driver_trip(db: Session, p: Principal, trip_id: int, allow_attendant: bool = True) -> TransportTrip:
    t = db.get(TransportTrip, trip_id) or _404("Trip not found")
    if p.can("transport:write"):
        return t
    st = staff_for(db, p)
    ok = st and (t.driver_staff_id == st.id or (allow_attendant and t.attendant_staff_id == st.id))
    if not ok:
        raise HTTPException(403, "This trip is not assigned to you")
    return t


@router.get("/driver/today", summary="Driver / attendant: today's assigned trips")
def driver_today(db: Session = Depends(get_db), p: Principal = Depends(current)):
    st = staff_for(db, p)
    if not st or not p.has_role("driver", "attendant"):
        raise HTTPException(403, "Driver or attendant access only")
    today = date.today()
    mine = or_(Vehicle.driver_staff_id == st.id, Vehicle.attendant_staff_id == st.id)
    route_ids = list(db.scalars(select(TransportRoute.id).join(Vehicle, Vehicle.id == TransportRoute.vehicle_id).where(mine)))
    if route_ids:
        ensure_trips(db, today, route_ids)
        db.commit()
    trips = db.scalars(select(TransportTrip).where(TransportTrip.trip_date == today,
                                                   or_(TransportTrip.driver_staff_id == st.id, TransportTrip.attendant_staff_id == st.id))
                       .order_by(TransportTrip.direction.desc())).all()
    v = db.scalar(select(Vehicle).where(mine))
    out = []
    for t in trips:
        r = db.get(TransportRoute, t.route_id)
        out.append(to_dict(t, extra={**_trip_ser(db, t), "stops": _route_ser(db, r)["stops"]}))
    return {"staff": {"id": st.id, "name": st.full_name, "type": st.staff_type, "phone": st.phone},
            "vehicle": to_dict(v, exclude={"insurance_policy"}) if v else None, "trips": out,
            "transport_manager_phones": [s.phone for s in db.scalars(select(Staff).where(
                Staff.user_id.in_(staff_with_roles(db, ["transport_manager"]) or [-1]))) if s.phone]}


@router.post("/trips/{trip_id}/start", summary="Driver starts the trip — location sharing is allowed only while a trip is started")
def start_trip(trip_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    t = _driver_trip(db, p, trip_id, allow_attendant=False)
    if t.status != "planned":
        raise HTTPException(409, f"Trip is {t.status}")
    if t.trip_date != date.today():
        raise HTTPException(409, "Only today's trips can be started")
    if db.scalar(select(TransportTrip.id).where(TransportTrip.vehicle_id == t.vehicle_id, TransportTrip.status == "started")):
        raise HTTPException(409, "This bus already has a trip in progress")
    t.status, t.started_at = "started", datetime.now(timezone.utc)
    r = db.get(TransportRoute, t.route_id)
    notify(db, guardians_for_stop(db, r.id, None, t.direction), "Bus started",
           f"Route {r.route_number} has started its {'morning pickup' if t.direction == 'pickup' else 'return'} trip.", "transport",
           channels=(), loop=getattr(request.app.state, "loop", None))
    hub.publish_threadsafe({"type": "trip", "status": "started", "trip_id": t.id, "route_id": t.route_id, "vehicle_id": t.vehicle_id},
                           getattr(request.app.state, "loop", None))
    audit(db, p, "start", "transport_trips", t.id, request=request)
    db.commit()
    return to_dict(t, extra=_trip_ser(db, t))


@router.post("/trips/{trip_id}/end")
def end_trip(trip_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    t = _driver_trip(db, p, trip_id, allow_attendant=False)
    if t.status != "started":
        raise HTTPException(409, "Trip is not in progress")
    t.status, t.ended_at = "completed", datetime.now(timezone.utc)
    # missed stops: stops never reached during the trip
    r = db.get(TransportRoute, t.route_id)
    missed = [rs.stop.name for rs in r.stops if not rs.is_archived and not (t.stop_progress or {}).get(str(rs.stop_id), {}).get("arrive")]
    if missed and t.stop_progress:
        db.add(TransportAlert(vehicle_id=t.vehicle_id, trip_id=t.id, kind="missed_stop", severity="medium",
                              message="Stops not reached by GPS: " + ", ".join(missed)))
    cache.delete(f"veh:{t.vehicle_id}")
    loop = getattr(request.app.state, "loop", None)
    notify(db, guardians_for_stop(db, r.id, None, t.direction), "Trip completed", f"Route {r.route_number} has completed its trip.",
           "transport", channels=(), loop=loop)
    hub.publish_threadsafe({"type": "trip", "status": "completed", "trip_id": t.id, "route_id": t.route_id, "vehicle_id": t.vehicle_id}, loop)
    audit(db, p, "end", "transport_trips", t.id, request=request)
    db.commit()
    return to_dict(t, extra={**_trip_ser(db, t), "missed_stops": missed})


@router.post("/trips/{trip_id}/cancel")
def cancel_trip(trip_id: int, request: Request, reason: str = "", db: Session = Depends(get_db), p: Principal = Depends(require("transport:write"))):
    t = db.get(TransportTrip, trip_id) or _404()
    if t.status in ("completed", "cancelled"):
        raise HTTPException(409, f"Trip already {t.status}")
    t.status, t.notes = "cancelled", reason
    r = db.get(TransportRoute, t.route_id)
    notify(db, guardians_for_stop(db, r.id, None, t.direction), "Trip cancelled", f"Route {r.route_number}: {reason}", "transport",
           loop=getattr(request.app.state, "loop", None))
    audit(db, p, "cancel", "transport_trips", t.id, reason=reason, request=request)
    db.commit()
    return to_dict(t)


@router.get("/trips/{trip_id}/manifest", summary="Passenger list (driver: names + stops only; attendant: + emergency contact, logged)")
def manifest(trip_id: int, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    t = _driver_trip(db, p, trip_id)
    st = staff_for(db, p)
    is_attendant = p.can("transport:read") or (st and t.attendant_staff_id == st.id)
    events = {}
    for e in db.scalars(select(PickupDropEvent).where(PickupDropEvent.trip_id == t.id).order_by(PickupDropEvent.id)):
        events.setdefault(e.student_id, []).append(e.event)
    rows = []
    for a in db.scalars(select(StudentTransportAssignment).where(StudentTransportAssignment.route_id == t.route_id,
                                                                 StudentTransportAssignment.is_active.is_(True))):
        s = db.get(Student, a.student_id)
        stop = db.get(TransportStop, a.pickup_stop_id if t.direction == "pickup" else a.drop_stop_id)
        row = {"student_id": s.id, "name": s.full_name, "class": s.section.label if s.section else "", "stop_id": stop.id, "stop": stop.name,
               "events": events.get(s.id, [])}
        if is_attendant:
            g = db.scalar(select(Guardian).join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id).where(
                StudentGuardian.student_id == s.id, StudentGuardian.is_emergency_contact.is_(True)))
            row["emergency_contact"] = {"name": g.full_name, "phone": g.phone} if g else None
        rows.append(row)
    if is_attendant:
        audit(db, p, "view_sensitive", "transport.manifest", t.id, request=request)
        db.commit()
    route = db.get(TransportRoute, t.route_id)
    order = {rs.stop_id: rs.sequence for rs in route.stops}
    rows.sort(key=lambda r: (order.get(r["stop_id"], 99) * (1 if t.direction == "pickup" else -1), r["name"]))
    return {"trip": to_dict(t, extra=_trip_ser(db, t)), "passengers": rows}


class PDEventIn(BaseModel):
    student_id: int
    event: str = Field(pattern=r"^(picked_up|dropped|absent)$")
    lat: float | None = None
    lng: float | None = None


@router.post("/trips/{trip_id}/events", summary="Confirm pickup / drop / absent for a passenger (notifies parents)")
def pd_event(trip_id: int, body: PDEventIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    t = _driver_trip(db, p, trip_id)
    if t.status != "started":
        raise HTTPException(409, "Start the trip first")
    a = db.scalar(select(StudentTransportAssignment).where(StudentTransportAssignment.student_id == body.student_id,
                                                           StudentTransportAssignment.route_id == t.route_id,
                                                           StudentTransportAssignment.is_active.is_(True)))
    if not a:
        raise HTTPException(422, "Student is not on this route")
    if db.scalar(select(PickupDropEvent.id).where(PickupDropEvent.trip_id == t.id, PickupDropEvent.student_id == body.student_id,
                                                  PickupDropEvent.event == body.event)):
        raise HTTPException(409, "Already recorded")
    stop_id = a.pickup_stop_id if t.direction == "pickup" else a.drop_stop_id
    db.add(PickupDropEvent(trip_id=t.id, student_id=body.student_id, stop_id=stop_id, event=body.event, recorded_by=p.id,
                           latitude=body.lat, longitude=body.lng))
    s = db.get(Student, body.student_id)
    from .attendance import guardian_user_ids
    msg = {"picked_up": f"{s.first_name} has boarded the bus", "dropped": f"{s.first_name} has been dropped at the stop",
           "absent": f"{s.first_name} was not at the stop for pickup"}[body.event]
    notify(db, guardian_user_ids(db, s.id), msg, f"{datetime.now(timezone.utc).astimezone().strftime('%I:%M %p')}", "transport",
           channels=("whatsapp", "sms"), loop=getattr(request.app.state, "loop", None))
    db.commit()
    return {"ok": True}


class AlertIn(BaseModel):
    kind: str = Field(pattern=r"^(sos|breakdown|delay|incident)$")
    message: str = ""
    lat: float | None = None
    lng: float | None = None
    delay_minutes: int | None = None


@router.post("/trips/{trip_id}/alerts", summary="Driver/attendant raises SOS, breakdown, delay or incident")
def raise_alert(trip_id: int, body: AlertIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(current)):
    t = _driver_trip(db, p, trip_id)
    sev = {"sos": "critical", "breakdown": "high", "delay": "medium", "incident": "high"}[body.kind]
    msg = body.message or (f"Delay of about {body.delay_minutes} min" if body.delay_minutes else body.kind)
    a = TransportAlert(vehicle_id=t.vehicle_id, trip_id=t.id, kind=body.kind, severity=sev, message=msg, latitude=body.lat,
                       longitude=body.lng, raised_by=p.id)
    db.add(a)
    db.flush()
    v, r = db.get(Vehicle, t.vehicle_id), db.get(TransportRoute, t.route_id)
    loop = getattr(request.app.state, "loop", None)
    leaders = staff_with_roles(db, ["transport_manager", "super_admin", "director", "principal"] if sev in ("critical", "high") else ["transport_manager"])
    notify(db, leaders, f"{body.kind.upper()}: {v.bus_code} (Route {r.route_number})", msg, "transport_alert", loop=loop)
    if body.kind in ("delay", "breakdown"):
        notify(db, guardians_for_stop(db, r.id, None, t.direction), f"Bus {body.kind}: Route {r.route_number}", msg, "transport",
               channels=("whatsapp", "sms"), loop=loop)
    hub.publish_threadsafe({"type": "alert", "kind": body.kind, "severity": sev, "vehicle_id": v.id, "route_id": r.id,
                            "message": f"{body.kind.upper()} {v.bus_code}: {msg}", "lat": body.lat, "lng": body.lng, "alert_id": a.id}, loop)
    db.commit()
    return to_dict(a)


class AlertStatusIn(BaseModel):
    status: str = Field(pattern=r"^(acknowledged|resolved)$")


@router.post("/alerts/{aid}/status")
def alert_status(aid: int, body: AlertStatusIn, request: Request, db: Session = Depends(get_db), p: Principal = Depends(require("transport:write"))):
    a = db.get(TransportAlert, aid) or _404()
    a.status = body.status
    if body.status == "resolved":
        a.resolved_by = p.id
    audit(db, p, body.status, "transport_alerts", aid, request=request)
    db.commit()
    return to_dict(a)


# ── GPS ingestion ──
class GPSPoint(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    speed: float | None = Field(default=None, ge=0, le=200)
    heading: float | None = Field(default=None, ge=0, le=360)
    accuracy: float | None = Field(default=None, ge=0)
    timestamp: datetime
    device_status: str = "ok"

    @field_validator("timestamp")
    @classmethod
    def sane_time(cls, v: datetime):
        v = v if v.tzinfo else v.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if v > now + timedelta(minutes=2) or v < now - timedelta(hours=12):
            raise ValueError("timestamp outside the accepted window")
        return v


class IngestIn(BaseModel):
    points: list[GPSPoint] = Field(min_length=1, max_length=500)
    trip_id: int | None = None  # required for driver-app ingestion
    source: str = Field(default="hardware", pattern=r"^(hardware|mobile_app|test_client)$")


@router.post("/gps/ingest", summary="Ingest GPS points from a registered tracker (X-Device-Id/X-Device-Key) or the driver's app (Bearer token + trip_id)")
def ingest(body: IngestIn, request: Request, x_device_id: str | None = Header(None), x_device_key: str | None = Header(None),
           authorization: str | None = Header(None), db: Session = Depends(get_db)):
    from ..services.infra import limiter
    device = None
    if x_device_id:
        device = db.scalar(select(GPSDevice).where(GPSDevice.device_uid == x_device_id, GPSDevice.status == "active"))
        if not device or not x_device_key or device.api_key_hash != hash_secret(x_device_key):
            raise HTTPException(401, "Unknown device or bad key")
        if not limiter.check(f"gps:{device.id}", 240):
            raise HTTPException(429, "Too many updates")
        if not device.vehicle_id:
            raise HTTPException(409, "Device is not attached to a vehicle")
        trip = db.scalar(select(TransportTrip).where(TransportTrip.vehicle_id == device.vehicle_id, TransportTrip.status == "started"))
        device.last_seen_at = datetime.now(timezone.utc)
        if not trip:
            db.commit()  # heartbeat recorded, location discarded: tracking happens only during authorised trips
            return {"ok": True, "stored": 0, "note": "No active trip — location not stored (privacy policy)"}
        source = "test_client" if body.source == "test_client" else device.kind
    elif authorization and authorization.lower().startswith("bearer "):
        p = principal_from_token(db, authorization.split(" ", 1)[1])
        if not body.trip_id:
            raise HTTPException(422, "trip_id is required for app-based tracking")
        trip = db.get(TransportTrip, body.trip_id) or _404("Trip not found")
        st = staff_for(db, p)
        if not (p.has_role("driver") and st and trip.driver_staff_id == st.id):
            raise HTTPException(403, "Only the assigned driver can send location for this trip")
        if trip.status != "started":
            raise HTTPException(409, "Trip is not in progress — start the trip to share location")
        source = "test_client" if body.source == "test_client" else "mobile_app"
    else:
        raise HTTPException(401, "Device credentials or driver token required")
    if source == "test_client" and settings.ENV == "production":
        raise HTTPException(403, "Test client is disabled in production")
    vehicle = db.get(Vehicle, trip.vehicle_id)
    state = None
    for pt in sorted(body.points, key=lambda x: x.timestamp):
        state = ingest_point(db, vehicle=vehicle, trip=trip, lat=pt.lat, lng=pt.lng, speed=pt.speed, heading=pt.heading,
                             accuracy=pt.accuracy, recorded_at=pt.timestamp, device_status=pt.device_status, source=source,
                             device_id=device.id if device else None, loop=getattr(request.app.state, "loop", None))
    db.commit()
    return {"ok": True, "stored": len(body.points), "trip_id": trip.id, "progress": trip.stop_progress, "eta": state["eta"] if state else {}}


# ── live views ──
def _live_state(db: Session, t: TransportTrip) -> dict:
    v, r = db.get(Vehicle, t.vehicle_id), db.get(TransportRoute, t.route_id)
    latest = cache.get_json(f"veh:{v.id}")
    if not latest or latest.get("trip_id") != t.id:
        loc = db.scalar(select(VehicleLocation).where(VehicleLocation.trip_id == t.id).order_by(VehicleLocation.recorded_at.desc()))
        latest = {"lat": loc.latitude, "lng": loc.longitude, "speed": loc.speed_kmph, "heading": loc.heading, "accuracy": loc.accuracy_m,
                  "recorded_at": _utc(loc.recorded_at).isoformat(), "source": loc.source,
                  "eta": eta_minutes(db, t, loc.latitude, loc.longitude, loc.speed_kmph)} if loc else None
    online = bool(latest and (datetime.now(timezone.utc) - datetime.fromisoformat(latest["recorded_at"])).total_seconds() < settings.GPS_OFFLINE_SECONDS)
    d = db.get(Staff, t.driver_staff_id) if t.driver_staff_id else None
    return {"trip_id": t.id, "status": t.status, "direction": t.direction, "vehicle_id": v.id, "bus_code": v.bus_code,
            "registration_number": v.registration_number, "route_id": r.id, "route_number": r.route_number, "route_name": r.name,
            "driver_name": d.full_name if d else "", "started_at": t.started_at.isoformat() if t.started_at else None,
            "position": latest, "gps_online": online, "progress": t.stop_progress or {}, "stops": _route_ser(db, r)["stops"],
            "path": r.path or []}


@router.get("/live", summary="Live fleet (all active buses) — super admin, director, transport manager")
def live(db: Session = Depends(get_db), p: Principal = Depends(require("gps:view_all", "gps:read"))):
    trips = db.scalars(select(TransportTrip).where(TransportTrip.status == "started")).all()
    from ..services.gps import school_point
    sl, sg, _ = school_point(db)
    fleet = db.scalars(select(Vehicle).where(Vehicle.is_archived.is_(False))).all()
    return {"school": {"lat": sl, "lng": sg}, "active": [_live_state(db, t) for t in trips],
            "fleet": {"total": len(fleet), "active_trips": len(trips), "in_maintenance": sum(1 for v in fleet if v.status == "maintenance")},
            "open_alerts": [to_dict(a, extra=_alert_ser(db, a)) for a in db.scalars(select(TransportAlert).where(TransportAlert.status == "open").order_by(TransportAlert.id.desc()).limit(20))]}


@router.get("/my-bus", summary="Parent/student: ONLY the bus assigned to their child; live position only while that trip is active")
def my_bus(student_id: int | None = None, db: Session = Depends(get_db), p: Principal = Depends(current)):
    if p.has_role("parent"):
        kids = parent_student_ids(db, p)
        if student_id is None and kids:
            student_id = sorted(kids)[0]
        if student_id not in kids:
            raise HTTPException(403, "Not your child")
    elif p.has_role("student"):
        s = student_for(db, p)
        if not s:
            raise HTTPException(404, "No student profile")
        student_id = s.id
    else:
        raise HTTPException(403, "Parents and students only")
    a = db.scalar(select(StudentTransportAssignment).where(StudentTransportAssignment.student_id == student_id,
                                                           StudentTransportAssignment.is_active.is_(True)))
    if not a:
        return {"assigned": False}
    r = db.get(TransportRoute, a.route_id)
    v = db.get(Vehicle, r.vehicle_id) if r.vehicle_id else None
    ps, ds = db.get(TransportStop, a.pickup_stop_id), db.get(TransportStop, a.drop_stop_id)
    trip = db.scalar(select(TransportTrip).where(TransportTrip.route_id == r.id, TransportTrip.status == "started"))
    live_state = None
    if trip:
        live_state = _live_state(db, trip)
        my_stop = ps.id if trip.direction == "pickup" else ds.id
        live_state["my_stop_id"] = my_stop
        live_state["my_eta_minutes"] = (live_state["position"] or {}).get("eta", {}).get(str(my_stop)) if live_state["position"] else None
        if live_state["position"] and live_state["my_eta_minutes"] is None:
            live_state["my_eta_minutes"] = (live_state["position"].get("eta") or {}).get(my_stop)
    d = db.get(Staff, v.driver_staff_id) if v and v.driver_staff_id else None
    rs_map = {rs.stop_id: rs for rs in r.stops}
    events = []
    if trip:
        events = [to_dict(e) for e in db.scalars(select(PickupDropEvent).where(PickupDropEvent.trip_id == trip.id, PickupDropEvent.student_id == student_id))]
    return {"assigned": True, "student_id": student_id, "route": {"id": r.id, "route_number": r.route_number, "name": r.name},
            "vehicle": {"bus_code": v.bus_code, "registration_number": v.registration_number} if v else None,
            "driver": {"name": d.full_name, "phone": d.phone} if d else None,
            "pickup_stop": {"id": ps.id, "name": ps.name, "lat": ps.latitude, "lng": ps.longitude,
                            "time": rs_map[ps.id].pickup_time.strftime("%H:%M") if ps.id in rs_map and rs_map[ps.id].pickup_time else ""},
            "drop_stop": {"id": ds.id, "name": ds.name, "lat": ds.latitude, "lng": ds.longitude,
                          "time": rs_map[ds.id].drop_time.strftime("%H:%M") if ds.id in rs_map and rs_map[ds.id].drop_time else ""},
            "stops": _route_ser(db, r)["stops"], "live": live_state, "events": events}


@router.get("/trips/{trip_id}/track", summary="Recorded GPS track of a trip")
def track(trip_id: int, db: Session = Depends(get_db), p: Principal = Depends(require("gps:read", "gps:view_all"))):
    t = db.get(TransportTrip, trip_id) or _404()
    pts = db.scalars(select(VehicleLocation).where(VehicleLocation.trip_id == t.id).order_by(VehicleLocation.recorded_at)).all()
    return {"trip": to_dict(t, extra=_trip_ser(db, t)), "km": route_km(pts),
            "points": [[x.latitude, x.longitude, x.speed_kmph, _utc(x.recorded_at).isoformat()] for x in pts]}


@router.get("/reports/fleet", summary="Fleet utilisation, trips, distance and GPS availability (from recorded data)")
def fleet_report(start: date, end: date, fmt: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("transport:read"))):
    rows = []
    for v in db.scalars(select(Vehicle).where(Vehicle.is_archived.is_(False))):
        trips = db.scalars(select(TransportTrip).where(TransportTrip.vehicle_id == v.id, TransportTrip.trip_date.between(start, end))).all()
        done = [t for t in trips if t.status == "completed"]
        km, covered, expected = 0.0, 0, 0
        has_pts = set(db.scalars(select(VehicleLocation.trip_id).where(VehicleLocation.trip_id.in_([t.id for t in done] or [-1])).distinct()))
        planned: dict[int, float] = {}
        for t in done:
            if t.id not in has_pts:
                # No GPS recorded for this run: count the route's planned road distance so totals still build up.
                if t.route_id not in planned:
                    r = db.get(TransportRoute, t.route_id)
                    planned[t.route_id] = planned_trip_km(db, r) if r else 0
                km += planned[t.route_id]
                continue
            pts = db.scalars(select(VehicleLocation).where(VehicleLocation.trip_id == t.id).order_by(VehicleLocation.recorded_at)).all()
            km += route_km(pts)
            if t.started_at and t.ended_at:
                mins = max(1, int((_utc(t.ended_at) - _utc(t.started_at)).total_seconds() // 60))
                expected += mins
                covered += len({(_utc(x.recorded_at).replace(second=0, microsecond=0)) for x in pts})
        fuel_l = db.scalar(select(func.coalesce(func.sum(FuelRecord.litres), 0)).where(FuelRecord.vehicle_id == v.id, FuelRecord.date.between(start, end)))
        fuel_c = db.scalar(select(func.coalesce(func.sum(FuelRecord.cost), 0)).where(FuelRecord.vehicle_id == v.id, FuelRecord.date.between(start, end)))
        mcost = db.scalar(select(func.coalesce(func.sum(VehicleMaintenance.cost), 0)).where(VehicleMaintenance.vehicle_id == v.id, VehicleMaintenance.date.between(start, end)))
        rows.append({"bus_code": v.bus_code, "registration_number": v.registration_number, "planned_trips": len(trips),
                     "completed_trips": len(done), "cancelled_trips": sum(1 for t in trips if t.status == "cancelled"),
                     "km": round(km, 1), "gps_availability_percent": round(100 * min(covered, expected) / expected, 1) if expected else None,
                     "fuel_litres": float(fuel_l), "fuel_cost": float(fuel_c), "maintenance_cost": float(mcost),
                     "km_per_litre": round(km / float(fuel_l), 2) if fuel_l else None})
    if fmt:
        return export_rows(rows, list(rows[0].keys()) if rows else ["bus_code"], "fleet_report", fmt)
    return rows


@router.get("/compliance", summary="Vehicle documents and driver licences expiring within N days")
def compliance(days: int = 30, db: Session = Depends(get_db), p: Principal = Depends(require("transport:read"))):
    lim, out = date.today() + timedelta(days=days), []
    for v in db.scalars(select(Vehicle).where(Vehicle.is_archived.is_(False))):
        for k, label in (("insurance_expiry", "Insurance"), ("fitness_expiry", "Fitness certificate"), ("permit_expiry", "Permit"),
                         ("pollution_expiry", "Pollution certificate"), ("next_service_date", "Service due")):
            d = getattr(v, k)
            if d and d <= lim:
                out.append({"bus_code": v.bus_code, "item": label, "date": d.isoformat(), "overdue": d < date.today()})
    for s in db.scalars(select(Staff).where(Staff.staff_type == "driver", Staff.license_expiry.is_not(None))):
        if s.license_expiry <= lim:
            out.append({"bus_code": "-", "item": f"Driving licence — {s.full_name}", "date": s.license_expiry.isoformat(), "overdue": s.license_expiry < date.today()})
    return sorted(out, key=lambda x: x["date"])


# ── WebSocket: live locations, alerts and personal notifications, filtered per user ──
ws_router = APIRouter()


@ws_router.websocket("/ws")
async def ws(websocket: WebSocket, token: str):
    db = SessionLocal()
    try:
        try:
            p = principal_from_token(db, token)
        except HTTPException:
            await websocket.close(code=4401)
            return
        view_all = p.can("gps:view_all") or p.can("gps:read")
        routes: set[int] = set()
        if not view_all:
            sids = set()
            if p.has_role("parent"):
                sids |= parent_student_ids(db, p)
            if p.has_role("student") and (s := student_for(db, p)):
                sids.add(s.id)
            routes = set(db.scalars(select(StudentTransportAssignment.route_id).where(
                StudentTransportAssignment.student_id.in_(sids or [-1]), StudentTransportAssignment.is_active.is_(True))))
            if p.has_role("driver", "attendant") and (st := staff_for(db, p)):
                routes |= set(db.scalars(select(TransportRoute.id).join(Vehicle, Vehicle.id == TransportRoute.vehicle_id).where(
                    or_(Vehicle.driver_staff_id == st.id, Vehicle.attendant_staff_id == st.id))))
        uid = p.id
    finally:
        db.close()

    def allow(ev: dict) -> bool:
        if ev.get("type") == "notification":
            return ev.get("user_id") == uid
        if ev.get("type") in ("location", "trip", "alert"):
            return view_all or ev.get("route_id") in routes
        return False

    await websocket.accept()
    cid = hub.add(websocket, allow)
    try:
        await websocket.send_json({"type": "hello", "scope": "all" if view_all else sorted(routes)})
        while True:
            await websocket.receive_text()  # keepalive pings from client
    except WebSocketDisconnect:
        pass
    finally:
        hub.remove(cid)

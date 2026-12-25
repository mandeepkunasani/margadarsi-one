"""Finance, HR/payroll, transport/GPS, library, inventory, communication."""
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text, Time, UniqueConstraint, true as sa_true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Entity

Money = Numeric(12, 2)

# ───────────────────────── Fees & finance ─────────────────────────


class FeeCategory(Entity):
    __tablename__ = "fee_categories"
    name: Mapped[str] = mapped_column(String(100), unique=True)  # Admission, Tuition, Transport ...
    code: Mapped[str] = mapped_column(String(30), unique=True)
    is_refundable: Mapped[bool] = mapped_column(Boolean, default=False)


class FeeStructure(Entity):
    __tablename__ = "fee_structures"
    __table_args__ = (UniqueConstraint("academic_year_id", "grade_id", "category_id"),)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"), index=True)
    grade_id: Mapped[int] = mapped_column(ForeignKey("grades.id"), index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("fee_categories.id"))
    amount: Mapped[Decimal] = mapped_column(Money)
    installments: Mapped[int] = mapped_column(Integer, default=1)


class FeePlan(Entity):
    """Installment plan template: list of {label, due_date, percent}."""
    __tablename__ = "fee_plans"
    name: Mapped[str] = mapped_column(String(100))
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"))
    schedule: Mapped[list] = mapped_column(JSON, default=list)
    late_fee_per_day: Mapped[Decimal] = mapped_column(Money, default=0)
    late_fee_max: Mapped[Decimal] = mapped_column(Money, default=0)
    grace_days: Mapped[int] = mapped_column(Integer, default=0)


class Concession(Entity):
    __tablename__ = "concessions"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("fee_categories.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(15), default="concession")  # concession|scholarship
    percent: Mapped[float] = mapped_column(Float, default=0)
    fixed_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    reason: Mapped[str] = mapped_column(String(255), default="")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class DiscountRequest(Entity):
    """A family asking, from the portal, for a discount on the term fee or the IIT fee. Administrators decide."""
    __tablename__ = "discount_requests"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("fee_categories.id"), nullable=True)
    percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    reason: Mapped[str] = mapped_column(String(300), default="")
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="requested", index=True)  # requested|approved|rejected|cancelled
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str] = mapped_column(String(300), default="")
    given_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    given_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    concession_id: Mapped[int | None] = mapped_column(ForeignKey("concessions.id"), nullable=True)


class FeeInvoice(Entity):
    __tablename__ = "fee_invoices"
    invoice_no: Mapped[str] = mapped_column(String(30), unique=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    items: Mapped[list] = mapped_column(JSON, default=list)  # [{category_id, name, amount, discount}]
    gross_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    discount_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    late_fee: Mapped[Decimal] = mapped_column(Money, default=0)
    net_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    paid_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    status: Mapped[str] = mapped_column(String(15), default="unpaid", index=True)  # unpaid|partial|paid|cancelled
    notes: Mapped[str] = mapped_column(Text, default="")

    @property
    def balance(self) -> Decimal:
        return Decimal(self.net_amount or 0) - Decimal(self.paid_amount or 0)


class Payment(Entity):
    """A payment attempt/record. Online payments stay 'pending' until a verified gateway webhook confirms them."""
    __tablename__ = "payments"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    method: Mapped[str] = mapped_column(String(20))  # cash|upi|bank_transfer|card|cheque|online
    reference: Mapped[str] = mapped_column(String(100), default="")  # UTR / cheque no / gateway payment id
    gateway_order_id: Mapped[str] = mapped_column(String(100), default="", index=True)
    status: Mapped[str] = mapped_column(String(15), default="pending", index=True)  # pending|success|failed|refunded
    paid_on: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    collected_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    invoice_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    reconciled: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(String(255), default="")


class FeeAllocation(Entity):
    __tablename__ = "fee_allocations"
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("fee_invoices.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)


class Receipt(Entity):
    __tablename__ = "receipts"
    receipt_no: Mapped[str] = mapped_column(String(30), unique=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"), unique=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    issued_on: Mapped[date] = mapped_column(Date)


class Refund(Entity):
    __tablename__ = "refunds"
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    reason: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(15), default="requested")  # requested|approved|paid|rejected
    method: Mapped[str] = mapped_column(String(20), default="bank_transfer")
    processed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Expense(Entity):
    __tablename__ = "expenses"
    date: Mapped[date] = mapped_column(Date, index=True)
    category: Mapped[str] = mapped_column(String(60), index=True)  # Electricity, Fuel, Maintenance ...
    description: Mapped[str] = mapped_column(String(255), default="")
    amount: Mapped[Decimal] = mapped_column(Money)
    payment_mode: Mapped[str] = mapped_column(String(20), default="cash")
    vendor: Mapped[str] = mapped_column(String(150), default="")
    bill_no: Mapped[str] = mapped_column(String(50), default="")
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class OtherIncome(Entity):
    __tablename__ = "other_income"
    date: Mapped[date] = mapped_column(Date, index=True)
    category: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(String(255), default="")
    amount: Mapped[Decimal] = mapped_column(Money)


# ───────────────────────── HR & payroll ─────────────────────────


class SalaryStructure(Entity):
    __tablename__ = "salary_structures"
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    effective_from: Mapped[date] = mapped_column(Date)
    basic: Mapped[Decimal] = mapped_column(Money)
    allowances: Mapped[list] = mapped_column(JSON, default=list)  # [{name, amount}] or [{name, percent_of_basic}]
    deductions: Mapped[list] = mapped_column(JSON, default=list)  # configurable statutory/other: [{name, amount|percent_of_basic}]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class PayrollRun(Entity):
    __tablename__ = "payroll_runs"
    __table_args__ = (UniqueConstraint("year", "month"),)
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(15), default="draft")  # draft|approved|paid
    working_days: Mapped[int] = mapped_column(Integer, default=26)
    total_gross: Mapped[Decimal] = mapped_column(Money, default=0)
    total_net: Mapped[Decimal] = mapped_column(Money, default=0)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class PayrollItem(Entity):
    __tablename__ = "payroll_items"
    __table_args__ = (UniqueConstraint("run_id", "staff_id"),)
    run_id: Mapped[int] = mapped_column(ForeignKey("payroll_runs.id"), index=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    days_payable: Mapped[float] = mapped_column(Float)
    lop_days: Mapped[float] = mapped_column(Float, default=0)
    basic: Mapped[Decimal] = mapped_column(Money)
    allowances: Mapped[list] = mapped_column(JSON, default=list)
    deductions: Mapped[list] = mapped_column(JSON, default=list)
    gross: Mapped[Decimal] = mapped_column(Money)
    total_deductions: Mapped[Decimal] = mapped_column(Money)
    net: Mapped[Decimal] = mapped_column(Money)
    payment_status: Mapped[str] = mapped_column(String(15), default="pending")  # pending|paid
    paid_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    payment_ref: Mapped[str] = mapped_column(String(100), default="")


# ───────────────────────── Transport & GPS ─────────────────────────


class Vehicle(Entity):
    __tablename__ = "vehicles"
    bus_code: Mapped[str] = mapped_column(String(20), unique=True)  # Bus ID e.g. BUS-01
    registration_number: Mapped[str] = mapped_column(String(20), unique=True)
    model: Mapped[str] = mapped_column(String(100), default="")
    capacity: Mapped[int] = mapped_column(Integer, default=40)
    driver_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    attendant_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    insurance_policy: Mapped[str] = mapped_column(String(60), default="")
    insurance_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    fitness_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    permit_number: Mapped[str] = mapped_column(String(60), default="")
    permit_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    pollution_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_service_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_service_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|maintenance|inactive


class GPSDevice(Entity):
    __tablename__ = "gps_devices"
    device_uid: Mapped[str] = mapped_column(String(64), unique=True)  # IMEI / serial
    kind: Mapped[str] = mapped_column(String(20), default="hardware")  # hardware|mobile_app
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True, index=True)
    api_key_hash: Mapped[str] = mapped_column(String(255))  # device authenticates with a per-device key
    status: Mapped[str] = mapped_column(String(15), default="active")  # active|disabled
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VehicleMaintenance(Entity):
    __tablename__ = "vehicle_maintenance"
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(40))  # service|repair|tyres|inspection
    description: Mapped[str] = mapped_column(Text, default="")
    cost: Mapped[Decimal] = mapped_column(Money, default=0)
    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vendor: Mapped[str] = mapped_column(String(150), default="")


class FuelRecord(Entity):
    __tablename__ = "fuel_records"
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    date: Mapped[date] = mapped_column(Date)
    litres: Mapped[float] = mapped_column(Float)
    cost: Mapped[Decimal] = mapped_column(Money)
    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    station: Mapped[str] = mapped_column(String(150), default="")


class TransportStop(Entity):
    __tablename__ = "transport_stops"
    name: Mapped[str] = mapped_column(String(150))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    landmark: Mapped[str] = mapped_column(String(200), default="")
    geofence_radius_m: Mapped[int] = mapped_column(Integer, default=80)


class TransportRoute(Entity):
    __tablename__ = "transport_routes"
    route_number: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    start_location: Mapped[str] = mapped_column(String(150), default="")
    destination: Mapped[str] = mapped_column(String(150), default="Margadarsi High School")
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True)
    morning_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    evening_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    path: Mapped[list] = mapped_column(JSON, default=list)  # optional polyline [[lat,lng],...]
    status: Mapped[str] = mapped_column(String(15), default="active")
    stops: Mapped[list["RouteStop"]] = relationship(order_by="RouteStop.sequence", lazy="selectin")


class RouteStop(Entity):
    __tablename__ = "route_stops"
    __table_args__ = (UniqueConstraint("route_id", "sequence"),)
    route_id: Mapped[int] = mapped_column(ForeignKey("transport_routes.id", ondelete="CASCADE"), index=True)
    stop_id: Mapped[int] = mapped_column(ForeignKey("transport_stops.id"))
    sequence: Mapped[int] = mapped_column(Integer)
    pickup_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    drop_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    stop: Mapped[TransportStop] = relationship(lazy="joined")


class StudentTransportAssignment(Entity):
    __tablename__ = "student_transport_assignments"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    route_id: Mapped[int] = mapped_column(ForeignKey("transport_routes.id"), index=True)
    pickup_stop_id: Mapped[int] = mapped_column(ForeignKey("transport_stops.id"))
    drop_stop_id: Mapped[int] = mapped_column(ForeignKey("transport_stops.id"))
    academic_year_id: Mapped[int | None] = mapped_column(ForeignKey("academic_years.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class TransportTrip(Entity):
    __tablename__ = "transport_trips"
    route_id: Mapped[int] = mapped_column(ForeignKey("transport_routes.id"), index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    driver_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True, index=True)
    attendant_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    trip_date: Mapped[date] = mapped_column(Date, index=True)
    direction: Mapped[str] = mapped_column(String(10))  # pickup (to school) | drop (from school)
    status: Mapped[str] = mapped_column(String(15), default="planned", index=True)  # planned|started|completed|cancelled
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stop_progress: Mapped[dict] = mapped_column(JSON, default=dict)  # {stop_id: {"approach": iso, "arrive": iso}}
    notes: Mapped[str] = mapped_column(String(255), default="")


class VehicleLocation(Entity):
    __tablename__ = "vehicle_locations"
    __table_args__ = (Index("ix_vehloc_vehicle_time", "vehicle_id", "recorded_at"),)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"))
    trip_id: Mapped[int | None] = mapped_column(ForeignKey("transport_trips.id"), nullable=True, index=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("gps_devices.id"), nullable=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    speed_kmph: Mapped[float | None] = mapped_column(Float, nullable=True)
    heading: Mapped[float | None] = mapped_column(Float, nullable=True)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    device_status: Mapped[str] = mapped_column(String(30), default="ok")
    source: Mapped[str] = mapped_column(String(15), default="hardware")  # hardware|mobile_app|test_client


class Geofence(Entity):
    __tablename__ = "geofences"
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(15), default="school")  # school|stop|depot
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    radius_m: Mapped[int] = mapped_column(Integer, default=150)
    stop_id: Mapped[int | None] = mapped_column(ForeignKey("transport_stops.id"), nullable=True)


class PickupDropEvent(Entity):
    __tablename__ = "pickup_drop_events"
    trip_id: Mapped[int] = mapped_column(ForeignKey("transport_trips.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    stop_id: Mapped[int | None] = mapped_column(ForeignKey("transport_stops.id"), nullable=True)
    event: Mapped[str] = mapped_column(String(15))  # picked_up|dropped|absent
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)


class TransportAlert(Entity):
    __tablename__ = "transport_alerts"
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True, index=True)
    trip_id: Mapped[int | None] = mapped_column(ForeignKey("transport_trips.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)  # sos|breakdown|delay|offline|missed_stop|incident|overspeed
    severity: Mapped[str] = mapped_column(String(10), default="medium")  # low|medium|high|critical
    message: Mapped[str] = mapped_column(Text, default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    raised_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(15), default="open", index=True)  # open|acknowledged|resolved
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


# ───────────────────────── Library ─────────────────────────


class Book(Entity):
    __tablename__ = "books"
    isbn: Mapped[str] = mapped_column(String(20), default="", index=True)
    title: Mapped[str] = mapped_column(String(300), index=True)
    author: Mapped[str] = mapped_column(String(200), default="")
    publisher: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(100), default="General")
    language: Mapped[str] = mapped_column(String(30), default="English")
    total_copies: Mapped[int] = mapped_column(Integer, default=1)
    available_copies: Mapped[int] = mapped_column(Integer, default=1)
    shelf: Mapped[str] = mapped_column(String(30), default="")
    price: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")  # charged as the fine if a copy is lost


class LibraryLoan(Entity):
    __tablename__ = "library_loans"
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True, index=True)
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    return_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    renewals: Mapped[int] = mapped_column(Integer, default=0)
    fine: Mapped[Decimal] = mapped_column(Money, default=0)
    fine_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(15), default="issued", index=True)  # issued|returned|lost
    fine_reason: Mapped[str] = mapped_column(String(120), default="", server_default="")
    copy_id: Mapped[int | None] = mapped_column(ForeignKey("book_copies.id"), nullable=True, index=True)


class BookCopy(Entity):
    """One physical copy of a book, with its own accession number."""
    __tablename__ = "book_copies"
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), index=True)
    accession_no: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(15), default="available", index=True)  # available|issued|lost


# ───────────────────────── Inventory ─────────────────────────


class Supplier(Entity):
    __tablename__ = "suppliers"
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(20), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    gstin: Mapped[str] = mapped_column(String(20), default="")


class InventoryItem(Entity):
    __tablename__ = "inventory_items"
    name: Mapped[str] = mapped_column(String(200))
    sku: Mapped[str] = mapped_column(String(50), unique=True)
    category: Mapped[str] = mapped_column(String(100), default="General")
    unit: Mapped[str] = mapped_column(String(20), default="pcs")
    quantity: Mapped[float] = mapped_column(Float, default=0)
    reorder_level: Mapped[float] = mapped_column(Float, default=0)
    unit_cost: Mapped[Decimal] = mapped_column(Money, default=0)
    is_asset: Mapped[bool] = mapped_column(Boolean, default=False)
    asset_tag: Mapped[str] = mapped_column(String(50), default="")
    location: Mapped[str] = mapped_column(String(100), default="")
    condition: Mapped[str] = mapped_column(String(30), default="good")


class StockMovement(Entity):
    __tablename__ = "stock_movements"
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))  # in|out|adjust
    quantity: Mapped[float] = mapped_column(Float)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    unit_cost: Mapped[Decimal] = mapped_column(Money, default=0)
    reference: Mapped[str] = mapped_column(String(100), default="")
    notes: Mapped[str] = mapped_column(String(255), default="")
    date: Mapped[date] = mapped_column(Date)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class AssetMaintenance(Entity):
    __tablename__ = "asset_maintenance"
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), index=True)
    date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text)
    cost: Mapped[Decimal] = mapped_column(Money, default=0)
    vendor: Mapped[str] = mapped_column(String(150), default="")


# ───────────────────────── Communication ─────────────────────────


class SchoolNotice(Entity):
    """Announcements & circulars with audience targeting."""
    __tablename__ = "school_notices"
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), default="announcement")  # announcement|circular|holiday|emergency
    audience_roles: Mapped[list[str]] = mapped_column(JSON, default=list)  # empty = everyone
    grade_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    section_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)  # show on website
    attachment_key: Mapped[str] = mapped_column(String(300), default="")
    published_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_by: Mapped[list[int]] = mapped_column(JSON, default=list)  # read receipts (user ids)


class Message(Entity):
    """Parent–teacher conversation thread."""
    __tablename__ = "messages"
    subject: Mapped[str] = mapped_column(String(200))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    participant_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(10), default="open")


class MessageReply(Entity):
    __tablename__ = "message_replies"
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    attachment_key: Mapped[str] = mapped_column(String(300), default="")
    read_by: Mapped[list[int]] = mapped_column(JSON, default=list)


class GalleryItem(Entity):
    __tablename__ = "gallery_items"
    title: Mapped[str] = mapped_column(String(200))
    image_url: Mapped[str] = mapped_column(String(500))
    caption: Mapped[str] = mapped_column(String(300), default="")
    album: Mapped[str] = mapped_column(String(100), default="General")
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())  # shown on the website
    visible_to_parents: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)

"""Day-to-day office work: substitute teachers, certificates, gate passes and the visitor log."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Entity


class SubstituteAssignment(Entity):
    """A free teacher covering one period of an absent teacher's class, confirmed by the headmaster."""
    __tablename__ = "substitute_assignments"
    __table_args__ = (UniqueConstraint("on_date", "period_id", "section_id"),)
    on_date: Mapped[date] = mapped_column(Date, index=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("periods.id"))
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)
    absent_staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    substitute_staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    note: Mapped[str] = mapped_column(String(200), default="")
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # the substitute can ask to be let off in a serious situation; the headmaster or admin accepts or rejects
    cancel_status: Mapped[str] = mapped_column(String(10), default="")  # ''|requested|accepted|rejected
    cancel_reason: Mapped[str] = mapped_column(String(300), default="")
    cancel_note: Mapped[str] = mapped_column(String(300), default="")
    cancel_handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Certificate(Entity):
    """A transfer, bonafide or study certificate the office printed, with a serial number anyone can check."""
    __tablename__ = "certificates"
    serial_no: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(15), index=True)  # transfer|bonafide|study
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    issued_on: Mapped[date] = mapped_column(Date)
    purpose: Mapped[str] = mapped_column(String(200), default="")
    fields: Mapped[dict] = mapped_column(JSON, default=dict)  # extra details for a transfer certificate
    issued_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    revoke_reason: Mapped[str] = mapped_column(String(200), default="")


class CertificateRequest(Entity):
    """A parent or student asking the office for a certificate online; the office makes it, or says why not."""
    __tablename__ = "certificate_requests"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))  # transfer|bonafide|study
    purpose: Mapped[str] = mapped_column(String(200), default="")
    reason: Mapped[str] = mapped_column(String(300), default="")  # why leaving, for a transfer certificate
    status: Mapped[str] = mapped_column(String(15), default="requested", index=True)  # requested|in_progress|ready|rejected
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str] = mapped_column(String(300), default="")  # the office's note back to the family
    certificate_id: Mapped[int | None] = mapped_column(ForeignKey("certificates.id"), nullable=True)


class GatePass(Entity):
    """A child taken home before the end of the day, with who collected them."""
    __tablename__ = "gate_passes"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    on_date: Mapped[date] = mapped_column(Date, index=True)
    out_time: Mapped[str] = mapped_column(String(5), default="")  # HH:MM school time
    collected_by: Mapped[str] = mapped_column(String(120))
    relation: Mapped[str] = mapped_column(String(40), default="")
    phone: Mapped[str] = mapped_column(String(20), default="")
    reason: Mapped[str] = mapped_column(String(200), default="")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    parents_told: Mapped[int] = mapped_column(Integer, default=0)
    photo_url: Mapped[str] = mapped_column(String(200), default="")  # photo of the person who took the child, taken at the gate
    pass_id: Mapped[int | None] = mapped_column(ForeignKey("gate_tokens.id"), nullable=True)  # the QR pass scanned, if any


class GateToken(Entity):
    """A QR pass made in the parent or student portal and scanned by the watchman at the gate.
    pickup: a child going home early (a registered parent, or someone else, named in the student portal: then the
    watchman must take that person's photo). visit: a parent coming into the school."""
    __tablename__ = "gate_tokens"
    code: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(10), default="pickup")  # pickup|visit
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    issued_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    issued_as: Mapped[str] = mapped_column(String(10), default="parent")  # parent|student
    guardian_id: Mapped[int | None] = mapped_column(ForeignKey("guardians.id"), nullable=True)
    collector_name: Mapped[str] = mapped_column(String(120), default="")
    collector_relation: Mapped[str] = mapped_column(String(40), default="")
    collector_phone: Mapped[str] = mapped_column(String(20), default="")
    registered: Mapped[bool] = mapped_column(Boolean, default=True)  # the collector is a registered parent or guardian
    reason: Mapped[str] = mapped_column(String(200), default="")
    to_meet: Mapped[str] = mapped_column(String(120), default="")
    valid_on: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(10), default="active", index=True)  # active|used|cancelled
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scanned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    photo_url: Mapped[str] = mapped_column(String(200), default="")
    visitor_id: Mapped[int | None] = mapped_column(ForeignKey("visitors.id"), nullable=True)


class Visitor(Entity):
    """Someone who came to the school: who, to meet whom, and when they came and left."""
    __tablename__ = "visitors"
    on_date: Mapped[date | None] = mapped_column(Date, index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(20), default="")
    purpose: Mapped[str] = mapped_column(String(200), default="")
    to_meet: Mapped[str] = mapped_column(String(120), default="")
    in_time: Mapped[str] = mapped_column(String(5), default="")
    out_time: Mapped[str] = mapped_column(String(5), default="")
    badge_no: Mapped[str] = mapped_column(String(20), default="")
    notes: Mapped[str] = mapped_column(Text, default="")

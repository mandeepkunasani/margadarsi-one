"""Teacher-portal classroom tools: parent-teacher meeting requests and live video sessions (class meetings with parents
and doubt-clearing sessions for students). Every join is logged."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Entity


class MeetingRequest(Entity):
    """A parent asks a teacher for a meeting about their child, or a teacher asks a parent. The other side accepts
    with a time, suggests another, or declines."""
    __tablename__ = "meeting_requests"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    from_side: Mapped[str] = mapped_column(String(10))  # parent|teacher
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    proposed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mode: Mapped[str] = mapped_column(String(10), default="in_person")  # in_person|video
    status: Mapped[str] = mapped_column(String(12), default="requested", index=True)  # requested|accepted|declined|done|cancelled
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    response_note: Mapped[str] = mapped_column(String(300), default="")
    room: Mapped[str] = mapped_column(String(60), default="")


class ClassSession(Entity):
    """A live video session in the portal. kind=class: a class teacher meets the parents of their class.
    kind=doubt: a student asks a subject teacher to clear a doubt; the teacher schedules it in a free period or on a
    holiday and may open it to the whole class. The child's parents can see and join every doubt session."""
    __tablename__ = "class_sessions"
    kind: Mapped[str] = mapped_column(String(10), index=True)  # class|doubt
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    doubt: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(12), default="requested", index=True)  # requested|scheduled|live|ended|declined
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    minutes: Mapped[int] = mapped_column(Integer, default=30)
    open_to_section: Mapped[bool] = mapped_column(Boolean, default=False)
    room: Mapped[str] = mapped_column(String(60), default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str] = mapped_column(String(300), default="")
    joins: Mapped[list] = mapped_column(JSON, default=list)  # [{user_id, name, role, at}]

"""Pictures stored in the database, achievements and the daily class diary."""
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, deferred, mapped_column

from ..db import Entity


class MediaFile(Entity):
    """An image kept in Postgres so it survives redeploys (the server's own disk is wiped on each deploy)."""
    __tablename__ = "media_files"
    mime: Mapped[str] = mapped_column(String(40))
    size: Mapped[int] = mapped_column(Integer, default=0)
    purpose: Mapped[str] = mapped_column(String(30), default="general")  # student_photo|staff_photo|gallery|achievement|diary
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary))


class Achievement(Entity):
    __tablename__ = "achievements"
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(20), default="other")  # topper|sports|star|cultural|other
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True, index=True)
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    name_text: Mapped[str] = mapped_column(String(200), default="")  # used when no student/staff is linked
    class_label: Mapped[str] = mapped_column(String(30), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    award_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    image_url: Mapped[str] = mapped_column(String(500), default="")
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)  # shown on the website
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)


class DiaryEntry(Entity):
    __tablename__ = "diary_entries"
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    entry_date: Mapped[date] = mapped_column(Date, index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    image_url: Mapped[str] = mapped_column(String(500), default="")
    posted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

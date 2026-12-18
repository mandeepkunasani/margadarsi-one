"""IIT Foundation programme: the end-of-Class-6 selection exam results and the scholarship each one earns."""
from sqlalchemy import Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Entity


class IITSelectionResult(Entity):
    """One candidate's marks in the IIT Foundation selection exam (Maths, Physics, Chemistry, 100 each). A current
    student is linked by student_id; a new joiner is recorded by name until admitted."""
    __tablename__ = "iit_selection_results"
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"), index=True)  # the year the IIT fee applies to
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True, index=True)
    candidate_name: Mapped[str] = mapped_column(String(120), default="")
    candidate_type: Mapped[str] = mapped_column(String(12), default="current")  # current|new
    for_class: Mapped[str] = mapped_column(String(20), default="Class 7")
    maths: Mapped[float] = mapped_column(Float, default=0)
    physics: Mapped[float] = mapped_column(Float, default=0)
    chemistry: Mapped[float] = mapped_column(Float, default=0)
    total: Mapped[float] = mapped_column(Float, default=0)
    percent: Mapped[float] = mapped_column(Float, default=0)
    scholarship_percent: Mapped[float] = mapped_column(Float, default=0)
    concession_id: Mapped[int | None] = mapped_column(ForeignKey("concessions.id"), nullable=True)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    exam_year: Mapped[int] = mapped_column(Integer, default=2027)

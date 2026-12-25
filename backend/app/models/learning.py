"""Learning and care: online MCQ tests, parent-teacher meeting slots, health records, syllabus and weekly lesson plans,
and the feedback box."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Entity


class Quiz(Entity):
    """A short multiple-choice test a teacher sets for one class; the app marks it."""
    __tablename__ = "quizzes"
    title: Mapped[str] = mapped_column(String(200))
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    section_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)  # every section writing it (one class, all its sections)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True, index=True)
    instructions: Mapped[str] = mapped_column(Text, default="")
    opens_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="draft", index=True)  # draft|open|closed
    show_answers: Mapped[bool] = mapped_column(Boolean, default=True)
    proctored: Mapped[bool] = mapped_column(Boolean, default=True)  # students must share webcam + screen while writing


class QuizQuestion(Entity):
    __tablename__ = "quiz_questions"
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quizzes.id"), index=True)
    number: Mapped[int] = mapped_column(Integer, default=1)
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON, default=list)
    answer: Mapped[int] = mapped_column(Integer, default=0)  # index into options
    topic: Mapped[str] = mapped_column(String(100), default="")
    marks: Mapped[float] = mapped_column(Float, default=1)


class QuizSession(Entity):
    """A student writing a proctored online test: they gave camera and screen permission; teachers watch live."""
    __tablename__ = "quiz_sessions"
    # one live (not archived) session per student; a cancelled or re-allowed test keeps the old one archived
    __table_args__ = (Index("uq_quiz_sessions_live", "quiz_id", "student_id", unique=True,
                            postgresql_where=text("is_archived = false"), sqlite_where=text("is_archived = 0")),)
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quizzes.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    camera_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    screen_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(12), default="live")  # live|submitted|stopped
    flags: Mapped[list] = mapped_column(JSON, default=list)  # [{at, kind, note}]
    stopped_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class ProctorFrame(Entity):
    """The latest webcam / screen picture of a writing student (one row each, overwritten every few seconds)."""
    __tablename__ = "proctor_frames"
    __table_args__ = (UniqueConstraint("session_id", "kind"),)
    session_id: Mapped[int] = mapped_column(ForeignKey("quiz_sessions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # camera|screen
    data: Mapped[bytes] = mapped_column(LargeBinary)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class QuizAttempt(Entity):
    __tablename__ = "quiz_attempts"
    __table_args__ = (Index("uq_quiz_attempts_live", "quiz_id", "student_id", unique=True,
                            postgresql_where=text("is_archived = false"), sqlite_where=text("is_archived = 0")),)
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quizzes.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)  # question id -> chosen option index
    score: Mapped[float] = mapped_column(Float, default=0)
    total: Mapped[float] = mapped_column(Float, default=0)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PtmSlot(Entity):
    """A 10-minute parent-teacher meeting slot a class teacher offers; one family books it."""
    __tablename__ = "ptm_slots"
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"), nullable=True, index=True)
    on_date: Mapped[date] = mapped_column(Date, index=True)
    start_time: Mapped[str] = mapped_column(String(5))
    end_time: Mapped[str] = mapped_column(String(5))
    place: Mapped[str] = mapped_column(String(100), default="")
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True)
    booked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    topic: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(10), default="open")  # open|booked|done|cancelled
    teacher_note: Mapped[str] = mapped_column(Text, default="")


class HealthRecord(Entity):
    """A health check: height, weight, eyes, blood group and allergies. Seen by the class teacher, the headmaster,
    the admin, the nurse and the child's own parents only."""
    __tablename__ = "health_records"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    on_date: Mapped[date] = mapped_column(Date)
    height_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    eye_left: Mapped[str] = mapped_column(String(20), default="")
    eye_right: Mapped[str] = mapped_column(String(20), default="")
    blood_group: Mapped[str] = mapped_column(String(5), default="")
    allergies: Mapped[str] = mapped_column(String(300), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class SyllabusUnit(Entity):
    """One chapter or unit of a subject's syllabus for a class, used to track progress."""
    __tablename__ = "syllabus_units"
    grade_id: Mapped[int] = mapped_column(ForeignKey("grades.id"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), index=True)
    number: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(200))


class LessonPlan(Entity):
    """A teacher's plan for one week of one subject in one class, reviewed by the headmaster."""
    __tablename__ = "lesson_plans"
    __table_args__ = (UniqueConstraint("section_id", "subject_id", "week_start"),)
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True, index=True)
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    week_start: Mapped[date] = mapped_column(Date, index=True)  # the Monday
    unit_ids: Mapped[list] = mapped_column(JSON, default=list)  # syllabus units this week finishes
    topics: Mapped[str] = mapped_column(Text, default="")
    objectives: Mapped[str] = mapped_column(Text, default="")
    activities: Mapped[str] = mapped_column(Text, default="")
    homework: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="draft", index=True)  # draft|submitted|approved|returned
    review_note: Mapped[str] = mapped_column(String(300), default="")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Feedback(Entity):
    """A suggestion or complaint from a parent, student or staff member; anonymous ones keep no name."""
    __tablename__ = "feedback"
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    from_role: Mapped[str] = mapped_column(String(30), default="")
    anonymous: Mapped[bool] = mapped_column(Boolean, default=False)
    kind: Mapped[str] = mapped_column(String(15), default="suggestion")  # suggestion|complaint|praise
    category: Mapped[str] = mapped_column(String(40), default="General")
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15), default="open", index=True)  # open|in_progress|closed
    response: Mapped[str] = mapped_column(Text, default="")
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    closed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    close_reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    closed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DbBackup(Entity):
    """A compressed copy of every table, taken once a day by the app itself (and on demand). The newest 7 are kept."""
    __tablename__ = "db_backups"
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    for_date: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(10), default="nightly")  # nightly|manual
    tables: Mapped[int] = mapped_column(Integer, default=0)
    rows: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    taken_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

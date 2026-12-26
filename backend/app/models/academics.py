"""Academic structure, people records, attendance, exams, homework."""
from datetime import date, datetime, time

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Entity


class AcademicYear(Entity):
    __tablename__ = "academic_years"
    name: Mapped[str] = mapped_column(String(20), unique=True)  # "2026-27"
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|closed


class Grade(Entity):
    __tablename__ = "grades"
    name: Mapped[str] = mapped_column(String(30), unique=True)  # LKG, UKG, Class 1..10
    order: Mapped[int] = mapped_column(Integer, default=0)
    sections: Mapped[list["Section"]] = relationship(back_populates="grade", lazy="selectin")


class Section(Entity):
    __tablename__ = "sections"
    __table_args__ = (UniqueConstraint("grade_id", "academic_year_id", "name"),)
    grade_id: Mapped[int] = mapped_column(ForeignKey("grades.id"), index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"), index=True)
    name: Mapped[str] = mapped_column(String(10))  # A, B, C
    capacity: Mapped[int] = mapped_column(Integer, default=40)
    room: Mapped[str] = mapped_column(String(30), default="")
    class_teacher_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    class_teacher2_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)  # second class teacher: the second half by roll number
    grade: Mapped[Grade] = relationship(back_populates="sections", lazy="joined")

    @property
    def label(self) -> str:
        return f"{self.grade.name}-{self.name}" if self.grade else self.name


class Subject(Entity):
    __tablename__ = "subjects"
    name: Mapped[str] = mapped_column(String(100))
    code: Mapped[str] = mapped_column(String(20), unique=True)
    grade_ids: Mapped[list[int]] = mapped_column(JSON, default=list)  # grades this subject is taught in
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False)


class Staff(Entity):
    __tablename__ = "staff"
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True, nullable=True)
    employee_id: Mapped[str] = mapped_column(String(30), unique=True, default="")
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100), default="")
    gender: Mapped[str] = mapped_column(String(10), default="")
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    phone: Mapped[str] = mapped_column(String(20), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    designation: Mapped[str] = mapped_column(String(100), default="Teacher")
    department: Mapped[str] = mapped_column(String(100), default="Academics")
    staff_type: Mapped[str] = mapped_column(String(30), default="teaching", index=True)  # teaching|non_teaching|driver|attendant
    qualification: Mapped[str] = mapped_column(String(200), default="")
    joining_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    employment_status: Mapped[str] = mapped_column(String(20), default="active")  # active|on_leave|resigned|terminated
    bank_account_masked: Mapped[str] = mapped_column(String(40), default="")
    license_number: Mapped[str] = mapped_column(String(40), default="")  # drivers
    license_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    photo_url: Mapped[str] = mapped_column(String(500), default="", server_default="")

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


class TeacherAssignment(Entity):
    __tablename__ = "teacher_assignments"
    __table_args__ = (UniqueConstraint("staff_id", "section_id", "subject_id"),)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)  # None = class teacher duty
    is_class_teacher: Mapped[bool] = mapped_column(Boolean, default=False)


class Period(Entity):
    __tablename__ = "periods"
    number: Mapped[int] = mapped_column(Integer, unique=True)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    is_break: Mapped[bool] = mapped_column(Boolean, default=False)


class TimetableEntry(Entity):
    __tablename__ = "timetables"
    __table_args__ = (UniqueConstraint("section_id", "day_of_week", "period_id"),)
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    day_of_week: Mapped[int] = mapped_column(Integer)  # 0=Mon .. 5=Sat
    period_id: Mapped[int] = mapped_column(ForeignKey("periods.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    room: Mapped[str] = mapped_column(String(30), default="")


class CalendarEvent(Entity):
    """School calendar: holidays, working-day overrides, events."""
    __tablename__ = "events"
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(20), default="event")  # event|holiday|exam|ptm|working_day
    is_public: Mapped[bool] = mapped_column(Boolean, default=True)
    academic_year_id: Mapped[int | None] = mapped_column(ForeignKey("academic_years.id"), nullable=True)


class Student(Entity):
    __tablename__ = "students"
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True, nullable=True)
    student_code: Mapped[str] = mapped_column(String(30), unique=True, default="")  # Student ID (auto)
    admission_number: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(100), index=True)
    middle_name: Mapped[str] = mapped_column(String(100), default="")
    last_name: Mapped[str] = mapped_column(String(100), default="", index=True)
    photo_url: Mapped[str] = mapped_column(String(500), default="")
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str] = mapped_column(String(10), default="")
    blood_group: Mapped[str] = mapped_column(String(5), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    village: Mapped[str] = mapped_column(String(100), default="")
    mandal: Mapped[str] = mapped_column(String(100), default="")
    district: Mapped[str] = mapped_column(String(100), default="Krishna")
    state: Mapped[str] = mapped_column(String(100), default="Andhra Pradesh")
    pincode: Mapped[str] = mapped_column(String(10), default="")
    previous_school: Mapped[str] = mapped_column(String(200), default="")
    admission_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    admitted_by_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True, index=True)  # the admissions PRO
    academic_year_id: Mapped[int | None] = mapped_column(ForeignKey("academic_years.id"), nullable=True)
    section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"), nullable=True, index=True)
    roll_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)  # active|transferred|withdrawn|alumni
    medical_notes: Mapped[str] = mapped_column(Text, default="")  # restricted
    section: Mapped[Section | None] = relationship(lazy="joined")

    @property
    def full_name(self) -> str:
        return " ".join(p for p in [self.first_name, self.middle_name, self.last_name] if p)


class Guardian(Entity):
    __tablename__ = "guardians"
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True, nullable=True)
    guardian_code: Mapped[str] = mapped_column(String(30), unique=True, default="")  # school-issued verification code (auto)
    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(20), index=True)
    alt_phone: Mapped[str] = mapped_column(String(20), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    occupation: Mapped[str] = mapped_column(String(100), default="")
    address: Mapped[str] = mapped_column(Text, default="")


class StudentGuardian(Entity):
    __tablename__ = "student_guardian_relationships"
    __table_args__ = (UniqueConstraint("student_id", "guardian_id"),)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    guardian_id: Mapped[int] = mapped_column(ForeignKey("guardians.id"), index=True)
    relationship_type: Mapped[str] = mapped_column(String(30), default="father")  # father|mother|guardian
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    is_emergency_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class StudentHistory(Entity):
    """Lifecycle history: admission, promotion, transfer, withdrawal, section change."""
    __tablename__ = "student_history"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    event: Mapped[str] = mapped_column(String(30))
    academic_year_id: Mapped[int | None] = mapped_column(ForeignKey("academic_years.id"), nullable=True)
    from_section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"), nullable=True)
    to_section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    performed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class StudentDocument(Entity):
    __tablename__ = "student_documents"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    doc_type: Mapped[str] = mapped_column(String(50))  # birth_certificate|transfer_certificate|aadhaar|photo|other
    file_key: Mapped[str] = mapped_column(String(300))
    original_name: Mapped[str] = mapped_column(String(255))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class StaffDocument(Entity):
    __tablename__ = "staff_documents"
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    doc_type: Mapped[str] = mapped_column(String(50))
    file_key: Mapped[str] = mapped_column(String(300))
    original_name: Mapped[str] = mapped_column(String(255))


class AdmissionApplication(Entity):
    __tablename__ = "admission_applications"
    application_no: Mapped[str] = mapped_column(String(30), unique=True, default="")
    kind: Mapped[str] = mapped_column(String(15), default="application")  # enquiry|application
    student_name: Mapped[str] = mapped_column(String(200))
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str] = mapped_column(String(10), default="")
    grade_applied_id: Mapped[int | None] = mapped_column(ForeignKey("grades.id"), nullable=True)
    guardian_name: Mapped[str] = mapped_column(String(200))
    guardian_phone: Mapped[str] = mapped_column(String(20), index=True)
    guardian_email: Mapped[str] = mapped_column(String(200), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    previous_school: Mapped[str] = mapped_column(String(200), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="submitted", index=True)
    # submitted|under_review|test_scheduled|approved|rejected|waitlisted|admitted
    test_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    test_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    documents_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    review_notes: Mapped[str] = mapped_column(Text, default="")
    admission_fee_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True)
    academic_year_id: Mapped[int | None] = mapped_column(ForeignKey("academic_years.id"), nullable=True)


class Attendance(Entity):
    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("student_id", "date", "period_number"),)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    period_number: Mapped[int] = mapped_column(Integer, default=0)  # 0 = daily attendance
    status: Mapped[str] = mapped_column(String(15))  # present|absent|late|half_day|leave
    remarks: Mapped[str] = mapped_column(String(255), default="")
    marked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    correction_reason: Mapped[str] = mapped_column(String(255), default="")


class StaffAttendance(Entity):
    __tablename__ = "staff_attendance"
    __table_args__ = (UniqueConstraint("staff_id", "date"),)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(15))  # present|absent|late|half_day|leave
    check_in: Mapped[time | None] = mapped_column(Time, nullable=True)
    check_out: Mapped[time | None] = mapped_column(Time, nullable=True)
    late: Mapped[bool] = mapped_column(Boolean, default=False)
    early_departure: Mapped[bool] = mapped_column(Boolean, default=False)
    remarks: Mapped[str] = mapped_column(String(255), default="")


class LeaveRequest(Entity):
    __tablename__ = "leave_requests"
    requester_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True)  # student leave (by parent)
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)  # staff leave
    leave_type: Mapped[str] = mapped_column(String(30), default="casual")
    from_date: Mapped[date] = mapped_column(Date)
    to_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15), default="pending", index=True)  # pending|approved|rejected|cancelled
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_note: Mapped[str] = mapped_column(String(255), default="")


class DisciplineRecord(Entity):
    __tablename__ = "discipline_records"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    date: Mapped[date] = mapped_column(Date)
    category: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text)
    action_taken: Mapped[str] = mapped_column(Text, default="")
    reported_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class GradeScale(Entity):
    __tablename__ = "grade_scales"
    name: Mapped[str] = mapped_column(String(50), default="Default")
    grade: Mapped[str] = mapped_column(String(5))  # A1, A2, B1 ...
    min_percent: Mapped[float] = mapped_column(Float)
    max_percent: Mapped[float] = mapped_column(Float)
    grade_point: Mapped[float] = mapped_column(Float, default=0)
    remark: Mapped[str] = mapped_column(String(50), default="")


class Assessment(Entity):
    """An examination (e.g. FA1, SA1) for an academic year."""
    __tablename__ = "assessments"
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(30), default="summative")  # formative|summative|unit_test|other
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("academic_years.id"), index=True)
    grade_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    pass_percent: Mapped[float] = mapped_column(Float, default=35.0)
    ranking_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|scheduled|marks_entry|approved|published


class ExamSchedule(Entity):
    __tablename__ = "exam_schedules"
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), index=True)
    grade_id: Mapped[int] = mapped_column(ForeignKey("grades.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    exam_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    max_marks: Mapped[float] = mapped_column(Float, default=100)
    pass_marks: Mapped[float] = mapped_column(Float, default=35)
    room: Mapped[str] = mapped_column(String(30), default="")


class Mark(Entity):
    __tablename__ = "marks"
    __table_args__ = (UniqueConstraint("assessment_id", "student_id", "subject_id"),)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    marks_obtained: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_marks: Mapped[float] = mapped_column(Float, default=100)
    is_absent: Mapped[bool] = mapped_column(Boolean, default=False)
    remarks: Mapped[str] = mapped_column(String(255), default="")
    entered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(15), default="entered")  # entered|approved


class MarkCorrectionRequest(Entity):
    __tablename__ = "mark_correction_requests"
    mark_id: Mapped[int] = mapped_column(ForeignKey("marks.id"))
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    new_marks: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15), default="pending")
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class ReportCard(Entity):
    __tablename__ = "report_cards"
    __table_args__ = (UniqueConstraint("assessment_id", "student_id"),)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    total_obtained: Mapped[float] = mapped_column(Float, default=0)
    total_max: Mapped[float] = mapped_column(Float, default=0)
    percentage: Mapped[float] = mapped_column(Float, default=0)
    overall_grade: Mapped[str] = mapped_column(String(5), default="")
    result: Mapped[str] = mapped_column(String(10), default="")  # pass|fail
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    teacher_remarks: Mapped[str] = mapped_column(Text, default="")
    principal_remarks: Mapped[str] = mapped_column(Text, default="")
    subjects: Mapped[list] = mapped_column(JSON, default=list)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Homework(Entity):
    __tablename__ = "homework"
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    assigned_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    max_marks: Mapped[float | None] = mapped_column(Float, nullable=True)
    links: Mapped[list] = mapped_column(JSON, default=list)
    allow_late: Mapped[bool] = mapped_column(Boolean, default=True)


class HomeworkAttachment(Entity):
    __tablename__ = "homework_attachments"
    homework_id: Mapped[int] = mapped_column(ForeignKey("homework.id"), index=True)
    file_key: Mapped[str] = mapped_column(String(300))
    original_name: Mapped[str] = mapped_column(String(255))


class HomeworkSubmission(Entity):
    __tablename__ = "homework_submissions"
    __table_args__ = (UniqueConstraint("homework_id", "student_id"),)
    homework_id: Mapped[int] = mapped_column(ForeignKey("homework.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    text: Mapped[str] = mapped_column(Text, default="")
    file_key: Mapped[str] = mapped_column(String(300), default="")
    original_name: Mapped[str] = mapped_column(String(255), default="")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_late: Mapped[bool] = mapped_column(Boolean, default=False)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(15), default="submitted")  # submitted|reviewed|returned
    marks: Mapped[float | None] = mapped_column(Float, nullable=True)
    feedback: Mapped[str] = mapped_column(Text, default="")


class StudyMaterial(Entity):
    __tablename__ = "study_materials"
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    grade_id: Mapped[int] = mapped_column(ForeignKey("grades.id"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    file_key: Mapped[str] = mapped_column(String(300), default="")
    original_name: Mapped[str] = mapped_column(String(255), default="")
    link: Mapped[str] = mapped_column(String(500), default="")
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

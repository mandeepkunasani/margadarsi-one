"""One-time (25 Dec 2026): online tests written class-wise.
• IIT Foundation: Classes 7–10 × Physics, Chemistry, Maths × 10 tests each (120), one test for all IIT sections of the class.
• School subjects, Classes 4–10: the per-section copies of each test become one test for every section of the class
  (IIT sections included, as they study the same school subjects). Classes 1–3 have no online tests.
Copies that are merged away, and tests of Classes 1–3, are archived, never deleted; tests already answered are left as they are."""
from collections import defaultdict

from sqlalchemy import func, select

from ..models import AcademicYear, Grade, Quiz, QuizAttempt, QuizQuestion, Section, Staff, Subject, SystemSetting

FLAG = "setup_20261225c_classwise_online_tests"


def _answered(db, qid: int) -> bool:
    return db.scalar(select(QuizAttempt.id).where(QuizAttempt.quiz_id == qid).limit(1)) is not None


def run(db) -> str | None:
    if db.scalar(select(SystemSetting.id).where(SystemSetting.key == FLAG)):
        return None
    y = db.scalar(select(AcademicYear).where(AcademicYear.is_current.is_(True)))
    if not y or not db.scalar(select(Quiz.id).limit(1)):
        return None
    from .iit_question_bank import make_test
    grades = {g.id: g for g in db.scalars(select(Grade))}
    secs = list(db.scalars(select(Section).where(Section.academic_year_id == y.id, Section.is_archived.is_(False)).order_by(Section.name)))
    by_grade = defaultdict(list)
    for s in secs:
        by_grade[s.grade_id].append(s)
    iit_subjects = {u.code: u for u in db.scalars(select(Subject).where(Subject.code.in_(["IITP", "IITC", "IITM"])))}
    iit_ids = {u.id for u in iit_subjects.values()}
    sec_ids = [s.id for s in secs]

    archived = merged = 0
    # 1. school subjects: one test per class
    groups = defaultdict(list)
    for q in db.scalars(select(Quiz).where(Quiz.is_archived.is_(False), Quiz.section_id.in_(sec_ids or [0])).order_by(Quiz.id)):
        sec = db.get(Section, q.section_id)
        g = grades.get(sec.grade_id)
        if q.subject_id in iit_ids:
            if not _answered(db, q.id):
                q.is_archived = True  # replaced by the class-wise IIT tests below
                archived += 1
            continue
        if g and g.order <= 4:  # Classes 1–3 (and below) have no online tests
            if not _answered(db, q.id):
                q.is_archived = True
                archived += 1
            continue
        groups[(sec.grade_id, q.subject_id, q.title)].append(q)
    for (gid, _sub, _t), qs in groups.items():
        keep = qs[0]
        keep.section_ids = [keep.section_id] + [s.id for s in by_grade[gid] if s.id != keep.section_id]
        for extra in qs[1:]:
            if not _answered(db, extra.id):
                extra.is_archived = True
                archived += 1
        merged += 1

    # 2. IIT Foundation: 10 tests per subject per class, for all IIT sections of the class
    faculty = defaultdict(list)
    for st in db.scalars(select(Staff).where(Staff.is_archived.is_(False), Staff.designation.like("IIT Foundation Faculty%")).order_by(Staff.id)):
        for code, word in (("IITP", "Physics"), ("IITC", "Chemistry"), ("IITM", "Mathematics")):
            if word in (st.designation or ""):
                faculty[code].append(st.id)
    made = 0
    for gid, ss in by_grade.items():
        g = grades.get(gid)
        cls = g.order - 1 if g else 0  # order 8 = Class 7
        iit_secs = [s for s in ss if (s.name or "").upper().startswith("IIT")]
        if cls not in (7, 8, 9, 10) or not iit_secs:
            continue
        for code, sub in iit_subjects.items():
            fac = faculty.get(code) or [None]
            for n in range(1, 11):
                title, qs = make_test(code, cls, n)
                if db.scalar(select(Quiz.id).where(Quiz.title == title, Quiz.is_archived.is_(False))):
                    continue
                quiz = Quiz(title=title, section_id=iit_secs[0].id, section_ids=[s.id for s in iit_secs], subject_id=sub.id,
                            staff_id=fac[(n - 1) % len(fac)],
                            instructions="IIT Foundation online test for all IIT sections. Keep your camera on and share your entire screen until you hand in.",
                            minutes=20, status="draft", show_answers=True, proctored=True)
                db.add(quiz)
                db.flush()
                for i, (t, opts, ans, topic) in enumerate(qs, 1):
                    db.add(QuizQuestion(quiz_id=quiz.id, number=i, text=t, options=opts, answer=ans, topic=topic, marks=4))
                made += 1
    db.add(SystemSetting(key=FLAG, value={"iit_tests": made, "school_tests_classwise": merged, "copies_archived": archived},
                         description="Class-wise online tests: IIT 10 per subject per class, school subjects one per class (done)"))
    db.commit()
    return f"{made} IIT tests, {merged} class-wise school tests, {archived} copies archived"

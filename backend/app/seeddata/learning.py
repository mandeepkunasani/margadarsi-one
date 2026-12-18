"""One-time starter content for 2026-27: syllabus chapters, weekly lesson plans from June to March, and monthly
practice tests (July to December) with students' results. Runs once; a system setting records that it ran.
Nothing here sends a message to anyone."""
import random
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from ..models.academics import Section, Student, TeacherAssignment
from ..models.core import SystemSetting
from ..models.learning import LessonPlan, Quiz, QuizAttempt, QuizQuestion, SyllabusUnit
from .questions import bank, maths
from .syllabus import SUBJECT_IDS, chapters

FLAG = "starter_learning_2026"
HOLIDAY_WEEKS = {date(2026, 10, 12), date(2026, 10, 19), date(2027, 1, 11), date(2027, 1, 18)}
FIRST_WEEK, LAST_WEEK = date(2026, 6, 15), date(2027, 3, 15)
TEST_SUBJECTS = {"Mathematics", "Physical Science", "Biological Science", "Environmental Studies (EVS)",
                 "Social Studies", "English", "Telugu", "Hindi", "Computer Science"}
MONTHS = [(2026, 7), (2026, 8), (2026, 9), (2026, 10), (2026, 11), (2026, 12)]
HEADMASTER_USER_ID = 4


def _weeks():
    d = FIRST_WEEK
    while d <= LAST_WEEK:
        if d not in HOLIDAY_WEEKS:
            yield d
        d += timedelta(days=7)


def _status(week: date) -> str:
    if week < date(2026, 12, 14):
        return "approved"
    if week <= date(2026, 12, 21):
        return "submitted"
    return "draft"


def seed_learning(db, today: date | None = None) -> dict:
    if db.scalar(select(SystemSetting).where(SystemSetting.key == FLAG)):
        return {"skipped": True}
    rng = random.Random(2026)
    today = today or date.today()
    out = {"units": 0, "plans": 0, "quizzes": 0, "attempts": 0}

    rows = db.execute(select(TeacherAssignment, Section).join(Section, Section.id == TeacherAssignment.section_id)
                      .where(TeacherAssignment.is_archived.is_(False), TeacherAssignment.subject_id.is_not(None),
                             TeacherAssignment.subject_id.in_(list(SUBJECT_IDS)))).all()
    # one teacher per section and subject
    teach: dict[tuple[int, int], tuple[int, int]] = {}
    for ta, sec in rows:
        teach.setdefault((sec.id, ta.subject_id), (ta.staff_id, sec.grade_id))

    # syllabus units per class and subject
    units: dict[tuple[int, int], list[SyllabusUnit]] = {}
    for (_, sub), (_, grade) in teach.items():
        if (grade, sub) in units:
            continue
        have = list(db.scalars(select(SyllabusUnit).where(SyllabusUnit.grade_id == grade, SyllabusUnit.subject_id == sub)
                               .order_by(SyllabusUnit.number)))
        if not have:
            for i, t in enumerate(chapters(grade, SUBJECT_IDS[sub]), 1):
                u = SyllabusUnit(grade_id=grade, subject_id=sub, number=i, title=t[:200])
                db.add(u)
                have.append(u)
                out["units"] += 1
        units[(grade, sub)] = have
    db.flush()

    weeks = list(_weeks())
    for (sec_id, sub), (staff_id, grade) in teach.items():
        chs = units.get((grade, sub)) or []
        if not chs:
            continue
        done = {p.week_start for p in db.scalars(select(LessonPlan).where(LessonPlan.section_id == sec_id,
                                                                          LessonPlan.subject_id == sub))}
        per = len(weeks) / len(chs)
        for wi, wk in enumerate(weeks):
            if wk in done:
                continue
            ci = min(int(wi / per), len(chs) - 1)
            ch = chs[ci]
            finishes = ci != min(int((wi + 1) / per), len(chs) - 1) or wi == len(weeks) - 1
            st = _status(wk)
            name = SUBJECT_IDS[sub]
            db.add(LessonPlan(
                staff_id=staff_id, section_id=sec_id, subject_id=sub, week_start=wk,
                unit_ids=[ch.id] if finishes else [],
                topics=f"Chapter {ch.number}: {ch.title}",
                objectives=f"Students understand the main ideas of {ch.title} and can answer the textbook questions.",
                activities=rng.choice(["Reading and explanation, board work, pair practice",
                                       "Discussion, worked examples, short class test",
                                       "Activity with charts and models, group work, recap quiz",
                                       "Textbook exercises in class, doubt clearing, oral questions"]),
                homework=rng.choice(["Textbook exercise questions", "Write the key points in the notebook",
                                     "Learn and practise the new words", "Complete the worksheet"]) if name not in
                ("Physical Education", "Art & Craft") else "",
                status=st, reviewed_by=HEADMASTER_USER_ID if st == "approved" else None,
                review_note="Good plan" if st == "approved" and rng.random() < .3 else ""))
            out["plans"] += 1
    db.flush()

    # monthly practice tests with results
    students: dict[int, list[int]] = {}
    for s in db.scalars(select(Student).where(Student.status == "active", Student.section_id.is_not(None))):
        students.setdefault(s.section_id, []).append(s.id)
    ability = {sid: rng.betavariate(5, 2) for ids in students.values() for sid in ids}
    for (sec_id, sub), (staff_id, grade) in teach.items():
        name = SUBJECT_IDS[sub]
        if grade < 3 or name not in TEST_SUBJECTS:
            continue
        chs = units.get((grade, sub)) or []
        qbank = None if name == "Mathematics" else bank(name, grade)
        if not chs or (name != "Mathematics" and not qbank):
            continue
        for mi, (y, m) in enumerate(MONTHS):
            opens = date(y, m, 18)
            due = opens + timedelta(days=4)
            if opens > today:
                continue
            ch = chs[min(int(mi * len(chs) / 9), len(chs) - 1)]
            title = f"{name}: {ch.title} ({opens.strftime('%B')} test)"
            if db.scalar(select(Quiz.id).where(Quiz.section_id == sec_id, Quiz.subject_id == sub, Quiz.title == title)):
                continue
            is_open = due >= today
            q = Quiz(title=title[:200], section_id=sec_id, subject_id=sub, staff_id=staff_id,
                     instructions="Answer all questions. Each question carries 1 mark.",
                     opens_on=opens, due_on=due, minutes=15, status="open" if is_open else "closed", show_answers=True)
            db.add(q)
            db.flush()
            qs = []
            if name == "Mathematics":
                items = [maths(grade, rng) for _ in range(5)]
            else:
                items = rng.sample(qbank, min(5, len(qbank)))
            for n, (text, opts, ans) in enumerate(items, 1):
                qq = QuizQuestion(quiz_id=q.id, number=n, text=text, options=list(opts), answer=ans,
                                  topic=ch.title[:100], marks=1)
                db.add(qq)
                qs.append(qq)
            db.flush()
            out["quizzes"] += 1
            if is_open:
                continue
            for sid in students.get(sec_id, []):
                if rng.random() > .88:
                    continue
                answers, score = {}, 0
                for qq in qs:
                    right = rng.random() < ability[sid] * .9 + .08
                    pick = qq.answer if right else rng.choice([i for i in range(len(qq.options)) if i != qq.answer])
                    answers[str(qq.id)] = pick
                    score += 1 if right else 0
                when = datetime.combine(opens + timedelta(days=rng.randint(0, 3)),
                                        time(rng.randint(10, 13), rng.randint(0, 59)), tzinfo=timezone.utc)
                db.add(QuizAttempt(quiz_id=q.id, student_id=sid, answers=answers, score=score, total=len(qs),
                                   submitted_at=when))
                out["attempts"] += 1
            db.flush()
    db.add(SystemSetting(key=FLAG, value=out))
    db.commit()
    return out

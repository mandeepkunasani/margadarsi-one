from datetime import date

from sqlalchemy import func, select

from app.models.learning import LessonPlan, Quiz, QuizAttempt, SyllabusUnit
from app.seeddata.learning import seed_learning


def test_starter_learning_runs_once(school, db):
    r = seed_learning(db, today=date(2026, 12, 18))
    assert r["plans"] > 50 and r["units"] > 0 and r["quizzes"] > 0
    assert db.scalar(select(func.count()).select_from(QuizAttempt)) == r["attempts"]
    assert db.scalar(select(func.count()).select_from(Quiz).where(Quiz.status == "open")) > 0
    assert seed_learning(db) == {"skipped": True}
    assert db.scalar(select(func.count()).select_from(LessonPlan)) == r["plans"]
    assert db.scalar(select(func.count()).select_from(SyllabusUnit)) == r["units"]
    st = {p.status for p in db.scalars(select(LessonPlan))}
    assert st == {"approved", "submitted", "draft"}

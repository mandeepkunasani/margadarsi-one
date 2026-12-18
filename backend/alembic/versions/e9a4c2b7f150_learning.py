"""learning: online tests, parent meetings, health records, syllabus, lesson plans and feedback

Revision ID: e9a4c2b7f150
Revises: d3f8b2a61c47
Create Date: 2026-12-18 17:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e9a4c2b7f150'
down_revision: Union[str, Sequence[str], None] = 'd3f8b2a61c47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _base():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false())]


def upgrade() -> None:
    op.create_table('quizzes', *_base(),
                    sa.Column('title', sa.String(200), nullable=False),
                    sa.Column('section_id', sa.Integer(), sa.ForeignKey('sections.id'), nullable=False),
                    sa.Column('subject_id', sa.Integer(), sa.ForeignKey('subjects.id'), nullable=False),
                    sa.Column('staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=True),
                    sa.Column('instructions', sa.Text(), nullable=False, server_default=''),
                    sa.Column('opens_on', sa.Date(), nullable=True),
                    sa.Column('due_on', sa.Date(), nullable=True),
                    sa.Column('minutes', sa.Integer(), nullable=True),
                    sa.Column('status', sa.String(10), nullable=False, server_default='draft'),
                    sa.Column('show_answers', sa.Boolean(), nullable=False, server_default=sa.true()))
    for c in ('section_id', 'staff_id', 'status', 'created_at', 'is_archived'):
        op.create_index(f'ix_quizzes_{c}', 'quizzes', [c])
    op.create_table('quiz_questions', *_base(),
                    sa.Column('quiz_id', sa.Integer(), sa.ForeignKey('quizzes.id'), nullable=False),
                    sa.Column('number', sa.Integer(), nullable=False, server_default='1'),
                    sa.Column('text', sa.Text(), nullable=False),
                    sa.Column('options', sa.JSON(), nullable=False),
                    sa.Column('answer', sa.Integer(), nullable=False, server_default='0'),
                    sa.Column('topic', sa.String(100), nullable=False, server_default=''),
                    sa.Column('marks', sa.Float(), nullable=False, server_default='1'))
    for c in ('quiz_id', 'created_at', 'is_archived'):
        op.create_index(f'ix_quiz_questions_{c}', 'quiz_questions', [c])
    op.create_table('quiz_attempts', *_base(),
                    sa.Column('quiz_id', sa.Integer(), sa.ForeignKey('quizzes.id'), nullable=False),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('answers', sa.JSON(), nullable=False),
                    sa.Column('score', sa.Float(), nullable=False, server_default='0'),
                    sa.Column('total', sa.Float(), nullable=False, server_default='0'),
                    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint('quiz_id', 'student_id'))
    for c in ('quiz_id', 'student_id', 'created_at', 'is_archived'):
        op.create_index(f'ix_quiz_attempts_{c}', 'quiz_attempts', [c])
    op.create_table('ptm_slots', *_base(),
                    sa.Column('staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=False),
                    sa.Column('section_id', sa.Integer(), sa.ForeignKey('sections.id'), nullable=True),
                    sa.Column('on_date', sa.Date(), nullable=False),
                    sa.Column('start_time', sa.String(5), nullable=False),
                    sa.Column('end_time', sa.String(5), nullable=False),
                    sa.Column('place', sa.String(100), nullable=False, server_default=''),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=True),
                    sa.Column('booked_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('topic', sa.String(200), nullable=False, server_default=''),
                    sa.Column('status', sa.String(10), nullable=False, server_default='open'),
                    sa.Column('teacher_note', sa.Text(), nullable=False, server_default=''))
    for c in ('staff_id', 'section_id', 'on_date', 'created_at', 'is_archived'):
        op.create_index(f'ix_ptm_slots_{c}', 'ptm_slots', [c])
    op.create_table('health_records', *_base(),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('on_date', sa.Date(), nullable=False),
                    sa.Column('height_cm', sa.Float(), nullable=True),
                    sa.Column('weight_kg', sa.Float(), nullable=True),
                    sa.Column('eye_left', sa.String(20), nullable=False, server_default=''),
                    sa.Column('eye_right', sa.String(20), nullable=False, server_default=''),
                    sa.Column('blood_group', sa.String(5), nullable=False, server_default=''),
                    sa.Column('allergies', sa.String(300), nullable=False, server_default=''),
                    sa.Column('notes', sa.Text(), nullable=False, server_default=''),
                    sa.Column('recorded_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True))
    for c in ('student_id', 'created_at', 'is_archived'):
        op.create_index(f'ix_health_records_{c}', 'health_records', [c])
    op.create_table('syllabus_units', *_base(),
                    sa.Column('grade_id', sa.Integer(), sa.ForeignKey('grades.id'), nullable=False),
                    sa.Column('subject_id', sa.Integer(), sa.ForeignKey('subjects.id'), nullable=False),
                    sa.Column('number', sa.Integer(), nullable=False, server_default='1'),
                    sa.Column('title', sa.String(200), nullable=False))
    for c in ('grade_id', 'subject_id', 'created_at', 'is_archived'):
        op.create_index(f'ix_syllabus_units_{c}', 'syllabus_units', [c])
    op.create_table('lesson_plans', *_base(),
                    sa.Column('staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=True),
                    sa.Column('section_id', sa.Integer(), sa.ForeignKey('sections.id'), nullable=False),
                    sa.Column('subject_id', sa.Integer(), sa.ForeignKey('subjects.id'), nullable=False),
                    sa.Column('week_start', sa.Date(), nullable=False),
                    sa.Column('unit_ids', sa.JSON(), nullable=False),
                    sa.Column('topics', sa.Text(), nullable=False, server_default=''),
                    sa.Column('objectives', sa.Text(), nullable=False, server_default=''),
                    sa.Column('activities', sa.Text(), nullable=False, server_default=''),
                    sa.Column('homework', sa.Text(), nullable=False, server_default=''),
                    sa.Column('status', sa.String(10), nullable=False, server_default='draft'),
                    sa.Column('review_note', sa.String(300), nullable=False, server_default=''),
                    sa.Column('reviewed_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.UniqueConstraint('section_id', 'subject_id', 'week_start'))
    for c in ('staff_id', 'section_id', 'week_start', 'status', 'created_at', 'is_archived'):
        op.create_index(f'ix_lesson_plans_{c}', 'lesson_plans', [c])
    op.create_table('feedback', *_base(),
                    sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('from_role', sa.String(30), nullable=False, server_default=''),
                    sa.Column('anonymous', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('kind', sa.String(15), nullable=False, server_default='suggestion'),
                    sa.Column('category', sa.String(40), nullable=False, server_default='General'),
                    sa.Column('subject', sa.String(200), nullable=False),
                    sa.Column('body', sa.Text(), nullable=False),
                    sa.Column('status', sa.String(15), nullable=False, server_default='open'),
                    sa.Column('response', sa.Text(), nullable=False, server_default=''),
                    sa.Column('handled_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('closed_on', sa.Date(), nullable=True))
    for c in ('user_id', 'status', 'created_at', 'is_archived'):
        op.create_index(f'ix_feedback_{c}', 'feedback', [c])

    op.create_table('db_backups', *_base(),
                    sa.Column('taken_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('for_date', sa.Date(), nullable=False),
                    sa.Column('kind', sa.String(10), nullable=False, server_default='nightly'),
                    sa.Column('tables', sa.Integer(), nullable=False, server_default='0'),
                    sa.Column('rows', sa.Integer(), nullable=False, server_default='0'),
                    sa.Column('size_bytes', sa.Integer(), nullable=False, server_default='0'),
                    sa.Column('data', sa.LargeBinary(), nullable=False),
                    sa.Column('taken_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True))
    for c in ('taken_at', 'for_date', 'created_at', 'is_archived'):
        op.create_index(f'ix_db_backups_{c}', 'db_backups', [c])


def downgrade() -> None:
    op.drop_table('db_backups')
    op.drop_table('feedback')
    op.drop_table('lesson_plans')
    op.drop_table('syllabus_units')
    op.drop_table('health_records')
    op.drop_table('ptm_slots')
    op.drop_table('quiz_attempts')
    op.drop_table('quiz_questions')
    op.drop_table('quizzes')

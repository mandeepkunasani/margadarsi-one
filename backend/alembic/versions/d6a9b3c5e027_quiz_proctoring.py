"""online test proctoring: quizzes.proctored, quiz_sessions, proctor_frames

Revision ID: d6a9b3c5e027
Revises: c4f8a2d6e915
Create Date: 2026-12-25 19:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd6a9b3c5e027'
down_revision: Union[str, Sequence[str], None] = 'c4f8a2d6e915'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _base():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false())]


def upgrade() -> None:
    op.add_column('quizzes', sa.Column('proctored', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_table('quiz_sessions', *_base(),
                    sa.Column('quiz_id', sa.Integer(), sa.ForeignKey('quizzes.id'), nullable=False),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('camera_ok', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('screen_ok', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('status', sa.String(12), nullable=False, server_default='live'),
                    sa.Column('flags', sa.JSON(), nullable=True),
                    sa.Column('stopped_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.UniqueConstraint('quiz_id', 'student_id'))
    op.create_index('ix_quiz_sessions_quiz_id', 'quiz_sessions', ['quiz_id'])
    op.create_index('ix_quiz_sessions_student_id', 'quiz_sessions', ['student_id'])
    op.create_index('ix_quiz_sessions_created_at', 'quiz_sessions', ['created_at'])
    op.create_index('ix_quiz_sessions_is_archived', 'quiz_sessions', ['is_archived'])
    op.create_table('proctor_frames', *_base(),
                    sa.Column('session_id', sa.Integer(), sa.ForeignKey('quiz_sessions.id'), nullable=False),
                    sa.Column('kind', sa.String(8), nullable=False),
                    sa.Column('data', sa.LargeBinary(), nullable=False),
                    sa.Column('taken_at', sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint('session_id', 'kind'))
    op.create_index('ix_proctor_frames_session_id', 'proctor_frames', ['session_id'])
    op.create_index('ix_proctor_frames_created_at', 'proctor_frames', ['created_at'])
    op.create_index('ix_proctor_frames_is_archived', 'proctor_frames', ['is_archived'])


def downgrade() -> None:
    op.drop_table('proctor_frames')
    op.drop_table('quiz_sessions')
    op.drop_column('quizzes', 'proctored')

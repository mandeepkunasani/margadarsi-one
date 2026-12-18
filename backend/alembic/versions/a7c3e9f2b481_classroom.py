"""teacher portal classroom tools: meeting requests, video sessions, substitute cancel requests

Revision ID: a7c3e9f2b481
Revises: f1b3d5a7c902
Create Date: 2026-12-18 23:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a7c3e9f2b481'
down_revision: Union[str, Sequence[str], None] = 'f1b3d5a7c902'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _base():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false())]


def upgrade() -> None:
    op.create_table('meeting_requests', *_base(),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=False),
                    sa.Column('from_side', sa.String(10), nullable=False),
                    sa.Column('requested_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('reason', sa.Text(), nullable=False, server_default=''),
                    sa.Column('proposed_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('mode', sa.String(10), nullable=False, server_default='in_person'),
                    sa.Column('status', sa.String(12), nullable=False, server_default='requested'),
                    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('response_note', sa.String(300), nullable=False, server_default=''),
                    sa.Column('room', sa.String(60), nullable=False, server_default=''))
    for c in ('student_id', 'staff_id', 'status', 'created_at', 'is_archived'):
        op.create_index(f'ix_meeting_requests_{c}', 'meeting_requests', [c])
    op.create_table('class_sessions', *_base(),
                    sa.Column('kind', sa.String(10), nullable=False),
                    sa.Column('section_id', sa.Integer(), sa.ForeignKey('sections.id'), nullable=False),
                    sa.Column('staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=False),
                    sa.Column('subject_id', sa.Integer(), sa.ForeignKey('subjects.id'), nullable=True),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=True),
                    sa.Column('title', sa.String(200), nullable=False, server_default=''),
                    sa.Column('doubt', sa.Text(), nullable=False, server_default=''),
                    sa.Column('status', sa.String(12), nullable=False, server_default='requested'),
                    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('minutes', sa.Integer(), nullable=False, server_default='30'),
                    sa.Column('open_to_section', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('room', sa.String(60), nullable=False, server_default=''),
                    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('note', sa.String(300), nullable=False, server_default=''),
                    sa.Column('joins', sa.JSON(), nullable=True))
    for c in ('kind', 'section_id', 'staff_id', 'student_id', 'status', 'created_at', 'is_archived'):
        op.create_index(f'ix_class_sessions_{c}', 'class_sessions', [c])
    op.add_column('substitute_assignments', sa.Column('cancel_status', sa.String(10), nullable=False, server_default=''))
    op.add_column('substitute_assignments', sa.Column('cancel_reason', sa.String(300), nullable=False, server_default=''))
    op.add_column('substitute_assignments', sa.Column('cancel_note', sa.String(300), nullable=False, server_default=''))
    op.add_column('substitute_assignments', sa.Column('cancel_handled_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True))


def downgrade() -> None:
    for c in ('cancel_handled_by', 'cancel_note', 'cancel_reason', 'cancel_status'):
        op.drop_column('substitute_assignments', c)
    op.drop_table('class_sessions')
    op.drop_table('meeting_requests')

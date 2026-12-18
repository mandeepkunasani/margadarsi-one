"""office tools: substitute teachers, certificates, gate passes and the visitor log

Revision ID: d3f8b2a61c47
Revises: c7e1a5d93b20
Create Date: 2026-12-18 16:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd3f8b2a61c47'
down_revision: Union[str, Sequence[str], None] = 'c7e1a5d93b20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _base():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false())]


def upgrade() -> None:
    op.create_table('substitute_assignments', *_base(),
                    sa.Column('on_date', sa.Date(), nullable=False),
                    sa.Column('period_id', sa.Integer(), sa.ForeignKey('periods.id'), nullable=False),
                    sa.Column('section_id', sa.Integer(), sa.ForeignKey('sections.id'), nullable=False),
                    sa.Column('subject_id', sa.Integer(), sa.ForeignKey('subjects.id'), nullable=True),
                    sa.Column('absent_staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=False),
                    sa.Column('substitute_staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=False),
                    sa.Column('note', sa.String(200), nullable=False, server_default=''),
                    sa.Column('confirmed_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.UniqueConstraint('on_date', 'period_id', 'section_id'))
    for c in ('on_date', 'section_id', 'absent_staff_id', 'substitute_staff_id', 'created_at', 'is_archived'):
        op.create_index(f'ix_substitute_assignments_{c}', 'substitute_assignments', [c])
    op.create_table('certificates', *_base(),
                    sa.Column('serial_no', sa.String(30), nullable=False),
                    sa.Column('kind', sa.String(15), nullable=False),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('issued_on', sa.Date(), nullable=False),
                    sa.Column('purpose', sa.String(200), nullable=False, server_default=''),
                    sa.Column('fields', sa.JSON(), nullable=True),
                    sa.Column('issued_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('revoked', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('revoke_reason', sa.String(200), nullable=False, server_default=''))
    op.create_index('ix_certificates_serial_no', 'certificates', ['serial_no'], unique=True)
    for c in ('kind', 'student_id', 'created_at', 'is_archived'):
        op.create_index(f'ix_certificates_{c}', 'certificates', [c])
    op.create_table('gate_passes', *_base(),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('on_date', sa.Date(), nullable=False),
                    sa.Column('out_time', sa.String(5), nullable=False, server_default=''),
                    sa.Column('collected_by', sa.String(120), nullable=False),
                    sa.Column('relation', sa.String(40), nullable=False, server_default=''),
                    sa.Column('phone', sa.String(20), nullable=False, server_default=''),
                    sa.Column('reason', sa.String(200), nullable=False, server_default=''),
                    sa.Column('approved_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('parents_told', sa.Integer(), nullable=False, server_default='0'))
    for c in ('student_id', 'on_date', 'created_at', 'is_archived'):
        op.create_index(f'ix_gate_passes_{c}', 'gate_passes', [c])
    op.create_table('visitors', *_base(),
                    sa.Column('on_date', sa.Date(), nullable=True),
                    sa.Column('name', sa.String(120), nullable=False),
                    sa.Column('phone', sa.String(20), nullable=False, server_default=''),
                    sa.Column('purpose', sa.String(200), nullable=False, server_default=''),
                    sa.Column('to_meet', sa.String(120), nullable=False, server_default=''),
                    sa.Column('in_time', sa.String(5), nullable=False, server_default=''),
                    sa.Column('out_time', sa.String(5), nullable=False, server_default=''),
                    sa.Column('badge_no', sa.String(20), nullable=False, server_default=''),
                    sa.Column('notes', sa.Text(), nullable=False, server_default=''))
    for c in ('on_date', 'created_at', 'is_archived'):
        op.create_index(f'ix_visitors_{c}', 'visitors', [c])


def downgrade() -> None:
    for t in ('visitors', 'gate_passes', 'certificates', 'substitute_assignments'):
        op.drop_table(t)

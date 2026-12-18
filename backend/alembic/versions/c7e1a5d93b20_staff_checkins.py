"""staff attendance by QR scan or manual entry, approved by school leaders

Revision ID: c7e1a5d93b20
Revises: b4d2e7c91a3f
Create Date: 2026-12-18 15:20:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c7e1a5d93b20'
down_revision: Union[str, Sequence[str], None] = 'b4d2e7c91a3f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('staff_checkins',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=False),
                    sa.Column('on_date', sa.Date(), nullable=False),
                    sa.Column('at_time', sa.String(5), nullable=False, server_default=''),
                    sa.Column('method', sa.String(10), nullable=False, server_default='scan'),
                    sa.Column('place', sa.String(10), nullable=False, server_default='class'),
                    sa.Column('section_id', sa.Integer(), sa.ForeignKey('sections.id'), nullable=True),
                    sa.Column('period_id', sa.Integer(), sa.ForeignKey('periods.id'), nullable=True),
                    sa.Column('subject_id', sa.Integer(), sa.ForeignKey('subjects.id'), nullable=True),
                    sa.Column('distance_m', sa.Integer(), nullable=True),
                    sa.Column('location', sa.String(20), nullable=False, server_default=''),
                    sa.Column('reason', sa.String(300), nullable=False, server_default=''),
                    sa.Column('status', sa.String(10), nullable=False, server_default='pending'),
                    sa.Column('decided_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('decided_at', sa.String(25), nullable=False, server_default=''),
                    sa.Column('decision_note', sa.String(200), nullable=False, server_default=''))
    for c in ('staff_id', 'on_date', 'section_id', 'status', 'created_at', 'is_archived'):
        op.create_index(f'ix_staff_checkins_{c}', 'staff_checkins', [c])
    op.add_column('users', sa.Column('photo_url', sa.String(500), nullable=False, server_default=''))


def downgrade() -> None:
    op.drop_column('users', 'photo_url')
    op.drop_table('staff_checkins')

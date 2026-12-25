"""discount requests from the parent and student portal

Revision ID: b2d6f8a0c413
Revises: a1c5e7f9b302
Create Date: 2026-12-25 13:40:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b2d6f8a0c413'
down_revision: Union[str, Sequence[str], None] = 'a1c5e7f9b302'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('discount_requests',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('academic_year_id', sa.Integer(), sa.ForeignKey('academic_years.id'), nullable=False),
                    sa.Column('category_id', sa.Integer(), sa.ForeignKey('fee_categories.id'), nullable=True),
                    sa.Column('percent', sa.Float(), nullable=True),
                    sa.Column('amount', sa.Numeric(12, 2), nullable=True),
                    sa.Column('reason', sa.String(300), nullable=False, server_default=''),
                    sa.Column('requested_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('status', sa.String(12), nullable=False, server_default='requested'),
                    sa.Column('decided_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('decision_note', sa.String(300), nullable=False, server_default=''),
                    sa.Column('given_percent', sa.Float(), nullable=True),
                    sa.Column('given_amount', sa.Numeric(12, 2), nullable=True),
                    sa.Column('concession_id', sa.Integer(), sa.ForeignKey('concessions.id'), nullable=True))
    op.create_index('ix_discount_requests_student_id', 'discount_requests', ['student_id'])
    op.create_index('ix_discount_requests_status', 'discount_requests', ['status'])
    op.create_index('ix_discount_requests_created_at', 'discount_requests', ['created_at'])
    op.create_index('ix_discount_requests_is_archived', 'discount_requests', ['is_archived'])


def downgrade() -> None:
    op.drop_table('discount_requests')

"""students.admitted_by_staff_id (the admissions PRO who brought the admission)

Revision ID: c4f8a2d6e915
Revises: b2d6f8a0c413
Create Date: 2026-12-25 18:05:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c4f8a2d6e915'
down_revision: Union[str, Sequence[str], None] = 'b2d6f8a0c413'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('students', sa.Column('admitted_by_staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=True))
    op.create_index('ix_students_admitted_by_staff_id', 'students', ['admitted_by_staff_id'])


def downgrade() -> None:
    op.drop_index('ix_students_admitted_by_staff_id', 'students')
    op.drop_column('students', 'admitted_by_staff_id')

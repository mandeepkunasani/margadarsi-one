"""sections.class_teacher2_id: two class teachers, each with half the class by roll number

Revision ID: a9d3e5f7b261
Revises: f8c2d5e7a149
Create Date: 2026-12-26 09:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a9d3e5f7b261'
down_revision: Union[str, Sequence[str], None] = 'f8c2d5e7a149'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('sections', sa.Column('class_teacher2_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=True))


def downgrade() -> None:
    op.drop_column('sections', 'class_teacher2_id')

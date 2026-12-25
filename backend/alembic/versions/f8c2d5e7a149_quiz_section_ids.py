"""quizzes.section_ids: one online test written by every section of a class

Revision ID: f8c2d5e7a149
Revises: e7b1c4d6f038
Create Date: 2026-12-25 19:50:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'f8c2d5e7a149'
down_revision: Union[str, Sequence[str], None] = 'e7b1c4d6f038'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('quizzes', sa.Column('section_ids', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('quizzes', 'section_ids')

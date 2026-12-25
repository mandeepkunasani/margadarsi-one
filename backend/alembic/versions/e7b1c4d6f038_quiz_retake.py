"""a cancelled or re-allowed test keeps old attempts/sessions archived: unique only among live rows

Revision ID: e7b1c4d6f038
Revises: d6a9b3c5e027
Create Date: 2026-12-25 19:20:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e7b1c4d6f038'
down_revision: Union[str, Sequence[str], None] = 'd6a9b3c5e027'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for t in ("quiz_attempts", "quiz_sessions"):
        op.drop_constraint(f"{t}_quiz_id_student_id_key", t, type_="unique")
        op.create_index(f"uq_{t}_live", t, ["quiz_id", "student_id"], unique=True, postgresql_where=sa.text("is_archived = false"))


def downgrade() -> None:
    for t in ("quiz_attempts", "quiz_sessions"):
        op.drop_index(f"uq_{t}_live", t)
        op.create_unique_constraint(f"{t}_quiz_id_student_id_key", t, ["quiz_id", "student_id"])

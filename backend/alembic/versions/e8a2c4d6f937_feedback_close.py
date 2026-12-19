"""Feedback: close reason, who closed it and when

Revision ID: e8a2c4d6f937
Revises: d7f1b3c5e826
"""
import sqlalchemy as sa
from alembic import op

revision = "e8a2c4d6f937"
down_revision = "d7f1b3c5e826"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("feedback", sa.Column("close_reason", sa.Text, nullable=False, server_default=""))
    op.add_column("feedback", sa.Column("closed_by", sa.Integer, nullable=True))
    op.add_column("feedback", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    if op.get_bind().dialect.name == "postgresql":
        op.create_foreign_key("fk_feedback_closed_by", "feedback", "users", ["closed_by"], ["id"])
    # items closed before this change keep their resolution note as the reason
    op.execute("UPDATE feedback SET close_reason = response, closed_by = handled_by WHERE status = 'closed'")


def downgrade():
    for c in ("closed_at", "closed_by", "close_reason"):
        op.drop_column("feedback", c)

"""IIT Foundation selection exam results

Revision ID: c6e9a2d4b713
Revises: b4d8e1f3a925
"""
import sqlalchemy as sa
from alembic import op

revision = "c6e9a2d4b713"
down_revision = "b4d8e1f3a925"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "iit_selection_results",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_archived", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("academic_year_id", sa.Integer, sa.ForeignKey("academic_years.id"), nullable=False),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("students.id"), nullable=True),
        sa.Column("candidate_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("candidate_type", sa.String(12), nullable=False, server_default="current"),
        sa.Column("for_class", sa.String(20), nullable=False, server_default="Class 7"),
        sa.Column("maths", sa.Float, nullable=False, server_default="0"),
        sa.Column("physics", sa.Float, nullable=False, server_default="0"),
        sa.Column("chemistry", sa.Float, nullable=False, server_default="0"),
        sa.Column("total", sa.Float, nullable=False, server_default="0"),
        sa.Column("percent", sa.Float, nullable=False, server_default="0"),
        sa.Column("scholarship_percent", sa.Float, nullable=False, server_default="0"),
        sa.Column("concession_id", sa.Integer, sa.ForeignKey("concessions.id"), nullable=True),
        sa.Column("recorded_by", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("exam_year", sa.Integer, nullable=False, server_default="2027"),
    )
    for c in ("academic_year_id", "student_id", "is_archived", "created_at"):
        op.create_index(f"ix_iit_selection_results_{c}", "iit_selection_results", [c])


def downgrade():
    op.drop_table("iit_selection_results")

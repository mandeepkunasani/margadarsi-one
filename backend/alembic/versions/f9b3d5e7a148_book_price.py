"""Book price (charged when a copy is lost) and the reason for a library fine

Revision ID: f9b3d5e7a148
Revises: e8a2c4d6f937
"""
import sqlalchemy as sa
from alembic import op

revision = "f9b3d5e7a148"
down_revision = "e8a2c4d6f937"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("books", sa.Column("price", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("library_loans", sa.Column("fine_reason", sa.String(120), nullable=False, server_default=""))


def downgrade():
    op.drop_column("library_loans", "fine_reason")
    op.drop_column("books", "price")

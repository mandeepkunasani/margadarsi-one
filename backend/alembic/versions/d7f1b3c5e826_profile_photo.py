"""Private profile photo for every user

Revision ID: d7f1b3c5e826
Revises: c6e9a2d4b713
"""
import sqlalchemy as sa
from alembic import op

revision = "d7f1b3c5e826"
down_revision = "c6e9a2d4b713"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("profile_photo_url", sa.String(500), nullable=False, server_default=""))


def downgrade():
    op.drop_column("users", "profile_photo_url")

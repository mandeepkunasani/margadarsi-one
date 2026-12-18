"""certificate requests from parents and students

Revision ID: f1b3d5a7c902
Revises: e9a4c2b7f150
Create Date: 2026-12-18 22:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'f1b3d5a7c902'
down_revision: Union[str, Sequence[str], None] = 'e9a4c2b7f150'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('certificate_requests',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('kind', sa.String(15), nullable=False),
                    sa.Column('purpose', sa.String(200), nullable=False, server_default=''),
                    sa.Column('reason', sa.String(300), nullable=False, server_default=''),
                    sa.Column('status', sa.String(15), nullable=False, server_default='requested'),
                    sa.Column('requested_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('handled_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('note', sa.String(300), nullable=False, server_default=''),
                    sa.Column('certificate_id', sa.Integer(), sa.ForeignKey('certificates.id'), nullable=True))
    op.create_index('ix_certificate_requests_student_id', 'certificate_requests', ['student_id'])
    op.create_index('ix_certificate_requests_status', 'certificate_requests', ['status'])
    op.create_index('ix_certificate_requests_created_at', 'certificate_requests', ['created_at'])
    op.create_index('ix_certificate_requests_is_archived', 'certificate_requests', ['is_archived'])


def downgrade() -> None:
    op.drop_table('certificate_requests')

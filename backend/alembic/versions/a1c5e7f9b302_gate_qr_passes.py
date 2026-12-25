"""QR gate passes made in the parent/student portal and scanned by the watchman

Revision ID: a1c5e7f9b302
Revises: f9b3d5e7a148
Create Date: 2026-12-25 12:45:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a1c5e7f9b302'
down_revision: Union[str, Sequence[str], None] = 'f9b3d5e7a148'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('gate_tokens',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('code', sa.String(24), nullable=False),
                    sa.Column('kind', sa.String(10), nullable=False, server_default='pickup'),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=False),
                    sa.Column('issued_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('issued_as', sa.String(10), nullable=False, server_default='parent'),
                    sa.Column('guardian_id', sa.Integer(), sa.ForeignKey('guardians.id'), nullable=True),
                    sa.Column('collector_name', sa.String(120), nullable=False, server_default=''),
                    sa.Column('collector_relation', sa.String(40), nullable=False, server_default=''),
                    sa.Column('collector_phone', sa.String(20), nullable=False, server_default=''),
                    sa.Column('registered', sa.Boolean(), nullable=False, server_default=sa.true()),
                    sa.Column('reason', sa.String(200), nullable=False, server_default=''),
                    sa.Column('to_meet', sa.String(120), nullable=False, server_default=''),
                    sa.Column('valid_on', sa.Date(), nullable=False),
                    sa.Column('status', sa.String(10), nullable=False, server_default='active'),
                    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('scanned_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('photo_url', sa.String(200), nullable=False, server_default=''),
                    sa.Column('visitor_id', sa.Integer(), sa.ForeignKey('visitors.id'), nullable=True))
    op.create_index('ix_gate_tokens_code', 'gate_tokens', ['code'], unique=True)
    op.create_index('ix_gate_tokens_student_id', 'gate_tokens', ['student_id'])
    op.create_index('ix_gate_tokens_valid_on', 'gate_tokens', ['valid_on'])
    op.create_index('ix_gate_tokens_status', 'gate_tokens', ['status'])
    op.create_index('ix_gate_tokens_created_at', 'gate_tokens', ['created_at'])
    op.create_index('ix_gate_tokens_is_archived', 'gate_tokens', ['is_archived'])
    op.add_column('gate_passes', sa.Column('photo_url', sa.String(200), nullable=False, server_default=''))
    op.add_column('gate_passes', sa.Column('pass_id', sa.Integer(), sa.ForeignKey('gate_tokens.id'), nullable=True))


def downgrade() -> None:
    op.drop_column('gate_passes', 'pass_id')
    op.drop_column('gate_passes', 'photo_url')
    op.drop_table('gate_tokens')

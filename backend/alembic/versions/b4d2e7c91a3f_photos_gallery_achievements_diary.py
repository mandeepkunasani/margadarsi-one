"""photos, gallery flags, achievements, daily diary

Revision ID: b4d2e7c91a3f
Revises: 56e891e3f0bc
Create Date: 2026-12-18 14:40:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b4d2e7c91a3f'
down_revision: Union[str, Sequence[str], None] = '56e891e3f0bc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _base():
    return [sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false())]


def upgrade() -> None:
    op.create_table('media_files', *_base(),
                    sa.Column('mime', sa.String(40), nullable=False),
                    sa.Column('size', sa.Integer(), nullable=False, server_default='0'),
                    sa.Column('purpose', sa.String(30), nullable=False, server_default='general'),
                    sa.Column('is_public', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('uploaded_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('data', sa.LargeBinary(), nullable=False))
    op.create_table('achievements', *_base(),
                    sa.Column('title', sa.String(200), nullable=False),
                    sa.Column('category', sa.String(20), nullable=False, server_default='other'),
                    sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), nullable=True),
                    sa.Column('staff_id', sa.Integer(), sa.ForeignKey('staff.id'), nullable=True),
                    sa.Column('name_text', sa.String(200), nullable=False, server_default=''),
                    sa.Column('class_label', sa.String(30), nullable=False, server_default=''),
                    sa.Column('description', sa.Text(), nullable=False, server_default=''),
                    sa.Column('award_date', sa.Date(), nullable=True),
                    sa.Column('image_url', sa.String(500), nullable=False, server_default=''),
                    sa.Column('is_public', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('is_featured', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index('ix_achievements_student_id', 'achievements', ['student_id'])
    op.create_table('diary_entries', *_base(),
                    sa.Column('section_id', sa.Integer(), sa.ForeignKey('sections.id'), nullable=False),
                    sa.Column('entry_date', sa.Date(), nullable=False),
                    sa.Column('note', sa.Text(), nullable=False, server_default=''),
                    sa.Column('image_url', sa.String(500), nullable=False, server_default=''),
                    sa.Column('posted_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True))
    op.create_index('ix_diary_entries_section_id', 'diary_entries', ['section_id'])
    op.create_index('ix_diary_entries_entry_date', 'diary_entries', ['entry_date'])
    for t in ('media_files', 'achievements', 'diary_entries'):
        op.create_index(f'ix_{t}_created_at', t, ['created_at'])
        op.create_index(f'ix_{t}_is_archived', t, ['is_archived'])
    op.add_column('gallery_items', sa.Column('is_public', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('gallery_items', sa.Column('visible_to_parents', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('gallery_items', sa.Column('event_date', sa.Date(), nullable=True))
    op.add_column('staff', sa.Column('photo_url', sa.String(500), nullable=False, server_default=''))


def downgrade() -> None:
    op.drop_column('staff', 'photo_url')
    for c in ('event_date', 'visible_to_parents', 'is_public'):
        op.drop_column('gallery_items', c)
    op.drop_table('diary_entries')
    op.drop_table('achievements')
    op.drop_table('media_files')

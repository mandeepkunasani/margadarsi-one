"""library: one row per physical copy with an accession number; loans name the copy

Revision ID: b4d8e1f3a925
Revises: a7c3e9f2b481
Create Date: 2026-12-18 23:20:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b4d8e1f3a925'
down_revision: Union[str, Sequence[str], None] = 'a7c3e9f2b481'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('book_copies',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('is_archived', sa.Boolean(), nullable=False, server_default=sa.false()),
                    sa.Column('book_id', sa.Integer(), sa.ForeignKey('books.id'), nullable=False),
                    sa.Column('accession_no', sa.String(20), nullable=False),
                    sa.Column('status', sa.String(15), nullable=False, server_default='available'))
    op.create_index('ix_book_copies_book_id', 'book_copies', ['book_id'])
    op.create_index('ix_book_copies_accession_no', 'book_copies', ['accession_no'], unique=True)
    op.create_index('ix_book_copies_status', 'book_copies', ['status'])
    op.create_index('ix_book_copies_is_archived', 'book_copies', ['is_archived'])
    op.create_index('ix_book_copies_created_at', 'book_copies', ['created_at'])
    op.add_column('library_loans', sa.Column('copy_id', sa.Integer(), nullable=True))
    op.create_index('ix_library_loans_copy_id', 'library_loans', ['copy_id'])
    if op.get_bind().dialect.name == 'postgresql':
        op.create_foreign_key('fk_library_loans_copy_id', 'library_loans', 'book_copies', ['copy_id'], ['id'])


def downgrade() -> None:
    if op.get_bind().dialect.name == 'postgresql':
        op.drop_constraint('fk_library_loans_copy_id', 'library_loans', type_='foreignkey')
    op.drop_index('ix_library_loans_copy_id', 'library_loans')
    op.drop_column('library_loans', 'copy_id')
    op.drop_table('book_copies')

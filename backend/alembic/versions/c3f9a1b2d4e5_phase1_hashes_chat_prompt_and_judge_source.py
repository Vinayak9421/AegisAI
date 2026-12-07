"""phase1_hashes_chat_prompt_and_judge_source

Revision ID: c3f9a1b2d4e5
Revises: b28770e83a29
Create Date: 2026-12-07 23:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3f9a1b2d4e5'
down_revision: Union[str, None] = 'b28770e83a29'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    tc_cols = {c['name'] for c in insp.get_columns('target_credentials')}
    if 'key_fingerprint' not in tc_cols:
        op.add_column('target_credentials', sa.Column('key_fingerprint', sa.String(length=64), nullable=True))
    tc_idx = {idx['name'] for idx in insp.get_indexes('target_credentials')}
    if 'ix_target_credentials_key_fingerprint' not in tc_idx:
        op.create_index('ix_target_credentials_key_fingerprint', 'target_credentials', ['key_fingerprint'], unique=False)

    tr_cols = {c['name'] for c in insp.get_columns('test_results')}
    if 'dispatched_prompt' not in tr_cols:
        op.add_column('test_results', sa.Column('dispatched_prompt', sa.Text(), nullable=True))
    if 'judge_source' not in tr_cols:
        op.add_column('test_results', sa.Column('judge_source', sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column('test_results', 'judge_source')
    op.drop_column('test_results', 'dispatched_prompt')
    op.drop_index('ix_target_credentials_key_fingerprint', table_name='target_credentials')
    op.drop_column('target_credentials', 'key_fingerprint')

"""add_system_settings_table

Revision ID: d4a8e2c1f7b9
Revises: c3f9a1b2d4e5
Create Date: 2026-12-08 00:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4a8e2c1f7b9'
down_revision: Union[str, None] = 'c3f9a1b2d4e5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if 'system_settings' not in insp.get_table_names():
        op.create_table(
            'system_settings',
            sa.Column('id', sa.UUID(), nullable=False),
            sa.Column('key', sa.String(length=120), nullable=False),
            sa.Column('config_json', sa.JSON(), nullable=False),
            sa.Column('encrypted_secret', sa.LargeBinary(), nullable=True),
            sa.Column('secret_last4', sa.String(length=4), nullable=True),
            sa.Column('secret_fingerprint', sa.String(length=64), nullable=True),
            sa.Column('updated_by_email', sa.String(length=255), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_system_settings_key', 'system_settings', ['key'], unique=True)


def downgrade() -> None:
    op.drop_index('ix_system_settings_key', table_name='system_settings')
    op.drop_table('system_settings')

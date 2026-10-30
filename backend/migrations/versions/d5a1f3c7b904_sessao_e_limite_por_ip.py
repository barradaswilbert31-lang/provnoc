"""versão da sessão (logout real) e índice para o limite de login por IP

Revision ID: d5a1f3c7b904
Revises: c3d8a6f0e217
Create Date: 2026-10-30 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5a1f3c7b904'
down_revision: Union[str, Sequence[str], None] = 'c3d8a6f0e217'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('session_version', sa.Integer(), server_default='0', nullable=False))
    op.create_index('ix_audit_log_ip_action_at', 'audit_log', ['ip', 'action', 'at'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_audit_log_ip_action_at', table_name='audit_log')
    op.drop_column('users', 'session_version')

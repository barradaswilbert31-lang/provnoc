"""verificação em duas etapas (TOTP) por usuário

Revision ID: e7a2b9c4d1f6
Revises: d5a1f3c7b904
Create Date: 2026-10-30 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'e7a2b9c4d1f6'
down_revision: Union[str, Sequence[str], None] = 'd5a1f3c7b904'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('totp_segredo', sa.String(length=64), nullable=True))
    op.add_column('users', sa.Column('totp_ativo', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('users', sa.Column('totp_ultimo_passo', sa.BigInteger(), nullable=True))
    op.add_column('users', sa.Column('totp_recuperacao', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'totp_recuperacao')
    op.drop_column('users', 'totp_ultimo_passo')
    op.drop_column('users', 'totp_ativo')
    op.drop_column('users', 'totp_segredo')

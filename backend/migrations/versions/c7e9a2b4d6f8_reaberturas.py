"""reaberturas do chamado (equipamento oscilando)

Revision ID: c7e9a2b4d6f8
Revises: b6d8f1a3c5e7
Create Date: 2026-10-31 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7e9a2b4d6f8'
down_revision: Union[str, Sequence[str], None] = 'b6d8f1a3c5e7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('incidents', sa.Column('reaberturas', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('incidents', 'reaberturas')

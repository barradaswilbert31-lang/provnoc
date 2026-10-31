"""interface monitorada caída: histerese no equipamento e tipo do chamado

Revision ID: e9a2c4d6f8b1
Revises: d8f1b3c5e7a9
Create Date: 2026-11-01 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e9a2c4d6f8b1'
down_revision: Union[str, Sequence[str], None] = 'd8f1b3c5e7a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('devices', sa.Column('if_caida', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('devices', sa.Column('if_fail_streak', sa.Integer(), server_default='0', nullable=False))
    op.add_column('devices', sa.Column('if_ok_streak', sa.Integer(), server_default='0', nullable=False))
    op.add_column('incidents', sa.Column('tipo', sa.String(length=12), server_default='queda', nullable=False))
    op.create_check_constraint('ck_incidents_tipo', 'incidents', "tipo IN ('queda','interface')")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_incidents_tipo', 'incidents', type_='check')
    op.drop_column('incidents', 'tipo')
    op.drop_column('devices', 'if_ok_streak')
    op.drop_column('devices', 'if_fail_streak')
    op.drop_column('devices', 'if_caida')

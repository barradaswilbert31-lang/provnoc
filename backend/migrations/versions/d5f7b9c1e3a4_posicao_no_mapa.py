"""posição dos equipamentos no mapa da rede

Revision ID: d5f7b9c1e3a4
Revises: c4e6a8b0d2f3
Create Date: 2026-11-03 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd5f7b9c1e3a4'
down_revision: Union[str, Sequence[str], None] = 'c4e6a8b0d2f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('devices', sa.Column('latitude', sa.Float(), nullable=True))
    op.add_column('devices', sa.Column('longitude', sa.Float(), nullable=True))
    op.create_check_constraint('ck_devices_posicao', 'devices',
                               "(latitude IS NULL) = (longitude IS NULL) AND (latitude IS NULL OR "
                               "(latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180))")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_devices_posicao', 'devices', type_='check')
    op.drop_column('devices', 'longitude')
    op.drop_column('devices', 'latitude')

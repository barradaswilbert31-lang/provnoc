"""pai reserva do equipamento (caminho redundante)

Revision ID: f1b3d5e7a9c2
Revises: e9a2c4d6f8b1
Create Date: 2026-11-01 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1b3d5e7a9c2'
down_revision: Union[str, Sequence[str], None] = 'e9a2c4d6f8b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('devices', sa.Column('backup_parent_id', sa.UUID(), nullable=True))
    op.create_foreign_key('fk_devices_reserva_mesmo_provedor', 'devices', 'devices',
                          ['backup_parent_id', 'provedor_id'], ['id', 'provedor_id'])
    op.create_check_constraint('ck_devices_reserva', 'devices',
                               "backup_parent_id IS NULL OR (backup_parent_id <> id AND backup_parent_id "
                               "IS DISTINCT FROM parent_id)")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_devices_reserva', 'devices', type_='check')
    op.drop_constraint('fk_devices_reserva_mesmo_provedor', 'devices', type_='foreignkey')
    op.drop_column('devices', 'backup_parent_id')

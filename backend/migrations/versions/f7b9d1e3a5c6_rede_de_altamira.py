"""contrato da rede de Altamira: região, bairro e capacidade dos equipamentos, porta da CTO na ONU
e provedor fictício

Revision ID: f7b9d1e3a5c6
Revises: e6a8c0d2f4b5
Create Date: 2026-11-04 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f7b9d1e3a5c6'
down_revision: Union[str, Sequence[str], None] = 'e6a8c0d2f4b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('provedores', sa.Column('ficticio', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('devices', sa.Column('regiao', sa.String(length=40), nullable=True))
    op.add_column('devices', sa.Column('bairro', sa.String(length=80), nullable=True))
    op.add_column('devices', sa.Column('capacidade', sa.SmallInteger(), nullable=True))
    op.create_check_constraint('ck_devices_capacidade', 'devices',
                               "capacidade IS NULL OR (type = 'cto' AND capacidade BETWEEN 1 AND 64)")
    op.add_column('onus', sa.Column('porta_cto', sa.SmallInteger(), nullable=True))
    op.create_unique_constraint('uq_onus_porta_da_cto', 'onus', ['device_id', 'porta_cto'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('uq_onus_porta_da_cto', 'onus', type_='unique')
    op.drop_column('onus', 'porta_cto')
    op.drop_constraint('ck_devices_capacidade', 'devices', type_='check')
    op.drop_column('devices', 'capacidade')
    op.drop_column('devices', 'bairro')
    op.drop_column('devices', 'regiao')
    op.drop_column('provedores', 'ficticio')

"""vizinhos LLDP lidos pelos coletores (descoberta de topologia)

Revision ID: b6d8f1a3c5e7
Revises: a9c3e5f7b2d4
Create Date: 2026-10-31 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b6d8f1a3c5e7'
down_revision: Union[str, Sequence[str], None] = 'a9c3e5f7b2d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'lldp_vizinhos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('provedor_id', sa.Integer(), nullable=False),
        sa.Column('device_id', sa.UUID(), nullable=False),
        sa.Column('porta_local', sa.String(length=64), nullable=False),
        sa.Column('vizinho', sa.String(length=100), nullable=False),
        sa.Column('porta_vizinho', sa.String(length=64), nullable=True),
        sa.Column('ip_vizinho', postgresql.INET(), nullable=True),
        sa.Column('origem', sa.String(length=40), nullable=False),
        sa.Column('coletado_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['device_id', 'provedor_id'], ['devices.id', 'devices.provedor_id'],
                                name='fk_lldp_equipamento_mesmo_provedor', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['provedor_id'], ['provedores.id'], name='lldp_vizinhos_provedor_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_lldp_vizinhos_provedor_id', 'lldp_vizinhos', ['provedor_id'], unique=False)
    op.create_index('ix_lldp_vizinhos_device_id', 'lldp_vizinhos', ['device_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_lldp_vizinhos_device_id', table_name='lldp_vizinhos')
    op.drop_index('ix_lldp_vizinhos_provedor_id', table_name='lldp_vizinhos')
    op.drop_table('lldp_vizinhos')

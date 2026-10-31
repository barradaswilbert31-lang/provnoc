"""janelas de manutenção programada

Revision ID: d8f1b3c5e7a9
Revises: c7e9a2b4d6f8
Create Date: 2026-10-31 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd8f1b3c5e7a9'
down_revision: Union[str, Sequence[str], None] = 'c7e9a2b4d6f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'manutencoes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('provedor_id', sa.Integer(), nullable=False),
        sa.Column('device_id', sa.UUID(), nullable=False),
        sa.Column('inicio', sa.DateTime(timezone=True), nullable=False),
        sa.Column('fim', sa.DateTime(timezone=True), nullable=False),
        sa.Column('motivo', sa.String(length=200), nullable=False),
        sa.Column('criada_por', sa.String(length=30), nullable=False),
        sa.Column('criada_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('cancelada_em', sa.DateTime(timezone=True), nullable=True),
        sa.Column('cancelada_por', sa.String(length=30), nullable=True),
        sa.CheckConstraint('fim > inicio', name='ck_manutencoes_periodo'),
        sa.ForeignKeyConstraint(['device_id', 'provedor_id'], ['devices.id', 'devices.provedor_id'],
                                name='fk_manutencoes_equipamento_mesmo_provedor', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['provedor_id'], ['provedores.id'], name='manutencoes_provedor_id_fkey'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_manutencoes_provedor_id', 'manutencoes', ['provedor_id'], unique=False)
    op.create_index('ix_manutencoes_device_id', 'manutencoes', ['device_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_manutencoes_device_id', table_name='manutencoes')
    op.drop_index('ix_manutencoes_provedor_id', table_name='manutencoes')
    op.drop_table('manutencoes')

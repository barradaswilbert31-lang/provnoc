"""clientes, ONUs, portas PON e limites de sinal

Revision ID: a2c4e6f8b0d1
Revises: f1b3d5e7a9c2
Create Date: 2026-11-02 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2c4e6f8b0d1'
down_revision: Union[str, Sequence[str], None] = 'f1b3d5e7a9c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIPOS_ANTES = "type IN ('router','pop','olt','cto','switch','radio')"
TIPOS_DEPOIS = "type IN ('router','pop','olt','pon','cto','switch','radio')"


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint('ck_devices_type', 'devices', type_='check')
    op.create_check_constraint('ck_devices_type', 'devices', TIPOS_DEPOIS)
    op.add_column('devices', sa.Column('adaptador', sa.String(length=20), nullable=True))
    op.create_check_constraint('ck_devices_adaptador', 'devices', "adaptador IS NULL OR type = 'olt'")

    op.add_column('provedores', sa.Column('onu_rx_bom', sa.Float(), server_default='-25', nullable=False))
    op.add_column('provedores', sa.Column('onu_rx_min', sa.Float(), server_default='-27', nullable=False))
    op.add_column('provedores', sa.Column('onu_rx_max', sa.Float(), server_default='-8', nullable=False))
    op.add_column('provedores', sa.Column('onu_quedas_amarelo', sa.Integer(), server_default='3', nullable=False))

    op.create_table(
        'clientes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('provedor_id', sa.Integer(), nullable=False),
        sa.Column('codigo', sa.String(length=40), nullable=False),
        sa.Column('plano', sa.String(length=60), nullable=True),
        sa.Column('situacao', sa.String(length=10), server_default='ativo', nullable=False),
        sa.Column('criado_por', sa.String(length=30), nullable=False),
        sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('alterado_por', sa.String(length=30), nullable=True),
        sa.Column('alterado_em', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("situacao IN ('ativo','suspenso','cancelado')", name='ck_clientes_situacao'),
        sa.ForeignKeyConstraint(['provedor_id'], ['provedores.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'provedor_id', name='uq_clientes_id_provedor'),
        sa.UniqueConstraint('provedor_id', 'codigo', name='uq_clientes_provedor_codigo'),
    )
    op.create_index(op.f('ix_clientes_provedor_id'), 'clientes', ['provedor_id'], unique=False)

    op.create_table(
        'onus',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('provedor_id', sa.Integer(), nullable=False),
        sa.Column('numero_serie', sa.String(length=16), nullable=False),
        sa.Column('cliente_id', sa.Integer(), nullable=True),
        sa.Column('device_id', sa.UUID(), nullable=False),
        sa.Column('modelo', sa.String(length=40), nullable=True),
        sa.Column('status', sa.String(length=12), server_default='sem_leitura', nullable=False),
        sa.Column('motivo', sa.String(length=12), nullable=True),
        sa.Column('rx_dbm', sa.Float(), nullable=True),
        sa.Column('status_desde', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('ultima_leitura', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sim_falha', sa.String(length=12), nullable=True),
        sa.Column('sim_atenuacao', sa.Float(), server_default='0', nullable=False),
        sa.CheckConstraint("status IN ('online','offline','sem_leitura')", name='ck_onus_status'),
        sa.CheckConstraint("motivo IS NULL OR motivo IN ('los','dying_gasp','desconhecido')", name='ck_onus_motivo'),
        sa.CheckConstraint("sim_falha IS NULL OR sim_falha IN ('los','dying_gasp')", name='ck_onus_sim_falha'),
        sa.ForeignKeyConstraint(['cliente_id', 'provedor_id'], ['clientes.id', 'clientes.provedor_id'],
                                name='fk_onus_cliente_mesmo_provedor'),
        sa.ForeignKeyConstraint(['device_id', 'provedor_id'], ['devices.id', 'devices.provedor_id'],
                                name='fk_onus_ponto_mesmo_provedor'),
        sa.ForeignKeyConstraint(['provedor_id'], ['provedores.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('cliente_id'),
        sa.UniqueConstraint('provedor_id', 'numero_serie', name='uq_onus_provedor_serie'),
    )
    op.create_index(op.f('ix_onus_device_id'), 'onus', ['device_id'], unique=False)
    op.create_index(op.f('ix_onus_provedor_id'), 'onus', ['provedor_id'], unique=False)

    op.create_table(
        'onu_eventos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('onu_id', sa.Integer(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('de', sa.String(length=12), nullable=False),
        sa.Column('para', sa.String(length=12), nullable=False),
        sa.Column('motivo', sa.String(length=12), nullable=True),
        sa.Column('rx_dbm', sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(['onu_id'], ['onus.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_onu_eventos_onu_at', 'onu_eventos', ['onu_id', 'at'], unique=False)

    op.create_table(
        'onu_sinal',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('onu_id', sa.Integer(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('rx_dbm', sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(['onu_id'], ['onus.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_onu_sinal_onu_at', 'onu_sinal', ['onu_id', 'at'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_onu_sinal_onu_at', table_name='onu_sinal')
    op.drop_table('onu_sinal')
    op.drop_index('ix_onu_eventos_onu_at', table_name='onu_eventos')
    op.drop_table('onu_eventos')
    op.drop_index(op.f('ix_onus_provedor_id'), table_name='onus')
    op.drop_index(op.f('ix_onus_device_id'), table_name='onus')
    op.drop_table('onus')
    op.drop_index(op.f('ix_clientes_provedor_id'), table_name='clientes')
    op.drop_table('clientes')
    for c in ('onu_quedas_amarelo', 'onu_rx_max', 'onu_rx_min', 'onu_rx_bom'):
        op.drop_column('provedores', c)
    op.drop_constraint('ck_devices_adaptador', 'devices', type_='check')
    op.drop_column('devices', 'adaptador')
    op.execute("DELETE FROM devices WHERE type = 'pon'")
    op.drop_constraint('ck_devices_type', 'devices', type_='check')
    op.create_check_constraint('ck_devices_type', 'devices', TIPOS_ANTES)

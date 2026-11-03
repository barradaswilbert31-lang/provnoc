"""roteadores dos clientes (TR-069): estado do CPE e tarefas do ACS

Revision ID: e6a8c0d2f4b5
Revises: d5f7b9c1e3a4
Create Date: 2026-11-03 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'e6a8c0d2f4b5'
down_revision: Union[str, Sequence[str], None] = 'd5f7b9c1e3a4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('provedores', sa.Column('acs', sa.String(length=12), nullable=True))
    op.create_table(
        'cpes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('onu_id', sa.Integer(), nullable=False),
        sa.Column('acs_id', sa.String(length=200), nullable=True),
        sa.Column('fabricante', sa.String(length=60), nullable=True),
        sa.Column('modelo', sa.String(length=60), nullable=True),
        sa.Column('firmware', sa.String(length=60), nullable=True),
        sa.Column('ultimo_contato', sa.DateTime(timezone=True), nullable=True),
        sa.Column('uptime_s', sa.BigInteger(), nullable=True),
        sa.Column('wifi', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('aparelhos', sa.Integer(), nullable=True),
        sa.Column('lido_em', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sim_sem_contato', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('sim_wifi_desligado', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.ForeignKeyConstraint(['onu_id'], ['onus.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('onu_id'),
    )
    op.create_table(
        'acs_tarefas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('provedor_id', sa.Integer(), nullable=False),
        sa.Column('onu_id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=12), nullable=False),
        sa.Column('estado', sa.String(length=10), server_default='pendente', nullable=False),
        sa.Column('pedida_por', sa.String(length=30), nullable=False),
        sa.Column('pedida_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('concluida_em', sa.DateTime(timezone=True), nullable=True),
        sa.Column('resultado', sa.String(length=300), nullable=True),
        sa.CheckConstraint("tipo IN ('reiniciar')", name='ck_acs_tarefas_tipo'),
        sa.CheckConstraint("estado IN ('pendente','feita','falhou')", name='ck_acs_tarefas_estado'),
        sa.ForeignKeyConstraint(['onu_id'], ['onus.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['provedor_id'], ['provedores.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_acs_tarefas_onu_id'), 'acs_tarefas', ['onu_id'], unique=False)
    op.create_index(op.f('ix_acs_tarefas_provedor_id'), 'acs_tarefas', ['provedor_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_acs_tarefas_provedor_id'), table_name='acs_tarefas')
    op.drop_index(op.f('ix_acs_tarefas_onu_id'), table_name='acs_tarefas')
    op.drop_table('acs_tarefas')
    op.drop_table('cpes')
    op.drop_column('provedores', 'acs')

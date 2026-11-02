"""causa provável do chamado (ONUs) e atendimentos de clientes

Revision ID: b3d5f7a9c1e2
Revises: a2c4e6f8b0d1
Create Date: 2026-11-02 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b3d5f7a9c1e2'
down_revision: Union[str, Sequence[str], None] = 'a2c4e6f8b0d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('incidents', sa.Column('causa_provavel', sa.String(length=200), nullable=True))
    op.create_table(
        'atendimentos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('provedor_id', sa.Integer(), nullable=False),
        sa.Column('cliente_id', sa.Integer(), nullable=False),
        sa.Column('aberto_por', sa.String(length=30), nullable=False),
        sa.Column('aberto_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('canal', sa.String(length=10), nullable=False),
        sa.Column('relato', sa.String(length=300), nullable=True),
        sa.Column('retrato', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('sugestao', sa.String(length=16), nullable=False),
        sa.Column('encaminhamento', sa.String(length=16), nullable=False),
        sa.Column('justificativa', sa.String(length=300), nullable=True),
        sa.Column('incident_id', sa.Integer(), nullable=True),
        sa.Column('estado', sa.String(length=12), nullable=False),
        sa.Column('data_visita', sa.Date(), nullable=True),
        sa.Column('turno', sa.String(length=5), nullable=True),
        sa.Column('tecnico', sa.String(length=30), nullable=True),
        sa.Column('diagnostico', sa.String(length=16), nullable=True),
        sa.Column('solucao', sa.String(length=300), nullable=True),
        sa.Column('cor_ao_fechar', sa.String(length=10), nullable=True),
        sa.Column('fechado_por', sa.String(length=30), nullable=True),
        sa.Column('fechado_em', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("canal IN ('telefone','whatsapp','balcao','outro')", name='ck_atendimentos_canal'),
        sa.CheckConstraint("encaminhamento IN ('vincular','remoto','orientar','visita','verificar_olt')",
                           name='ck_atendimentos_encaminhamento'),
        sa.CheckConstraint("estado IN ('remoto','orientacao','visita','vinculado','escalado','resolvido','cancelado')",
                           name='ck_atendimentos_estado'),
        sa.CheckConstraint("turno IS NULL OR turno IN ('manha','tarde')", name='ck_atendimentos_turno'),
        sa.ForeignKeyConstraint(['cliente_id', 'provedor_id'], ['clientes.id', 'clientes.provedor_id'],
                                name='fk_atendimentos_cliente_mesmo_provedor', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['incident_id'], ['incidents.id']),
        sa.ForeignKeyConstraint(['provedor_id'], ['provedores.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_atendimentos_cliente_id'), 'atendimentos', ['cliente_id'], unique=False)
    op.create_index(op.f('ix_atendimentos_incident_id'), 'atendimentos', ['incident_id'], unique=False)
    op.create_index(op.f('ix_atendimentos_provedor_id'), 'atendimentos', ['provedor_id'], unique=False)
    op.create_table(
        'atendimento_eventos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('atendimento_id', sa.Integer(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('autor', sa.String(length=30), nullable=False),
        sa.Column('descricao', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['atendimento_id'], ['atendimentos.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_atendimento_eventos_atendimento_id'), 'atendimento_eventos', ['atendimento_id'],
                    unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_atendimento_eventos_atendimento_id'), table_name='atendimento_eventos')
    op.drop_table('atendimento_eventos')
    op.drop_index(op.f('ix_atendimentos_provedor_id'), table_name='atendimentos')
    op.drop_index(op.f('ix_atendimentos_incident_id'), table_name='atendimentos')
    op.drop_index(op.f('ix_atendimentos_cliente_id'), table_name='atendimentos')
    op.drop_table('atendimentos')
    op.drop_column('incidents', 'causa_provavel')

"""fila de notificações e aviso de coletor sem sinal

Revision ID: f4b8d2e6a1c9
Revises: e7a2b9c4d1f6
Create Date: 2026-10-31 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'f4b8d2e6a1c9'
down_revision: Union[str, Sequence[str], None] = 'e7a2b9c4d1f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'notificacoes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('criada_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('tipo', sa.String(length=30), nullable=False),
        sa.Column('titulo', sa.String(length=200), nullable=False),
        sa.Column('texto', sa.Text(), nullable=False),
        sa.Column('estado', sa.String(length=12), server_default='pendente', nullable=False),
        sa.Column('tentativas', sa.Integer(), server_default='0', nullable=False),
        sa.Column('canais', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('enviada_em', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ultimo_erro', sa.Text(), nullable=True),
        sa.CheckConstraint("estado IN ('pendente','enviada','falhou','sem_canal')", name='ck_notificacoes_estado'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_notificacoes_criada_em'), 'notificacoes', ['criada_em'], unique=False)
    op.create_index(op.f('ix_notificacoes_estado'), 'notificacoes', ['estado'], unique=False)
    op.add_column('collectors', sa.Column('alerta_sem_sinal_em', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('collectors', 'alerta_sem_sinal_em')
    op.drop_index(op.f('ix_notificacoes_estado'), table_name='notificacoes')
    op.drop_index(op.f('ix_notificacoes_criada_em'), table_name='notificacoes')
    op.drop_table('notificacoes')

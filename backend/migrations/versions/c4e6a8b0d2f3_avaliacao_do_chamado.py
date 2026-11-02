"""avaliação do chamado pelo NOC (piloto)

Revision ID: c4e6a8b0d2f3
Revises: b3d5f7a9c1e2
Create Date: 2026-11-03 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4e6a8b0d2f3'
down_revision: Union[str, Sequence[str], None] = 'b3d5f7a9c1e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('incidents', sa.Column('avaliacao', sa.String(length=12), nullable=True))
    op.add_column('incidents', sa.Column('avaliacao_clientes', sa.Integer(), nullable=True))
    op.add_column('incidents', sa.Column('avaliacao_nota', sa.String(length=300), nullable=True))
    op.add_column('incidents', sa.Column('avaliado_por', sa.String(length=30), nullable=True))
    op.add_column('incidents', sa.Column('avaliado_em', sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint('ck_incidents_avaliacao', 'incidents',
                               "avaliacao IS NULL OR avaliacao IN ('correta','incorreta','falso_alarme')")
    op.create_check_constraint('ck_incidents_avaliacao_clientes', 'incidents',
                               "avaliacao_clientes IS NULL OR avaliacao_clientes >= 0")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_incidents_avaliacao_clientes', 'incidents', type_='check')
    op.drop_constraint('ck_incidents_avaliacao', 'incidents', type_='check')
    for c in ('avaliado_em', 'avaliado_por', 'avaliacao_nota', 'avaliacao_clientes', 'avaliacao'):
        op.drop_column('incidents', c)

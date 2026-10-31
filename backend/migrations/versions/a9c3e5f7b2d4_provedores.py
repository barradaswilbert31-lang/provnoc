"""provedores (multi-tenant)

Cria a tabela provedores com o provedor da plataforma e põe nele tudo o que já existe.
Os nomes de equipamentos e de coletores passam a ser únicos por provedor, e o pai de um
equipamento (e a causa raiz de um chamado) precisa ser do mesmo provedor.

Revision ID: a9c3e5f7b2d4
Revises: f4b8d2e6a1c9
Create Date: 2026-10-31 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9c3e5f7b2d4'
down_revision: Union[str, Sequence[str], None] = 'f4b8d2e6a1c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# tabelas cujas linhas pertencem a um provedor (a auditoria aceita vazio)
DONAS = ['devices', 'incidents', 'users', 'collectors', 'topology_imports', 'notificacoes']


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'provedores',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('slug', sa.String(length=30), nullable=False),
        sa.Column('nome', sa.String(length=100), nullable=False),
        sa.Column('plataforma', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('ativo', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('telegram_chat_id', sa.String(length=64), nullable=True),
        sa.Column('email_para', sa.String(length=400), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug'),
    )
    op.create_index('uq_provedores_plataforma', 'provedores', ['plataforma'], unique=True,
                    postgresql_where=sa.text('plataforma'))
    principal = op.get_bind().execute(sa.text(
        "INSERT INTO provedores (slug, nome, plataforma) VALUES ('principal', 'Provedor principal', true) "
        "RETURNING id")).scalar_one()

    for tabela in DONAS:
        op.add_column(tabela, sa.Column('provedor_id', sa.Integer(), nullable=True))
        op.execute(sa.text(f"UPDATE {tabela} SET provedor_id = :p").bindparams(p=principal))
        op.alter_column(tabela, 'provedor_id', nullable=False)
        op.create_foreign_key(f'{tabela}_provedor_id_fkey', tabela, 'provedores', ['provedor_id'], ['id'])
        op.create_index(f'ix_{tabela}_provedor_id', tabela, ['provedor_id'], unique=False)

    op.add_column('audit_log', sa.Column('provedor_id', sa.Integer(), nullable=True))
    op.execute(sa.text("UPDATE audit_log a SET provedor_id = u.provedor_id FROM users u WHERE u.username = a.username"))
    op.create_foreign_key('audit_log_provedor_id_fkey', 'audit_log', 'provedores', ['provedor_id'], ['id'])
    op.create_index('ix_audit_log_provedor_id', 'audit_log', ['provedor_id', 'id'], unique=False)

    # nomes únicos dentro do provedor
    op.drop_constraint('devices_name_key', 'devices', type_='unique')
    op.create_unique_constraint('uq_devices_provedor_nome', 'devices', ['provedor_id', 'name'])
    op.drop_constraint('collectors_name_key', 'collectors', type_='unique')
    op.create_unique_constraint('uq_collectors_provedor_nome', 'collectors', ['provedor_id', 'name'])

    # pai e causa raiz no mesmo provedor
    op.create_unique_constraint('uq_devices_id_provedor', 'devices', ['id', 'provedor_id'])
    op.drop_constraint('devices_parent_id_fkey', 'devices', type_='foreignkey')
    op.create_foreign_key('fk_devices_pai_mesmo_provedor', 'devices', 'devices',
                          ['parent_id', 'provedor_id'], ['id', 'provedor_id'])
    op.drop_constraint('incidents_root_device_id_fkey', 'incidents', type_='foreignkey')
    op.create_foreign_key('fk_incidents_raiz_mesmo_provedor', 'incidents', 'devices',
                          ['root_device_id', 'provedor_id'], ['id', 'provedor_id'])


def downgrade() -> None:
    """Downgrade schema. Só funciona com um provedor (nomes podem ter ficado repetidos entre provedores)."""
    op.drop_constraint('fk_incidents_raiz_mesmo_provedor', 'incidents', type_='foreignkey')
    op.create_foreign_key('incidents_root_device_id_fkey', 'incidents', 'devices', ['root_device_id'], ['id'])
    op.drop_constraint('fk_devices_pai_mesmo_provedor', 'devices', type_='foreignkey')
    op.create_foreign_key('devices_parent_id_fkey', 'devices', 'devices', ['parent_id'], ['id'])
    op.drop_constraint('uq_devices_id_provedor', 'devices', type_='unique')
    op.drop_constraint('uq_collectors_provedor_nome', 'collectors', type_='unique')
    op.create_unique_constraint('collectors_name_key', 'collectors', ['name'])
    op.drop_constraint('uq_devices_provedor_nome', 'devices', type_='unique')
    op.create_unique_constraint('devices_name_key', 'devices', ['name'])

    op.drop_index('ix_audit_log_provedor_id', table_name='audit_log')
    op.drop_constraint('audit_log_provedor_id_fkey', 'audit_log', type_='foreignkey')
    op.drop_column('audit_log', 'provedor_id')
    for tabela in reversed(DONAS):
        op.drop_index(f'ix_{tabela}_provedor_id', table_name=tabela)
        op.drop_constraint(f'{tabela}_provedor_id_fkey', tabela, type_='foreignkey')
        op.drop_column(tabela, 'provedor_id')
    op.drop_index('uq_provedores_plataforma', table_name='provedores', postgresql_where=sa.text('plataforma'))
    op.drop_table('provedores')

"""empresa: CNAEs principal e secundários, dados complementares; CNAE: atividades, situação e
registro de atualizações da tabela

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('cnae_subclasse') as b:
        b.add_column(sa.Column('atividades', sa.JSON(), nullable=True))
        b.add_column(sa.Column('observacoes', sa.JSON(), nullable=True))
        b.add_column(sa.Column('ativo', sa.Boolean(), nullable=False, server_default=sa.true()))
    with op.batch_alter_table('empresa') as b:
        b.add_column(sa.Column('nome_fantasia', sa.String(length=200), nullable=True))
        b.add_column(sa.Column('observacoes', sa.Text(), nullable=True))
        b.add_column(sa.Column('ativa', sa.Boolean(), nullable=False, server_default=sa.true()))
        b.add_column(sa.Column('criado_em', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('atualizado_em', sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        'empresa_cnae',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('empresa_id', sa.Integer(), sa.ForeignKey('empresa.id', ondelete='CASCADE'), nullable=False),
        sa.Column('codigo', sa.String(length=9), sa.ForeignKey('cnae_subclasse.codigo'), nullable=False),
        sa.Column('tipo', sa.String(length=10), nullable=False),
        sa.Column('ordem', sa.Integer(), nullable=False),
        sa.CheckConstraint("tipo in ('principal','secundario')", name='ck_empresa_cnae_tipo'),
        sa.CheckConstraint('ordem between 0 and 99', name='ck_empresa_cnae_ordem'),
        sa.UniqueConstraint('empresa_id', 'codigo'),
    )
    op.create_index('ix_empresa_cnae_empresa_id', 'empresa_cnae', ['empresa_id'])
    op.create_index('ix_empresa_cnae_codigo', 'empresa_cnae', ['codigo'])
    op.create_table(
        'cnae_atualizacao',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('data_hora', sa.DateTime(timezone=True), nullable=False),
        sa.Column('usuario_id', sa.Integer(), sa.ForeignKey('usuario.id'), nullable=True),
        sa.Column('origem', sa.String(length=20), nullable=False),
        sa.Column('nome_arquivo', sa.String(length=255), nullable=True),
        sa.Column('formato', sa.String(length=20), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('versao_tabela', sa.String(length=10), nullable=False),
        sa.Column('modo', sa.String(length=10), nullable=False),
        *[sa.Column(c, sa.Integer(), nullable=False)
          for c in ('total', 'novos', 'alterados', 'desativados', 'reativados', 'enriquecidos')],
        sa.Column('detalhe', sa.JSON(), nullable=True),
        sa.Column('motivo', sa.Text(), nullable=True),
    )
    # Empresas existentes: o CNAE principal já cadastrado vira a linha "principal" (só se existir na tabela).
    op.execute("""
        INSERT INTO empresa_cnae (empresa_id, codigo, tipo, ordem)
        SELECT e.id, e.cnae_principal, 'principal', 0 FROM empresa e
        JOIN cnae_subclasse s ON s.codigo = e.cnae_principal
    """)


def downgrade() -> None:
    op.drop_table('cnae_atualizacao')
    op.drop_index('ix_empresa_cnae_codigo', 'empresa_cnae')
    op.drop_index('ix_empresa_cnae_empresa_id', 'empresa_cnae')
    op.drop_table('empresa_cnae')
    with op.batch_alter_table('empresa') as b:
        for c in ('atualizado_em', 'criado_em', 'ativa', 'observacoes', 'nome_fantasia'):
            b.drop_column(c)
    with op.batch_alter_table('cnae_subclasse') as b:
        for c in ('ativo', 'observacoes', 'atividades'):
            b.drop_column(c)

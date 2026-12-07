"""projetor: cenários com premissas, capacidade mensal dos produtos e cenário aplicado

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'premissa_cenario',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('versao_id', sa.Integer(), sa.ForeignKey('demonstrativo_versao.id', ondelete='CASCADE'),
                  nullable=False),
        sa.Column('nome', sa.String(length=12), nullable=False),
        sa.Column('variacao_quantidade', sa.Numeric(9, 4), nullable=False),
        sa.Column('variacao_preco', sa.Numeric(9, 4), nullable=False),
        sa.Column('metodo', sa.String(length=20), nullable=True),
        sa.Column('parametros', sa.JSON(), nullable=False),
        sa.Column('justificativa', sa.Text(), nullable=True),
        sa.UniqueConstraint('versao_id', 'nome'),
        sa.CheckConstraint("nome in ('conservador','realista','otimista')", name='ck_premissa_nome'),
    )
    op.create_index('ix_premissa_cenario_versao_id', 'premissa_cenario', ['versao_id'])
    with op.batch_alter_table('item_produto') as b:
        b.add_column(sa.Column('capacidade_mensal', sa.Numeric(15, 2), nullable=True))
    with op.batch_alter_table('cenario_projecao') as b:
        b.add_column(sa.Column('cenario', sa.String(length=12), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('cenario_projecao') as b:
        b.drop_column('cenario')
    with op.batch_alter_table('item_produto') as b:
        b.drop_column('capacidade_mensal')
    op.drop_index('ix_premissa_cenario_versao_id', 'premissa_cenario')
    op.drop_table('premissa_cenario')

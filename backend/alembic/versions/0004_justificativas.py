"""justificativas: dados reais por campo, nível do texto e conferência da IA

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'informacao_secao',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('versao_id', sa.Integer(), sa.ForeignKey('demonstrativo_versao.id', ondelete='CASCADE'),
                  nullable=False),
        sa.Column('secao', sa.String(length=30), nullable=False),
        sa.Column('dados', sa.JSON(), nullable=False),
        sa.Column('atualizado_em', sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint('versao_id', 'secao'),
    )
    op.create_index('ix_informacao_secao_versao_id', 'informacao_secao', ['versao_id'])
    with op.batch_alter_table('texto_secao') as b:
        b.add_column(sa.Column('nivel', sa.String(length=10), nullable=True))
    with op.batch_alter_table('modelo_justificativa') as b:
        b.add_column(sa.Column('nivel_texto', sa.String(length=10), nullable=False, server_default='tecnico'))
    with op.batch_alter_table('uso_ia') as b:
        b.add_column(sa.Column('nivel', sa.String(length=10), nullable=True))
        b.add_column(sa.Column('verificacao', sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('uso_ia') as b:
        b.drop_column('verificacao')
        b.drop_column('nivel')
    with op.batch_alter_table('modelo_justificativa') as b:
        b.drop_column('nivel_texto')
    with op.batch_alter_table('texto_secao') as b:
        b.drop_column('nivel')
    op.drop_index('ix_informacao_secao_versao_id', 'informacao_secao')
    op.drop_table('informacao_secao')

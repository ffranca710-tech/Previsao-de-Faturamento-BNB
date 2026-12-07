"""biblioteca CNAE: hierarquia e busca nas subclasses; aprovação dos modelos de justificativa

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('cnae_subclasse') as b:
        for c in ('classe_descricao', 'grupo_descricao', 'divisao_descricao', 'secao_descricao'):
            b.add_column(sa.Column(c, sa.String(length=300), nullable=True))
        b.add_column(sa.Column('busca', sa.Text(), nullable=True))
    with op.batch_alter_table('modelo_justificativa') as b:
        b.add_column(sa.Column('titulo', sa.String(length=120), nullable=True))
        b.add_column(sa.Column('observacao', sa.Text(), nullable=True))
        b.add_column(sa.Column('aprovado_por', sa.Integer(), nullable=True))
        b.add_column(sa.Column('aprovado_em', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('criado_em', sa.DateTime(timezone=True), nullable=True))
        b.create_foreign_key('fk_modelo_justificativa_aprovado_por', 'usuario', ['aprovado_por'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('modelo_justificativa') as b:
        b.drop_constraint('fk_modelo_justificativa_aprovado_por', type_='foreignkey')
        for c in ('criado_em', 'aprovado_em', 'aprovado_por', 'observacao', 'titulo'):
            b.drop_column(c)
    with op.batch_alter_table('cnae_subclasse') as b:
        for c in ('busca', 'secao_descricao', 'divisao_descricao', 'grupo_descricao', 'classe_descricao'):
            b.drop_column(c)

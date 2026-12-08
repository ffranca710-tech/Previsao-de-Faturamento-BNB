"""gerador: composição registrada em cada documento e autorização de mudança institucional

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('documento_gerado') as b:
        b.add_column(sa.Column('composicao', sa.JSON(), nullable=True))
    op.create_table(
        'autorizacao_modelo',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('versao_modelo', sa.String(length=10), nullable=False),
        sa.Column('impressao_digital', sa.String(length=64), nullable=False),
        sa.Column('motivo', sa.Text(), nullable=False),
        sa.Column('diferencas', sa.JSON(), nullable=False),
        sa.Column('autorizado_por', sa.Integer(), sa.ForeignKey('usuario.id'), nullable=False),
        sa.Column('autorizado_em', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_autorizacao_modelo_impressao_digital', 'autorizacao_modelo', ['impressao_digital'])


def downgrade() -> None:
    op.drop_index('ix_autorizacao_modelo_impressao_digital', 'autorizacao_modelo')
    op.drop_table('autorizacao_modelo')
    with op.batch_alter_table('documento_gerado') as b:
        b.drop_column('composicao')

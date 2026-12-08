"""Etapa 6: autorizacao_modelo.autorizado_em obrigatório, como no modelo de dados.

Diferença achada pelo `alembic check` nos testes de finalização: a migração 0006 criou a
coluna aceitando vazio. Toda autorização já grava a data; linhas antigas sem data (não deve
haver) recebem a data da migração.

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("update autorizacao_modelo set autorizado_em = current_timestamp where autorizado_em is null")
    with op.batch_alter_table("autorizacao_modelo") as t:
        t.alter_column("autorizado_em", existing_type=sa.DateTime(timezone=True), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("autorizacao_modelo") as t:
        t.alter_column("autorizado_em", existing_type=sa.DateTime(timezone=True), nullable=True)

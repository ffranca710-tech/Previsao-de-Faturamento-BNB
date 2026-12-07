from alembic import context

import app.models  # noqa: F401
from app.db import Base, criar_engine

alvo = Base.metadata


def rodar():
    url = context.config.get_main_option("sqlalchemy.url") or None
    engine = criar_engine(url)
    with engine.connect() as conexao:
        context.configure(connection=conexao, target_metadata=alvo, render_as_batch=True, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


rodar()

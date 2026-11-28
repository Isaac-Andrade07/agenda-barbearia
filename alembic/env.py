"""Configuração das migrações: usa a mesma URL e os mesmos modelos da aplicação."""

from sqlalchemy import create_engine

from alembic import context
from app import models  # noqa: F401  (registra as tabelas no Base.metadata)
from app.config import get_settings
from app.database import Base

alvo = Base.metadata


def rodar_offline() -> None:
    context.configure(url=get_settings().database_url, target_metadata=alvo, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def rodar_online() -> None:
    engine = create_engine(get_settings().database_url)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=alvo, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    rodar_offline()
else:
    rodar_online()

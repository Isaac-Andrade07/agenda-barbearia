"""Conexão com o banco e tipos compartilhados."""

from collections.abc import Iterator
from datetime import UTC, datetime

from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator


class Base(DeclarativeBase):
    pass


class UTCDateTime(TypeDecorator):
    """Guarda sempre em UTC e devolve sempre com fuso (o SQLite perde o fuso sozinho)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Datas precisam ter fuso horário")
        value = value.astimezone(UTC)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


def criar_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        extra = {}
        if url in ("sqlite://", "sqlite:///:memory:"):
            extra["poolclass"] = StaticPool  # banco em memória: todas as sessões usam a mesma conexão
        engine = create_engine(url, connect_args={"check_same_thread": False}, **extra)

        @event.listens_for(engine, "connect")
        def _ativar_fk(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")

        return engine
    return create_engine(url, pool_pre_ping=True)


class Banco:
    """Guarda o engine e a fábrica de sessões (trocável nos testes)."""

    def __init__(self) -> None:
        self.engine: Engine | None = None
        self.SessionLocal: sessionmaker[Session] | None = None

    def configurar(self, url: str) -> None:
        self.engine = criar_engine(url)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)


banco = Banco()


def get_db() -> Iterator[Session]:
    assert banco.SessionLocal is not None, "Banco não configurado"
    db = banco.SessionLocal()
    try:
        yield db
    finally:
        db.close()

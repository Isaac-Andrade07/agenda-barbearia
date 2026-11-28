"""Tabelas do banco (SQLAlchemy 2.0)."""

from datetime import UTC, datetime, time
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    event,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base, UTCDateTime


def agora_utc() -> datetime:
    return datetime.now(UTC)


class Papel(StrEnum):
    CLIENTE = "cliente"
    ADMIN = "admin"


class Status(StrEnum):
    CONFIRMADO = "confirmado"
    CANCELADO = "cancelado"
    CONCLUIDO = "concluido"
    FALTOU = "faltou"


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    telefone: Mapped[str | None] = mapped_column(String(20))
    senha_hash: Mapped[str] = mapped_column(String(100))
    papel: Mapped[str] = mapped_column(String(10), default=Papel.CLIENTE)
    criado_em: Mapped[datetime] = mapped_column(UTCDateTime, default=agora_utc)

    __table_args__ = (CheckConstraint("papel in ('cliente', 'admin')", name="ck_usuarios_papel"),)


class Profissional(Base):
    __tablename__ = "profissionais"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(80))
    bio: Mapped[str | None] = mapped_column(String(200))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

    horarios: Mapped[list["HorarioTrabalho"]] = relationship(
        back_populates="profissional",
        cascade="all, delete-orphan",
        order_by="(HorarioTrabalho.dia_semana, HorarioTrabalho.inicio)",
    )


class Servico(Base):
    __tablename__ = "servicos"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(80), unique=True)
    duracao_min: Mapped[int] = mapped_column(Integer)
    preco_centavos: Mapped[int] = mapped_column(Integer)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint("duracao_min > 0 AND duracao_min <= 480", name="ck_servicos_duracao"),
        CheckConstraint("preco_centavos >= 0", name="ck_servicos_preco"),
    )


class HorarioTrabalho(Base):
    """Expediente semanal. Pode haver mais de uma faixa no mesmo dia (ex.: pausa para almoço)."""

    __tablename__ = "horarios_trabalho"

    id: Mapped[int] = mapped_column(primary_key=True)
    profissional_id: Mapped[int] = mapped_column(ForeignKey("profissionais.id", ondelete="CASCADE"), index=True)
    dia_semana: Mapped[int] = mapped_column(Integer)  # 0 = segunda ... 6 = domingo
    inicio: Mapped[time] = mapped_column(Time)
    fim: Mapped[time] = mapped_column(Time)

    profissional: Mapped[Profissional] = relationship(back_populates="horarios")

    __table_args__ = (
        CheckConstraint("dia_semana BETWEEN 0 AND 6", name="ck_horarios_dia"),
        CheckConstraint("fim > inicio", name="ck_horarios_ordem"),
    )


class Bloqueio(Base):
    """Folga, férias ou qualquer período em que o profissional não atende."""

    __tablename__ = "bloqueios"

    id: Mapped[int] = mapped_column(primary_key=True)
    profissional_id: Mapped[int] = mapped_column(ForeignKey("profissionais.id", ondelete="CASCADE"), index=True)
    inicio: Mapped[datetime] = mapped_column(UTCDateTime)
    fim: Mapped[datetime] = mapped_column(UTCDateTime)
    motivo: Mapped[str | None] = mapped_column(String(120))

    __table_args__ = (CheckConstraint("fim > inicio", name="ck_bloqueios_ordem"),)


class Agendamento(Base):
    __tablename__ = "agendamentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    profissional_id: Mapped[int] = mapped_column(ForeignKey("profissionais.id"))
    servico_id: Mapped[int] = mapped_column(ForeignKey("servicos.id"))
    inicio: Mapped[datetime] = mapped_column(UTCDateTime)
    fim: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(12), default=Status.CONFIRMADO)
    # Preço "congelado" no momento da reserva: se o serviço mudar de preço, o histórico não muda.
    preco_centavos: Mapped[int] = mapped_column(Integer)
    observacao: Mapped[str | None] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(UTCDateTime, default=agora_utc, server_default=func.now())
    cancelado_em: Mapped[datetime | None] = mapped_column(UTCDateTime)

    cliente: Mapped[Usuario] = relationship()
    profissional: Mapped[Profissional] = relationship()
    servico: Mapped[Servico] = relationship()

    __table_args__ = (
        CheckConstraint("fim > inicio", name="ck_agendamentos_ordem"),
        CheckConstraint("status in ('confirmado', 'cancelado', 'concluido', 'faltou')", name="ck_agendamentos_status"),
        Index("ix_agendamentos_prof_inicio", "profissional_id", "inicio"),
        # Trava final contra horário duplicado, feita pelo próprio PostgreSQL:
        # dois agendamentos ativos do mesmo profissional não podem ter horários que se cruzam,
        # mesmo que duas pessoas cliquem em "confirmar" no mesmo milissegundo.
        ExcludeConstraint(
            ("profissional_id", "="),
            (text("tstzrange(inicio, fim, '[)')"), "&&"),
            name="ex_agendamentos_sem_conflito",
            using="gist",
            where=text("status <> 'cancelado'"),
        ).ddl_if(dialect="postgresql"),
    )


@event.listens_for(Base.metadata, "before_create")
def _extensoes(_target, connection, **_kw) -> None:
    # A trava de conflito usa um índice GiST com "=" em número inteiro: precisa da extensão btree_gist.
    if connection.dialect.name == "postgresql":
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))

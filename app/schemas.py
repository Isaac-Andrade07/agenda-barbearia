"""Formato dos dados que entram e saem da API (validação com Pydantic)."""

import re
from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class Modelo(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Usuários e login ----------


class RegistroIn(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    email: EmailStr
    telefone: str | None = Field(default=None, max_length=20)
    senha: str = Field(min_length=8, max_length=72)

    @field_validator("nome")
    @classmethod
    def limpar_nome(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Nome muito curto")
        return v

    @field_validator("email")
    @classmethod
    def email_minusculo(cls, v: str) -> str:
        return v.lower()

    @field_validator("telefone")
    @classmethod
    def validar_telefone(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        digitos = re.sub(r"\D", "", v)
        if not 10 <= len(digitos) <= 13:
            raise ValueError("Telefone inválido (use DDD + número)")
        return digitos

    @field_validator("senha")
    @classmethod
    def senha_forte(cls, v: str) -> str:
        if len(v.encode()) > 72:
            raise ValueError("Senha muito longa")
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("A senha precisa ter letras e números")
        return v


class UsuarioOut(Modelo):
    id: int
    nome: str
    email: str
    telefone: str | None
    papel: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioOut


# ---------- Serviços ----------


class ServicoIn(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    duracao_min: int = Field(gt=0, le=480)
    preco_centavos: int = Field(ge=0, le=10_000_000)
    ativo: bool = True

    @field_validator("duracao_min")
    @classmethod
    def multiplo_de_5(cls, v: int) -> int:
        if v % 5:
            raise ValueError("A duração deve ser múltipla de 5 minutos")
        return v


class ServicoUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=80)
    duracao_min: int | None = Field(default=None, gt=0, le=480)
    preco_centavos: int | None = Field(default=None, ge=0, le=10_000_000)
    ativo: bool | None = None


class ServicoOut(Modelo):
    id: int
    nome: str
    duracao_min: int
    preco_centavos: int
    ativo: bool


# ---------- Profissionais e expediente ----------


class FaixaHorario(BaseModel):
    dia_semana: int = Field(ge=0, le=6, description="0 = segunda ... 6 = domingo")
    inicio: time
    fim: time

    @model_validator(mode="after")
    def ordem(self):
        if self.fim <= self.inicio:
            raise ValueError("O fim precisa ser depois do início")
        return self


class ProfissionalIn(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    bio: str | None = Field(default=None, max_length=200)
    ativo: bool = True


class ProfissionalUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=80)
    bio: str | None = Field(default=None, max_length=200)
    ativo: bool | None = None


class ProfissionalOut(Modelo):
    id: int
    nome: str
    bio: str | None
    ativo: bool
    horarios: list[FaixaHorario] = []


class ExpedienteIn(BaseModel):
    faixas: list[FaixaHorario] = Field(max_length=28)

    @model_validator(mode="after")
    def sem_sobreposicao(self):
        por_dia: dict[int, list[FaixaHorario]] = {}
        for f in self.faixas:
            por_dia.setdefault(f.dia_semana, []).append(f)
        for faixas in por_dia.values():
            faixas.sort(key=lambda f: f.inicio)
            for a, b in zip(faixas, faixas[1:], strict=False):
                if b.inicio < a.fim:
                    raise ValueError("Há faixas de horário que se sobrepõem no mesmo dia")
        return self


class BloqueioIn(BaseModel):
    inicio: datetime
    fim: datetime
    motivo: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validar(self):
        if self.inicio.tzinfo is None or self.fim.tzinfo is None:
            raise ValueError("Informe as datas com fuso horário (ex.: 2026-12-01T09:00:00-03:00)")
        if self.fim <= self.inicio:
            raise ValueError("O fim precisa ser depois do início")
        return self


class BloqueioOut(Modelo):
    id: int
    profissional_id: int
    inicio: datetime
    fim: datetime
    motivo: str | None


# ---------- Disponibilidade e agendamentos ----------


class DisponibilidadeOut(BaseModel):
    data: date
    profissional_id: int
    servico_id: int
    horarios: list[datetime]


class AgendamentoIn(BaseModel):
    servico_id: int
    profissional_id: int
    inicio: datetime
    observacao: str | None = Field(default=None, max_length=300)

    @field_validator("inicio")
    @classmethod
    def com_fuso(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("Informe o horário com fuso (ex.: 2026-12-01T09:00:00-03:00)")
        return v


class StatusIn(BaseModel):
    status: str = Field(pattern="^(concluido|faltou)$")


class ResumoServico(Modelo):
    id: int
    nome: str
    duracao_min: int


class ResumoProfissional(Modelo):
    id: int
    nome: str


class ResumoCliente(Modelo):
    id: int
    nome: str
    telefone: str | None


class AgendamentoOut(Modelo):
    id: int
    inicio: datetime
    fim: datetime
    status: str
    preco_centavos: int
    observacao: str | None
    servico: ResumoServico
    profissional: ResumoProfissional
    pode_cancelar: bool = False


class AgendamentoAdminOut(AgendamentoOut):
    cliente: ResumoCliente


class ResumoDiaOut(BaseModel):
    data: date
    total: int
    confirmados: int
    concluidos: int
    cancelados: int
    faltas: int
    faturamento_previsto_centavos: int
    faturamento_realizado_centavos: int

"""Serviços, profissionais, expediente e bloqueios."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from ..deps import Admin, Db, Relogio
from ..models import Agendamento, Bloqueio, HorarioTrabalho, Profissional, Servico, Status
from ..schemas import (
    BloqueioIn,
    BloqueioOut,
    ExpedienteIn,
    ProfissionalIn,
    ProfissionalOut,
    ProfissionalUpdate,
    ServicoIn,
    ServicoOut,
    ServicoUpdate,
)

router = APIRouter(tags=["Catálogo"])


def _servico(db: Db, servico_id: int) -> Servico:
    s = db.get(Servico, servico_id)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Serviço não encontrado.")
    return s


def _profissional(db: Db, profissional_id: int) -> Profissional:
    p = db.get(Profissional, profissional_id)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profissional não encontrado.")
    return p


def _salvar(db: Db, msg_duplicado: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, msg_duplicado) from None


# ---------- Serviços ----------


@router.get("/servicos", response_model=list[ServicoOut])
def listar_servicos(db: Db, incluir_inativos: bool = False) -> list[Servico]:
    q = select(Servico).order_by(Servico.preco_centavos, Servico.nome)
    if not incluir_inativos:
        q = q.where(Servico.ativo.is_(True))
    return list(db.scalars(q))


@router.post("/servicos", response_model=ServicoOut, status_code=status.HTTP_201_CREATED)
def criar_servico(dados: ServicoIn, db: Db, _: Admin) -> Servico:
    s = Servico(**dados.model_dump())
    db.add(s)
    _salvar(db, "Já existe um serviço com este nome.")
    return s


@router.patch("/servicos/{servico_id}", response_model=ServicoOut)
def editar_servico(servico_id: int, dados: ServicoUpdate, db: Db, _: Admin) -> Servico:
    s = _servico(db, servico_id)
    novos = dados.model_dump(exclude_unset=True)
    if "duracao_min" in novos and novos["duracao_min"] % 5:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A duração deve ser múltipla de 5 minutos.")
    for campo, valor in novos.items():
        setattr(s, campo, valor)
    _salvar(db, "Já existe um serviço com este nome.")
    return s


# ---------- Profissionais ----------


@router.get("/profissionais", response_model=list[ProfissionalOut])
def listar_profissionais(db: Db, incluir_inativos: bool = False) -> list[Profissional]:
    q = select(Profissional).options(selectinload(Profissional.horarios)).order_by(Profissional.nome)
    if not incluir_inativos:
        q = q.where(Profissional.ativo.is_(True))
    return list(db.scalars(q))


@router.post("/profissionais", response_model=ProfissionalOut, status_code=status.HTTP_201_CREATED)
def criar_profissional(dados: ProfissionalIn, db: Db, _: Admin) -> Profissional:
    p = Profissional(**dados.model_dump())
    db.add(p)
    db.commit()
    return p


@router.patch("/profissionais/{profissional_id}", response_model=ProfissionalOut)
def editar_profissional(profissional_id: int, dados: ProfissionalUpdate, db: Db, _: Admin) -> Profissional:
    p = _profissional(db, profissional_id)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(p, campo, valor)
    db.commit()
    return p


@router.put("/profissionais/{profissional_id}/expediente", response_model=ProfissionalOut)
def definir_expediente(profissional_id: int, dados: ExpedienteIn, db: Db, _: Admin) -> Profissional:
    """Substitui o expediente semanal inteiro do profissional.

    Agendamentos já marcados não são apagados: se ficarem fora do novo expediente,
    continuam valendo e aparecem normalmente na agenda.
    """
    p = _profissional(db, profissional_id)
    p.horarios.clear()
    db.flush()
    for f in dados.faixas:
        p.horarios.append(HorarioTrabalho(dia_semana=f.dia_semana, inicio=f.inicio, fim=f.fim))
    db.commit()
    db.refresh(p)
    return p


# ---------- Bloqueios (folgas, férias) ----------


@router.get("/profissionais/{profissional_id}/bloqueios", response_model=list[BloqueioOut])
def listar_bloqueios(profissional_id: int, db: Db, _: Admin, agora: Relogio) -> list[Bloqueio]:
    _profissional(db, profissional_id)
    q = (
        select(Bloqueio)
        .where(Bloqueio.profissional_id == profissional_id, Bloqueio.fim > agora() - timedelta(days=1))
        .order_by(Bloqueio.inicio)
    )
    return list(db.scalars(q))


@router.post(
    "/profissionais/{profissional_id}/bloqueios", response_model=BloqueioOut, status_code=status.HTTP_201_CREATED
)
def criar_bloqueio(profissional_id: int, dados: BloqueioIn, db: Db, _: Admin) -> Bloqueio:
    _profissional(db, profissional_id)
    if dados.fim - dados.inicio > timedelta(days=60):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Um bloqueio pode durar no máximo 60 dias.")
    conflitos = db.scalar(
        select(Agendamento.id)
        .where(
            Agendamento.profissional_id == profissional_id,
            Agendamento.status == Status.CONFIRMADO,
            Agendamento.inicio < dados.fim,
            Agendamento.fim > dados.inicio,
        )
        .limit(1)
    )
    if conflitos:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Existem agendamentos confirmados nesse período. Cancele ou remarque antes de bloquear.",
        )
    b = Bloqueio(profissional_id=profissional_id, **dados.model_dump())
    db.add(b)
    db.commit()
    return b


@router.delete("/bloqueios/{bloqueio_id}", status_code=status.HTTP_204_NO_CONTENT)
def remover_bloqueio(bloqueio_id: int, db: Db, _: Admin) -> Response:
    b = db.get(Bloqueio, bloqueio_id)
    if not b:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bloqueio não encontrado.")
    db.delete(b)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

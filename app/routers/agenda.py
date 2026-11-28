"""Horários livres e agendamentos (cliente e administrador)."""

from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, joinedload

from ..config import get_settings
from ..deps import Admin, Db, Relogio, UsuarioAtual
from ..models import Agendamento, Bloqueio, HorarioTrabalho, Papel, Profissional, Servico, Status
from ..regras import Faixa, Intervalo, gerar_horarios, horario_disponivel, limites_do_dia, pode_cancelar
from ..schemas import (
    AgendamentoAdminOut,
    AgendamentoIn,
    AgendamentoOut,
    DisponibilidadeOut,
    ResumoDiaOut,
    StatusIn,
)

router = APIRouter(tags=["Agenda"])

MSG_OCUPADO = "Esse horário não está mais disponível. Escolha outro."
TENTATIVAS = 3
TRAVA_AGENDA = 7301  # "espaço" das travas de agenda (pg_advisory_xact_lock usa dois números)


def _travar_profissional(db: Session, profissional_id: int) -> None:
    """Coloca em fila quem está reservando com o MESMO profissional (só no PostgreSQL).

    A trava dura até o fim da transação (commit/rollback). Assim a checagem "está livre?"
    e a gravação acontecem uma de cada vez por profissional, sem deadlock. A restrição
    EXCLUDE da tabela continua lá como rede de segurança.
    """
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:chave, :prof)"), {"chave": TRAVA_AGENDA, "prof": profissional_id}
        )


def _eh_disputa(erro: OperationalError) -> bool:
    # 40P01 = deadlock detectado; 40001 = falha de serialização
    return getattr(erro.orig, "sqlstate", None) in {"40P01", "40001"}


# ---------- apoio ----------


def _ativos(db: Session, servico_id: int, profissional_id: int) -> tuple[Servico, Profissional]:
    servico = db.get(Servico, servico_id)
    if not servico or not servico.ativo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Serviço não encontrado.")
    prof = db.get(Profissional, profissional_id)
    if not prof or not prof.ativo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profissional não encontrado.")
    return servico, prof


def _contexto(db: Session, prof_id: int, servico: Servico, dia: date, agora: datetime) -> dict:
    """Tudo que as regras precisam saber sobre um dia de um profissional."""
    s = get_settings()
    # Busca com folga de 1 dia para os lados: cobre serviços que atravessam a meia-noite em UTC.
    ini, fim = limites_do_dia(dia, s.fuso)
    ini, fim = ini - timedelta(days=1), fim + timedelta(days=1)

    agendados = db.execute(
        select(Agendamento.inicio, Agendamento.fim).where(
            Agendamento.profissional_id == prof_id,
            Agendamento.status != Status.CANCELADO,
            Agendamento.inicio < fim,
            Agendamento.fim > ini,
        )
    ).all()
    bloqueios = db.execute(
        select(Bloqueio.inicio, Bloqueio.fim).where(
            Bloqueio.profissional_id == prof_id, Bloqueio.inicio < fim, Bloqueio.fim > ini
        )
    ).all()
    faixas = db.scalars(select(HorarioTrabalho).where(HorarioTrabalho.profissional_id == prof_id)).all()

    return {
        "faixas": [Faixa(f.dia_semana, f.inicio, f.fim) for f in faixas],
        "ocupados": [Intervalo(i, f) for i, f in [*agendados, *bloqueios]],
        "duracao_min": servico.duracao_min,
        "passo_min": s.intervalo_slots_min,
        "fuso": s.fuso,
        "nao_antes_de": agora + timedelta(minutes=s.antecedencia_min_min),
    }


def _dia_permitido(dia: date, agora: datetime) -> bool:
    s = get_settings()
    hoje = agora.astimezone(s.fuso).date()
    return hoje <= dia <= hoje + timedelta(days=s.dias_max_futuro)


def _saida(ag: Agendamento, agora: datetime) -> dict:
    s = get_settings()
    dados = AgendamentoOut.model_validate(ag).model_dump()
    dados["inicio"] = ag.inicio.astimezone(s.fuso)
    dados["fim"] = ag.fim.astimezone(s.fuso)
    dados["pode_cancelar"] = ag.status == Status.CONFIRMADO and pode_cancelar(
        ag.inicio, agora, s.cancelamento_limite_horas
    )
    return dados


# ---------- público ----------


@router.get("/disponibilidade", response_model=DisponibilidadeOut)
def disponibilidade(
    db: Db,
    agora: Relogio,
    servico_id: int,
    profissional_id: int,
    data: date = Query(description="Dia no formato AAAA-MM-DD"),
) -> DisponibilidadeOut:
    """Horários livres de um profissional, para um serviço, em um dia."""
    servico, prof = _ativos(db, servico_id, profissional_id)
    momento = agora()
    horarios: list[datetime] = []
    if _dia_permitido(data, momento):
        horarios = gerar_horarios(data, **_contexto(db, prof.id, servico, data, momento))
    return DisponibilidadeOut(data=data, profissional_id=prof.id, servico_id=servico.id, horarios=horarios)


# ---------- cliente ----------


@router.post("/agendamentos", response_model=AgendamentoOut, status_code=status.HTTP_201_CREATED)
def agendar(dados: AgendamentoIn, db: Db, usuario: UsuarioAtual, agora: Relogio) -> dict:
    s = get_settings()
    momento = agora()
    servico, prof = _ativos(db, dados.servico_id, dados.profissional_id)
    inicio = dados.inicio
    fim = inicio + timedelta(minutes=servico.duracao_min)
    dia = inicio.astimezone(s.fuso).date()

    if not _dia_permitido(dia, momento):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Só é possível agendar a partir de hoje e até {s.dias_max_futuro} dias à frente.",
        )

    ativos = db.scalar(
        select(func.count(Agendamento.id)).where(
            Agendamento.cliente_id == usuario.id,
            Agendamento.status == Status.CONFIRMADO,
            Agendamento.inicio > momento,
        )
    )
    if ativos >= s.max_agendamentos_ativos:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Você já tem {ativos} horários marcados. Conclua ou cancele um antes de marcar outro.",
        )

    choque_cliente = db.scalar(
        select(Agendamento.id)
        .where(
            Agendamento.cliente_id == usuario.id,
            Agendamento.status == Status.CONFIRMADO,
            Agendamento.inicio < fim,
            Agendamento.fim > inicio,
        )
        .limit(1)
    )
    if choque_cliente:
        raise HTTPException(status.HTTP_409_CONFLICT, "Você já tem outro horário marcado nesse período.")

    for tentativa in range(TENTATIVAS):
        _travar_profissional(db, prof.id)
        if not horario_disponivel(inicio, **_contexto(db, prof.id, servico, dia, momento)):
            raise HTTPException(status.HTTP_409_CONFLICT, MSG_OCUPADO)

        ag = Agendamento(
            cliente_id=usuario.id,
            profissional_id=prof.id,
            servico_id=servico.id,
            inicio=inicio,
            fim=fim,
            status=Status.CONFIRMADO,
            preco_centavos=servico.preco_centavos,
            observacao=(dados.observacao or "").strip() or None,
        )
        db.add(ag)
        try:
            db.commit()
            break
        except IntegrityError:
            # Duas pessoas confirmaram o mesmo horário ao mesmo tempo: o PostgreSQL barrou a segunda.
            db.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, MSG_OCUPADO) from None
        except OperationalError as erro:
            # Com várias gravações disputando o mesmo horário, o PostgreSQL pode encerrar uma delas
            # por "deadlock". Não é erro do cliente: confere de novo e tenta outra vez.
            db.rollback()
            if not _eh_disputa(erro) or tentativa == TENTATIVAS - 1:
                raise
    db.refresh(ag)
    return _saida(ag, momento)


@router.get("/agendamentos/meus", response_model=list[AgendamentoOut])
def meus_agendamentos(db: Db, usuario: UsuarioAtual, agora: Relogio, passados: bool = False) -> list[dict]:
    momento = agora()
    q = (
        select(Agendamento)
        .options(joinedload(Agendamento.servico), joinedload(Agendamento.profissional))
        .where(Agendamento.cliente_id == usuario.id)
    )
    if passados:
        q = q.where(Agendamento.inicio <= momento).order_by(Agendamento.inicio.desc()).limit(50)
    else:
        q = q.where(Agendamento.inicio > momento, Agendamento.status != Status.CANCELADO).order_by(Agendamento.inicio)
    return [_saida(a, momento) for a in db.scalars(q)]


@router.post("/agendamentos/{agendamento_id}/cancelar", response_model=AgendamentoOut)
def cancelar(agendamento_id: int, db: Db, usuario: UsuarioAtual, agora: Relogio) -> dict:
    s = get_settings()
    momento = agora()
    ag = db.get(Agendamento, agendamento_id)
    eh_admin = usuario.papel == Papel.ADMIN
    # Para quem não é dono, responde 404 (não revela que o agendamento existe).
    if not ag or (ag.cliente_id != usuario.id and not eh_admin):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agendamento não encontrado.")
    if ag.status != Status.CONFIRMADO:
        raise HTTPException(status.HTTP_409_CONFLICT, "Só dá para cancelar agendamentos confirmados.")
    if not eh_admin and not pode_cancelar(ag.inicio, momento, s.cancelamento_limite_horas):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Cancelamento online só até {s.cancelamento_limite_horas}h antes. Fale com a barbearia.",
        )
    ag.status = Status.CANCELADO
    ag.cancelado_em = momento
    db.commit()
    return _saida(ag, momento)


# ---------- administrador ----------


@router.get("/admin/agenda", response_model=list[AgendamentoAdminOut], tags=["Administração"])
def agenda_do_dia(
    db: Db,
    _: Admin,
    agora: Relogio,
    data: date,
    profissional_id: int | None = None,
    incluir_cancelados: bool = False,
) -> list[dict]:
    s = get_settings()
    ini, fim = limites_do_dia(data, s.fuso)
    q = (
        select(Agendamento)
        .options(joinedload(Agendamento.servico), joinedload(Agendamento.profissional), joinedload(Agendamento.cliente))
        .where(Agendamento.inicio >= ini, Agendamento.inicio < fim)
        .order_by(Agendamento.inicio, Agendamento.profissional_id)
    )
    if profissional_id:
        q = q.where(Agendamento.profissional_id == profissional_id)
    if not incluir_cancelados:
        q = q.where(Agendamento.status != Status.CANCELADO)
    momento = agora()
    saida = []
    for ag in db.scalars(q):
        d = _saida(ag, momento)
        d["cliente"] = ag.cliente
        d["pode_cancelar"] = ag.status == Status.CONFIRMADO
        saida.append(AgendamentoAdminOut.model_validate(d))
    return saida


@router.patch("/admin/agendamentos/{agendamento_id}/status", response_model=AgendamentoOut, tags=["Administração"])
def marcar_status(agendamento_id: int, dados: StatusIn, db: Db, _: Admin, agora: Relogio) -> dict:
    momento = agora()
    ag = db.get(Agendamento, agendamento_id)
    if not ag:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agendamento não encontrado.")
    if ag.status != Status.CONFIRMADO:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esse agendamento já foi finalizado ou cancelado.")
    if ag.inicio > momento:
        raise HTTPException(status.HTTP_409_CONFLICT, "Só dá para finalizar depois do horário de início.")
    ag.status = dados.status
    db.commit()
    return _saida(ag, momento)


@router.get("/admin/resumo", response_model=ResumoDiaOut, tags=["Administração"])
def resumo_do_dia(db: Db, _: Admin, data: date) -> ResumoDiaOut:
    s = get_settings()
    ini, fim = limites_do_dia(data, s.fuso)
    linhas = db.execute(
        select(Agendamento.status, func.count(), func.coalesce(func.sum(Agendamento.preco_centavos), 0))
        .where(Agendamento.inicio >= ini, Agendamento.inicio < fim)
        .group_by(Agendamento.status)
    ).all()
    por = {st: (int(n), int(v)) for st, n, v in linhas}
    c = lambda st: por.get(st, (0, 0))  # noqa: E731
    return ResumoDiaOut(
        data=data,
        total=sum(n for n, _ in por.values()),
        confirmados=c(Status.CONFIRMADO)[0],
        concluidos=c(Status.CONCLUIDO)[0],
        cancelados=c(Status.CANCELADO)[0],
        faltas=c(Status.FALTOU)[0],
        faturamento_previsto_centavos=c(Status.CONFIRMADO)[1] + c(Status.CONCLUIDO)[1],
        faturamento_realizado_centavos=c(Status.CONCLUIDO)[1],
    )

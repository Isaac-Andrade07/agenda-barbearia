"""Regras puras da agenda: não precisam de banco nem de servidor."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.regras import Faixa, Intervalo, gerar_horarios, horario_disponivel, pode_cancelar

FUSO = ZoneInfo("America/Sao_Paulo")
TERCA = date(2026, 12, 1)
MANHA_E_TARDE = [Faixa(1, time(9), time(12)), Faixa(1, time(13), time(19))]
MUITO_CEDO = datetime(2026, 1, 1, tzinfo=FUSO)


def h(hora, minuto=0, dia=TERCA):
    return datetime.combine(dia, time(hora, minuto), tzinfo=FUSO)


def horarios(ocupados=(), duracao=30, passo=15, faixas=MANHA_E_TARDE, nao_antes_de=MUITO_CEDO, dia=TERCA):
    return gerar_horarios(dia, faixas, ocupados, duracao, passo, FUSO, nao_antes_de)


def test_gera_horarios_dentro_do_expediente():
    hs = horarios()
    assert hs[0] == h(9)
    assert hs[-1] == h(18, 30)  # 18h30 + 30min = 19h, último que cabe
    assert h(11, 30) in hs and h(11, 45) not in hs  # 11h45 + 30min passaria do almoço
    assert all(not (h(12) <= x < h(13)) for x in hs)


def test_servico_longo_respeita_o_fim_da_faixa():
    hs = horarios(duracao=60)
    assert h(11) in hs and h(11, 15) not in hs
    assert hs[-1] == h(18)


def test_dia_sem_expediente_nao_tem_horarios():
    domingo = date(2026, 12, 6)
    assert horarios(dia=domingo) == []


def test_ocupado_remove_horarios_que_cruzam():
    ocupado = Intervalo(h(10), h(10, 30))
    hs = horarios(ocupados=[ocupado])
    assert h(9, 30) in hs  # termina exatamente às 10h: pode
    assert h(9, 45) not in hs  # 9h45-10h15 cruza
    assert h(10) not in hs and h(10, 15) not in hs
    assert h(10, 30) in hs  # começa exatamente quando o outro termina: pode


def test_bloqueio_do_dia_inteiro_zera_a_agenda():
    assert horarios(ocupados=[Intervalo(h(0), h(23, 59))]) == []


def test_antecedencia_minima():
    hs = horarios(nao_antes_de=h(14, 5))
    assert hs[0] == h(14, 15)


def test_passo_de_30_minutos():
    hs = horarios(passo=30)
    assert h(9, 15) not in hs and h(9, 30) in hs


def test_horario_disponivel_aceita_so_horarios_exatos():
    ctx = dict(faixas=MANHA_E_TARDE, ocupados=[], duracao_min=30, passo_min=15, fuso=FUSO, nao_antes_de=MUITO_CEDO)
    assert horario_disponivel(h(9), **ctx)
    assert not horario_disponivel(h(9, 7), **ctx)  # fora da grade de 15 em 15
    assert not horario_disponivel(h(12, 15), **ctx)  # horário de almoço
    assert not horario_disponivel(h(20), **ctx)  # fora do expediente


def test_horario_disponivel_funciona_com_outro_fuso():
    ctx = dict(faixas=MANHA_E_TARDE, ocupados=[], duracao_min=30, passo_min=15, fuso=FUSO, nao_antes_de=MUITO_CEDO)
    nove_em_utc = h(9).astimezone(ZoneInfo("UTC"))  # 12h UTC
    assert horario_disponivel(nove_em_utc, **ctx)


@pytest.mark.parametrize(
    ("antes", "esperado"),
    [(timedelta(hours=3), True), (timedelta(hours=2), True), (timedelta(hours=1, minutes=59), False)],
)
def test_pode_cancelar(antes, esperado):
    inicio = h(15)
    assert pode_cancelar(inicio, inicio - antes, 2) is esperado


def test_duracao_invalida():
    with pytest.raises(ValueError):
        horarios(duracao=0)

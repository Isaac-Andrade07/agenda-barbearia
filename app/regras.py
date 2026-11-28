"""Regras puras da agenda (sem banco, sem HTTP): fáceis de ler e de testar.

Tudo que decide "esse horário está livre?" passa por aqui. A rota que mostra os horários
e a rota que confirma o agendamento usam a MESMA função, então o que aparece na tela
é exatamente o que o servidor aceita.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Faixa:
    dia_semana: int  # 0 = segunda ... 6 = domingo
    inicio: time
    fim: time


@dataclass(frozen=True)
class Intervalo:
    inicio: datetime
    fim: datetime

    def cruza(self, outro_inicio: datetime, outro_fim: datetime) -> bool:
        # Intervalos meio-abertos [inicio, fim): terminar às 10h e começar às 10h NÃO é conflito.
        return self.inicio < outro_fim and outro_inicio < self.fim


def gerar_horarios(
    dia: date,
    faixas: Iterable[Faixa],
    ocupados: Iterable[Intervalo],
    duracao_min: int,
    passo_min: int,
    fuso: ZoneInfo,
    nao_antes_de: datetime,
) -> list[datetime]:
    """Lista os horários de início livres em um dia, no fuso da barbearia.

    - Só dentro do expediente (cada faixa do dia da semana, ex.: 9h-12h e 13h-19h).
    - O serviço inteiro precisa caber antes do fim da faixa.
    - Não pode cruzar com agendamentos ou bloqueios existentes.
    - Não pode começar antes de `nao_antes_de` (agora + antecedência mínima).
    """
    if duracao_min <= 0 or passo_min <= 0:
        raise ValueError("duração e passo precisam ser positivos")

    duracao = timedelta(minutes=duracao_min)
    passo = timedelta(minutes=passo_min)
    ocupados = list(ocupados)
    livres: list[datetime] = []

    for faixa in sorted((f for f in faixas if f.dia_semana == dia.weekday()), key=lambda f: f.inicio):
        t = datetime.combine(dia, faixa.inicio, tzinfo=fuso)
        fim_faixa = datetime.combine(dia, faixa.fim, tzinfo=fuso)
        while t + duracao <= fim_faixa:
            fim = t + duracao
            if t >= nao_antes_de and not any(o.cruza(t, fim) for o in ocupados):
                livres.append(t)
            t += passo
    return livres


def horario_disponivel(inicio: datetime, **kwargs) -> bool:
    """O horário pedido é exatamente um dos horários livres daquele dia?"""
    fuso: ZoneInfo = kwargs["fuso"]
    dia_local = inicio.astimezone(fuso).date()
    return any(h == inicio for h in gerar_horarios(dia_local, **kwargs))


def pode_cancelar(inicio: datetime, agora: datetime, limite_horas: int) -> bool:
    return inicio - agora >= timedelta(hours=limite_horas)


def limites_do_dia(dia: date, fuso: ZoneInfo) -> tuple[datetime, datetime]:
    """Começo e fim do dia no fuso local (para buscar no banco o que cai naquele dia)."""
    inicio = datetime.combine(dia, time.min, tzinfo=fuso)
    return inicio, inicio + timedelta(days=1)

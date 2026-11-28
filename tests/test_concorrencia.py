"""Várias pessoas tentando o MESMO horário ao mesmo tempo (só roda com PostgreSQL).

Duas camadas de proteção:
1. Trava por profissional (pg_advisory_xact_lock): as reservas do mesmo profissional
   são conferidas e gravadas uma de cada vez.
2. Restrição EXCLUDE na tabela: mesmo que a camada 1 falhe, o banco recusa horários que se cruzam.
"""

import threading

import pytest
from fastapi.testclient import TestClient

from app import regras
from tests.conftest import EH_POSTGRES, local

pytestmark = pytest.mark.skipif(not EH_POSTGRES, reason="precisa de PostgreSQL")


def _disparar_juntos(client, clientes, corpo):
    """Dispara uma reserva por cliente, todas liberadas no mesmo instante."""
    largada = threading.Barrier(len(clientes), timeout=10)
    respostas: list[int] = []
    trava = threading.Lock()

    def tentar(headers):
        largada.wait()
        r = client.post("/agendamentos", json=corpo, headers=headers)
        with trava:
            respostas.append(r.status_code)

    threads = [threading.Thread(target=tentar, args=(h,)) for h in clientes]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return sorted(respostas)


def _corpo(client):
    servico = next(s for s in client.get("/servicos").json() if s["nome"] == "Corte de cabelo")
    prof = client.get("/profissionais").json()[0]
    return {"servico_id": servico["id"], "profissional_id": prof["id"], "inicio": local(2026, 12, 2, 10).isoformat()}


def test_dez_pessoas_no_mesmo_horario_so_uma_ganha(app, demo, criar_cliente):
    with TestClient(app) as client:
        corpo = _corpo(client)
        clientes = [criar_cliente(f"Cliente {i}") for i in range(10)]
        respostas = _disparar_juntos(client, clientes, corpo)
    assert respostas == [201] + [409] * 9


def test_restricao_do_banco_segura_mesmo_sem_a_trava(app, demo, criar_cliente, monkeypatch):
    """Desliga a camada 1 e força as duas requisições a passarem pela checagem juntas."""
    monkeypatch.setattr("app.routers.agenda._travar_profissional", lambda db, prof_id: None)

    barreira = threading.Barrier(2, timeout=10)
    original = regras.horario_disponivel
    por_thread = threading.local()

    def checagem_lenta(*args, **kwargs):
        resultado = original(*args, **kwargs)
        if not getattr(por_thread, "ja_esperou", False):  # segura só a primeira checagem
            por_thread.ja_esperou = True
            barreira.wait()
        return resultado

    monkeypatch.setattr("app.routers.agenda.horario_disponivel", checagem_lenta)

    with TestClient(app) as client:
        corpo = _corpo(client)
        clientes = [criar_cliente("Ana"), criar_cliente("Beto")]
        respostas = _disparar_juntos(client, clientes, corpo)
    # As duas acharam o horário livre, mas o PostgreSQL só deixou uma gravar.
    assert respostas == [201, 409]

from datetime import timedelta

import pytest

from tests.conftest import local

TERCA = "2026-12-01"
QUARTA = "2026-12-02"


@pytest.fixture
def ids(client, demo):
    servicos = {s["nome"]: s["id"] for s in client.get("/servicos").json()}
    profs = {p["nome"]: p["id"] for p in client.get("/profissionais").json()}
    return {
        "corte": servicos["Corte de cabelo"],
        "combo": servicos["Corte + barba"],
        "rafael": profs["Rafael Lima"],
        "bruno": profs["Bruno Costa"],
    }


def livres(client, ids, data=QUARTA, servico="corte", prof="rafael"):
    r = client.get("/disponibilidade", params={"servico_id": ids[servico], "profissional_id": ids[prof], "data": data})
    assert r.status_code == 200, r.text
    return r.json()["horarios"]


def agendar(client, headers, ids, inicio, servico="corte", prof="rafael", **extra):
    return client.post(
        "/agendamentos",
        json={"servico_id": ids[servico], "profissional_id": ids[prof], "inicio": inicio.isoformat(), **extra},
        headers=headers,
    )


# ---------- disponibilidade ----------


def test_disponibilidade_vem_no_fuso_da_barbearia(client, ids):
    hs = livres(client, ids)
    assert hs[0] == "2026-12-02T09:00:00-03:00"
    assert hs[-1] == "2026-12-02T18:30:00-03:00"


def test_hoje_respeita_a_antecedencia_minima(client, ids, relogio):
    relogio.agora = local(2026, 12, 1, 10, 50)
    hs = livres(client, ids, data=TERCA)
    assert hs[0] == "2026-12-01T13:00:00-03:00"  # 11h50 é o mínimo; 12h-13h é almoço


def test_dias_fora_da_janela_nao_tem_horarios(client, ids):
    assert livres(client, ids, data="2026-11-30") == []  # ontem
    assert livres(client, ids, data="2027-01-15") == []  # mais de 30 dias
    assert livres(client, ids, data="2026-12-07") == []  # segunda: não trabalha


# ---------- agendar ----------


def test_agendar_e_listar(client, cliente, ids):
    r = agendar(client, cliente, ids, local(2026, 12, 2, 10), observacao="  degradê baixo ")
    assert r.status_code == 201, r.text
    ag = r.json()
    assert ag["status"] == "confirmado"
    assert ag["inicio"] == "2026-12-02T10:00:00-03:00" and ag["fim"] == "2026-12-02T10:30:00-03:00"
    assert ag["preco_centavos"] == 4000 and ag["observacao"] == "degradê baixo"
    assert ag["pode_cancelar"] is True

    meus = client.get("/agendamentos/meus", headers=cliente).json()
    assert [a["id"] for a in meus] == [ag["id"]]
    assert "2026-12-02T10:00:00-03:00" not in livres(client, ids)


def test_agendar_exige_login(client, ids):
    assert agendar(client, {}, ids, local(2026, 12, 2, 10)).status_code == 401


def test_horario_ocupado_por_outro_cliente(client, criar_cliente, ids):
    a, b = criar_cliente("Ana"), criar_cliente("Beto")
    assert agendar(client, a, ids, local(2026, 12, 2, 10)).status_code == 201
    r = agendar(client, b, ids, local(2026, 12, 2, 10, 15))  # cruzaria 10h15-10h45
    assert r.status_code == 409
    # Com outro profissional o mesmo horário está livre.
    assert agendar(client, b, ids, local(2026, 12, 2, 10), prof="bruno").status_code == 201


def test_servico_longo_nao_cabe_antes_de_outro(client, criar_cliente, ids):
    a, b = criar_cliente("Ana"), criar_cliente("Beto")
    agendar(client, a, ids, local(2026, 12, 2, 10))
    assert "2026-12-02T09:00:00-03:00" in livres(client, ids, servico="combo")
    assert "2026-12-02T09:15:00-03:00" not in livres(client, ids, servico="combo")
    assert agendar(client, b, ids, local(2026, 12, 2, 9, 30), servico="combo").status_code == 409


@pytest.mark.parametrize(
    ("inicio", "motivo"),
    [
        (local(2026, 12, 2, 10, 5), "fora da grade de 15 minutos"),
        (local(2026, 12, 2, 12, 15), "horário de almoço"),
        (local(2026, 12, 2, 18, 45), "passaria do fim do expediente"),
        (local(2026, 12, 7, 10), "segunda-feira, sem expediente"),
        (local(2026, 12, 1, 8, 30), "em cima da hora (menos de 1h)"),
    ],
)
def test_horarios_invalidos(client, cliente, ids, inicio, motivo):
    assert agendar(client, cliente, ids, inicio).status_code == 409, motivo


def test_passado_e_longe_demais(client, cliente, ids):
    assert agendar(client, cliente, ids, local(2026, 11, 28, 10)).status_code == 422
    assert agendar(client, cliente, ids, local(2027, 2, 2, 10)).status_code == 422


def test_horario_sem_fuso_e_recusado(client, cliente, ids):
    r = client.post(
        "/agendamentos",
        json={"servico_id": ids["corte"], "profissional_id": ids["rafael"], "inicio": "2026-12-02T10:00:00"},
        headers=cliente,
    )
    assert r.status_code == 422


def test_mesmo_horario_enviado_em_utc(client, cliente, ids):
    inicio_utc = local(2026, 12, 2, 10).astimezone(__import__("zoneinfo").ZoneInfo("UTC"))
    r = agendar(client, cliente, ids, inicio_utc)
    assert r.status_code == 201
    assert r.json()["inicio"] == "2026-12-02T10:00:00-03:00"


def test_cliente_nao_pode_estar_em_dois_lugares(client, cliente, ids):
    assert agendar(client, cliente, ids, local(2026, 12, 2, 10)).status_code == 201
    r = agendar(client, cliente, ids, local(2026, 12, 2, 10), prof="bruno")
    assert r.status_code == 409
    assert "outro horário" in r.json()["detail"]


def test_limite_de_agendamentos_ativos(client, cliente, ids):
    for dia in (2, 3, 4):
        assert agendar(client, cliente, ids, local(2026, 12, dia, 10)).status_code == 201
    r = agendar(client, cliente, ids, local(2026, 12, 5, 10))
    assert r.status_code == 409


def test_servico_ou_profissional_inativo(client, admin, cliente, ids):
    client.patch(f"/servicos/{ids['corte']}", json={"ativo": False}, headers=admin)
    assert agendar(client, cliente, ids, local(2026, 12, 2, 10)).status_code == 404
    assert (
        client.get(
            "/disponibilidade", params={"servico_id": ids["corte"], "profissional_id": ids["rafael"], "data": QUARTA}
        ).status_code
        == 404
    )


def test_preco_fica_congelado(client, admin, cliente, ids):
    agendar(client, cliente, ids, local(2026, 12, 2, 10))
    client.patch(f"/servicos/{ids['corte']}", json={"preco_centavos": 9900}, headers=admin)
    assert client.get("/agendamentos/meus", headers=cliente).json()[0]["preco_centavos"] == 4000


# ---------- bloqueios ----------


def test_bloqueio_tira_horarios(client, admin, ids):
    r = client.post(
        f"/profissionais/{ids['rafael']}/bloqueios",
        json={"inicio": "2026-12-02T09:00:00-03:00", "fim": "2026-12-02T12:00:00-03:00", "motivo": "Médico"},
        headers=admin,
    )
    assert r.status_code == 201
    assert livres(client, ids)[0] == "2026-12-02T13:00:00-03:00"
    client.delete(f"/bloqueios/{r.json()['id']}", headers=admin)
    assert livres(client, ids)[0] == "2026-12-02T09:00:00-03:00"


def test_bloqueio_em_cima_de_agendamento_e_recusado(client, admin, cliente, ids):
    agendar(client, cliente, ids, local(2026, 12, 2, 10))
    r = client.post(
        f"/profissionais/{ids['rafael']}/bloqueios",
        json={"inicio": "2026-12-02T00:00:00-03:00", "fim": "2026-12-03T00:00:00-03:00"},
        headers=admin,
    )
    assert r.status_code == 409


# ---------- cancelar ----------


def test_cancelar_libera_o_horario(client, criar_cliente, ids):
    a, b = criar_cliente("Ana"), criar_cliente("Beto")
    ag = agendar(client, a, ids, local(2026, 12, 2, 10)).json()
    r = client.post(f"/agendamentos/{ag['id']}/cancelar", headers=a)
    assert r.status_code == 200 and r.json()["status"] == "cancelado"
    assert client.get("/agendamentos/meus", headers=a).json() == []  # some dos próximos
    assert client.post(f"/agendamentos/{ag['id']}/cancelar", headers=a).status_code == 409
    assert agendar(client, b, ids, local(2026, 12, 2, 10)).status_code == 201


def test_cancelar_em_cima_da_hora(client, cliente, ids, relogio):
    ag = agendar(client, cliente, ids, local(2026, 12, 2, 10)).json()
    relogio.agora = local(2026, 12, 2, 8, 30)
    assert client.get("/agendamentos/meus", headers=cliente).json()[0]["pode_cancelar"] is False
    assert client.post(f"/agendamentos/{ag['id']}/cancelar", headers=cliente).status_code == 409


def test_cliente_nao_cancela_agendamento_de_outro(client, criar_cliente, ids):
    a, b = criar_cliente("Ana"), criar_cliente("Beto")
    ag = agendar(client, a, ids, local(2026, 12, 2, 10)).json()
    assert client.post(f"/agendamentos/{ag['id']}/cancelar", headers=b).status_code == 404


def test_admin_cancela_a_qualquer_momento(client, admin, cliente, ids, relogio):
    ag = agendar(client, cliente, ids, local(2026, 12, 2, 10)).json()
    relogio.agora = local(2026, 12, 2, 9, 50)
    assert client.post(f"/agendamentos/{ag['id']}/cancelar", headers=admin).status_code == 200


# ---------- administrador ----------


def test_agenda_do_dia_e_resumo(client, admin, criar_cliente, ids, relogio):
    a, b, c = criar_cliente("Ana"), criar_cliente("Beto"), criar_cliente("Caio")
    ag1 = agendar(client, a, ids, local(2026, 12, 2, 9)).json()
    ag2 = agendar(client, b, ids, local(2026, 12, 2, 10), servico="combo", prof="bruno").json()
    ag3 = agendar(client, c, ids, local(2026, 12, 2, 15)).json()
    client.post(f"/agendamentos/{ag3['id']}/cancelar", headers=c)

    agenda = client.get("/admin/agenda", params={"data": QUARTA}, headers=admin).json()
    assert [x["cliente"]["nome"] for x in agenda] == ["Ana", "Beto"]
    filtrada = client.get("/admin/agenda", params={"data": QUARTA, "profissional_id": ids["bruno"]}, headers=admin)
    assert len(filtrada.json()) == 1
    com_cancelados = client.get("/admin/agenda", params={"data": QUARTA, "incluir_cancelados": True}, headers=admin)
    assert len(com_cancelados.json()) == 3

    # Não dá para finalizar antes do horário.
    r = client.patch(f"/admin/agendamentos/{ag1['id']}/status", json={"status": "concluido"}, headers=admin)
    assert r.status_code == 409

    relogio.agora = local(2026, 12, 2, 12)
    assert (
        client.patch(f"/admin/agendamentos/{ag1['id']}/status", json={"status": "concluido"}, headers=admin).status_code
        == 200
    )
    assert (
        client.patch(f"/admin/agendamentos/{ag2['id']}/status", json={"status": "faltou"}, headers=admin).status_code
        == 200
    )
    assert (
        client.patch(f"/admin/agendamentos/{ag2['id']}/status", json={"status": "concluido"}, headers=admin).status_code
        == 409
    )
    assert (
        client.patch(f"/admin/agendamentos/{ag1['id']}/status", json={"status": "cancelado"}, headers=admin).status_code
        == 422
    )

    resumo = client.get("/admin/resumo", params={"data": QUARTA}, headers=admin).json()
    assert resumo == {
        "data": QUARTA,
        "total": 3,
        "confirmados": 0,
        "concluidos": 1,
        "cancelados": 1,
        "faltas": 1,
        "faturamento_previsto_centavos": 4000,
        "faturamento_realizado_centavos": 4000,
    }


def test_rotas_de_admin_sao_protegidas(client, cliente):
    assert client.get("/admin/agenda", params={"data": QUARTA}, headers=cliente).status_code == 403
    assert client.get("/admin/resumo", params={"data": QUARTA}, headers=cliente).status_code == 403


def test_historico_de_passados(client, cliente, ids, relogio):
    agendar(client, cliente, ids, local(2026, 12, 2, 10))
    relogio.agora = local(2026, 12, 2, 10) + timedelta(hours=1)
    assert client.get("/agendamentos/meus", headers=cliente).json() == []
    assert len(client.get("/agendamentos/meus?passados=true", headers=cliente).json()) == 1


def test_saude(client):
    assert client.get("/saude").json() == {"status": "ok"}

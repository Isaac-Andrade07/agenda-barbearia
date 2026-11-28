def test_lista_publica_de_servicos_e_profissionais(client, demo):
    servicos = client.get("/servicos").json()
    assert [s["nome"] for s in servicos][0] == "Sobrancelha"  # ordenado pelo preço
    assert len(servicos) == 5
    profs = client.get("/profissionais").json()
    assert len(profs) == 2
    assert len(profs[0]["horarios"]) == 10


def test_cliente_nao_pode_mexer_no_catalogo(client, cliente, demo):
    r = client.post("/servicos", json={"nome": "Hack", "duracao_min": 30, "preco_centavos": 0}, headers=cliente)
    assert r.status_code == 403
    r = client.post("/servicos", json={"nome": "Hack", "duracao_min": 30, "preco_centavos": 0})
    assert r.status_code == 401


def test_admin_cria_edita_e_desativa_servico(client, admin):
    r = client.post("/servicos", json={"nome": "Luzes", "duracao_min": 90, "preco_centavos": 12000}, headers=admin)
    assert r.status_code == 201
    sid = r.json()["id"]
    r = client.patch(f"/servicos/{sid}", json={"preco_centavos": 13000, "ativo": False}, headers=admin)
    assert r.json()["preco_centavos"] == 13000
    assert client.get("/servicos").json() == []
    assert len(client.get("/servicos?incluir_inativos=true").json()) == 1


def test_servico_com_nome_repetido_e_duracao_invalida(client, admin):
    dados = {"nome": "Luzes", "duracao_min": 90, "preco_centavos": 12000}
    assert client.post("/servicos", json=dados, headers=admin).status_code == 201
    assert client.post("/servicos", json=dados, headers=admin).status_code == 409
    r = client.post("/servicos", json={**dados, "nome": "Outro", "duracao_min": 32}, headers=admin)
    assert r.status_code == 422
    assert "múltipla de 5" in r.json()["detail"]


def test_expediente_substitui_e_valida_sobreposicao(client, admin):
    pid = client.post("/profissionais", json={"nome": "Carlos"}, headers=admin).json()["id"]
    faixas = [
        {"dia_semana": 0, "inicio": "09:00", "fim": "12:00"},
        {"dia_semana": 0, "inicio": "13:00", "fim": "18:00"},
    ]
    r = client.put(f"/profissionais/{pid}/expediente", json={"faixas": faixas}, headers=admin)
    assert r.status_code == 200 and len(r.json()["horarios"]) == 2

    r = client.put(
        f"/profissionais/{pid}/expediente",
        json={"faixas": [{"dia_semana": 2, "inicio": "10:00", "fim": "11:00"}]},
        headers=admin,
    )
    assert [f["dia_semana"] for f in r.json()["horarios"]] == [2]

    sobrepostas = [
        {"dia_semana": 0, "inicio": "09:00", "fim": "12:00"},
        {"dia_semana": 0, "inicio": "11:00", "fim": "14:00"},
    ]
    r = client.put(f"/profissionais/{pid}/expediente", json={"faixas": sobrepostas}, headers=admin)
    assert r.status_code == 422
    r = client.put(
        f"/profissionais/{pid}/expediente",
        json={"faixas": [{"dia_semana": 7, "inicio": "09:00", "fim": "10:00"}]},
        headers=admin,
    )
    assert r.status_code == 422


def test_profissional_inativo_some_da_lista(client, admin, demo):
    pid = client.get("/profissionais").json()[0]["id"]
    client.patch(f"/profissionais/{pid}", json={"ativo": False}, headers=admin)
    assert len(client.get("/profissionais").json()) == 1


def test_recursos_inexistentes(client, admin):
    assert client.patch("/servicos/999", json={"nome": "Novo nome"}, headers=admin).status_code == 404
    assert client.patch("/profissionais/999", json={"nome": "Novo nome"}, headers=admin).status_code == 404
    assert client.delete("/bloqueios/999", headers=admin).status_code == 404

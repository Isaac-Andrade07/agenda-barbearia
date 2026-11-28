from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings


def test_registrar_e_consultar_perfil(client):
    r = client.post(
        "/auth/registrar",
        json={"nome": "  Ana   Souza ", "email": "Ana@Email.com", "telefone": "(41) 99999-0000", "senha": "abc12345"},
    )
    assert r.status_code == 201
    corpo = r.json()
    assert corpo["usuario"]["nome"] == "Ana Souza"
    assert corpo["usuario"]["email"] == "ana@email.com"
    assert corpo["usuario"]["telefone"] == "41999990000"
    assert corpo["usuario"]["papel"] == "cliente"
    assert "senha" not in str(corpo["usuario"])

    eu = client.get("/auth/eu", headers={"Authorization": f"Bearer {corpo['access_token']}"})
    assert eu.status_code == 200 and eu.json()["email"] == "ana@email.com"


def test_email_duplicado(client):
    dados = {"nome": "Ana", "email": "ana@email.com", "senha": "abc12345"}
    assert client.post("/auth/registrar", json=dados).status_code == 201
    r = client.post("/auth/registrar", json={**dados, "email": "ANA@email.com"})
    assert r.status_code == 409


def test_senha_fraca_e_mensagem_em_portugues(client):
    r = client.post("/auth/registrar", json={"nome": "Ana", "email": "ana@email.com", "senha": "somenteletras"})
    assert r.status_code == 422
    assert r.json()["detail"] == "A senha precisa ter letras e números"


def test_nao_da_para_se_registrar_como_admin(client):
    r = client.post(
        "/auth/registrar", json={"nome": "Ana", "email": "ana@email.com", "senha": "abc12345", "papel": "admin"}
    )
    assert r.status_code == 201
    assert r.json()["usuario"]["papel"] == "cliente"


def test_login_ok_e_senha_errada(client):
    client.post("/auth/registrar", json={"nome": "Ana", "email": "ana@email.com", "senha": "abc12345"})
    ok = client.post("/auth/login", data={"username": "ANA@email.com", "password": "abc12345"})
    assert ok.status_code == 200
    errado = client.post("/auth/login", data={"username": "ana@email.com", "password": "errada123"})
    assert errado.status_code == 401
    inexistente = client.post("/auth/login", data={"username": "nao@existe.com", "password": "abc12345"})
    assert inexistente.status_code == 401
    assert errado.json()["detail"] == inexistente.json()["detail"]  # não revela se o e-mail existe


def test_bloqueia_depois_de_muitas_tentativas(client):
    client.post("/auth/registrar", json={"nome": "Ana", "email": "ana@email.com", "senha": "abc12345"})
    for _ in range(get_settings().login_max_falhas):
        assert client.post("/auth/login", data={"username": "ana@email.com", "password": "x1234567"}).status_code == 401
    r = client.post("/auth/login", data={"username": "ana@email.com", "password": "abc12345"})
    assert r.status_code == 429


def test_token_invalido_ou_expirado(client):
    assert client.get("/auth/eu").status_code == 401
    assert client.get("/auth/eu", headers={"Authorization": "Bearer lixo"}).status_code == 401

    vencido = jwt.encode(
        {"sub": "1", "exp": datetime.now(UTC) - timedelta(minutes=1)}, get_settings().jwt_secret, algorithm="HS256"
    )
    assert client.get("/auth/eu", headers={"Authorization": f"Bearer {vencido}"}).status_code == 401

    forjado = jwt.encode(
        {"sub": "1", "papel": "admin", "exp": datetime.now(UTC) + timedelta(hours=1)},
        "uma-outra-chave-qualquer-com-32-bytes-ou-mais",
        algorithm="HS256",
    )
    assert client.get("/auth/eu", headers={"Authorization": f"Bearer {forjado}"}).status_code == 401

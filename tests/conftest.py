"""Preparação dos testes.

Por padrão os testes usam SQLite em memória (rápido, roda em qualquer lugar).
Com TEST_DATABASE_URL apontando para um PostgreSQL, rodam no banco de verdade
(é assim no GitHub Actions), inclusive o teste de concorrência.
"""

import os

os.environ.setdefault("JWT_SECRET", "chave-somente-para-testes-automatizados-1234")
os.environ.setdefault("BCRYPT_CUSTO", "4")  # senhas mais rápidas só nos testes

from datetime import datetime  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import seed  # noqa: E402
from app.database import Base, banco  # noqa: E402
from app.deps import get_relogio  # noqa: E402
from app.main import criar_app  # noqa: E402
from app.models import Papel, Usuario  # noqa: E402
from app.security import gerar_hash, limite_login  # noqa: E402

FUSO = ZoneInfo("America/Sao_Paulo")
URL = os.environ.get("TEST_DATABASE_URL") or "sqlite://"
EH_POSTGRES = URL.startswith("postgres")


def local(ano, mes, dia, hora=0, minuto=0) -> datetime:
    return datetime(ano, mes, dia, hora, minuto, tzinfo=FUSO)


class RelogioFixo:
    """Relógio controlado pelo teste. Começa numa terça-feira, 01/12/2026, às 08:00."""

    def __init__(self) -> None:
        self.agora = local(2026, 12, 1, 8, 0)

    def __call__(self) -> datetime:
        return self.agora


@pytest.fixture
def relogio() -> RelogioFixo:
    return RelogioFixo()


@pytest.fixture
def app(relogio):
    from app.config import Settings

    url = Settings(database_url=URL).database_url  # normaliza o prefixo do PostgreSQL
    aplicacao = criar_app(url)
    Base.metadata.drop_all(banco.engine)
    Base.metadata.create_all(banco.engine)
    aplicacao.dependency_overrides[get_relogio] = lambda: relogio
    limite_login.resetar_tudo()
    yield aplicacao
    banco.engine.dispose()


@pytest.fixture
def db(app):
    with banco.SessionLocal() as s:
        yield s


@pytest.fixture
def client(app) -> TestClient:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def demo(db):
    """Serviços e 2 profissionais trabalhando de terça a sábado, 9h-12h e 13h-19h."""
    seed.criar_dados_demo(db)
    return db


def _token(client: TestClient, email: str, senha: str) -> dict:
    r = client.post("/auth/login", data={"username": email, "password": senha})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client, db) -> dict:
    db.add(Usuario(nome="Admin", email="admin@teste.com", senha_hash=gerar_hash("admin1234"), papel=Papel.ADMIN))
    db.commit()
    return _token(client, "admin@teste.com", "admin1234")


@pytest.fixture
def criar_cliente(client):
    contador = {"n": 0}

    def _criar(nome: str = "Cliente") -> dict:
        contador["n"] += 1
        email = f"cliente{contador['n']}@teste.com"
        r = client.post("/auth/registrar", json={"nome": nome, "email": email, "senha": "senha1234"})
        assert r.status_code == 201, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _criar


@pytest.fixture
def cliente(criar_cliente) -> dict:
    return criar_cliente("Maria")

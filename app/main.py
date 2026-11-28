"""Ponto de entrada da API."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import seed
from .config import CHAVE_PADRAO, get_settings
from .database import banco
from .routers import agenda, auth, catalogo

DESCRICAO = """
API de agendamento para barbearias: clientes escolhem serviço, profissional e horário;
o administrador gerencia serviços, expediente, folgas e a agenda do dia.

**Como testar aqui:** crie uma conta em `POST /auth/registrar`, clique em **Authorize**
e entre com o e-mail (no campo *username*) e a senha.
"""


NOMES_CAMPOS = {
    "nome": "Nome",
    "email": "E-mail",
    "senha": "Senha",
    "telefone": "Telefone",
    "inicio": "Início",
    "fim": "Fim",
    "duracao_min": "Duração",
    "preco_centavos": "Preço",
    "dia_semana": "Dia da semana",
    "data": "Data",
    "observacao": "Observação",
    "motivo": "Motivo",
    "status": "Status",
}


def traduzir_erro(e: dict, campo: str) -> str:
    """Converte os erros do Pydantic (em inglês) em mensagens curtas em português."""
    tipo, ctx = e.get("type", ""), e.get("ctx") or {}
    nome = NOMES_CAMPOS.get(campo.split(".")[-1], campo)
    if tipo == "value_error":
        return str(e.get("msg", "")).removeprefix("Value error, ")
    mensagens = {
        "missing": f"{nome}: campo obrigatório",
        "string_too_short": f"{nome}: mínimo de {ctx.get('min_length')} caracteres",
        "string_too_long": f"{nome}: máximo de {ctx.get('max_length')} caracteres",
        "greater_than": f"{nome}: precisa ser maior que {ctx.get('gt')}",
        "greater_than_equal": f"{nome}: precisa ser no mínimo {ctx.get('ge')}",
        "less_than_equal": f"{nome}: precisa ser no máximo {ctx.get('le')}",
        "string_pattern_mismatch": f"{nome}: valor não permitido",
        "too_long": f"{nome}: itens demais",
    }
    if tipo in mensagens:
        return mensagens[tipo]
    if tipo.startswith(("int_", "float_", "bool_", "date", "time", "datetime")):
        return f"{nome}: formato inválido"
    return f"{nome}: valor inválido"


def criar_app(database_url: str | None = None) -> FastAPI:
    s = get_settings()
    url = database_url or s.database_url
    if s.jwt_secret == CHAVE_PADRAO and not url.startswith("sqlite"):
        raise RuntimeError("Defina JWT_SECRET (uma chave longa e aleatória) antes de usar um banco de produção.")
    banco.configurar(url)

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI):
        with banco.SessionLocal() as db:
            seed.garantir_admin(db, s)
            if s.criar_dados_demo:
                seed.criar_dados_demo(db)
        yield

    app = FastAPI(
        title="Agenda Barbearia API",
        version="1.0.0",
        description=DESCRICAO,
        lifespan=ciclo_de_vida,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.lista_cors,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(RequestValidationError)
    async def erro_validacao(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Mensagens curtas e em português, prontas para mostrar na tela.
        erros = []
        for e in exc.errors():
            campo = ".".join(str(p) for p in e.get("loc", [])[1:]) or "dados"
            erros.append({"campo": campo, "mensagem": traduzir_erro(e, campo)})
        detalhe = erros[0]["mensagem"] if erros else "Dados inválidos."
        return JSONResponse(status_code=422, content={"detail": detalhe, "erros": erros})

    @app.get("/saude", tags=["Sistema"])
    def saude() -> dict:
        """Usado pelo serviço de hospedagem para saber se a API está no ar."""
        with banco.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(catalogo.router)
    app.include_router(agenda.router)
    return app


app = criar_app()

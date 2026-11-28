"""Dependências reutilizadas pelas rotas: usuário logado, permissão de admin e relógio."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import Papel, Usuario
from .security import ler_token

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")

Db = Annotated[Session, Depends(get_db)]


def get_relogio() -> Callable[[], datetime]:
    """Retorna uma função que diz "que horas são". Nos testes ela é trocada por um relógio fixo."""
    return lambda: datetime.now(UTC)


Relogio = Annotated[Callable[[], datetime], Depends(get_relogio)]


def usuario_atual(db: Db, token: Annotated[str, Depends(oauth2)]) -> Usuario:
    erro = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sessão inválida ou expirada. Entre novamente.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    dados = ler_token(token)
    if not dados:
        raise erro
    try:
        usuario = db.get(Usuario, int(dados["sub"]))
    except (TypeError, ValueError):
        raise erro from None
    if usuario is None:
        raise erro
    return usuario


UsuarioAtual = Annotated[Usuario, Depends(usuario_atual)]


def somente_admin(usuario: UsuarioAtual) -> Usuario:
    if usuario.papel != Papel.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Apenas administradores podem fazer isso.")
    return usuario


Admin = Annotated[Usuario, Depends(somente_admin)]

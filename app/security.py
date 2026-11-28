"""Senhas (bcrypt), tokens (JWT) e limite de tentativas de login."""

import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from .config import get_settings

ALGORITMO = "HS256"


def gerar_hash(senha: str) -> str:
    return bcrypt.hashpw(senha.encode(), bcrypt.gensalt(rounds=get_settings().bcrypt_custo)).decode()


def conferir_senha(senha: str, senha_hash: str) -> bool:
    try:
        return bcrypt.checkpw(senha.encode(), senha_hash.encode())
    except ValueError:
        return False


# Hash "falso" usado quando o e-mail não existe, para o login levar o mesmo tempo
# nos dois casos (assim ninguém descobre quais e-mails estão cadastrados pelo tempo de resposta).
HASH_FALSO = gerar_hash("senha-que-nao-existe")


def criar_token(usuario_id: int, papel: str) -> str:
    s = get_settings()
    agora = datetime.now(UTC)
    dados = {"sub": str(usuario_id), "papel": papel, "iat": agora, "exp": agora + timedelta(minutes=s.jwt_expira_min)}
    return jwt.encode(dados, s.jwt_secret, algorithm=ALGORITMO)


def ler_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGORITMO], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None


class LimiteLogin:
    """Bloqueia por alguns minutos quem erra a senha muitas vezes seguidas.

    Fica em memória: simples e suficiente para uma instância só. Com várias instâncias,
    o próximo passo seria guardar isso no Redis.
    """

    def __init__(self) -> None:
        self._falhas: dict[str, deque[float]] = defaultdict(deque)
        self._trava = threading.Lock()

    def _limpar(self, chave: str, agora: float, janela: float) -> deque[float]:
        fila = self._falhas[chave]
        while fila and agora - fila[0] > janela:
            fila.popleft()
        return fila

    def bloqueado(self, chave: str) -> bool:
        s = get_settings()
        with self._trava:
            fila = self._limpar(chave, time.monotonic(), s.login_janela_min * 60)
            return len(fila) >= s.login_max_falhas

    def registrar_falha(self, chave: str) -> None:
        with self._trava:
            self._falhas[chave].append(time.monotonic())

    def limpar(self, chave: str) -> None:
        with self._trava:
            self._falhas.pop(chave, None)

    def resetar_tudo(self) -> None:
        with self._trava:
            self._falhas.clear()


limite_login = LimiteLogin()

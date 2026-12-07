"""Senhas (Argon2) e tokens de sessão (JWT de curta duração)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.config import config

_hasher = PasswordHasher()
ALGORITMO = "HS256"


def gerar_hash(senha: str) -> str:
    if len(senha) < 10:
        raise ValueError("A senha deve ter pelo menos 10 caracteres.")
    return _hasher.hash(senha)


def conferir_senha(senha: str, hash_: str) -> bool:
    try:
        return _hasher.verify(hash_, senha)
    except VerifyMismatchError:
        return False


def criar_token(usuario_id: int, papel: str) -> str:
    agora = datetime.now(timezone.utc)
    dados = {"sub": str(usuario_id), "papel": papel, "iat": agora,
             "exp": agora + timedelta(minutes=config().jwt_minutos)}
    return jwt.encode(dados, config().jwt_segredo, algorithm=ALGORITMO)


def ler_token(token: str) -> dict:
    return jwt.decode(token, config().jwt_segredo, algorithms=[ALGORITMO])


class LimiteTentativas:
    """Bloqueia o login de um e-mail (e do IP) após muitas senhas erradas seguidas.
    Em memória: vale por processo da API, o que basta para uma instalação de um servidor."""

    def __init__(self, maximo: int = 5, janela_s: int = 15 * 60):
        import threading
        self.maximo, self.janela_s = maximo, janela_s
        self._falhas: dict[str, list[float]] = {}
        self._trava = threading.Lock()

    def _recentes(self, chave: str, agora: float) -> list[float]:
        return [t for t in self._falhas.get(chave, []) if agora - t < self.janela_s]

    def bloqueado(self, *chaves: str) -> bool:
        import time
        agora = time.monotonic()
        with self._trava:
            return any(len(self._recentes(c, agora)) >= self.maximo for c in chaves)

    def falhou(self, *chaves: str) -> None:
        import time
        agora = time.monotonic()
        with self._trava:
            for c in chaves:
                self._falhas[c] = self._recentes(c, agora) + [agora]

    def acertou(self, *chaves: str) -> None:
        with self._trava:
            for c in chaves:
                self._falhas.pop(c, None)


tentativas = LimiteTentativas()
SEGREDO_PADRAO = "troque-este-segredo-em-producao-antes-de-usar"


def conferir_configuracao() -> None:
    """Recusa subir com o segredo de exemplo fora do SQLite de desenvolvimento."""
    cfg = config()
    if cfg.jwt_segredo == SEGREDO_PADRAO and not cfg.database_url.startswith("sqlite"):
        raise RuntimeError("Defina DRP_JWT_SEGREDO (ex.: python -c 'import secrets; print(secrets.token_hex(32))').")
    if len(cfg.jwt_segredo) < 32:
        raise RuntimeError("DRP_JWT_SEGREDO precisa ter pelo menos 32 caracteres.")

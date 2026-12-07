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

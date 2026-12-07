from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.auditoria import definir_contexto
from app.core.seguranca import ler_token
from app.db import obter_sessao
from app.models import Usuario

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")
SessaoDep = Annotated[Session, Depends(obter_sessao)]


def usuario_logado(sessao: SessaoDep, token: Annotated[str, Depends(oauth2)]) -> Usuario:
    erro = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão inválida ou expirada.",
                         headers={"WWW-Authenticate": "Bearer"})
    try:
        dados = ler_token(token)
    except jwt.PyJWTError:
        raise erro
    usuario = sessao.get(Usuario, int(dados["sub"]))
    if not usuario or not usuario.ativo:
        raise erro
    definir_contexto(sessao, usuario_id=usuario.id)
    return usuario


UsuarioDep = Annotated[Usuario, Depends(usuario_logado)]


def exigir_papel(*papeis: str):
    def _verificar(usuario: UsuarioDep) -> Usuario:
        if usuario.papel not in papeis:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Seu perfil não permite esta ação.")
        return usuario
    return _verificar

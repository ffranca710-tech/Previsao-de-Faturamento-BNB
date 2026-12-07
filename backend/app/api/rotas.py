from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import SessaoDep, UsuarioDep, exigir_papel
from app.api.schemas import (EmpresaEntrada, EmpresaSaida, HistoricoSaida, ProfissionalEntrada,
                             ProfissionalSaida, Token, UsuarioCriar, UsuarioSaida)
from app import cnae
from app.core.auditoria import definir_contexto
from app.core.seguranca import conferir_senha, criar_token, gerar_hash, tentativas
from app.models import Empresa, HistoricoAlteracao, Profissional, Representante, Usuario
from app.validacao.documentos import tipo_documento

auth = APIRouter(prefix="/auth", tags=["autenticação"])
api = APIRouter(tags=["cadastros"])
EditorDep = Annotated[Usuario, Depends(exigir_papel("admin", "contador"))]
AdminDep = Annotated[Usuario, Depends(exigir_papel("admin"))]


@auth.post("/login", response_model=Token)
def login(request: Request, sessao: SessaoDep, form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    chaves = (f"email:{form.username.lower()}", f"ip:{request.client.host if request.client else '?'}")
    if tentativas.bloqueado(*chaves):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Muitas tentativas com senha errada. Aguarde 15 minutos e tente de novo.")
    u = sessao.scalar(select(Usuario).where(Usuario.email == form.username.lower()))
    if not u or not u.ativo or not conferir_senha(form.password, u.senha_hash):
        tentativas.falhou(*chaves)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    tentativas.acertou(*chaves)
    return Token(access_token=criar_token(u.id, u.papel))


class TrocaSenha(BaseModel):
    senha_atual: str
    senha_nova: str = Field(min_length=10)


@auth.post("/senha", status_code=204)
def trocar_senha(dados: TrocaSenha, sessao: SessaoDep, u: UsuarioDep):
    if not conferir_senha(dados.senha_atual, u.senha_hash):
        raise HTTPException(400, "Senha atual incorreta.")
    definir_contexto(sessao, u.id, "Troca de senha pelo próprio usuário")
    u.senha_hash = gerar_hash(dados.senha_nova)
    sessao.commit()


@auth.get("/eu", response_model=UsuarioSaida)
def eu(usuario: UsuarioDep):
    return usuario


@api.post("/usuarios", response_model=UsuarioSaida, status_code=201)
def criar_usuario(dados: UsuarioCriar, sessao: SessaoDep, _: AdminDep):
    u = Usuario(nome=dados.nome, email=dados.email.lower(), senha_hash=gerar_hash(dados.senha), papel=dados.papel)
    sessao.add(u)
    try:
        sessao.commit()
    except IntegrityError:
        raise HTTPException(409, "Já existe usuário com este e-mail.")
    return u


@api.get("/usuarios", response_model=list[UsuarioSaida])
def listar_usuarios(sessao: SessaoDep, _: AdminDep):
    return sessao.scalars(select(Usuario).order_by(Usuario.nome)).all()


class UsuarioAlterar(BaseModel):
    papel: str | None = Field(default=None, pattern="^(admin|contador|revisor)$")
    ativo: bool | None = None
    senha_nova: str | None = Field(default=None, min_length=10)


@api.put("/usuarios/{uid}", response_model=UsuarioSaida)
def alterar_usuario(uid: int, dados: UsuarioAlterar, sessao: SessaoDep, admin: AdminDep):
    u = sessao.get(Usuario, uid)
    if not u:
        raise HTTPException(404, "Usuário não encontrado.")
    if u.id == admin.id and (dados.ativo is False or (dados.papel and dados.papel != "admin")):
        raise HTTPException(409, "Você não pode desativar nem rebaixar o próprio usuário.")
    definir_contexto(sessao, admin.id, "Alteração de usuário pelo administrador")
    if dados.papel:
        u.papel = dados.papel
    if dados.ativo is not None:
        u.ativo = dados.ativo
    if dados.senha_nova:
        u.senha_hash = gerar_hash(dados.senha_nova)
    sessao.commit()
    return u


@api.post("/profissionais", response_model=ProfissionalSaida, status_code=201)
def criar_profissional(dados: ProfissionalEntrada, sessao: SessaoDep, _: EditorDep):
    p = Profissional(**dados.model_dump())
    sessao.add(p)
    sessao.commit()
    return p


@api.get("/profissionais", response_model=list[ProfissionalSaida])
def listar_profissionais(sessao: SessaoDep, _: UsuarioDep):
    return sessao.scalars(select(Profissional).order_by(Profissional.nome)).all()


def _aplicar(sessao, empresa: Empresa, dados: EmpresaEntrada):
    empresa.razao_social = dados.razao_social.strip()
    empresa.documento = dados.documento
    empresa.tipo_documento = tipo_documento(dados.documento)
    empresa.municipio = dados.municipio.strip()
    empresa.uf = dados.uf
    if not cnae.codigo_valido(sessao, dados.cnae_principal):
        raise HTTPException(422, f"CNAE {dados.cnae_principal} não existe na tabela oficial CNAE 2.3.")
    empresa.cnae_principal = dados.cnae_principal
    empresa.representantes = [Representante(nome=r.nome.strip(), cpf=r.cpf, ordem=i)
                              for i, r in enumerate(dados.representantes, start=1)]


@api.post("/empresas", response_model=EmpresaSaida, status_code=201)
def criar_empresa(dados: EmpresaEntrada, sessao: SessaoDep, _: EditorDep):
    definir_contexto(sessao, motivo=dados.motivo)
    e = Empresa()
    _aplicar(sessao, e, dados)
    sessao.add(e)
    try:
        sessao.commit()
    except IntegrityError:
        raise HTTPException(409, "Já existe empresa com este CNPJ/CPF.")
    return e


@api.put("/empresas/{empresa_id}", response_model=EmpresaSaida)
def alterar_empresa(empresa_id: int, dados: EmpresaEntrada, sessao: SessaoDep, _: EditorDep):
    e = sessao.get(Empresa, empresa_id)
    if not e:
        raise HTTPException(404, "Empresa não encontrada.")
    definir_contexto(sessao, motivo=dados.motivo)
    e.representantes.clear()
    sessao.flush()
    _aplicar(sessao, e, dados)
    sessao.commit()
    return e


@api.get("/empresas/{empresa_id}", response_model=EmpresaSaida)
def obter_empresa(empresa_id: int, sessao: SessaoDep, _: UsuarioDep):
    e = sessao.get(Empresa, empresa_id)
    if not e:
        raise HTTPException(404, "Empresa não encontrada.")
    return e


@api.get("/historico/{entidade}/{entidade_id}", response_model=list[HistoricoSaida])
def historico(entidade: str, entidade_id: str, sessao: SessaoDep, _: UsuarioDep):
    return sessao.scalars(select(HistoricoAlteracao)
                          .where(HistoricoAlteracao.entidade == entidade,
                                 HistoricoAlteracao.entidade_id == entidade_id)
                          .order_by(HistoricoAlteracao.id)).all()

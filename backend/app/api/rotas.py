from __future__ import annotations

import logging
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
from app.models import Empresa, EmpresaCnae, HistoricoAlteracao, Profissional, Representante, Usuario
from app.validacao.documentos import tipo_documento

_log = logging.getLogger("drp.login")
auth = APIRouter(prefix="/auth", tags=["autenticação"])
api = APIRouter(tags=["cadastros"])
EditorDep = Annotated[Usuario, Depends(exigir_papel("admin", "contador"))]
AdminDep = Annotated[Usuario, Depends(exigir_papel("admin"))]


@auth.post("/login", response_model=Token)
def login(request: Request, sessao: SessaoDep, form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    email = form.username.strip().lower()
    chaves = (f"email:{email}", f"ip:{request.client.host if request.client else '?'}")
    if tentativas.bloqueado(*chaves):
        _log.warning("Login bloqueado por excesso de tentativas: %s", email)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Muitas tentativas com senha errada. Aguarde 15 minutos e tente de novo.")
    u = sessao.scalar(select(Usuario).where(Usuario.email == email))
    if not u or not u.ativo or not conferir_senha(form.password, u.senha_hash):
        # A tela recebe sempre a mesma mensagem; o motivo real vai só para o log do servidor.
        motivo = "e-mail não cadastrado" if not u else "usuário inativo" if not u.ativo else "senha não confere"
        _log.warning("Login recusado para %s: %s", email, motivo)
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


def _conferir_cnaes(sessao, empresa: Empresa, dados: EmpresaEntrada) -> list[tuple[str, str]]:
    """Regras dos CNAEs da empresa. Devolve [(codigo, tipo)] na ordem: principal, secundários."""
    sec = dados.cnaes_secundarios
    if sec and not dados.cnae_principal:
        raise HTTPException(422, "Informe o CNAE principal antes dos secundários.")
    if dados.cnae_principal in sec:
        raise HTTPException(422, f"O CNAE {dados.cnae_principal} já é o principal; não repita como secundário.")
    repetidos = sorted({c for c in sec if sec.count(c) > 1})
    if repetidos:
        raise HTTPException(422, f"CNAE secundário repetido: {', '.join(repetidos)}.")
    ja_tinha = {c.codigo for c in empresa.cnaes}
    for c in ([dados.cnae_principal] if dados.cnae_principal else []) + sec:
        if not cnae.codigo_valido(sessao, c):
            raise HTTPException(422, f"CNAE {c} não existe na tabela oficial CNAE.")
        # Código que saiu da tabela oficial: a empresa pode mantê-lo, mas não incluí-lo de novo.
        if c not in ja_tinha and not cnae.codigo_valido(sessao, c, exigir_ativo=True):
            raise HTTPException(422, f"CNAE {c} foi desativado na última atualização da tabela oficial.")
    return ([(dados.cnae_principal, "principal")] if dados.cnae_principal else []) + [(c, "secundario") for c in sec]


def _aplicar(sessao, empresa: Empresa, dados: EmpresaEntrada):
    lista = _conferir_cnaes(sessao, empresa, dados)
    empresa.razao_social = dados.razao_social.strip()
    empresa.nome_fantasia = (dados.nome_fantasia or "").strip() or None
    empresa.documento = dados.documento
    empresa.tipo_documento = tipo_documento(dados.documento)
    empresa.municipio = dados.municipio.strip()
    empresa.uf = dados.uf
    empresa.observacoes = (dados.observacoes or "").strip() or None
    empresa.ativa = dados.ativa
    empresa.cnae_principal = dados.cnae_principal
    # Só mexe nas linhas que mudaram: o histórico registra exatamente o que entrou e o que saiu.
    atuais = {c.codigo: c for c in empresa.cnaes}
    novos = {cod for cod, _ in lista}
    for cod in set(atuais) - novos:
        empresa.cnaes.remove(atuais[cod])
    sessao.flush()
    for ordem, (cod, tipo) in enumerate(lista):
        linha = atuais.get(cod)
        if linha is None:
            empresa.cnaes.append(EmpresaCnae(codigo=cod, tipo=tipo, ordem=ordem))
        else:
            linha.tipo, linha.ordem = tipo, ordem
    empresa.cnaes.sort(key=lambda c: c.ordem)
    novos_reps = [(r.nome.strip(), r.cpf) for r in dados.representantes]
    if [(r.nome, r.cpf) for r in empresa.representantes] != novos_reps:   # só troca se mudou (histórico limpo)
        empresa.representantes.clear()
        sessao.flush()
        empresa.representantes = [Representante(nome=n, cpf=c, ordem=i) for i, (n, c) in enumerate(novos_reps, start=1)]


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
    if not dados.motivo or len(dados.motivo.strip()) < 3:
        raise HTTPException(422, "Informe o motivo da alteração (fica no histórico da empresa).")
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

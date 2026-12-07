"""Rotas da tabela CNAE e da biblioteca de justificativas (Etapa 5)."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app import biblioteca, cnae
from app.api.demonstrativos import (DemonstrativoSaida, EditorDep, RevisorDep, _obter, _saida, _transicao)
from app.api.deps import SessaoDep, UsuarioDep
from app.core.auditoria import definir_contexto
from app.demonstrativo import servico
from app.models import SECOES, CnaeSubclasse, ModeloJustificativa

rotas = APIRouter(tags=["biblioteca CNAE"])


class CnaeSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    codigo: str
    descricao: str
    classe: str
    classe_descricao: str | None
    grupo: str
    grupo_descricao: str | None
    divisao: str
    divisao_descricao: str | None
    secao: str
    secao_descricao: str | None


@rotas.get("/cnae", response_model=list[CnaeSaida])
def buscar_cnae(sessao: SessaoDep, _: UsuarioDep, q: str = "", limite: int = 20):
    """Busca por código (8690, 8690-9/01) ou palavras ("salão de beleza", "loja de roupas")."""
    return cnae.buscar(sessao, q, max(1, min(limite, 50)))


@rotas.get("/cnae/tabela")
def info_tabela(sessao: SessaoDep, _: UsuarioDep):
    total = sessao.scalar(select(func.count()).select_from(CnaeSubclasse))
    versao = sessao.scalar(select(CnaeSubclasse.versao_tabela).limit(1))
    return {"versao": versao, "subclasses": total, "arquivo": cnae.ARQUIVO.name,
            "sha256": cnae.ARQUIVO.with_name(cnae.ARQUIVO.name + ".sha256").read_text().strip()}


@rotas.get("/cnae/{codigo:path}", response_model=CnaeSaida)
def obter_cnae(codigo: str, sessao: SessaoDep, _: UsuarioDep):
    s = cnae.obter(sessao, codigo)
    if not s:
        raise HTTPException(404, "Subclasse CNAE não encontrada.")
    return s


# ---------------------------------------------------------------- modelos de justificativa

class ModeloEntrada(BaseModel):
    codigo_cnae: str = Field(description="0000-0/00 (subclasse), 0000-0 (classe), 00 (divisão) ou * (todos)")
    secao: str
    titulo: str = Field(min_length=3, max_length=120)
    texto: str = Field(min_length=1, max_length=2000)
    observacao: str | None = Field(default=None, max_length=1000)


class ModeloSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    codigo_cnae: str
    nivel: str = ""
    secao: str
    titulo: str | None
    texto: str
    observacao: str | None
    status: str
    versao: int
    autor_id: int | None
    aprovado_por: int | None
    aprovado_em: datetime | None
    lacunas: int = 0


def _modelo_saida(m: ModeloJustificativa) -> ModeloSaida:
    r = ModeloSaida.model_validate(m)
    r.nivel, r.lacunas = biblioteca.nivel(m.codigo_cnae), len(biblioteca.lacunas(m.texto))
    return r


def _modelo(sessao, mid: int) -> ModeloJustificativa:
    m = sessao.get(ModeloJustificativa, mid)
    if not m:
        raise HTTPException(404, "Modelo não encontrado.")
    return m


def _validar(sessao, dados: ModeloEntrada):
    try:
        biblioteca.validar_modelo(sessao, dados.codigo_cnae, dados.secao, dados.texto)
    except biblioteca.ModeloInvalido as e:
        raise HTTPException(422, str(e))


@rotas.get("/modelos", response_model=list[ModeloSaida])
def listar_modelos(sessao: SessaoDep, _: UsuarioDep, cnae_codigo: str | None = None, secao: str | None = None,
                   status: str | None = None):
    q = select(ModeloJustificativa)
    if cnae_codigo:
        q = q.where(ModeloJustificativa.codigo_cnae.in_(biblioteca.chaves(cnae_codigo)))
    if secao:
        q = q.where(ModeloJustificativa.secao == secao)
    if status:
        q = q.where(ModeloJustificativa.status == status)
    ordem = {s: i for i, s in enumerate(SECOES)}
    modelos = sorted(sessao.scalars(q), key=lambda m: (m.codigo_cnae != "*", m.codigo_cnae, ordem.get(m.secao, 9), m.id))
    return [_modelo_saida(m) for m in modelos]


@rotas.post("/modelos", response_model=ModeloSaida, status_code=201)
def criar_modelo(dados: ModeloEntrada, sessao: SessaoDep, u: EditorDep):
    _validar(sessao, dados)
    definir_contexto(sessao, u.id, "Novo modelo de justificativa")
    m = ModeloJustificativa(**dados.model_dump(), status="rascunho", versao=1, autor_id=u.id)
    sessao.add(m)
    sessao.commit()
    return _modelo_saida(m)


@rotas.put("/modelos/{mid}", response_model=ModeloSaida)
def alterar_modelo(mid: int, dados: ModeloEntrada, sessao: SessaoDep, u: EditorDep):
    """Alterar gera nova versão em rascunho; a versão anterior fica no histórico de alterações."""
    m = _modelo(sessao, mid)
    _validar(sessao, dados)
    definir_contexto(sessao, u.id, "Alteração de modelo de justificativa")
    biblioteca.alterar(m, **dados.model_dump())
    sessao.commit()
    return _modelo_saida(m)


@rotas.post("/modelos/{mid}/aprovar", response_model=ModeloSaida)
def aprovar_modelo(mid: int, sessao: SessaoDep, u: RevisorDep):
    m = _modelo(sessao, mid)
    definir_contexto(sessao, u.id, "Aprovação de modelo de justificativa")
    try:
        biblioteca.aprovar(m, u.id)
    except biblioteca.ModeloInvalido as e:
        raise HTTPException(409, str(e))
    sessao.commit()
    return _modelo_saida(m)


@rotas.post("/modelos/{mid}/arquivar", response_model=ModeloSaida)
def arquivar_modelo(mid: int, sessao: SessaoDep, u: RevisorDep):
    m = _modelo(sessao, mid)
    definir_contexto(sessao, u.id, "Modelo de justificativa arquivado")
    m.status = "arquivado"
    sessao.commit()
    return _modelo_saida(m)


# ---------------------------------------------------------------- uso no demonstrativo

class SugestaoSaida(BaseModel):
    modelo: ModeloSaida
    texto_preenchido: str
    lacunas: list[str]


@rotas.get("/demonstrativos/{demonstrativo_id}/modelos", response_model=list[SugestaoSaida])
def sugestoes(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep, secao: str | None = None):
    """Modelos aprovados para o CNAE do demonstrativo (ou da empresa), do mais específico ao geral."""
    d = _obter(sessao, demonstrativo_id)
    ctx = servico.contexto_biblioteca(sessao, d)
    saida = []
    for m in biblioteca.aplicaveis(sessao, ctx["cnae"] or None, secao):
        texto = biblioteca.preencher(m.texto, ctx)
        saida.append(SugestaoSaida(modelo=_modelo_saida(m), texto_preenchido=texto, lacunas=biblioteca.lacunas(texto)))
    return saida


@rotas.post("/demonstrativos/{demonstrativo_id}/textos/{secao}/usar-modelo/{mid}", response_model=DemonstrativoSaida)
def usar_modelo(demonstrativo_id: int, secao: str, mid: int, sessao: SessaoDep, u: EditorDep):
    d, m = _obter(sessao, demonstrativo_id), _modelo(sessao, mid)
    if m.secao != secao:
        raise HTTPException(422, "O modelo é de outra seção.")
    definir_contexto(sessao, u.id, f"Texto da biblioteca: modelo #{m.id} versão {m.versao}")
    _transicao(lambda: servico.usar_modelo(sessao, d, m))
    sessao.commit()
    return _saida(sessao, d)

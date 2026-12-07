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


# ---------------------------------------------------------------- textos com IA (Etapa 6)

class GerarIAEntrada(BaseModel):
    instrucoes: str | None = Field(default=None, max_length=1000,
                                   description="Orientação opcional (ex.: 'destacar a sazonalidade do verão')")


class GerarIASaida(BaseModel):
    demonstrativo: DemonstrativoSaida
    fatos_usados: list[str]
    lacunas: list[str]
    modelo: str


class UsoIASaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    secao: str
    modelo: str
    tokens: int | None
    usuario_id: int | None
    data_hora: datetime
    prompt_resumo: str
    resposta: str


@rotas.get("/ia/status")
def status_ia(_: UsuarioDep):
    from app import ia
    from app.config import config
    return {"habilitada": ia.habilitada(), "modelo": config().ia_modelo}


@rotas.post("/demonstrativos/{demonstrativo_id}/textos/{secao}/gerar-ia", response_model=GerarIASaida)
def gerar_ia(demonstrativo_id: int, secao: str, dados: GerarIAEntrada, sessao: SessaoDep, u: EditorDep):
    """Gera um RASCUNHO com IA. Sem dados pessoais no envio; fatos ausentes viram lacunas."""
    from app import ia
    d = _obter(sessao, demonstrativo_id)
    if secao not in SECOES:
        raise HTTPException(422, f"Seção desconhecida: {secao}")
    definir_contexto(sessao, u.id, f"Rascunho gerado por IA ({secao})")
    try:
        r = _transicao(lambda: servico.gerar_texto_ia(sessao, d, secao, dados.instrucoes, u.id))
    except ia.IAIndisponivel as e:
        raise HTTPException(503, str(e))
    except ia.IARecusou as e:
        raise HTTPException(422, str(e))
    sessao.commit()
    return GerarIASaida(demonstrativo=_saida(sessao, d), fatos_usados=r.fatos_usados, lacunas=r.lacunas, modelo=r.modelo)


@rotas.get("/demonstrativos/{demonstrativo_id}/uso-ia", response_model=list[UsoIASaida])
def historico_ia(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep):
    from app.models import UsoIA
    d = _obter(sessao, demonstrativo_id)
    ids = [v.id for v in d.versoes]
    return sessao.scalars(select(UsoIA).where(UsoIA.versao_id.in_(ids)).order_by(UsoIA.id.desc())).all()


# ---------------------------------------------------------------- histórico do demonstrativo (Etapa 7)

class HistoricoItem(BaseModel):
    data_hora: datetime
    usuario: str | None
    entidade: str
    entidade_id: str
    acao: str
    campo: str | None
    valor_anterior: str | None
    valor_novo: str | None
    motivo: str | None


FILHAS = ("item_produto", "receita_mensal", "texto_secao", "cenario_projecao", "documento_gerado")
CAMPOS_TECNICOS = {"id", "versao_id", "demonstrativo_id", "hash_conteudo", "caminho"}


@rotas.get("/demonstrativos/{demonstrativo_id}/historico", response_model=list[HistoricoItem])
def historico_demonstrativo(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep, limite: int = 500):
    """Histórico de tudo que compõe o demonstrativo, inclusive linhas já removidas."""
    from sqlalchemy import and_, or_
    from app.models import HistoricoAlteracao as H, Usuario
    d = _obter(sessao, demonstrativo_id)
    vids = [str(v.id) for v in d.versoes]
    filhas = sessao.execute(select(H.entidade, H.entidade_id).where(
        H.entidade.in_(FILHAS), H.campo == "versao_id", H.valor_novo.in_(vids)).distinct()).all()
    alvos = [and_(H.entidade == "demonstrativo", H.entidade_id == str(d.id)),
             and_(H.entidade == "demonstrativo_versao", H.entidade_id.in_(vids))]
    alvos += [and_(H.entidade == e, H.entidade_id == i) for e, i in filhas]
    linhas = sessao.scalars(select(H).where(or_(*alvos), H.campo.not_in(CAMPOS_TECNICOS))
                            .order_by(H.id.desc()).limit(max(1, min(limite, 2000)))).all()
    nomes = {u.id: u.nome for u in sessao.scalars(select(Usuario))}
    return [HistoricoItem(data_hora=h.data_hora, usuario=nomes.get(h.usuario_id), entidade=h.entidade,
                          entidade_id=h.entidade_id, acao=h.acao, campo=h.campo, valor_anterior=h.valor_anterior,
                          valor_novo=h.valor_novo, motivo=h.motivo) for h in linhas]

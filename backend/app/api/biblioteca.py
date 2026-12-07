"""Rotas da tabela CNAE e da biblioteca de justificativas (Etapa 5)."""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app import biblioteca, cnae
from app.cnae import atualizacao
from app.config import config
from app.api.demonstrativos import (DemonstrativoSaida, EditorDep, RevisorDep, _obter, _saida, _transicao)
from app.api.deps import SessaoDep, UsuarioDep
from app.api.rotas import AdminDep
from app.core.auditoria import definir_contexto
from app.demonstrativo import servico
from app.models import SECOES, CnaeAtualizacao, CnaeSubclasse, EmpresaCnae, ModeloJustificativa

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
    ativo: bool = True
    atividade_encontrada: str | None = None


class CnaeDetalhe(CnaeSaida):
    atividades: list[str] | None = None
    observacoes: list[str] | None = None
    versao_tabela: str
    empresas: int = 0


class AtualizacaoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    data_hora: datetime
    usuario_id: int | None
    origem: str
    nome_arquivo: str | None
    formato: str
    sha256: str
    versao_tabela: str
    modo: str
    total: int
    novos: int
    alterados: int
    desativados: int
    reativados: int
    enriquecidos: int
    motivo: str | None


class AplicarEntrada(BaseModel):
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    modo: str = Field(default="completa", pattern=r"^(completa|parcial)$")
    versao_tabela: str = Field(default="2.3", min_length=1, max_length=10)
    motivo: str = Field(min_length=5, max_length=500)


URL_IBGE = "https://servicodados.ibge.gov.br/api/v2/cnae/subclasses"


@rotas.get("/cnae", response_model=list[CnaeSaida])
def buscar_cnae(sessao: SessaoDep, _: UsuarioDep, q: str = "", limite: int = 20, secao: str | None = None,
                divisao: str | None = None, incluir_inativos: bool = False):
    """Busca por código (8690, 8690-9/01), descrição ou atividade ("salão de beleza", "loja de roupas"),
    com filtro opcional por seção (A-U) e divisão (2 dígitos)."""
    achados = cnae.buscar(sessao, q, max(1, min(limite, 100)), secao=secao, divisao=divisao,
                          incluir_inativos=incluir_inativos)
    saida = []
    for s in achados:
        r = CnaeSaida.model_validate(s)
        r.atividade_encontrada = cnae.atividade_encontrada(s, q)
        saida.append(r)
    return saida


@rotas.get("/cnae/tabela")
def info_tabela(sessao: SessaoDep, _: UsuarioDep):
    total = sessao.scalar(select(func.count()).select_from(CnaeSubclasse))
    ativas = sessao.scalar(select(func.count()).select_from(CnaeSubclasse).where(CnaeSubclasse.ativo.is_(True)))
    com_atividades = sessao.scalar(select(func.count()).select_from(CnaeSubclasse)
                                   .where(CnaeSubclasse.atividades.is_not(None)))
    versao = sessao.scalar(select(CnaeSubclasse.versao_tabela).limit(1))
    ultima = sessao.scalar(select(CnaeAtualizacao).order_by(CnaeAtualizacao.id.desc()).limit(1))
    return {"versao": versao, "subclasses": total, "ativas": ativas, "com_atividades": com_atividades,
            "arquivo": cnae.ARQUIVO.name,
            "sha256": cnae.ARQUIVO.with_name(cnae.ARQUIVO.name + ".sha256").read_text().strip(),
            "ultima_atualizacao": AtualizacaoSaida.model_validate(ultima) if ultima else None}


@rotas.get("/cnae/categorias")
def categorias_cnae(sessao: SessaoDep, _: UsuarioDep, nivel: str = "secao", pai: str | None = None):
    """Hierarquia oficial: seção > divisão > grupo > classe. `pai` = código do nível de cima."""
    try:
        return cnae.categorias(sessao, nivel, pai)
    except ValueError as e:
        raise HTTPException(422, str(e))


@rotas.get("/cnae/atualizacoes", response_model=list[AtualizacaoSaida])
def listar_atualizacoes(sessao: SessaoDep, _: UsuarioDep):
    return sessao.scalars(select(CnaeAtualizacao).order_by(CnaeAtualizacao.id.desc())).all()


@rotas.get("/cnae/atualizacoes/{aid}")
def detalhe_atualizacao(aid: int, sessao: SessaoDep, _: UsuarioDep):
    a = sessao.get(CnaeAtualizacao, aid)
    if not a:
        raise HTTPException(404, "Atualização não encontrada.")
    return {**AtualizacaoSaida.model_validate(a).model_dump(), "detalhe": a.detalhe}


def _pendentes() -> Path:
    pasta = Path(config().pasta_documentos) / "cnae_pendente"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _previa(sessao, nome: str, dados: bytes, modo: str, origem: str) -> dict:
    if len(dados) > 30 * 1024 * 1024:
        raise HTTPException(413, "Arquivo maior que 30 MB.")
    try:
        formato, registros = cnae.ler_arquivo(nome, dados)
        analise = atualizacao.analisar(sessao, registros, modo)
    except cnae.TabelaInvalida as e:
        raise HTTPException(422, str(e))
    sha = hashlib.sha256(dados).hexdigest()
    (_pendentes() / f"{sha}.bin").write_bytes(dados)
    (_pendentes() / f"{sha}.json").write_text(json.dumps({"nome": nome, "origem": origem}), encoding="utf-8")
    return {"sha256": sha, "nome_arquivo": nome, "formato": formato, "origem": origem, **analise.resumo()}


@rotas.post("/cnae/atualizacao/previa")
async def previa_atualizacao(sessao: SessaoDep, _: AdminDep, arquivo: UploadFile, modo: str = Form("completa")):
    """Fase 1: confere o arquivo oficial e mostra o que mudaria. Nada é gravado na tabela."""
    return _previa(sessao, arquivo.filename or "arquivo", await arquivo.read(), modo, "arquivo")


@rotas.post("/cnae/atualizacao/previa-ibge")
def previa_ibge(sessao: SessaoDep, _: AdminDep, modo: str = "completa"):
    """Baixa a tabela direto da API oficial do IBGE (exige acesso à internet no servidor)."""
    try:
        with urllib.request.urlopen(URL_IBGE, timeout=60) as r:
            dados = r.read()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Não foi possível baixar do IBGE ({type(e).__name__}). "
                                 "Baixe o arquivo em outro computador e envie pela opção de arquivo.")
    return _previa(sessao, "ibge_api_cnae_subclasses.json", dados, modo, "ibge_api")


@rotas.post("/cnae/atualizacao", response_model=AtualizacaoSaida)
def aplicar_atualizacao(dados: AplicarEntrada, sessao: SessaoDep, adm: AdminDep):
    """Fase 2: aplica o arquivo conferido na prévia (identificado pelo SHA-256)."""
    arq, meta = _pendentes() / f"{dados.sha256}.bin", _pendentes() / f"{dados.sha256}.json"
    if not arq.exists():
        raise HTTPException(404, "Prévia não encontrada. Envie o arquivo de novo.")
    conteudo, info = arq.read_bytes(), json.loads(meta.read_text(encoding="utf-8"))
    if hashlib.sha256(conteudo).hexdigest() != dados.sha256:
        raise HTTPException(409, "O arquivo da prévia foi alterado. Envie de novo.")
    try:
        formato, registros = cnae.ler_arquivo(info["nome"], conteudo)
        analise = atualizacao.analisar(sessao, registros, dados.modo)
    except cnae.TabelaInvalida as e:
        raise HTTPException(422, str(e))
    reg = atualizacao.aplicar(sessao, analise, origem=info["origem"], formato=formato, nome_arquivo=info["nome"],
                              sha256=dados.sha256, versao_tabela=dados.versao_tabela, usuario_id=adm.id,
                              motivo=dados.motivo)
    sessao.commit()
    arq.unlink(missing_ok=True)
    meta.unlink(missing_ok=True)
    return reg


@rotas.get("/cnae/{codigo:path}", response_model=CnaeDetalhe)
def obter_cnae(codigo: str, sessao: SessaoDep, _: UsuarioDep):
    s = cnae.obter(sessao, codigo)
    if not s:
        raise HTTPException(404, "Subclasse CNAE não encontrada.")
    r = CnaeDetalhe.model_validate(s)
    r.empresas = sessao.scalar(select(func.count()).select_from(EmpresaCnae).where(EmpresaCnae.codigo == codigo))
    return r


# ---------------------------------------------------------------- modelos de justificativa

class ModeloEntrada(BaseModel):
    codigo_cnae: str = Field(description="0000-0/00 (subclasse), 0000-0 (classe), 00 (divisão) ou * (todos)")
    secao: str
    titulo: str = Field(min_length=3, max_length=120)
    texto: str = Field(min_length=1, max_length=2000)
    observacao: str | None = Field(default=None, max_length=1000)
    nivel_texto: str = Field(default="tecnico", pattern=r"^(sintetico|tecnico|completo)$")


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
    nivel_texto: str = "tecnico"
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
                   status: str | None = None, nivel_texto: str | None = None):
    q = select(ModeloJustificativa)
    if nivel_texto:
        q = q.where(ModeloJustificativa.nivel_texto == nivel_texto)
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
def sugestoes(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep, secao: str | None = None,
              nivel_texto: str | None = None):
    """Modelos aprovados para o CNAE do demonstrativo (ou da empresa), do mais específico ao geral,
    já preenchidos com o cadastro e com os dados informados no questionário do campo."""
    d = _obter(sessao, demonstrativo_id)
    ctx = servico.contexto_biblioteca(sessao, d)
    saida = []
    for m in biblioteca.aplicaveis(sessao, ctx["cnae"] or None, secao):
        if nivel_texto and m.nivel_texto != nivel_texto:
            continue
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
    nivel: str = Field(default="tecnico", pattern=r"^(sintetico|tecnico|completo)$")


class GerarIASaida(BaseModel):
    demonstrativo: DemonstrativoSaida
    fatos_usados: list[str]
    lacunas: list[str]
    modelo: str
    nivel: str = "tecnico"
    verificacao: dict = {}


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
    nivel: str | None = None
    verificacao: dict | None = None


@rotas.get("/justificativas/questionarios")
def questionarios(_: UsuarioDep):
    """Campos de dados reais de cada seção e os níveis de texto disponíveis."""
    from app import justificativas
    return {"secoes": justificativas.QUESTIONARIOS,
            "niveis": {k: v["rotulo"] for k, v in justificativas.NIVEIS_TEXTO.items()}}


@rotas.put("/demonstrativos/{demonstrativo_id}/informacoes/{secao}", response_model=DemonstrativoSaida)
def salvar_informacoes(demonstrativo_id: int, secao: str, dados: dict, sessao: SessaoDep, u: EditorDep):
    """Grava os dados reais informados para um campo de justificativa (questionário)."""
    from app import justificativas
    d = _obter(sessao, demonstrativo_id)
    definir_contexto(sessao, u.id, f"Dados informados: {secao}")
    try:
        _transicao(lambda: servico.salvar_informacoes(d, secao, dados))
    except justificativas.InformacaoInvalida as e:
        raise HTTPException(422, str(e))
    sessao.commit()
    return _saida(sessao, d)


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
        r = _transicao(lambda: servico.gerar_texto_ia(sessao, d, secao, dados.instrucoes, u.id, dados.nivel))
    except ia.IAIndisponivel as e:
        raise HTTPException(503, str(e))
    except ia.IARecusou as e:
        raise HTTPException(422, str(e))
    sessao.commit()
    return GerarIASaida(demonstrativo=_saida(sessao, d), fatos_usados=r.fatos_usados, lacunas=r.lacunas, modelo=r.modelo,
                        nivel=dados.nivel, verificacao=r.verificacao)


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


FILHAS = ("item_produto", "receita_mensal", "texto_secao", "cenario_projecao", "documento_gerado", "informacao_secao",
         "premissa_cenario")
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

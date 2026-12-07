"""API do Módulo 1: Gerador do Demonstrativo."""
from __future__ import annotations

import tempfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.api.deps import SessaoDep, UsuarioDep, exigir_papel
from app.api.schemas import EmpresaSaida, ProfissionalSaida
from app.calculo.motor import ZERO, distribuir_uniforme
from app.core.auditoria import definir_contexto
from app.demonstrativo import servico
from app.excel.gerador import gerar
from app.models import SECOES, Demonstrativo, DocumentoGerado, Empresa, Profissional, Usuario
from app.validacao.demonstrativo import DemonstrativoInvalido

rotas = APIRouter(tags=["demonstrativos"])
EditorDep = Annotated[Usuario, Depends(exigir_papel("admin", "contador"))]
AprovadorDep = Annotated[Usuario, Depends(exigir_papel("admin", "contador", "revisor"))]

Valor = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)]


class ItemEntrada(BaseModel):
    nome: str = Field(min_length=1, max_length=200)
    quantidade_ano: Valor | None = None
    valor_unitario: Valor | None = None


class ConteudoEntrada(BaseModel):
    data_demonstrativo: date | None = None
    atividade: str | None = Field(default=None, max_length=300)
    cnae: str | None = Field(default=None, pattern=r"^\d{4}-\d/\d{2}$")
    itens: list[ItemEntrada] | None = Field(default=None, max_length=6)
    receitas_mensais: list[Valor | None] | None = Field(default=None, min_length=12, max_length=12)
    textos: dict[str, str] | None = None
    motivo_diferenca: str | None = None
    motivo: str | None = Field(default=None, description="Motivo da alteração, para o histórico")

    @field_validator("textos")
    @classmethod
    def _secoes(cls, v):
        if v and set(v) - set(SECOES):
            raise ValueError(f"Seções válidas: {', '.join(SECOES)}")
        return v


class CriarEntrada(BaseModel):
    empresa_id: int
    profissional_id: int | None = None


class ItemSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ordem: int
    nome: str
    quantidade_ano: Decimal | None
    valor_unitario: Decimal | None
    valor_total: Decimal | None


class TextoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    secao: str
    texto: str
    origem: str
    status: str
    aprovado_em: datetime | None


class DocumentoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tipo: str
    sha256: str
    versao_modelo_bnb: str
    gerado_em: datetime


class VersaoSaida(BaseModel):
    numero: int
    tipo: str
    data_demonstrativo: date | None
    atividade: str | None
    cnae: str | None
    itens: list[ItemSaida]
    receitas_mensais: list[Decimal | None]
    textos: dict[str, TextoSaida]
    total_produtos: Decimal
    total_meses: Decimal
    diferenca: Decimal
    motivo_diferenca: str | None
    hash_conteudo: str | None
    documentos: list[DocumentoSaida]


class Pend(BaseModel):
    nivel: str
    campo: str
    mensagem: str


class DemonstrativoSaida(BaseModel):
    id: int
    status: str
    empresa: EmpresaSaida
    profissional: ProfissionalSaida | None
    versao_atual: int
    versoes: list[dict]
    versao: VersaoSaida
    pendencias: list[Pend]


class Resumo(BaseModel):
    id: int
    status: str
    empresa: str
    documento: str
    versao_atual: int
    tipo: str
    total_meses: Decimal | None


def _saida(sessao, d: Demonstrativo) -> DemonstrativoSaida:
    v = servico.versao_atual(d)
    docs = sessao.scalars(select(DocumentoGerado).where(DocumentoGerado.versao_id == v.id)).all() if v.id else []
    tp, tm = v.total_produtos or ZERO, v.total_meses or ZERO
    return DemonstrativoSaida(
        id=d.id, status=d.status, empresa=EmpresaSaida.model_validate(d.empresa),
        profissional=ProfissionalSaida.model_validate(d.profissional) if d.profissional else None,
        versao_atual=d.versao_atual,
        versoes=[{"numero": x.numero, "tipo": x.tipo, "criado_em": x.criado_em} for x in d.versoes],
        versao=VersaoSaida(
            numero=v.numero, tipo=v.tipo, data_demonstrativo=v.data_demonstrativo, atividade=v.atividade,
            cnae=v.cnae, itens=[ItemSaida.model_validate(i) for i in v.itens],
            receitas_mensais=[r.receita_prevista for r in sorted(v.receitas, key=lambda r: r.mes)],
            textos={t.secao: TextoSaida.model_validate(t) for t in v.textos},
            total_produtos=tp, total_meses=tm, diferenca=tm - tp, motivo_diferenca=v.motivo_diferenca,
            hash_conteudo=v.hash_conteudo, documentos=[DocumentoSaida.model_validate(x) for x in docs]),
        pendencias=[Pend(**p.__dict__) for p in servico.pendencias(d)])


def _obter(sessao, demonstrativo_id: int) -> Demonstrativo:
    d = sessao.get(Demonstrativo, demonstrativo_id)
    if not d:
        raise HTTPException(404, "Demonstrativo não encontrado.")
    return d


def _transicao(fn):
    try:
        return fn()
    except servico.TransicaoInvalida as e:
        raise HTTPException(409, str(e))
    except DemonstrativoInvalido as e:
        raise HTTPException(422, [p.__dict__ for p in e.pendencias])


@rotas.get("/empresas", response_model=list[EmpresaSaida])
def listar_empresas(sessao: SessaoDep, _: UsuarioDep):
    return sessao.scalars(select(Empresa).order_by(Empresa.razao_social)).all()


@rotas.get("/demonstrativos", response_model=list[Resumo])
def listar(sessao: SessaoDep, _: UsuarioDep):
    saida = []
    for d in sessao.scalars(select(Demonstrativo).order_by(Demonstrativo.id.desc())).all():
        v = servico.versao_atual(d)
        saida.append(Resumo(id=d.id, status=d.status, empresa=d.empresa.razao_social, documento=d.empresa.documento,
                            versao_atual=d.versao_atual, tipo=v.tipo, total_meses=v.total_meses))
    return saida


@rotas.post("/demonstrativos", response_model=DemonstrativoSaida, status_code=201)
def criar(dados: CriarEntrada, sessao: SessaoDep, u: EditorDep):
    if not sessao.get(Empresa, dados.empresa_id):
        raise HTTPException(422, "Empresa não encontrada.")
    if dados.profissional_id and not sessao.get(Profissional, dados.profissional_id):
        raise HTTPException(422, "Profissional não encontrado.")
    d = servico.criar(sessao, dados.empresa_id, dados.profissional_id, u.id)
    sessao.commit()
    return _saida(sessao, d)


@rotas.get("/demonstrativos/{demonstrativo_id}", response_model=DemonstrativoSaida)
def obter(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep):
    return _saida(sessao, _obter(sessao, demonstrativo_id))


@rotas.put("/demonstrativos/{demonstrativo_id}/conteudo", response_model=DemonstrativoSaida)
def salvar(demonstrativo_id: int, dados: ConteudoEntrada, sessao: SessaoDep, _: EditorDep):
    d = _obter(sessao, demonstrativo_id)
    definir_contexto(sessao, motivo=dados.motivo)
    _transicao(lambda: servico.salvar_conteudo(d, dados.model_dump(exclude_unset=True, exclude={"motivo"})))
    sessao.commit()
    return _saida(sessao, d)


@rotas.put("/demonstrativos/{demonstrativo_id}/profissional/{profissional_id}", response_model=DemonstrativoSaida)
def definir_profissional(demonstrativo_id: int, profissional_id: int, sessao: SessaoDep, _: EditorDep):
    d = _obter(sessao, demonstrativo_id)
    _transicao(lambda: servico.exigir_editavel(d))
    if not sessao.get(Profissional, profissional_id):
        raise HTTPException(422, "Profissional não encontrado.")
    d.profissional_id = profissional_id
    sessao.commit()
    sessao.refresh(d)
    return _saida(sessao, d)


@rotas.post("/demonstrativos/{demonstrativo_id}/textos/{secao}/aprovar", response_model=DemonstrativoSaida)
def aprovar_texto(demonstrativo_id: int, secao: str, sessao: SessaoDep, u: AprovadorDep):
    d = _obter(sessao, demonstrativo_id)
    _transicao(lambda: servico.aprovar_texto(d, secao, u.id))
    sessao.commit()
    return _saida(sessao, d)


@rotas.post("/demonstrativos/{demonstrativo_id}/aprovar", response_model=DemonstrativoSaida)
def aprovar(demonstrativo_id: int, sessao: SessaoDep, _: AprovadorDep):
    d = _obter(sessao, demonstrativo_id)
    _transicao(lambda: servico.aprovar(d))
    sessao.commit()
    return _saida(sessao, d)


class MotivoEntrada(BaseModel):
    motivo: str = Field(min_length=3)


@rotas.post("/demonstrativos/{demonstrativo_id}/reabrir", response_model=DemonstrativoSaida)
def reabrir(demonstrativo_id: int, dados: MotivoEntrada, sessao: SessaoDep, _: EditorDep):
    d = _obter(sessao, demonstrativo_id)
    definir_contexto(sessao, motivo=dados.motivo)
    _transicao(lambda: servico.reabrir(d))
    sessao.commit()
    return _saida(sessao, d)


class EmitirEntrada(BaseModel):
    formatos: list[str] = Field(default=["xlsx", "pdf"])

    @field_validator("formatos")
    @classmethod
    def _f(cls, v):
        if not v or set(v) - {"xlsx", "pdf", "xls"}:
            raise ValueError("Formatos válidos: xlsx, pdf, xls.")
        return v


@rotas.post("/demonstrativos/{demonstrativo_id}/emitir", response_model=DemonstrativoSaida)
def emitir(demonstrativo_id: int, dados: EmitirEntrada, sessao: SessaoDep, u: EditorDep):
    d = _obter(sessao, demonstrativo_id)
    _transicao(lambda: servico.emitir(sessao, d, u.id, tuple(dados.formatos)))
    sessao.commit()
    return _saida(sessao, d)


@rotas.post("/demonstrativos/{demonstrativo_id}/retificar", response_model=DemonstrativoSaida)
def retificar(demonstrativo_id: int, dados: MotivoEntrada, sessao: SessaoDep, u: EditorDep):
    d = _obter(sessao, demonstrativo_id)
    definir_contexto(sessao, motivo=dados.motivo)
    _transicao(lambda: servico.retificar(d, u.id))
    sessao.commit()
    return _saida(sessao, d)


@rotas.get("/demonstrativos/{demonstrativo_id}/previa.pdf")
def previa(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep):
    """Prévia fiel do PDF, sem validar e sem registrar emissão."""
    d = _obter(sessao, demonstrativo_id)
    dados = servico.dados_para_documento(d)
    with tempfile.TemporaryDirectory() as tmp:
        r = gerar(dados, Path(tmp), nome="previa", formatos=("pdf",), validar_antes=False)
        conteudo = r.arquivos["pdf"].caminho.read_bytes()
    return Response(conteudo, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="previa_{d.id}.pdf"'})


@rotas.get("/documentos/{documento_id}")
def baixar(documento_id: int, sessao: SessaoDep, _: UsuarioDep):
    doc = sessao.get(DocumentoGerado, documento_id)
    if not doc or not Path(doc.caminho).exists():
        raise HTTPException(404, "Documento não encontrado.")
    tipos = {"pdf": "application/pdf", "xls": "application/vnd.ms-excel",
             "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    return FileResponse(doc.caminho, media_type=tipos[doc.tipo], filename=Path(doc.caminho).name,
                        headers={"X-SHA256": doc.sha256})


class DistribuirEntrada(BaseModel):
    total_anual: Valor


class PassoSaida(BaseModel):
    mes: int
    formula: str
    resultado: Decimal


class DistribuicaoSaida(BaseModel):
    receitas_mensais: list[Decimal]
    memoria: list[PassoSaida]


@rotas.post("/calculo/distribuir-uniforme", response_model=DistribuicaoSaida)
def distribuir(dados: DistribuirEntrada, _: UsuarioDep):
    meses, memoria = distribuir_uniforme(dados.total_anual)
    return DistribuicaoSaida(receitas_mensais=meses, memoria=[PassoSaida(**m.__dict__) for m in memoria])

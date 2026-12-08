"""API do Módulo 1: Gerador do Demonstrativo."""
from __future__ import annotations

import tempfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, func, or_, select

from app import biblioteca, cnae
from app.api.deps import SessaoDep, UsuarioDep, exigir_papel
from app.api.schemas import EmpresaSaida, ProfissionalSaida
from app.calculo import cenarios as cen
from app.calculo import projecao as proj
from app.calculo.motor import ZERO, distribuir_uniforme
from app.core.auditoria import definir_contexto
from app.demonstrativo import servico
from app.excel import conferencia, institucional
from app.excel.gerador import gerar
from app.excel.mapa import carregar_mapa
from app.models import (SECOES, Demonstrativo, DocumentoGerado, Empresa, EmpresaCnae, HistoricoAlteracao, Profissional,
                        SazonalidadeCnae, Usuario)
from app.validacao.demonstrativo import DemonstrativoInvalido

rotas = APIRouter(tags=["demonstrativos"])
EditorDep = Annotated[Usuario, Depends(exigir_papel("admin", "contador"))]
AprovadorDep = Annotated[Usuario, Depends(exigir_papel("admin", "contador", "revisor"))]
# Fatores de sazonalidade alteram valores financeiros: quem aprova é admin ou revisor, não quem digita.
RevisorDep = Annotated[Usuario, Depends(exigir_papel("admin", "revisor"))]
AdminDep = Annotated[Usuario, Depends(exigir_papel("admin"))]

Valor = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)]


class ItemEntrada(BaseModel):
    nome: str = Field(min_length=1, max_length=200)
    quantidade_ano: Valor | None = None
    valor_unitario: Valor | None = None
    capacidade_mensal: Valor | None = Field(default=None, description="Quantidade máxima que a empresa consegue "
                                                                       "vender/produzir por mês (opcional)")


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
    capacidade_mensal: Decimal | None = None


class TextoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    secao: str
    texto: str
    origem: str
    status: str
    aprovado_em: datetime | None
    nivel: str | None = None


class DocumentoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tipo: str
    sha256: str
    versao_modelo_bnb: str
    gerado_em: datetime
    conferencia_ok: bool | None = None
    verificacoes: int | None = None

    @classmethod
    def de(cls, x) -> "DocumentoSaida":
        c = x.conferencia or {}
        return cls(id=x.id, tipo=x.tipo, sha256=x.sha256, versao_modelo_bnb=x.versao_modelo_bnb, gerado_em=x.gerado_em,
                   conferencia_ok=c.get("ok"), verificacoes=c.get("total"))


class VersaoSaida(BaseModel):
    numero: int
    tipo: str
    data_demonstrativo: date | None
    atividade: str | None
    cnae: str | None
    itens: list[ItemSaida]
    receitas_mensais: list[Decimal | None]
    textos: dict[str, TextoSaida]
    informacoes: dict[str, dict] = {}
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
            informacoes=servico.informacoes(v),
            total_produtos=tp, total_meses=tm, diferenca=tm - tp, motivo_diferenca=v.motivo_diferenca,
            hash_conteudo=v.hash_conteudo, documentos=[DocumentoSaida.de(x) for x in docs]),
        pendencias=[Pend(**p.__dict__) for p in servico.pendencias(d)])


def _obter(sessao, demonstrativo_id: int) -> Demonstrativo:
    d = sessao.get(Demonstrativo, demonstrativo_id)
    if not d:
        raise HTTPException(404, "Demonstrativo não encontrado.")
    return d


def _transicao(fn):
    try:
        return fn()
    except (servico.TransicaoInvalida, institucional.ConteudoInstitucionalAlterado) as e:
        raise HTTPException(409, str(e))
    except conferencia.ArquivoReprovado as e:
        raise HTTPException(422, {"mensagem": str(e), "conferencia": e.conferencia.resumo()})
    except DemonstrativoInvalido as e:
        raise HTTPException(422, [p.__dict__ for p in e.pendencias])


@rotas.get("/empresas", response_model=list[EmpresaSaida])
def listar_empresas(sessao: SessaoDep, _: UsuarioDep, q: str = "", cnae_codigo: str = Query("", alias="cnae"),
                    incluir_inativas: bool = True):
    """Pesquisa de empresas por razão social, nome fantasia ou CNPJ/CPF (`q`) e por CNAE principal ou
    secundário (`cnae`: código completo ou começo dele, como 47 ou 4781)."""
    consulta = select(Empresa).order_by(Empresa.razao_social)
    if not incluir_inativas:
        consulta = consulta.where(Empresa.ativa.is_(True))
    termo = q.strip()
    if termo:
        digitos = "".join(ch for ch in termo if ch.isdigit())
        filtros = [Empresa.razao_social.ilike(f"%{termo}%"), Empresa.nome_fantasia.ilike(f"%{termo}%")]
        if digitos:
            filtros.append(func.replace(func.replace(func.replace(Empresa.documento, ".", ""), "-", ""), "/", "")
                           .like(f"%{digitos}%"))
        consulta = consulta.where(or_(*filtros))
    codigo = "".join(ch for ch in cnae_codigo if ch.isdigit())
    if codigo:
        sub = select(EmpresaCnae.empresa_id).where(
            func.replace(func.replace(EmpresaCnae.codigo, "-", ""), "/", "").like(f"{codigo}%"))
        consulta = consulta.where(Empresa.id.in_(sub))
    return sessao.scalars(consulta).unique().all()


@rotas.get("/empresas/{empresa_id}/historico")
def historico_empresa(empresa_id: int, sessao: SessaoDep, _: UsuarioDep):
    """Histórico do cadastro: a própria empresa, seus CNAEs e representantes, com usuário, data e motivo."""
    if not sessao.get(Empresa, empresa_id):
        raise HTTPException(404, "Empresa não encontrada.")
    filhos = {}
    for entidade in ("empresa_cnae", "representante"):
        ids = sessao.scalars(select(HistoricoAlteracao.entidade_id).where(
            HistoricoAlteracao.entidade == entidade, HistoricoAlteracao.campo == "empresa_id",
            or_(HistoricoAlteracao.valor_novo == str(empresa_id), HistoricoAlteracao.valor_anterior == str(empresa_id))))
        filhos[entidade] = set(ids)
    conds = [and_(HistoricoAlteracao.entidade == "empresa", HistoricoAlteracao.entidade_id == str(empresa_id))]
    conds += [and_(HistoricoAlteracao.entidade == ent, HistoricoAlteracao.entidade_id.in_(ids))
              for ent, ids in filhos.items() if ids]
    regs = sessao.scalars(select(HistoricoAlteracao).where(or_(*conds)).order_by(HistoricoAlteracao.id)).all()
    nomes = {u.id: u.nome for u in sessao.scalars(select(Usuario))}
    return [{"entidade": h.entidade, "acao": h.acao, "campo": h.campo, "valor_anterior": h.valor_anterior,
             "valor_novo": h.valor_novo, "usuario": nomes.get(h.usuario_id), "motivo": h.motivo,
             "data_hora": h.data_hora} for h in regs if h.campo not in ("id", "empresa_id", "ordem", "criado_em", "atualizado_em")]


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
    if not cnae.codigo_valido(sessao, dados.cnae):
        raise HTTPException(422, f"CNAE {dados.cnae} não existe na tabela oficial CNAE 2.3.")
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
        r = _transicao(lambda: gerar(dados, Path(tmp), nome="previa", formatos=("pdf",), validar_antes=False,
                                     autorizadas=servico.autorizacoes_modelo(sessao),
                                     propriedades=servico.propriedades_arquivo(servico.composicao(sessao, d))))
        conteudo = r.arquivos["pdf"].caminho.read_bytes()
    return Response(conteudo, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="previa_{d.id}.pdf"'})


@rotas.post("/demonstrativos/{demonstrativo_id}/previa")
def gerar_previa(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep) -> dict:
    """Prévia antes da emissão: Excel, PDF e imagem da página, já reabertos e conferidos."""
    d = _obter(sessao, demonstrativo_id)
    return _transicao(lambda: servico.gerar_previa(sessao, d))


TIPOS_ARQUIVO = {"pdf": "application/pdf", "xls": "application/vnd.ms-excel", "png": "image/png", "zip": "application/zip",
                 "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


@rotas.get("/demonstrativos/{demonstrativo_id}/previa/{tipo}")
def arquivo_previa(demonstrativo_id: int, tipo: str, sessao: SessaoDep, _: UsuarioDep):
    d = _obter(sessao, demonstrativo_id)
    if tipo not in ("pdf", "xlsx", "png"):
        raise HTTPException(404, "Tipo de prévia desconhecido.")
    caminho = servico.pasta_previa(d) / f"previa.{tipo}"
    if not caminho.exists():
        raise HTTPException(404, "Gere a prévia primeiro.")
    v = servico.versao_atual(d)
    return FileResponse(caminho, media_type=TIPOS_ARQUIVO[tipo],
                        filename=f"PREVIA_demonstrativo_{d.id}_v{v.numero}_{v.tipo}.{tipo}",
                        headers={"Cache-Control": "no-store"})


class DocumentoVersaoSaida(DocumentoSaida):
    versao: int
    versao_tipo: str
    tamanho: int | None = None


@rotas.get("/demonstrativos/{demonstrativo_id}/documentos", response_model=list[DocumentoVersaoSaida])
def documentos_todas_versoes(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep):
    """Arquivos emitidos de todas as versões (original e retificadoras), mais recentes primeiro."""
    d = _obter(sessao, demonstrativo_id)
    versoes = {v.id: v for v in d.versoes}
    docs = sessao.scalars(select(DocumentoGerado).where(DocumentoGerado.versao_id.in_(versoes))
                          .order_by(DocumentoGerado.id.desc())).all()
    return [DocumentoVersaoSaida(**DocumentoSaida.de(x).model_dump(), versao=versoes[x.versao_id].numero,
                                 versao_tipo=versoes[x.versao_id].tipo,
                                 tamanho=Path(x.caminho).stat().st_size if Path(x.caminho).exists() else None)
            for x in docs]


@rotas.get("/documentos/{documento_id}/conferencia")
def conferencia_documento(documento_id: int, sessao: SessaoDep, _: UsuarioDep) -> dict:
    doc = sessao.get(DocumentoGerado, documento_id)
    if not doc:
        raise HTTPException(404, "Documento não encontrado.")
    return doc.conferencia or {}


@rotas.get("/demonstrativos/{demonstrativo_id}/versoes/{numero}/pacote.zip")
def pacote(demonstrativo_id: int, numero: int, sessao: SessaoDep, _: UsuarioDep):
    """Todos os arquivos emitidos de uma versão + composição, conferência e códigos SHA-256."""
    import io
    import json
    import zipfile
    d = _obter(sessao, demonstrativo_id)
    v = next((x for x in d.versoes if x.numero == numero), None)
    if v is None:
        raise HTTPException(404, "Versão não encontrada.")
    docs = sessao.scalars(select(DocumentoGerado).where(DocumentoGerado.versao_id == v.id)).all()
    if not docs:
        raise HTTPException(404, "Esta versão ainda não foi emitida.")
    buf = io.BytesIO()
    leia = [f"Demonstrativo de Receitas Projetadas nº {d.id}, versão {v.numero} ({v.tipo})",
            f"Modelo BNB {docs[0].versao_modelo_bnb}. Emitido em {docs[0].gerado_em:%d/%m/%Y %H:%M} (UTC).", "",
            "Arquivos e SHA-256 (confira com: sha256sum <arquivo>):"]
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for x in docs:
            caminho = Path(x.caminho)
            if not caminho.exists():
                raise HTTPException(410, f"Arquivo {caminho.name} não está mais no servidor.")
            z.write(caminho, caminho.name)
            c = x.conferencia or {}
            leia.append(f"  {x.sha256}  {caminho.name}  (conferência: {c.get('aprovadas', '?')}/{c.get('total', '?')})")
        z.writestr("composicao.json", json.dumps(docs[0].composicao or {}, ensure_ascii=False, indent=1, default=str))
        z.writestr("conferencia.json", json.dumps({x.tipo: x.conferencia for x in docs}, ensure_ascii=False, indent=1))
        z.writestr("LEIA-ME.txt", "\n".join(leia) + "\n")
    nome = f"demonstrativo_{d.id}_v{v.numero}_{v.tipo}.zip"
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@rotas.get("/demonstrativos/{demonstrativo_id}/composicao")
def composicao(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep) -> dict:
    """De onde vem cada parte do documento (cadastro, CNAE, produtos, projeção/cenário, justificativas
    por nível, conteúdo institucional). É o que fica gravado em cada emissão."""
    d = _obter(sessao, demonstrativo_id)
    comp = servico.composicao(sessao, d)
    comp["modelo"].update(_situacao_modelo(sessao, resumida=True))
    return comp


@rotas.get("/documentos/{documento_id}/composicao")
def composicao_emitida(documento_id: int, sessao: SessaoDep, _: UsuarioDep) -> dict:
    doc = sessao.get(DocumentoGerado, documento_id)
    if not doc:
        raise HTTPException(404, "Documento não encontrado.")
    return doc.composicao or {}


def _situacao_modelo(sessao, resumida: bool = False) -> dict:
    from app.models import AutorizacaoModelo
    mapa = carregar_mapa()
    ref = mapa.dados["impressao_digital_institucional"]
    atual_ass, atual = institucional.do_modelo(mapa)
    autorizacoes = sessao.scalars(select(AutorizacaoModelo).order_by(AutorizacaoModelo.id.desc())).all()
    autorizada = atual == ref or atual in {a.impressao_digital for a in autorizacoes}
    saida = {"versao": mapa.dados["versao_modelo"], "impressao_referencia": ref, "impressao_atual": atual,
             "integro": atual == ref, "autorizado": autorizada}
    if resumida:
        return saida
    saida["diferencas"] = institucional.diferencas(institucional.referencia(mapa), atual_ass, limite=200)
    nomes = {x.id: x.nome for x in sessao.scalars(select(Usuario))}
    saida.update({
        "textos": institucional.textos_institucionais(mapa),
        "correcoes": mapa.dados["correcoes_aplicadas"], "formatos": mapa.dados.get("formatos_autorizados", []),
        "removidos": mapa.dados["removidos_na_conversao"],
        "autorizacoes": [{"impressao_digital": a.impressao_digital, "motivo": a.motivo, "autorizado_por": nomes.get(a.autorizado_por),
                          "autorizado_em": a.autorizado_em, "diferencas": a.diferencas} for a in autorizacoes]})
    return saida


@rotas.get("/modelo-bnb")
def modelo_bnb(sessao: SessaoDep, _: UsuarioDep) -> dict:
    """Situação do conteúdo institucional do modelo: íntegro, alterado e autorizado, ou bloqueado."""
    return _situacao_modelo(sessao)


class AutorizarEntrada(BaseModel):
    motivo: str = Field(min_length=10, max_length=2000)


@rotas.post("/modelo-bnb/autorizar")
def autorizar_modelo(dados: AutorizarEntrada, sessao: SessaoDep, u: AdminDep) -> dict:
    """Administrador autoriza o conteúdo institucional atual do modelo (ex.: nova versão do BNB)."""
    from app.models import AutorizacaoModelo
    sit = _situacao_modelo(sessao, resumida=True)
    if sit["autorizado"]:
        raise HTTPException(409, "O conteúdo institucional atual já está autorizado; nada a autorizar.")
    mapa = carregar_mapa()
    atual_ass, _ = institucional.do_modelo(mapa)
    dif = institucional.diferencas(institucional.referencia(mapa), atual_ass, limite=200)
    sessao.add(AutorizacaoModelo(versao_modelo=mapa.dados["versao_modelo"], impressao_digital=sit["impressao_atual"],
                                 motivo=dados.motivo, diferencas=dif, autorizado_por=u.id))
    sessao.commit()
    return _situacao_modelo(sessao)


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


# ---------------------------------------------------------------- Projetor de 12 meses (Etapa 4)

Percentual = Annotated[Decimal, Field(max_digits=9, decimal_places=4)]


METODOS_ACEITOS = "^(uniforme|rampa|crescimento|sazonal|manual|personalizada|constante|progressiva|implantacao_gradual)$"
CAMPOS_METODO = {"rampa": ("percentual_inicial", "meses_ate_estabilizar"), "crescimento": ("taxa_mensal",),
                 "sazonal": ("sazonalidade_id",), "manual": ("valores",), "personalizada": ("percentuais",)}


class ProjecaoEntrada(BaseModel):
    metodo: str = Field(pattern=METODOS_ACEITOS, description="constante, progressiva, implantacao_gradual, sazonal, "
                                                             "personalizada (ou os códigos antigos)")
    total_anual: Valor | None = Field(default=None, description="Vazio = total de produtos do demonstrativo")
    percentual_inicial: Percentual | None = None
    meses_ate_estabilizar: int | None = Field(default=None, ge=1, le=12)
    taxa_mensal: Percentual | None = None
    sazonalidade_id: int | None = None
    valores: list[Valor] | None = Field(default=None, min_length=12, max_length=12)
    percentuais: list[Percentual] | None = Field(default=None, min_length=12, max_length=12,
                                                 description="Personalizada: participação de cada mês (% ou pesos)")
    mes_inicial: date | None = Field(default=None, description="Mês/ano do 1º mês da projeção (opcional)")

    @property
    def codigo(self) -> str:
        return proj.SINONIMOS.get(self.metodo, self.metodo)

    def parametros(self) -> dict:
        return _parametros(self, self.codigo)


def _parametros(obj, metodo: str) -> dict:
    saida = {}
    for c in CAMPOS_METODO.get(metodo, ()):
        v = getattr(obj, c, None)
        if v is None:
            continue
        saida[c] = [format(x, "f") for x in v] if isinstance(v, list) else (format(v, "f") if isinstance(v, Decimal) else v)
    return saida


class IndicadoresSaida(BaseModel):
    acumulado: list[Decimal]
    participacao: list[Decimal | None]
    total_anual: Decimal
    media_mensal: Decimal
    maior_mes: int
    maior_valor: Decimal
    menor_mes: int
    menor_valor: Decimal
    amplitude: Decimal
    desvio_padrao: Decimal
    coeficiente_variacao: Decimal | None
    primeiro_semestre: Decimal
    segundo_semestre: Decimal
    pct_primeiro_semestre: Decimal | None
    pct_segundo_semestre: Decimal | None
    mes_metade: int | None
    variacao_mes1_mes12: Decimal | None
    meses_sem_receita: list[int]
    memoria: list[str]


def _ind(receitas) -> IndicadoresSaida:
    i = cen.indicadores(receitas)
    return IndicadoresSaida(**{k: getattr(i, k) for k in IndicadoresSaida.model_fields})


class ProjecaoSaida(BaseModel):
    metodo: str
    nome_metodo: str = ""
    descricao: str
    total_anual: Decimal
    pesos: list[Decimal]
    receitas_mensais: list[Decimal]
    memoria: list[PassoSaida]
    parametros: dict = {}
    mes_inicial: date | None = None
    cenario: str | None = None
    indicadores: IndicadoresSaida | None = None


def _projetar(sessao, dados: ProjecaoEntrada, total):
    if dados.codigo != "manual" and total is None:
        raise HTTPException(422, "Informe o total anual.")
    try:
        p = servico.calcular_projecao(sessao, dados.codigo, dados.parametros(), total)
    except (servico.proj.ParametroInvalido, ValueError, TypeError) as e:
        raise HTTPException(422, str(e))
    return _saida_projecao(p, dados.parametros(), dados.mes_inicial), p


def _saida_projecao(p, parametros, mes_inicial=None, cenario=None) -> ProjecaoSaida:
    return ProjecaoSaida(metodo=p.metodo, nome_metodo=proj.NOMES.get(p.metodo, p.metodo), descricao=p.descricao,
                         total_anual=p.total, pesos=p.pesos, receitas_mensais=p.receitas,
                         memoria=[PassoSaida(**m.__dict__) for m in p.memoria], parametros=parametros,
                         mes_inicial=mes_inicial, cenario=cenario, indicadores=_ind(p.receitas))


@rotas.post("/calculo/projetar", response_model=ProjecaoSaida)
def simular(dados: ProjecaoEntrada, sessao: SessaoDep, _: UsuarioDep):
    """Simula um método sem gravar nada."""
    return _projetar(sessao, dados, dados.total_anual)[0]


@rotas.post("/demonstrativos/{demonstrativo_id}/projecao", response_model=DemonstrativoSaida)
def aplicar_projecao(demonstrativo_id: int, dados: ProjecaoEntrada, sessao: SessaoDep, u: EditorDep):
    """Aplica a projeção nos 12 meses do rascunho e grava cenário + memória de cálculo."""
    d = _obter(sessao, demonstrativo_id)
    v = servico.versao_atual(d)
    total = dados.total_anual if dados.total_anual is not None else v.total_produtos
    _, p = _projetar(sessao, dados, total)
    definir_contexto(sessao, u.id, f"Projeção aplicada: {p.metodo}")
    _transicao(lambda: servico.aplicar_projecao(d, p, dados.parametros(), dados.mes_inicial))
    sessao.commit()
    sessao.refresh(d)
    return _saida(sessao, d)


@rotas.get("/demonstrativos/{demonstrativo_id}/projecao", response_model=ProjecaoSaida | None)
def consultar_projecao(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep):
    v = servico.versao_atual(_obter(sessao, demonstrativo_id))
    if not v.cenarios:
        return None
    c = v.cenarios[0]
    prm = {k: x for k, x in c.parametros.items() if k not in ("total_anual", "descricao")}
    receitas = [m.resultado for m in c.memoria]
    return ProjecaoSaida(metodo=c.metodo, nome_metodo=proj.NOMES.get(c.metodo, c.metodo),
                         descricao=c.parametros.get("descricao", ""),
                         total_anual=Decimal(c.parametros.get("total_anual", "0")),
                         pesos=[Decimal(m.entradas.get("peso", "0")) for m in c.memoria],
                         receitas_mensais=receitas,
                         memoria=[PassoSaida(mes=m.mes, formula=m.formula, resultado=m.resultado) for m in c.memoria],
                         parametros=prm, mes_inicial=c.mes_inicial, cenario=c.cenario,
                         indicadores=_ind(receitas) if len(receitas) == 12 else None)


# ---------------------------------------------------------------- Cenários (Etapa 3)

class PremissaEntrada(BaseModel):
    variacao_quantidade: Percentual = Field(default=Decimal(0), gt=-100, le=500)
    variacao_preco: Percentual = Field(default=Decimal(0), gt=-100, le=500)
    metodo: str | None = Field(default=None, pattern=METODOS_ACEITOS,
                               description="Vazio = mesmo método da projeção do demonstrativo")
    percentual_inicial: Percentual | None = None
    meses_ate_estabilizar: int | None = Field(default=None, ge=1, le=12)
    taxa_mensal: Percentual | None = None
    sazonalidade_id: int | None = None
    percentuais: list[Percentual] | None = Field(default=None, min_length=12, max_length=12)
    justificativa: str | None = Field(default=None, max_length=2000)
    motivo: str | None = None


class CapacidadeSaida(BaseModel):
    nome: str
    capacidade_mensal: Decimal
    quantidade_ano: Decimal
    quantidades: list[Decimal]
    utilizacao: list[Decimal]
    meses_acima: list[int]
    maior_utilizacao: Decimal
    memoria: list[str]


class CenarioSaida(BaseModel):
    nome: str
    rotulo: str
    premissas: dict
    itens: list[dict]
    total_anual: Decimal
    memoria_premissas: list[str]
    projecao: ProjecaoSaida
    capacidade: list[CapacidadeSaida]
    avisos: list[dict]
    confere_com_produtos: bool


class CenariosSaida(BaseModel):
    total_produtos: Decimal
    metodo_base: str
    nome_metodo_base: str
    cenario_aplicado: str | None
    cenarios: list[CenarioSaida]


def _cenarios(sessao, d) -> CenariosSaida:
    v = servico.versao_atual(d)
    try:
        lista = servico.calcular_cenarios(sessao, d)
    except (servico.proj.ParametroInvalido, ValueError, TypeError) as e:
        raise HTTPException(422, str(e))
    base, _ = servico.metodo_base(v)
    tp = v.total_produtos or ZERO
    saida = []
    for r in lista:
        rc = r["cenario"]
        saida.append(CenarioSaida(
            nome=r["nome"], rotulo=cen.NOMES_CENARIO[r["nome"]], premissas=r["premissas"], itens=rc.itens,
            total_anual=rc.total, memoria_premissas=rc.memoria,
            projecao=_saida_projecao(r["projecao"], r["parametros"], cenario=r["nome"]),
            capacidade=[CapacidadeSaida(**c.__dict__) for c in r["capacidade"]], avisos=r["avisos"],
            confere_com_produtos=rc.total == tp))
    aplicado = v.cenarios[0].cenario if v.cenarios else None
    return CenariosSaida(total_produtos=tp, metodo_base=base, nome_metodo_base=proj.NOMES.get(base, base),
                         cenario_aplicado=aplicado, cenarios=saida)


@rotas.get("/demonstrativos/{demonstrativo_id}/cenarios", response_model=CenariosSaida)
def consultar_cenarios(demonstrativo_id: int, sessao: SessaoDep, _: UsuarioDep):
    """Conservador, realista e otimista sobre os produtos atuais: totais, meses, indicadores e capacidade."""
    return _cenarios(sessao, _obter(sessao, demonstrativo_id))


@rotas.put("/demonstrativos/{demonstrativo_id}/cenarios/{nome}", response_model=CenariosSaida)
def salvar_premissas(demonstrativo_id: int, nome: str, dados: PremissaEntrada, sessao: SessaoDep, u: EditorDep):
    if nome not in cen.CENARIOS:
        raise HTTPException(404, "Cenário desconhecido. Use conservador, realista ou otimista.")
    d = _obter(sessao, demonstrativo_id)
    metodo = proj.SINONIMOS.get(dados.metodo, dados.metodo) if dados.metodo else None
    entrada = {"variacao_quantidade": dados.variacao_quantidade, "variacao_preco": dados.variacao_preco,
               "metodo": metodo, "parametros": _parametros(dados, metodo) if metodo else {},
               "justificativa": dados.justificativa}
    definir_contexto(sessao, u.id, dados.motivo or f"Premissas do cenário {nome}")
    try:
        _transicao(lambda: servico.salvar_premissa(d, nome, entrada))
        sessao.flush()
        saida = _cenarios(sessao, d)        # valida o método antes de gravar
    except servico.proj.ParametroInvalido as e:
        sessao.rollback()
        raise HTTPException(422, str(e))
    except HTTPException:
        sessao.rollback()
        raise
    sessao.commit()
    return saida


class AplicarCenarioEntrada(BaseModel):
    mes_inicial: date | None = None


@rotas.post("/demonstrativos/{demonstrativo_id}/cenarios/{nome}/aplicar", response_model=DemonstrativoSaida)
def aplicar_cenario(demonstrativo_id: int, nome: str, dados: AplicarCenarioEntrada, sessao: SessaoDep, u: EditorDep):
    """Grava nos 12 meses a curva do cenário (só se o total do cenário for o faturamento dos produtos)."""
    if nome not in cen.CENARIOS:
        raise HTTPException(404, "Cenário desconhecido.")
    d = _obter(sessao, demonstrativo_id)
    definir_contexto(sessao, u.id, f"Projeção aplicada do cenário {nome}")
    try:
        _transicao(lambda: servico.aplicar_cenario(sessao, d, nome, dados.mes_inicial))
    except (servico.proj.ParametroInvalido, ValueError) as e:
        raise HTTPException(422, str(e))
    sessao.commit()
    sessao.refresh(d)
    return _saida(sessao, d)


# ---------------------------------------------------------------- Perfis de sazonalidade por CNAE

Fator = Annotated[Decimal, Field(gt=0, le=100, max_digits=9, decimal_places=4)]


class SazonalidadeEntrada(BaseModel):
    codigo_cnae: str = Field(pattern=r"^\d{4}-\d/\d{2}$")
    fatores: list[Fator] = Field(min_length=12, max_length=12)
    fonte: str = Field(min_length=10, max_length=1000,
                       description="Origem dos fatores (ex.: histórico de faturamento 2023-2025 da empresa, estudo setorial)")


class SazonalidadeSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    codigo_cnae: str
    fatores: list[Decimal]
    fonte: str
    aprovado_por: int | None
    aprovado: bool = False


def _exigir_cnae(sessao, codigo):
    if not cnae.codigo_valido(sessao, codigo):
        raise HTTPException(422, f"CNAE {codigo} não existe na tabela oficial CNAE 2.3.")


def _perfil(sessao, sid: int) -> SazonalidadeCnae:
    s = sessao.get(SazonalidadeCnae, sid)
    if not s:
        raise HTTPException(404, "Perfil de sazonalidade não encontrado.")
    return s


def _saz_saida(s) -> SazonalidadeSaida:
    r = SazonalidadeSaida.model_validate(s)
    r.aprovado = s.aprovado_por is not None
    return r


@rotas.get("/sazonalidades", response_model=list[SazonalidadeSaida])
def listar_sazonalidades(sessao: SessaoDep, _: UsuarioDep, cnae: str | None = None):
    q = select(SazonalidadeCnae).order_by(SazonalidadeCnae.codigo_cnae, SazonalidadeCnae.id)
    if cnae:
        q = q.where(SazonalidadeCnae.codigo_cnae == cnae)
    return [_saz_saida(s) for s in sessao.scalars(q)]


@rotas.post("/sazonalidades", response_model=SazonalidadeSaida, status_code=201)
def criar_sazonalidade(dados: SazonalidadeEntrada, sessao: SessaoDep, u: EditorDep):
    """Cadastra um perfil. Ele só pode ser usado depois de aprovado por um admin ou revisor."""
    definir_contexto(sessao, u.id, "Cadastro de perfil de sazonalidade")
    _exigir_cnae(sessao, dados.codigo_cnae)
    s = SazonalidadeCnae(codigo_cnae=dados.codigo_cnae, fatores=[format(f, "f") for f in dados.fatores],
                         fonte=dados.fonte.strip())
    sessao.add(s)
    sessao.commit()
    return _saz_saida(s)


@rotas.put("/sazonalidades/{sid}", response_model=SazonalidadeSaida)
def alterar_sazonalidade(sid: int, dados: SazonalidadeEntrada, sessao: SessaoDep, u: EditorDep):
    """Alterar fatores ou fonte desfaz a aprovação: o perfil precisa ser aprovado de novo."""
    s = _perfil(sessao, sid)
    _exigir_cnae(sessao, dados.codigo_cnae)
    definir_contexto(sessao, u.id, "Alteração de perfil de sazonalidade")
    s.codigo_cnae, s.fatores, s.fonte = dados.codigo_cnae, [format(f, "f") for f in dados.fatores], dados.fonte.strip()
    s.aprovado_por = None
    sessao.commit()
    return _saz_saida(s)


@rotas.post("/sazonalidades/{sid}/aprovar", response_model=SazonalidadeSaida)
def aprovar_sazonalidade(sid: int, sessao: SessaoDep, u: RevisorDep):
    s = _perfil(sessao, sid)
    definir_contexto(sessao, u.id, "Aprovação de perfil de sazonalidade")
    s.aprovado_por = u.id
    sessao.commit()
    return _saz_saida(s)

"""Regras do ciclo de vida do demonstrativo (Módulo 1).

rascunho --aprovar--> aprovado --emitir--> emitido --retificar--> nova versão (rascunho)
    ^                    |
    +------reabrir-------+
Uma versão emitida nunca é alterada: a retificadora cria a versão seguinte.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from app.calculo.motor import Item, conferir
from app.config import config
from app.demonstrativo.dados import DadosDemonstrativo, Representante
from app.excel.gerador import gerar
from app.models import (SECOES, Demonstrativo, DemonstrativoVersao, DocumentoGerado, ItemProduto,
                        ReceitaMensal, TextoSecao)
from app.validacao.demonstrativo import Pendencia, validar


class TransicaoInvalida(Exception):
    pass


def versao_atual(d: Demonstrativo) -> DemonstrativoVersao:
    return next(v for v in d.versoes if v.numero == d.versao_atual)


def criar(sessao: Session, empresa_id: int, profissional_id: int | None, usuario_id: int) -> Demonstrativo:
    d = Demonstrativo(empresa_id=empresa_id, profissional_id=profissional_id, status="rascunho", versao_atual=1)
    v = DemonstrativoVersao(numero=1, tipo="original", criado_por=usuario_id)
    v.receitas = [ReceitaMensal(mes=m) for m in range(1, 13)]
    d.versoes.append(v)
    sessao.add(d)
    return d


def exigir_editavel(d: Demonstrativo):
    if d.status != "rascunho":
        raise TransicaoInvalida(f"O demonstrativo está '{d.status}'. Reabra (se aprovado) ou retifique (se emitido).")


def salvar_conteudo(d: Demonstrativo, conteudo: dict) -> DemonstrativoVersao:
    exigir_editavel(d)
    v = versao_atual(d)
    for campo in ("data_demonstrativo", "atividade", "cnae", "motivo_diferenca"):
        if campo in conteudo:
            setattr(v, campo, conteudo[campo])
    if "itens" in conteudo:
        v.itens.clear()
        for ordem, it in enumerate(conteudo["itens"], 1):
            item = Item(it["nome"], it.get("quantidade_ano"), it.get("valor_unitario"))
            v.itens.append(ItemProduto(ordem=ordem, nome=it["nome"], quantidade_ano=it.get("quantidade_ano"),
                                       valor_unitario=it.get("valor_unitario"), valor_total=item.valor_total))
    if "receitas_mensais" in conteudo:
        valores = conteudo["receitas_mensais"]
        por_mes = {r.mes: r for r in v.receitas}
        for mes in range(1, 13):
            if mes not in por_mes:
                por_mes[mes] = ReceitaMensal(mes=mes)
                v.receitas.append(por_mes[mes])
            por_mes[mes].receita_prevista = valores[mes - 1]
    if "textos" in conteudo:
        atuais = {t.secao: t for t in v.textos}
        for secao, texto in conteudo["textos"].items():
            if secao not in SECOES:
                raise ValueError(f"Seção desconhecida: {secao}")
            t = atuais.get(secao)
            if t is None:
                v.textos.append(TextoSecao(secao=secao, texto=texto, origem="manual", status="editado"))
            elif t.texto != texto:
                t.texto, t.status, t.aprovado_por, t.aprovado_em = texto, "editado", None, None
    atualizar_totais(v)
    return v


def atualizar_totais(v: DemonstrativoVersao):
    itens = [Item(i.nome, i.quantidade_ano, i.valor_unitario) for i in v.itens]
    meses = [r.receita_prevista for r in sorted(v.receitas, key=lambda r: r.mes)]
    c = conferir(itens, meses if len(meses) == 12 else [None] * 12)
    v.total_produtos, v.total_meses = c.total_produtos, c.total_meses


def aprovar_texto(d: Demonstrativo, secao: str, usuario_id: int) -> TextoSecao:
    exigir_editavel(d)
    t = next((t for t in versao_atual(d).textos if t.secao == secao), None)
    if t is None or not t.texto.strip():
        raise TransicaoInvalida("Não há texto nesta seção para aprovar.")
    t.status, t.aprovado_por, t.aprovado_em = "aprovado", usuario_id, datetime.now(timezone.utc)
    return t


def dados_para_documento(d: Demonstrativo) -> DadosDemonstrativo:
    v, e, p = versao_atual(d), d.empresa, d.profissional
    return DadosDemonstrativo(
        tipo=v.tipo, cliente_nome=e.razao_social.upper(), cliente_documento=e.documento,
        data_demonstrativo=v.data_demonstrativo, municipio_uf=e.municipio_uf, atividade=v.atividade or "",
        profissional=p.texto_modelo if p else "",
        representantes=[Representante(r.nome.upper(), r.cpf) for r in e.representantes],
        itens=[Item(i.nome, i.quantidade_ano, i.valor_unitario) for i in v.itens],
        receitas_mensais=[r.receita_prevista for r in sorted(v.receitas, key=lambda r: r.mes)],
        textos={t.secao: t.texto for t in v.textos}, motivo_diferenca=v.motivo_diferenca)


def pendencias(d: Demonstrativo) -> list[Pendencia]:
    p = validar(dados_para_documento(d))
    if not d.profissional_id:
        p.append(Pendencia("erro", "profissional", "Selecione o profissional habilitado."))
    textos = {t.secao: t for t in versao_atual(d).textos}
    for secao in SECOES:
        t = textos.get(secao)
        if t and t.texto.strip() and t.status != "aprovado":
            p.append(Pendencia("erro", secao, "Texto ainda não aprovado."))
    return p


def _hash_conteudo(dados: DadosDemonstrativo) -> str:
    def conv(o):
        if isinstance(o, Decimal):
            return format(o, "f")
        if hasattr(o, "isoformat"):
            return o.isoformat()
        if hasattr(o, "__dict__"):
            return o.__dict__
        return str(o)
    return hashlib.sha256(json.dumps(dados, default=conv, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def aprovar(d: Demonstrativo) -> DemonstrativoVersao:
    exigir_editavel(d)
    erros = [p for p in pendencias(d) if p.nivel == "erro"]
    if erros:
        raise TransicaoInvalida("Corrija as pendências antes de aprovar: " +
                                "; ".join(f"{p.campo}: {p.mensagem}" for p in erros))
    v = versao_atual(d)
    v.hash_conteudo = _hash_conteudo(dados_para_documento(d))
    d.status = "aprovado"
    return v


def reabrir(d: Demonstrativo):
    if d.status != "aprovado":
        raise TransicaoInvalida("Só um demonstrativo aprovado (ainda não emitido) pode ser reaberto.")
    d.status = "rascunho"
    versao_atual(d).hash_conteudo = None


def emitir(sessao: Session, d: Demonstrativo, usuario_id: int, formatos: tuple[str, ...]) -> list[DocumentoGerado]:
    if d.status != "aprovado":
        raise TransicaoInvalida("Aprove o demonstrativo antes de emitir.")
    v = versao_atual(d)
    dados = dados_para_documento(d)
    if _hash_conteudo(dados) != v.hash_conteudo:
        raise TransicaoInvalida("Os dados mudaram depois da aprovação (ex.: cadastro da empresa). Reabra e aprove de novo.")
    pasta = Path(config().pasta_documentos) / f"demonstrativo-{d.id}" / f"v{v.numero}"
    nome = f"demonstrativo_{d.id}_v{v.numero}_{v.tipo}"
    resultado = gerar(dados, pasta, nome=nome, formatos=formatos)
    docs = [DocumentoGerado(versao_id=v.id, tipo=tipo, caminho=str(a.caminho), sha256=a.sha256,
                            versao_modelo_bnb=resultado.versao_modelo.replace("/", "-")[:10], gerado_por=usuario_id)
            for tipo, a in resultado.arquivos.items()]
    sessao.add_all(docs)
    d.status = "emitido"
    return docs


def retificar(d: Demonstrativo, usuario_id: int) -> DemonstrativoVersao:
    if d.status != "emitido":
        raise TransicaoInvalida("Só um demonstrativo emitido pode ser retificado.")
    ant = versao_atual(d)
    nova = DemonstrativoVersao(numero=ant.numero + 1, tipo="retificadora", criado_por=usuario_id,
                               data_demonstrativo=ant.data_demonstrativo, atividade=ant.atividade, cnae=ant.cnae)
    nova.itens = [ItemProduto(ordem=i.ordem, nome=i.nome, quantidade_ano=i.quantidade_ano,
                              valor_unitario=i.valor_unitario, valor_total=i.valor_total) for i in ant.itens]
    nova.receitas = [ReceitaMensal(mes=r.mes, receita_prevista=r.receita_prevista) for r in ant.receitas]
    # O quadro J39 vira "Justificativa para o Ajuste das Receitas": começa vazio, para ser escrito.
    nova.textos = [TextoSecao(secao=t.secao, texto=t.texto, origem=t.origem, status="editado")
                   for t in ant.textos if t.secao != "comentario_receita"]
    d.versoes.append(nova)
    d.versao_atual = nova.numero
    d.status = "rascunho"
    atualizar_totais(nova)
    return nova

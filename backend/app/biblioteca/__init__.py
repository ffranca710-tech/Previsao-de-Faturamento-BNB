"""Biblioteca de justificativas por CNAE (Módulo 2).

Um modelo vale para um nível da CNAE: subclasse (8690-9/01), classe (8690-9), divisão (86) ou
todos ("*"). Para um CNAE, a biblioteca oferece os modelos APROVADOS do mais específico ao mais geral.

Regra contra informação inventada: o modelo só traz frases genéricas, campos do cadastro
({{empresa}}, {{municipio_uf}}, {{atividade}}, {{cnae}}, {{cnae_descricao}}), campos dos dados reais
informados no questionário do demonstrativo ({{canais}}, {{publico}}, {{anos_atividade}},
{{valor_recursos_proprios}} etc., ver app/justificativas) e lacunas [preencher: ...]. Campo sem
dado vira lacuna. Um texto com lacuna não pode ser aprovado.

Cada modelo tem um nível de texto: sintético, técnico ou completo.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import SECOES, CnaeSubclasse, ModeloJustificativa

ARQUIVO_INICIAL = Path(__file__).resolve().parents[2] / "dados" / "biblioteca" / "modelos_iniciais.json"
NIVEIS = (("subclasse", re.compile(r"^\d{4}-\d/\d{2}$")), ("classe", re.compile(r"^\d{4}-\d$")),
          ("divisao", re.compile(r"^\d{2}$")), ("geral", re.compile(r"^\*$")))
LACUNA = re.compile(r"\[preencher:[^\]]*\]", re.IGNORECASE)
VARIAVEL = re.compile(r"\{\{\s*(\w+)\s*\}\}")
VARIAVEIS_CADASTRO = ("empresa", "municipio_uf", "atividade", "cnae", "cnae_descricao")


def _variaveis() -> tuple[str, ...]:
    from app.justificativas import CAMPOS
    return VARIAVEIS_CADASTRO + tuple(CAMPOS)


VARIAVEIS = _variaveis()   # cadastro + dados informados nos questionários dos campos


class ModeloInvalido(ValueError):
    pass


def nivel(codigo: str) -> str:
    for nome, padrao in NIVEIS:
        if padrao.match(codigo or ""):
            return nome
    raise ModeloInvalido("CNAE do modelo: subclasse 0000-0/00, classe 0000-0, divisão 00 ou * para todos.")


def validar_modelo(sessao: Session, codigo: str, secao: str, texto: str) -> None:
    n = nivel(codigo)
    if secao not in SECOES:
        raise ModeloInvalido(f"Seção desconhecida: {secao}")
    if not texto.strip():
        raise ModeloInvalido("O texto do modelo está vazio.")
    desconhecidas = sorted(set(VARIAVEL.findall(texto)) - set(VARIAVEIS))
    if desconhecidas:
        raise ModeloInvalido(f"Campos desconhecidos: {', '.join(desconhecidas)}. Use: {', '.join(VARIAVEIS)}.")
    col = {"subclasse": CnaeSubclasse.codigo, "classe": CnaeSubclasse.classe, "divisao": CnaeSubclasse.divisao}.get(n)
    if col is not None and not sessao.scalar(select(func.count()).where(col == codigo)):
        raise ModeloInvalido(f"O código {codigo} não existe na tabela oficial CNAE 2.3.")


def chaves(codigo_cnae: str | None) -> list[str]:
    """Do mais específico ao mais geral."""
    if not codigo_cnae:
        return ["*"]
    return [codigo_cnae, codigo_cnae[:6], codigo_cnae[:2], "*"]


def aplicaveis(sessao: Session, codigo_cnae: str | None, secao: str | None = None) -> list[ModeloJustificativa]:
    ordem = chaves(codigo_cnae)
    q = select(ModeloJustificativa).where(ModeloJustificativa.status == "aprovado",
                                          ModeloJustificativa.codigo_cnae.in_(ordem))
    if secao:
        q = q.where(ModeloJustificativa.secao == secao)
    return sorted(sessao.scalars(q), key=lambda m: (ordem.index(m.codigo_cnae), m.secao, m.id))


def preencher(texto: str, contexto: dict[str, str]) -> str:
    """Troca {{campo}} pelos dados do cadastro e do questionário. Campo sem dado vira lacuna
    [preencher: nome do campo], que impede a aprovação até ser trocada por dado real."""
    from app.justificativas import CAMPOS

    def troca(m):
        valor = (contexto.get(m.group(1)) or "").strip()
        rotulo = CAMPOS[m.group(1)][1]["rotulo"].lower() if m.group(1) in CAMPOS else m.group(1)
        return valor or f"[preencher: {rotulo}]"
    return VARIAVEL.sub(troca, texto)


def lacunas(texto: str) -> list[str]:
    return LACUNA.findall(texto or "")


def aprovar(m: ModeloJustificativa, usuario_id: int) -> None:
    if m.status == "arquivado":
        raise ModeloInvalido("Modelo arquivado não pode ser aprovado.")
    m.status, m.aprovado_por, m.aprovado_em = "aprovado", usuario_id, datetime.now(timezone.utc)


def alterar(m: ModeloJustificativa, **campos) -> None:
    """Qualquer alteração gera nova versão em rascunho; a anterior fica no histórico."""
    mudou = any(getattr(m, k) != v for k, v in campos.items())
    if not mudou:
        return
    for k, v in campos.items():
        setattr(m, k, v)
    m.versao = (m.versao or 1) + 1
    m.status, m.aprovado_por, m.aprovado_em = "rascunho", None, None


def carregar_iniciais(sessao: Session, arquivo: Path = ARQUIVO_INICIAL) -> int:
    """Carrega como RASCUNHO (precisam de aprovação) os modelos iniciais que ainda não existem na
    biblioteca, identificados pelo título. Modelos já existentes nunca são alterados."""
    existentes = set(sessao.scalars(select(ModeloJustificativa.titulo)))
    novos = 0
    for m in json.loads(arquivo.read_text(encoding="utf-8")):
        if m["titulo"] in existentes:
            continue
        validar_modelo(sessao, m["codigo_cnae"], m["secao"], m["texto"])
        sessao.add(ModeloJustificativa(codigo_cnae=m["codigo_cnae"], secao=m["secao"], titulo=m["titulo"],
                                       texto=m["texto"], status="rascunho", versao=1,
                                       nivel_texto=m.get("nivel_texto", "tecnico"),
                                       observacao="Modelo inicial do sistema. Revise antes de aprovar."))
        novos += 1
    sessao.flush()
    return novos

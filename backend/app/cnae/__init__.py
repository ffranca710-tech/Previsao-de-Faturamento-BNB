"""Tabela oficial de subclasses CNAE 2.3 (IBGE/CONCLA) e busca.

A tabela vem de dados/cnae/cnae_2_3_subclasses.csv, conferido por SHA-256 antes de importar.
A origem e as conferências estão em dados/cnae/FONTE.md.
"""
from __future__ import annotations

import csv
import hashlib
import re
import unicodedata
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import CnaeSubclasse

PASTA = Path(__file__).resolve().parents[2] / "dados" / "cnae"
ARQUIVO = PASTA / "cnae_2_3_subclasses.csv"
VERSAO_TABELA = "2.3"
SUBCLASSE = re.compile(r"^\d{4}-\d/\d{2}$")


class TabelaInvalida(Exception):
    pass


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento e com espaços simples, para busca."""
    t = unicodedata.normalize("NFKD", texto or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).casefold().split())


def so_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto or "")


def ler_tabela(caminho: Path = ARQUIVO) -> list[dict]:
    """Lê e confere a tabela: hash, formato dos códigos, unicidade e hierarquia."""
    dados = caminho.read_bytes()
    esperado_arq = caminho.with_name(caminho.name + ".sha256")
    if esperado_arq.exists() and hashlib.sha256(dados).hexdigest() != esperado_arq.read_text().strip():
        raise TabelaInvalida(f"SHA-256 de {caminho.name} não confere: o arquivo foi alterado.")
    linhas = list(csv.DictReader(dados.decode("utf-8").splitlines()))
    vistos = set()
    for r in linhas:
        c = r["codigo"]
        if not SUBCLASSE.match(c) or c in vistos:
            raise TabelaInvalida(f"Código inválido ou repetido: {c}")
        if c[:6] != r["classe"] or c[:2] != r["divisao"] or r["grupo"] != f"{c[:2]}.{c[2]}":
            raise TabelaInvalida(f"Hierarquia inconsistente em {c}")
        vistos.add(c)
    return linhas


def importar(sessao: Session, caminho: Path = ARQUIVO) -> dict:
    """Importa ou atualiza a tabela (idempotente). Retorna contagens."""
    linhas = ler_tabela(caminho)
    atuais = {s.codigo: s for s in sessao.scalars(select(CnaeSubclasse))}
    novos = alterados = 0
    for r in linhas:
        campos = {k: r[k] for k in ("descricao", "classe", "classe_descricao", "grupo", "grupo_descricao",
                                     "divisao", "divisao_descricao", "secao", "secao_descricao")}
        campos["versao_tabela"] = VERSAO_TABELA
        campos["busca"] = normalizar(" ".join([r["codigo"], so_digitos(r["codigo"]), r["descricao"],
                                               r["classe_descricao"], r["grupo_descricao"], r["divisao_descricao"]]))
        s = atuais.get(r["codigo"])
        if s is None:
            sessao.add(CnaeSubclasse(codigo=r["codigo"], **campos))
            novos += 1
        elif any(getattr(s, k) != v for k, v in campos.items()):
            for k, v in campos.items():
                setattr(s, k, v)
            alterados += 1
    sessao.flush()
    return {"total": len(linhas), "novos": novos, "alterados": alterados}


def garantir_tabela(sessao: Session) -> None:
    if not sessao.scalar(select(func.count()).select_from(CnaeSubclasse)):
        importar(sessao)
        sessao.commit()


def buscar(sessao: Session, termo: str, limite: int = 20) -> list[CnaeSubclasse]:
    """Busca por código (com ou sem pontuação, inclusive parcial) ou por palavras da descrição."""
    termo = (termo or "").strip()
    digitos = so_digitos(termo)
    q = select(CnaeSubclasse)
    if digitos and len(digitos) == len(re.sub(r"[\s./-]", "", termo)):
        q = q.where(func.replace(func.replace(CnaeSubclasse.codigo, "-", ""), "/", "").like(f"{digitos}%"))
        return list(sessao.scalars(q.order_by(CnaeSubclasse.codigo).limit(limite)))
    palavras = [p for p in normalizar(termo).split() if len(p) >= 2 and p not in PARADAS]
    if not palavras:
        return []
    for p in palavras:
        q = q.where(or_(*[CnaeSubclasse.busca.like(f"%{a}%") for a in _alternativas(p)]))
    achados = list(sessao.scalars(q.limit(500)))
    # Mais relevante primeiro: palavras na própria descrição da subclasse, depois descrição mais curta.
    def nota(s):
        d = normalizar(s.descricao)
        return (-sum(any(a in d for a in _alternativas(p)) for p in palavras),
                not d.startswith(palavras[0]), len(d), s.codigo)
    return sorted(achados, key=nota)[:limite]


PARADAS = {"de", "da", "do", "das", "dos", "e", "em", "para", "com", "a", "o", "as", "os", "no", "na"}

# Palavras do dia a dia -> termos usados nas denominações oficiais. Só amplia a busca;
# o código e a descrição exibidos continuam sendo os da tabela oficial.
SINONIMOS = {
    "roupa": ["vestuario"], "roupas": ["vestuario"], "salao": ["cabeleireir"], "beleza": ["cabeleireir", "estetica"],
    "mercadinho": ["minimercad", "mercearia"], "supermercado": ["supermercad"], "oficina": ["manutencao e reparacao"],
    "academia": ["condicionamento fisico"], "dentista": ["odontolog"], "medico": ["medic"], "clinica": ["clinic", "ambulatorial"],
    "advogado": ["juridic"], "advocacia": ["juridic"], "contador": ["contabil"], "contabilidade": ["contabil"],
    "pet": ["animais domesticos"], "celular": ["telefon", "comunicacao"], "lanche": ["lanchonete"], "bar": ["bares"],
    "padaria": ["padaria"], "construcao": ["construc", "obras"], "frete": ["transporte rodoviario de carga"],
    "loja": ["comercio varejista"], "venda": ["comercio"], "vendas": ["comercio"], "ti": ["informacao", "software"],
    "software": ["software", "programas de computador"], "costura": ["confeccao", "costura"], "farmacia": ["farmaceutic"],
    "mecanica": ["mecanic"], "moto": ["motocicleta"], "motos": ["motocicleta"], "carro": ["veiculos automotores"],
}


def _alternativas(palavra: str) -> list[str]:
    alt = list(SINONIMOS.get(palavra, []))
    alt.append(palavra[:-2] if len(palavra) >= 7 else palavra)   # radical simples: farmacia ~ farmaceuticos
    return alt


def obter(sessao: Session, codigo: str) -> CnaeSubclasse | None:
    return sessao.get(CnaeSubclasse, codigo) if codigo else None


def codigo_valido(sessao: Session, codigo: str | None) -> bool:
    """Confere o código na tabela oficial (vazio é aceito). Sem tabela carregada, aceita só o formato."""
    if not codigo:
        return True
    if not sessao.scalar(select(func.count()).select_from(CnaeSubclasse)):
        return bool(SUBCLASSE.match(codigo))
    return sessao.get(CnaeSubclasse, codigo) is not None

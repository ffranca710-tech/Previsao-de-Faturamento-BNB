"""Conteúdo institucional do modelo BNB: tudo o que não é campo de preenchimento.

Títulos, declaração, observações, rótulos, fórmulas, mesclagens, estilos, larguras, alturas e
configuração de impressão. O sistema nunca escreve nessas células (preencher.py só grava células
de entrada), e o gerador confere isso em cada documento:

1. o modelo mestre em disco precisa ter uma impressão digital (SHA-256 da assinatura estrutural)
   autorizada: a de referência, gravada no mapa de células, ou uma autorizada depois por um
   administrador, com motivo (tabela autorizacao_modelo);
2. o documento preenchido precisa ter exatamente o mesmo conteúdo institucional do modelo.
Qualquer diferença bloqueia a geração.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from app.excel.assinatura import assinatura
from app.excel.mapa import MapaCelulas, carregar_mapa


class ConteudoInstitucionalAlterado(Exception):
    pass


def assinatura_institucional(ws: Worksheet, mapa: MapaCelulas) -> dict:
    a = assinatura(ws, set(mapa.celulas_de_entrada()))
    a.pop("linhas_ocultas")        # a regra de impressão da macro oculta linhas conforme o preenchimento
    return json.loads(json.dumps(a, ensure_ascii=False, default=str))   # mesma forma do arquivo de referência


def impressao_digital(a: dict) -> str:
    return hashlib.sha256(json.dumps(a, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def do_modelo(mapa: MapaCelulas | None = None, arquivo: Path | None = None) -> tuple[dict, str]:
    mapa = mapa or carregar_mapa()
    ws = openpyxl.load_workbook(arquivo or mapa.arquivo_modelo)[mapa.aba]
    a = assinatura_institucional(ws, mapa)
    return a, impressao_digital(a)


def referencia(mapa: MapaCelulas | None = None) -> dict:
    """Assinatura institucional de referência, versionada no código (sem dados de cliente)."""
    mapa = mapa or carregar_mapa()
    versao = mapa.dados["arquivo_modelo"].removeprefix("modelo_bnb_").removesuffix(".xlsx")
    return json.loads((Path(__file__).parent / f"institucional_{versao}.json").read_text(encoding="utf-8"))


def diferencas(a: dict, b: dict, limite: int = 20) -> list[str]:
    saida = []
    for ref in sorted(set(a["celulas"]) | set(b["celulas"])):
        x, y = a["celulas"].get(ref), b["celulas"].get(ref)
        if x != y:
            campos = sorted(k for k in set(x or {}) | set(y or {}) if (x or {}).get(k) != (y or {}).get(k))
            saida.append(f"{ref}: {', '.join(campos)}")
    for chave in ("mesclagens", "larguras", "alturas", "impressao", "protegida", "comentarios"):
        if a.get(chave) != b.get(chave):
            saida.append(chave)
    return saida[:limite]


def conferir_modelo(mapa: MapaCelulas, autorizadas: set[str] | None = None) -> str:
    """Bloqueia se o modelo mestre em disco foi alterado sem autorização. Devolve a impressão digital."""
    _, h = do_modelo(mapa)
    if h != mapa.dados["impressao_digital_institucional"] and h not in (autorizadas or set()):
        raise ConteudoInstitucionalAlterado(
            "O conteúdo institucional do modelo BNB foi alterado e ainda não foi autorizado por um administrador. "
            "Nenhum documento é gerado até a autorização (menu Modelo BNB).")
    return h


def conferir_documento(ws: Worksheet, mapa: MapaCelulas, referencia: dict):
    """O documento preenchido tem de manter o conteúdo institucional do modelo, célula a célula."""
    dif = diferencas(referencia, assinatura_institucional(ws, mapa))
    if dif:
        raise ConteudoInstitucionalAlterado("Conteúdo institucional diferente do modelo em: " + "; ".join(dif))


def textos_institucionais(mapa: MapaCelulas | None = None) -> list[dict]:
    """Textos fixos impressos (área C2:N91), para conferência na tela. Fórmulas mostradas como fórmulas."""
    mapa = mapa or carregar_mapa()
    ws = openpyxl.load_workbook(mapa.arquivo_modelo)[mapa.aba]
    entradas = set(mapa.celulas_de_entrada())
    saida = []
    for linha in ws.iter_rows(min_row=2, max_row=91, min_col=3, max_col=14):
        for c in linha:
            if c.coordinate in entradas or c.value in (None, ""):
                continue
            saida.append({"celula": c.coordinate, "texto": str(c.value), "formula": str(c.value).startswith("=")})
    return saida

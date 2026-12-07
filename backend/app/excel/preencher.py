"""Preenchimento do modelo mestre BNB (núcleo usado pelo gerador da Etapa 2).

Só grava em células listadas no mapa como entrada e desbloqueadas no modelo.
"""
from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from pathlib import Path

import openpyxl

from app.excel.mapa import MapaCelulas, carregar_mapa


class CelulaProtegida(Exception):
    pass


def _numero(valor) -> Decimal:
    """Valores entram na planilha como número, nunca como texto: um texto "1234.56"
    seria lido de forma diferente conforme o idioma de quem abre o arquivo."""
    try:
        return valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except Exception as erro:  # noqa: BLE001
        raise ValueError(f"Valor numérico inválido: {valor!r}") from erro


def _gravar(ws, ref: str, valor, permitidas: set[str]):
    if ref not in permitidas:
        raise CelulaProtegida(f"{ref} não é célula de entrada do modelo.")
    if ws[ref].protection.locked:
        raise CelulaProtegida(f"{ref} está bloqueada no modelo BNB.")
    if isinstance(valor, Decimal):
        valor = float(valor) if valor != valor.to_integral() else int(valor)
    ws[ref].value = valor


def preencher(dados: dict, mapa: MapaCelulas | None = None) -> openpyxl.Workbook:
    """dados = {campo: valor, 'representantes': [{nome, cpf}], 'itens': [{nome, quantidade_ano,
    valor_unitario}], 'receitas_mensais': [12 valores]}"""
    mapa = mapa or carregar_mapa()
    wb = openpyxl.load_workbook(mapa.arquivo_modelo)
    ws = wb[mapa.aba]
    permitidas = set(mapa.celulas_de_entrada())

    for campo, cfg in mapa.dados["campos"].items():
        if campo in dados and dados[campo] not in (None, ""):
            _gravar(ws, cfg["celula"], dados[campo], permitidas)

    listas = mapa.dados["listas"]
    for nome in ("representantes", "itens"):
        cfg = listas[nome]
        registros = dados.get(nome, [])
        if len(registros) > cfg["maximo"]:
            raise ValueError(f"{nome}: máximo {cfg['maximo']} no modelo BNB.")
        for linha, reg in zip(cfg["linhas"], registros):
            for chave, col in cfg["colunas"].items():
                if reg.get(chave) not in (None, ""):
                    valor = reg[chave] if chave == "nome" or nome == "representantes" else _numero(reg[chave])
                    _gravar(ws, f"{col['coluna']}{linha}", valor, permitidas)

    meses = dados.get("receitas_mensais")
    if meses is not None:
        celulas = listas["receitas_mensais"]["celulas"]
        if len(meses) != len(celulas):
            raise ValueError("São exigidos 12 meses.")
        for ref, v in zip(celulas, meses):
            if v not in (None, ""):
                _gravar(ws, ref, _numero(v), permitidas)
    return wb


def salvar(wb: openpyxl.Workbook, destino: Path | None = None) -> bytes:
    buf = BytesIO()
    wb.save(buf)
    conteudo = buf.getvalue()
    if destino:
        destino.write_bytes(conteudo)
    return conteudo

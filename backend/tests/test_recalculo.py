"""Dupla checagem: motor Python x LibreOffice recalculando o arquivo preenchido."""
import shutil
import tempfile
from decimal import Decimal as D
from pathlib import Path

import pytest

from app.calculo.motor import Item, conferir, distribuir_uniforme
from app.excel.mapa import carregar_mapa
from app.excel.preencher import CelulaProtegida, preencher, salvar
from app.excel.recalculo import recalcular
from tests.conftest import EXEMPLO_ITENS, EXEMPLO_MESES

MAPA = carregar_mapa()
pytestmark = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice não instalado")


def _dados(itens, meses):
    return {"tipo_original": "X",
            "itens": [{"nome": n, "quantidade_ano": q, "valor_unitario": v} for n, q, v in itens],
            "receitas_mensais": meses}


def _comparar(itens, meses):
    wb = preencher(_dados(itens, meses))
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "x.xlsx"
        salvar(wb, arq)
        linhas = MAPA.dados["listas"]["itens"]["linhas"]
        lo = recalcular(arq, [f"M{l}" for l in linhas] + ["D45"], MAPA.aba)
    conf = conferir([Item(*i) for i in itens], meses)
    for (n, q, v), l in zip(itens, linhas):
        assert D(str(round(lo[f"M{l}"], 2))).quantize(D("0.01")) == Item(n, q, v).valor_total
    assert D(str(round(lo["D45"], 2))).quantize(D("0.01")) == conf.total_meses
    return conf


def test_exemplo_original_libreoffice_igual_ao_motor():
    conf = _comparar(EXEMPLO_ITENS, EXEMPLO_MESES)
    assert conf.total_meses == conf.total_produtos == D("1800000.00")


def test_valores_quebrados():
    itens = [("A", "3", "1234.57"), ("B", "12.5", "99.99"), ("C", "7", "0.33")]
    total = sum(Item(*i).valor_total for i in itens)
    meses, _ = distribuir_uniforme(total)
    conf = _comparar(itens, meses)
    assert conf.confere


def test_nao_grava_em_celula_bloqueada():
    from openpyxl import load_workbook
    from app.excel.preencher import _gravar
    ws = load_workbook(MAPA.arquivo_modelo)[MAPA.aba]
    with pytest.raises(CelulaProtegida):
        _gravar(ws, "M26", 1, {"M26"})
    with pytest.raises(CelulaProtegida):
        _gravar(ws, "D45", 1, set(MAPA.celulas_de_entrada()))

from decimal import Decimal as D

import pytest

from app.calculo.motor import (Item, conferir, distribuir_uniforme, total_meses, total_produtos,
                               valor_total_item)
from tests.conftest import EXEMPLO_ITENS, EXEMPLO_MESES


def test_formula_valor_total_reproduz_excel():
    assert valor_total_item(None, None) is None            # =IF(AND(J="",K=""),"",...)
    assert valor_total_item("", "") is None
    assert valor_total_item(30, 7000) == D("210000.00")
    assert valor_total_item(30, None) == D("0.00")          # célula vazia vale 0 em J*K
    assert valor_total_item("2.5", "10.10") == D("25.25")
    assert valor_total_item("3", "0.335") == D("1.01")      # 1,005 -> meio para cima


def test_float_e_recusado():
    with pytest.raises(TypeError):
        valor_total_item(0.1, 3)


def test_exemplo_da_planilha_original_fecha_1_800_000():
    itens = [Item(*i) for i in EXEMPLO_ITENS]
    assert [i.valor_total for i in itens] == [D("210000.00"), D("750000.00"), D("80000.00"),
                                             D("400000.00"), D("60000.00"), D("300000.00")]
    c = conferir(itens, EXEMPLO_MESES)
    assert c.total_produtos == D("1800000.00")
    assert c.total_meses == D("1800000.00")
    assert c.confere


def test_conferencia_aponta_diferenca():
    c = conferir([Item("A", 1, 1000)], [100] * 12)
    assert c.diferenca == D("200.00") and not c.confere


def test_limites_do_modelo():
    with pytest.raises(ValueError):
        total_produtos([Item("x", 1, 1)] * 7)
    with pytest.raises(ValueError):
        total_meses([1] * 11)


def test_meses_vazios_contam_zero_como_sum():
    assert total_meses([None, "", 10, *([0] * 9)]) == D("10.00")


@pytest.mark.parametrize("total", ["100.00", "0.00", "0.01", "0.11", "1800000.00", "999999.99", "12345.67"])
def test_distribuicao_uniforme_fecha_ao_centavo(total):
    meses, memoria = distribuir_uniforme(total)
    assert len(meses) == 12 and len(memoria) == 12
    assert sum(meses) == D(total)
    assert all(m.quantize(D("0.01")) == m for m in meses)


def test_distribuicao_varredura_ampla():
    for centavos in range(0, 100_000, 7):
        total = D(centavos) / 100
        assert sum(distribuir_uniforme(total)[0]) == total

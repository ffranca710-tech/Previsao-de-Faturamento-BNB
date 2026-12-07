from decimal import Decimal as D

import pytest

from app.calculo.projecao import ParametroInvalido, crescimento, manual, rampa, repartir, sazonal, uniforme

TOTAIS = ["0.00", "0.01", "100.00", "213333.30", "1800000.00", "999999.99", "12345.67"]


@pytest.mark.parametrize("total", TOTAIS)
@pytest.mark.parametrize("fabrica", [
    lambda t: uniforme(t), lambda t: rampa(t, 30, 6), lambda t: rampa(t, "12.5", 12), lambda t: rampa(t, 100, 1),
    lambda t: crescimento(t, 3), lambda t: crescimento(t, "-2.5"),
    lambda t: sazonal(t, ["0.8", "0.9", 1, 1, "1.1", "1.2", "1.3", 1, 1, "0.9", "0.9", "0.9"], "teste"),
])
def test_soma_fecha_ao_centavo_e_nunca_negativa(total, fabrica):
    p = fabrica(total)
    assert sum(p.receitas) == D(total)
    assert all(r >= 0 and r == r.quantize(D("0.01")) for r in p.receitas)
    assert len(p.memoria) == 12 and [m.resultado for m in p.memoria] == p.receitas


def test_uniforme_igual_ao_motor_original():
    from app.calculo.motor import distribuir_uniforme
    for t in TOTAIS:
        assert uniforme(t).receitas == distribuir_uniforme(t)[0]


def test_rampa_cresce_e_estabiliza():
    p = rampa("120000", 25, 5)
    r = p.receitas
    assert r[0] < r[1] < r[2] < r[3] < r[4]
    assert r[4] == r[5] == r[10]                     # estabilizado do mês 5 em diante
    assert (r[0] / r[5]).quantize(D("0.01")) == D("0.25")


def test_crescimento_composto():
    p = crescimento("1000000", 5)
    assert all(p.receitas[i] < p.receitas[i + 1] for i in range(11))
    assert (p.receitas[1] / p.receitas[0]).quantize(D("0.001")) == D("1.050")


def test_sazonal_proporcional():
    fatores = [1] * 11 + [2]
    p = sazonal("1300", fatores, "teste")
    assert p.receitas[:11] == [D("100.00")] * 11 and p.receitas[11] == D("200.00")


def test_manual_documenta_sem_redistribuir():
    p = manual(["10", "20.5", *(["0"] * 10)])
    assert p.total == D("30.50") and p.receitas[1] == D("20.50")


def test_memoria_e_auditavel():
    p = rampa("1000", 50, 3)
    assert p.memoria[0].formula.startswith("1.000,00 × 0,5 / ")
    assert "fecha o total" in p.memoria[11].formula


@pytest.mark.parametrize("chamada", [
    lambda: rampa(100, 0, 6), lambda: rampa(100, 101, 6), lambda: rampa(100, 50, 13),
    lambda: crescimento(100, -60), lambda: sazonal(100, [1] * 11, "x"), lambda: sazonal(100, [0] * 12, "x"),
    lambda: repartir("-1", [D(1)] * 12, "x", ""), lambda: manual(["-1"] + ["0"] * 11),
])
def test_parametros_invalidos(chamada):
    with pytest.raises(ParametroInvalido):
        chamada()


def test_formato_brasileiro_nos_textos():
    from app.calculo.formato import numero, reais
    assert reais("269604") == "269.604,00" and reais("0.5") == "0,50" and reais("-1234.5") == "-1.234,50"
    assert numero("1.05") == "1,05" and numero("12") == "12" and numero("1234.5") == "1.234,5"
    p = uniforme("269604")
    assert p.memoria[0].formula == "269.604,00 × 1 / 12 = 22.467,00 (arredondado)"

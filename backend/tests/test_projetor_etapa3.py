"""Etapa 3: Projetor Financeiro de 12 meses — testes matemáticos e de integração.

Duas famílias de teste:
1. Exemplos calculados à mão (valores esperados escritos no teste, conferidos fora do sistema).
2. Propriedades verificadas em milhares de casos aleatórios com semente fixa (reprodutíveis):
   o total fecha ao centavo, nenhum mês negativo, acumulado cresce e termina no total, etc.
"""
import random
from decimal import Decimal as D

import pytest

from app.calculo import cenarios as cen
from app.calculo import projecao as proj
from app.calculo.motor import arredondar, distribuir_uniforme
from tests.test_api import EMPRESA, _token, cliente  # noqa: F401  (fixture)

C = D("0.01")


# ---------------------------------------------------------------- 1. exemplos à mão

ITENS = [cen.ItemCenario("Camiseta", D(100), D(50), D(9)), cen.ItemCenario("Uniforme escolar", D(20), D(1000))]


def test_constante_a_mao():
    # 25.000 / 12 = 2.083,333... -> 2.083,33 nos meses 1..11; mês 12 = 25.000 − 11 × 2.083,33 = 2.083,37
    p = proj.uniforme(D(25000))
    assert p.receitas[:11] == [D("2083.33")] * 11 and p.receitas[11] == D("2083.37")
    i = cen.indicadores(p.receitas)
    assert i.total_anual == D(25000) and i.media_mensal == D("2083.33")
    assert i.acumulado[5] == D("12499.98")        # 6 × 2.083,33
    assert i.mes_metade == 7                        # 12.499,98 ainda é < 12.500
    assert i.pct_primeiro_semestre == D("50.00") and i.pct_segundo_semestre == D("50.00")
    assert i.maior_mes == 12 and i.amplitude == D("0.04")


def test_cenarios_a_mao():
    # Realista: 100 × 50 + 20 × 1.000 = 25.000
    # Conservador (−15% quantidade): 85 × 50 + 17 × 1.000 = 21.250
    # Otimista (+10% quantidade, +5% preço): 110 × 52,50 + 22 × 1.050 = 5.775 + 23.100 = 28.875
    assert cen.aplicar_premissas("realista", ITENS, 0, 0).total == D(25000)
    assert cen.aplicar_premissas("conservador", ITENS, -15, 0).total == D(21250)
    r = cen.aplicar_premissas("otimista", ITENS, 10, 5)
    assert r.total == D(28875)
    assert [x["valor_total"] for x in r.itens] == [D(5775), D(23100)]
    assert "quantidade 100 × (1 + 10%) = 110" in r.memoria[0] and "= 5.775,00" in r.memoria[0]


def test_implantacao_gradual_indicadores_e_capacidade_a_mao():
    # Otimista acima, implantação gradual: mês 1 = 50% de um mês normal, estabiliza no mês 4.
    # Pesos 0,5; 0,6667; 0,8333; 1 (×9) -> soma 11 -> mês normal = 28.875 / 11 = 2.625
    r = cen.projetar_cenario("otimista", ITENS, 10, 5, lambda t: proj.rampa(t, 50, 4))
    m = r["projecao"].receitas
    assert m == [D("1312.50"), D("1750.00"), D("2187.50")] + [D("2625.00")] * 9
    i = r["indicadores"]
    assert i.media_mensal == D("2406.25")                       # 28.875 / 12
    assert i.primeiro_semestre == D(13125) and i.segundo_semestre == D(15750)
    assert i.pct_primeiro_semestre == D("45.45")                # 13.125 / 28.875
    assert i.mes_metade == 7                                     # 14.437,50 atingido no mês 7
    assert i.variacao_mes1_mes12 == D("100.00")                 # (2.625 − 1.312,50) / 1.312,50
    assert i.desvio_padrao == D("418.87")                        # √(2.105.468,75 / 12)
    assert i.coeficiente_variacao == D("17.41")
    # Capacidade da camiseta: 9 por mês. Quantidade anual 110; mês normal = 110 × 2.625 / 28.875 = 10 un.
    cap = r["capacidade"][0]
    assert cap.quantidades[0] == D("5.00") and cap.quantidades[3] == D("10.00")
    assert cap.utilizacao[3] == D("111.11") and cap.meses_acima == list(range(4, 13))
    assert any(a["nivel"] == "erro" and "capacidade de 9" in a["mensagem"] for a in r["avisos"])
    # Realista constante cabe na capacidade: 100 × 2.083,33 / 25.000 = 8,33 un = 92,56%
    r2 = cen.projetar_cenario("realista", ITENS, 0, 0, proj.uniforme)
    assert r2["capacidade"][0].utilizacao[0] == D("92.56") and not r2["capacidade"][0].meses_acima
    assert not [a for a in r2["avisos"] if a["nivel"] == "erro"]


def test_personalizada_a_mao():
    pct = ["5", "5", "6", "7", "8", "9", "10", "10", "10", "10", "10", "10"]     # soma 100
    p = proj.personalizada(D(50000), pct)
    assert p.receitas[0] == D(2500) and p.receitas[5] == D(4500) and sum(p.receitas) == D(50000)
    assert "somam 100%" in p.descricao
    q = proj.personalizada(D(50000), [str(D(x) * 2) for x in pct])               # soma 200: pesos relativos
    assert q.receitas == p.receitas and "pesos relativos" in q.descricao


def test_nomes_da_etapa_3_e_sinonimos():
    assert proj.normalizar_metodo("constante") == "uniforme"
    assert proj.normalizar_metodo("progressiva") == "crescimento"
    assert proj.normalizar_metodo("implantacao_gradual") == "rampa"
    assert proj.normalizar_metodo("sazonal") == "sazonal"
    assert proj.normalizar_metodo("personalizada") == "personalizada"
    with pytest.raises(proj.ParametroInvalido):
        proj.normalizar_metodo("chute")
    assert proj.NOMES["rampa"] == "Implantação gradual"


@pytest.mark.parametrize("chamada", [
    lambda: proj.personalizada(1000, ["1"] * 11),
    lambda: proj.personalizada(1000, ["-1"] + ["1"] * 11),
    lambda: proj.personalizada(1000, ["0"] * 12),
    lambda: cen.aplicar_premissas("x", ITENS, -100, 0),
    lambda: cen.indicadores(["1"] * 11),
    lambda: cen.indicadores(["-1"] + ["1"] * 11),
])
def test_entradas_invalidas(chamada):
    with pytest.raises(ValueError):
        chamada()


def test_receita_zerada_nao_divide_por_zero():
    i = cen.indicadores([0] * 12)
    assert i.total_anual == 0 and i.coeficiente_variacao is None and i.mes_metade is None
    assert i.pct_primeiro_semestre is None and i.meses_sem_receita == list(range(1, 13))
    assert cen.capacidade(ITENS, [0] * 12)[0].quantidades == [D(0)] * 12


# ---------------------------------------------------------------- 2. propriedades em casos aleatórios

def _metodos(rnd: random.Random, total):
    return [
        proj.uniforme(total),
        proj.rampa(total, D(rnd.randint(1, 100)), rnd.randint(1, 12)),
        proj.crescimento(total, D(rnd.randint(-4999, 10000)) / 100),
        proj.sazonal(total, [D(rnd.randint(0, 300)) / 100 or D(1) for _ in range(12)], "teste"),
        proj.personalizada(total, [D(rnd.randint(0, 2000)) / 100 for _ in range(11)] + [D(1)]),
    ]


@pytest.mark.parametrize("semente", range(20))
def test_propriedades_de_todos_os_metodos(semente):
    rnd = random.Random(semente)
    for _ in range(50):
        total = arredondar(D(rnd.randint(0, 10**11)) / 100)
        for p in _metodos(rnd, total):
            assert len(p.receitas) == 12
            assert sum(p.receitas) == total, p.metodo                     # fecha ao centavo
            assert all(x >= 0 and x == x.quantize(C) for x in p.receitas)   # nunca negativo, 2 casas
            soma = sum(p.pesos)
            for m in range(11):                                         # meses 1..11 seguem a fórmula
                assert p.receitas[m] == arredondar(total * p.pesos[m] / soma)
            ideal12 = total * p.pesos[11] / soma                        # mês 12 só absorve arredondamento
            assert abs(p.receitas[11] - ideal12) <= D("0.055")
            i = cen.indicadores(p.receitas)
            assert i.acumulado[-1] == total
            assert all(a <= b for a, b in zip(i.acumulado, i.acumulado[1:]))
            assert abs(i.media_mensal * 12 - total) <= D("0.06")
            assert i.primeiro_semestre + i.segundo_semestre == total
            if total:
                assert i.pct_primeiro_semestre + i.pct_segundo_semestre == 100
                assert i.acumulado[i.mes_metade - 1] * 2 >= total
                assert i.mes_metade == 1 or i.acumulado[i.mes_metade - 2] * 2 < total
            assert i.menor_valor <= i.media_mensal + C and i.maior_valor >= i.media_mensal - C
            assert i.amplitude == i.maior_valor - i.menor_valor


@pytest.mark.parametrize("semente", range(10))
def test_formas_das_curvas(semente):
    rnd = random.Random(1000 + semente)
    for _ in range(50):
        total = arredondar(D(rnd.randint(1200, 10**10)) / 100)
        g = D(rnd.randint(1, 1000)) / 100
        prog = proj.crescimento(total, g).receitas
        assert all(a <= b for a, b in zip(prog[:11], prog[1:11]))           # progressiva: não cai
        n, p0 = rnd.randint(2, 12), D(rnd.randint(1, 99))
        r = proj.rampa(total, p0, n).receitas
        assert all(a <= b for a, b in zip(r[:11], r[1:11]))                 # implantação: não cai
        assert len(set(r[n - 1:11])) <= 1                                    # estável depois do mês n
        k = proj.uniforme(total).receitas
        assert max(k) - min(k) <= D("0.12")                                  # constante: só centavos
        assert k == distribuir_uniforme(total)[0]                            # igual ao motor original
        fatores = [D(rnd.randint(1, 300)) / 100 for _ in range(12)]
        s1 = proj.sazonal(total, fatores, "x").receitas
        s2 = proj.sazonal(total, [f * 7 for f in fatores], "x").receitas
        assert s1 == s2                                                       # só a proporção importa


@pytest.mark.parametrize("semente", range(10))
def test_cenarios_e_capacidade_aleatorios(semente):
    rnd = random.Random(2000 + semente)
    for _ in range(30):
        itens = [cen.ItemCenario(f"P{j}", D(rnd.randint(1, 5000)), D(rnd.randint(1, 10**6)) / 100,
                                 D(rnd.randint(1, 1000))) for j in range(rnd.randint(1, 6))]
        produtos = sum(arredondar(i.quantidade_ano * i.valor_unitario) for i in itens)
        assert cen.aplicar_premissas("realista", itens, 0, 0).total == produtos    # realista = produtos
        vs = sorted(D(rnd.randint(-9900, 50000)) / 100 for _ in range(3))
        totais = [cen.aplicar_premissas("x", itens, v, 0).total for v in vs]
        assert totais == sorted(totais)                                             # mais quantidade, mais receita
        totais = [cen.aplicar_premissas("x", itens, 0, v).total for v in vs]
        assert totais == sorted(totais)                                             # mais preço, mais receita
        p = proj.rampa(produtos, D(rnd.randint(1, 100)), rnd.randint(1, 12))
        for c in cen.capacidade(itens, p.receitas):
            assert abs(sum(c.quantidades) - c.quantidade_ano) <= D("0.06")          # meses somam o ano
            for q, u in zip(c.quantidades, c.utilizacao):
                assert u == arredondar(q / c.capacidade_mensal * 100)
            assert c.meses_acima == [m + 1 for m in range(12) if c.utilizacao[m] > 100]


# ---------------------------------------------------------------- 3. integração com o demonstrativo (API)

PRODUTOS = {"itens": [{"nome": "Camiseta", "quantidade_ano": "100", "valor_unitario": "50", "capacidade_mensal": "9"},
                      {"nome": "Uniforme escolar", "quantidade_ano": "20", "valor_unitario": "1000"}]}


def _demonstrativo(c, h):
    eid = c.post("/empresas", headers=h, json=EMPRESA).json()["id"]
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    r = c.put(f"/demonstrativos/{did}/conteudo", headers=h, json=PRODUTOS)
    assert r.status_code == 200, r.text
    return did


def test_api_metodos_com_nomes_novos_e_indicadores(cliente):  # noqa: F811
    h = _token(cliente)
    for metodo, extra in [("constante", {}), ("progressiva", {"taxa_mensal": "3"}),
                          ("implantacao_gradual", {"percentual_inicial": "50", "meses_ate_estabilizar": 4}),
                          ("personalizada", {"percentuais": ["8.5"] * 11 + ["6.5"]})]:
        r = cliente.post("/calculo/projetar", headers=h, json={"metodo": metodo, "total_anual": "25000", **extra})
        assert r.status_code == 200, (metodo, r.text)
        p = r.json()
        assert sum(D(x) for x in p["receitas_mensais"]) == D(25000)
        assert p["indicadores"]["acumulado"][-1] == "25000.00" and p["nome_metodo"]
    assert p["metodo"] == "personalizada" and p["receitas_mensais"][0] == "2125.00"
    r = cliente.post("/calculo/projetar", headers=h, json={"metodo": "personalizada", "total_anual": "1"})
    assert r.status_code == 422


def test_api_cenarios_premissas_aplicar_e_historico(cliente):  # noqa: F811
    h = _token(cliente)
    did = _demonstrativo(cliente, h)
    c = cliente.get(f"/demonstrativos/{did}/cenarios", headers=h).json()
    tot = {x["nome"]: D(x["total_anual"]) for x in c["cenarios"]}
    assert tot == {"conservador": D(21250), "realista": D(25000), "otimista": D(27500)}
    assert c["metodo_base"] == "uniforme" and all(x["premissas"]["padrao"] for x in c["cenarios"])
    real = next(x for x in c["cenarios"] if x["nome"] == "realista")
    assert real["confere_com_produtos"] and real["capacidade"][0]["utilizacao"][0] == "92.56"

    # Premissas configuradas pelo usuário: otimista +10% quantidade, +5% preço, implantação gradual.
    r = cliente.put(f"/demonstrativos/{did}/cenarios/otimista", headers=h, json={
        "variacao_quantidade": "10", "variacao_preco": "5", "metodo": "implantacao_gradual",
        "percentual_inicial": "50", "meses_ate_estabilizar": 4, "justificativa": "Contrato com 2 escolas",
        "motivo": "Premissas do cliente"})
    assert r.status_code == 200, r.text
    ot = next(x for x in r.json()["cenarios"] if x["nome"] == "otimista")
    assert ot["total_anual"] == "28875.00" and ot["projecao"]["receitas_mensais"][0] == "1312.50"
    assert ot["premissas"]["padrao"] is False and ot["projecao"]["metodo"] == "rampa"
    assert any(a["nivel"] == "erro" and "capacidade" in a["mensagem"] for a in ot["avisos"])
    assert not ot["confere_com_produtos"]

    # Cenário que não fecha com os produtos não entra no documento.
    r = cliente.post(f"/demonstrativos/{did}/cenarios/otimista/aplicar", headers=h, json={})
    assert r.status_code == 409 and "ajuste quantidades" in r.json()["detail"]
    # Realista (total = produtos) entra; meses gravados e cenário registrado.
    r = cliente.post(f"/demonstrativos/{did}/cenarios/realista/aplicar", headers=h, json={"mes_inicial": "2027-01-01"})
    assert r.status_code == 200, r.text
    v = r.json()["versao"]
    assert v["total_meses"] == "25000.00" and v["diferenca"] == "0.00"
    p = cliente.get(f"/demonstrativos/{did}/projecao", headers=h).json()
    assert p["cenario"] == "realista" and p["indicadores"]["media_mensal"] == "2083.33"
    hist = cliente.get(f"/demonstrativos/{did}/historico", headers=h).json()
    assert any(x["entidade"] == "premissa_cenario" and x["campo"] == "variacao_quantidade" for x in hist)

    # Método inválido nas premissas é recusado sem gravar.
    r = cliente.put(f"/demonstrativos/{did}/cenarios/conservador", headers=h, json={"metodo": "progressiva"})
    assert r.status_code == 422
    c = cliente.get(f"/demonstrativos/{did}/cenarios", headers=h).json()
    assert next(x for x in c["cenarios"] if x["nome"] == "conservador")["premissas"]["padrao"] is True
    assert cliente.put(f"/demonstrativos/{did}/cenarios/pessimo", headers=h, json={}).status_code == 404


def test_api_capacidade_vira_pendencia_do_demonstrativo(cliente):  # noqa: F811
    h = _token(cliente)
    did = _demonstrativo(cliente, h)
    d = cliente.post(f"/demonstrativos/{did}/projecao", headers=h, json={"metodo": "constante"}).json()
    assert not [p for p in d["pendencias"] if p["campo"] == "capacidade"]
    assert d["versao"]["itens"][0]["capacidade_mensal"] == "9.00"
    # Implantação gradual (10% no mês 1, estável no mês 4): pesos 0,1 + 0,4 + 0,7 + 9 × 1 = 10,2
    # -> mês normal 25.000 / 10,2 = 2.450,98 -> 100 × 2.450,98 / 25.000 = 9,80 camisetas > 9 por mês.
    d = cliente.post(f"/demonstrativos/{did}/projecao", headers=h,
                     json={"metodo": "implantacao_gradual", "percentual_inicial": "10", "meses_ate_estabilizar": 4}).json()
    cap = [p for p in d["pendencias"] if p["campo"] == "capacidade"]
    assert cap and cap[0]["nivel"] == "erro" and "Camiseta" in cap[0]["mensagem"]
    # Mês sem receita gera aviso de coerência.
    meses = ["0"] + ["2272.72"] * 10 + ["2272.80"]
    d = cliente.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"receitas_mensais": meses}).json()
    assert any(p["nivel"] == "aviso" and "Meses sem receita: 1" in p["mensagem"] for p in d["pendencias"])

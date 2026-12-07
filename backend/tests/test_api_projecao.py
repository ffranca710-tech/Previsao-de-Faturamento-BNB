"""Etapa 4: projetor de 12 meses e perfis de sazonalidade pela API."""
from decimal import Decimal

from tests.test_api import EMPRESA, _token, cliente  # noqa: F401  (fixture)

ITENS = {"itens": [{"nome": "Serviço A", "quantidade_ano": "30", "valor_unitario": "7000"},
                   {"nome": "Serviço B", "quantidade_ano": "10", "valor_unitario": "333.33"}]}
FATORES = ["0.8", "0.8", "0.9", "1", "1", "1", "1.1", "1.1", "1", "1", "1.1", "1.2"]


def _demonstrativo(c, h):
    eid = c.post("/empresas", headers=h, json=EMPRESA).json()["id"]
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json=ITENS)
    return did


def test_simular_nao_grava_e_fecha_total(cliente):  # noqa: F811
    h = _token(cliente)
    r = cliente.post("/calculo/projetar", headers=h, json={"metodo": "rampa", "total_anual": "213333.30",
                                                            "percentual_inicial": "40", "meses_ate_estabilizar": 6})
    assert r.status_code == 200, r.text
    p = r.json()
    meses = [Decimal(x) for x in p["receitas_mensais"]]
    assert sum(meses) == Decimal("213333.30") and meses[0] < meses[5] and meses[5] == meses[6]
    assert len(p["memoria"]) == 12 and "fecha o total" in p["memoria"][-1]["formula"]


def test_parametros_invalidos(cliente):  # noqa: F811
    h = _token(cliente)
    assert cliente.post("/calculo/projetar", headers=h, json={"metodo": "rampa", "total_anual": "1000",
                                                               "percentual_inicial": "0", "meses_ate_estabilizar": 3}).status_code == 422
    assert cliente.post("/calculo/projetar", headers=h, json={"metodo": "crescimento", "total_anual": "1000",
                                                               "taxa_mensal": "-60"}).status_code == 422
    assert cliente.post("/calculo/projetar", headers=h, json={"metodo": "xyz", "total_anual": "1"}).status_code == 422
    assert cliente.post("/calculo/projetar", headers=h, json={"metodo": "uniforme"}).status_code == 422


def test_aplicar_grava_cenario_memoria_e_historico(cliente):  # noqa: F811
    h = _token(cliente)
    did = _demonstrativo(cliente, h)
    assert cliente.get(f"/demonstrativos/{did}/projecao", headers=h).json() is None
    d = cliente.post(f"/demonstrativos/{did}/projecao", headers=h,
                     json={"metodo": "crescimento", "taxa_mensal": "2", "mes_inicial": "2027-01-01"}).json()
    assert d["versao"]["total_meses"] == "213333.30" and d["versao"]["diferenca"] == "0.00"
    p = cliente.get(f"/demonstrativos/{did}/projecao", headers=h).json()
    assert p["metodo"] == "crescimento" and p["parametros"] == {"taxa_mensal": "2"}
    assert p["receitas_mensais"] == d["versao"]["receitas_mensais"] and p["mes_inicial"] == "2027-01-01"
    hist = cliente.get(f"/historico/demonstrativo/{did}", headers=h).json()
    assert hist  # histórico de alterações existe

    # Ajuste manual de um mês: a memória passa a registrar valores informados pelo usuário.
    meses = d["versao"]["receitas_mensais"]
    meses[0] = str(Decimal(meses[0]) + 1)
    cliente.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"receitas_mensais": meses})
    p = cliente.get(f"/demonstrativos/{did}/projecao", headers=h).json()
    assert p["metodo"] == "manual" and p["memoria"][0]["formula"].startswith("Informado pelo usuário")


def test_sazonalidade_exige_aprovacao(cliente):  # noqa: F811
    h = _token(cliente)
    did = _demonstrativo(cliente, h)
    assert cliente.post("/sazonalidades", headers=h, json={"codigo_cnae": "8690-9/01", "fatores": FATORES,
                                                            "fonte": "curta"}).status_code == 422
    assert cliente.post("/sazonalidades", headers=h, json={"codigo_cnae": "8690-9/01", "fatores": FATORES[:11],
                                                            "fonte": "Histórico de faturamento 2023-2025"}).status_code == 422
    s = cliente.post("/sazonalidades", headers=h, json={"codigo_cnae": "8690-9/01", "fatores": FATORES,
                                                         "fonte": "Histórico de faturamento 2023-2025 da empresa"}).json()
    assert s["aprovado"] is False
    corpo = {"metodo": "sazonal", "sazonalidade_id": s["id"]}
    assert cliente.post(f"/demonstrativos/{did}/projecao", headers=h, json=corpo).status_code == 422
    s = cliente.post(f"/sazonalidades/{s['id']}/aprovar", headers=h).json()
    assert s["aprovado"] is True
    d = cliente.post(f"/demonstrativos/{did}/projecao", headers=h, json=corpo).json()
    meses = [Decimal(x) for x in d["versao"]["receitas_mensais"]]
    assert sum(meses) == Decimal("213333.30") and meses[11] > meses[0]
    assert "Fonte: Histórico" in cliente.get(f"/demonstrativos/{did}/projecao", headers=h).json()["descricao"]
    # alterar o perfil desfaz a aprovação
    s = cliente.put(f"/sazonalidades/{s['id']}", headers=h, json={"codigo_cnae": "8690-9/01", "fatores": FATORES,
                                                                   "fonte": "Histórico revisado 2023-2025"}).json()
    assert s["aprovado"] is False
    assert len(cliente.get("/sazonalidades?cnae=8690-9/01", headers=h).json()) == 1


def test_contador_cadastra_mas_nao_aprova_sazonalidade(cliente):  # noqa: F811
    from tests.test_api import SENHA
    h = _token(cliente)
    cliente.post("/usuarios", headers=h, json={"nome": "Cont", "email": "cont@exemplo.com.br", "senha": SENHA,
                                               "papel": "contador"})
    ct = _token(cliente, "cont@exemplo.com.br")
    s = cliente.post("/sazonalidades", headers=ct, json={"codigo_cnae": "4781-4/00", "fatores": FATORES,
                                                          "fonte": "Estudo setorial de varejo de vestuário"})
    assert s.status_code == 201
    assert cliente.post(f"/sazonalidades/{s.json()['id']}/aprovar", headers=ct).status_code == 403


def test_historico_do_demonstrativo_inclui_itens_removidos(cliente):  # noqa: F811
    h = _token(cliente)
    did = _demonstrativo(cliente, h)
    cliente.put(f"/demonstrativos/{did}/conteudo", headers=h,
                json={"itens": [{"nome": "Só um", "quantidade_ano": "1", "valor_unitario": "10"}], "motivo": "Revisão"})
    hist = cliente.get(f"/demonstrativos/{did}/historico", headers=h).json()
    assert any(x["entidade"] == "item_produto" and x["acao"] == "excluir" and x["valor_anterior"] == "Serviço B"
               for x in hist)
    assert any(x["motivo"] == "Revisão" for x in hist) and hist[0]["usuario"] is not None
    assert not any(x["campo"] in ("id", "versao_id") for x in hist)

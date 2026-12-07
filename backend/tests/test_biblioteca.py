"""Etapa 5: biblioteca de justificativas por CNAE e uso no demonstrativo."""
import pytest

from app import biblioteca, cnae
from tests.test_api import EMPRESA, SENHA, _token, cliente  # noqa: F401  (fixture)


@pytest.fixture
def c(cliente):  # noqa: F811
    with cliente.Sessao() as s:
        cnae.importar(s)
        biblioteca.carregar_iniciais(s)
        s.commit()
    return cliente


def _aprovar_todos(c, h):
    for m in c.get("/modelos?status=rascunho", headers=h).json():
        assert c.post(f"/modelos/{m['id']}/aprovar", headers=h).status_code == 200


def test_busca_cnae_pela_api(c):
    h = _token(c)
    r = c.get("/cnae", params={"q": "salão de beleza"}, headers=h).json()
    assert r[0]["codigo"] == "9602-5/01" and r[0]["divisao_descricao"]
    assert c.get("/cnae/9602-5/01", headers=h).json()["classe"] == "9602-5"
    assert c.get("/cnae/9602-5/77", headers=h).status_code == 404
    info = c.get("/cnae/tabela", headers=h).json()
    assert info["subclasses"] == 1332 and info["versao"] == "2.3" and len(info["sha256"]) == 64


def test_cnae_inexistente_e_recusado(c):
    h = _token(c)
    assert c.post("/empresas", headers=h, json={**EMPRESA, "cnae_principal": "8690-9/77"}).status_code == 422
    assert c.post("/empresas", headers=h, json=EMPRESA).status_code == 201


def test_modelos_iniciais_entram_como_rascunho(c):
    h = _token(c)
    todos = c.get("/modelos", headers=h).json()
    assert len(todos) == 27 and {m["status"] for m in todos} == {"rascunho"}
    # nenhum fato pronto: o fato do cliente vem de lacuna ou de campo do questionário do demonstrativo
    from app.justificativas import CAMPOS
    assert all(m["lacunas"] > 0 or any(f"{{{{{k}}}}}" in m["texto"] for k in CAMPOS) for m in todos)
    assert {m["nivel_texto"] for m in todos} == {"sintetico", "tecnico", "completo"}
    assert {m["nivel"] for m in todos} == {"geral", "divisao"}


def test_validacao_de_modelo(c):
    h = _token(c)
    base = {"codigo_cnae": "96", "secao": "clientes", "titulo": "Teste", "texto": "Clientes de {{municipio_uf}}."}
    assert c.post("/modelos", headers=h, json=base).status_code == 201
    assert c.post("/modelos", headers=h, json={**base, "codigo_cnae": "8690-9/77"}).status_code == 422
    assert c.post("/modelos", headers=h, json={**base, "codigo_cnae": "1234"}).status_code == 422
    assert c.post("/modelos", headers=h, json={**base, "secao": "outra"}).status_code == 422
    r = c.post("/modelos", headers=h, json={**base, "texto": "Fatura {{faturamento}}"})
    assert r.status_code == 422 and "faturamento" in r.json()["detail"]


def test_alterar_gera_versao_e_exige_nova_aprovacao(c):
    h = _token(c)
    m = c.post("/modelos", headers=h, json={"codigo_cnae": "9602-5", "secao": "clientes", "titulo": "Salão",
                                            "texto": "Clientes do bairro [preencher: bairro]."}).json()
    m = c.post(f"/modelos/{m['id']}/aprovar", headers=h).json()
    assert m["status"] == "aprovado" and m["aprovado_por"]
    m = c.put(f"/modelos/{m['id']}", headers=h, json={"codigo_cnae": "9602-5", "secao": "clientes", "titulo": "Salão",
                                                       "texto": "Clientes dos bairros [preencher: bairros]."}).json()
    assert m["versao"] == 2 and m["status"] == "rascunho" and m["aprovado_por"] is None
    hist = c.get(f"/historico/modelo_justificativa/{m['id']}", headers=h).json()
    assert any("bairro]" in str(x) for x in hist)                     # versão anterior preservada no histórico


def test_contador_nao_aprova_modelo(c):
    h = _token(c)
    c.post("/usuarios", headers=h, json={"nome": "Cont", "email": "cont@exemplo.com.br", "senha": SENHA, "papel": "contador"})
    ct = _token(c, "cont@exemplo.com.br")
    m = c.post("/modelos", headers=ct, json={"codigo_cnae": "*", "secao": "clientes", "titulo": "Xyz", "texto": "Y"}).json()
    assert c.post(f"/modelos/{m['id']}/aprovar", headers=ct).status_code == 403


def test_uso_no_demonstrativo_com_lacunas(c):
    h = _token(c)
    eid = c.post("/empresas", headers=h, json={**EMPRESA, "cnae_principal": "4781-4/00"}).json()["id"]
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    assert c.get(f"/demonstrativos/{did}/modelos", headers=h).json() == []   # rascunhos não aparecem
    _aprovar_todos(c, h)
    sug = c.get(f"/demonstrativos/{did}/modelos", params={"secao": "canais_venda"}, headers=h).json()
    # do mais específico (divisão 47) ao geral
    assert [s["modelo"]["codigo_cnae"] for s in sug] == ["47", "*", "*", "*", "*"]
    tecnico = c.get(f"/demonstrativos/{did}/modelos", params={"secao": "canais_venda", "nivel_texto": "sintetico"},
                    headers=h).json()
    assert [s["modelo"]["titulo"] for s in tecnico] == ["Canais (sintético, com dados informados)"]
    assert "FORTALEZA - CE" in sug[0]["texto_preenchido"] and sug[0]["lacunas"]
    # CNAE informado no demonstrativo prevalece sobre o da empresa
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"cnae": "5611-2/01", "atividade": "Restaurante"})
    sug = c.get(f"/demonstrativos/{did}/modelos", params={"secao": "canais_venda"}, headers=h).json()
    assert sug[0]["modelo"]["codigo_cnae"] == "56"

    mid = sug[0]["modelo"]["id"]
    assert c.post(f"/demonstrativos/{did}/textos/clientes/usar-modelo/{mid}", headers=h).status_code == 422
    d = c.post(f"/demonstrativos/{did}/textos/canais_venda/usar-modelo/{mid}", headers=h).json()
    t = d["versao"]["textos"]["canais_venda"]
    assert t["origem"] == "biblioteca" and t["status"] == "sugerido" and "[preencher:" in t["texto"]
    assert any(p["campo"] == "canais_venda" and "lacuna" in p["mensagem"] for p in d["pendencias"])
    r = c.post(f"/demonstrativos/{did}/textos/canais_venda/aprovar", headers=h)
    assert r.status_code == 409 and "lacunas" in r.json()["detail"]

    # o usuário completa com dados reais e então aprova
    texto = t["texto"].replace("[preencher: nº]", "40")
    import re
    texto = re.sub(r"\[preencher:[^\]]*\]", "dado real", texto)
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"textos": {"canais_venda": texto}})
    d = c.post(f"/demonstrativos/{did}/textos/canais_venda/aprovar", headers=h).json()
    assert d["versao"]["textos"]["canais_venda"]["status"] == "aprovado"


def test_campo_sem_dado_vira_lacuna():
    assert biblioteca.preencher("A {{atividade}} em {{municipio_uf}}", {"municipio_uf": "CRATO - CE"}) == \
        "A [preencher: atividade] em CRATO - CE"

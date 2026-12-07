"""Etapa 3: ciclo completo do demonstrativo pela API."""
import shutil

import pytest

from tests.test_api import EMPRESA, SENHA, _token, cliente  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice não instalado")

TEXTOS = {"comentario_receita": "Receita distribuída de forma uniforme.", "canais_venda": "Atendimento presencial.",
          "clientes": "Pessoas físicas do município.", "experiencia": "Sócio com experiência no ramo.",
          "origem_recursos": "Capital próprio dos sócios."}
CONTEUDO = {"data_demonstrativo": "2026-12-07", "atividade": "Atividade de teste", "cnae": "8690-9/01",
            "itens": [{"nome": "Serviço A", "quantidade_ano": "30", "valor_unitario": "7000"},
                      {"nome": "Serviço B", "quantidade_ano": "10", "valor_unitario": "333.33"}],
            "textos": TEXTOS}


@pytest.fixture
def preparado(cliente, tmp_path, monkeypatch):  # noqa: F811
    from app.config import config
    monkeypatch.setattr(config(), "pasta_documentos", str(tmp_path / "docs"))
    h = _token(cliente)
    eid = cliente.post("/empresas", headers=h, json=EMPRESA).json()["id"]
    pid = cliente.post("/profissionais", headers=h, json={"nome": "Profissional Teste", "conselho": "CRC",
                                                            "registro": "000000/O-0", "uf": "CE"}).json()["id"]
    return cliente, h, eid, pid


def test_ciclo_completo(preparado):
    c, h, eid, pid = preparado
    d = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()
    did = d["id"]
    assert d["status"] == "rascunho" and d["versao"]["tipo"] == "original"
    assert any(p["campo"] == "profissional" for p in d["pendencias"])

    d = c.put(f"/demonstrativos/{did}/profissional/{pid}", headers=h).json()
    d = c.put(f"/demonstrativos/{did}/conteudo", headers=h, json=CONTEUDO).json()
    assert d["versao"]["itens"][1]["valor_total"] == "3333.30"
    assert d["versao"]["total_produtos"] == "213333.30"

    dist = c.post("/calculo/distribuir-uniforme", headers=h, json={"total_anual": d["versao"]["total_produtos"]}).json()
    assert dist["receitas_mensais"][:2] == ["17777.78"] * 2 and dist["receitas_mensais"][-1] == "17777.72" and len(dist["memoria"]) == 12
    d = c.post(f"/demonstrativos/{did}/projecao", headers=h, json={"metodo": "uniforme"}).json()
    assert d["versao"]["receitas_mensais"] == dist["receitas_mensais"] and d["versao"]["diferenca"] == "0.00"

    # textos ainda não aprovados bloqueiam a aprovação
    r = c.post(f"/demonstrativos/{did}/aprovar", headers=h)
    assert r.status_code == 409 and "não aprovado" in r.json()["detail"]
    for secao in TEXTOS:
        d = c.post(f"/demonstrativos/{did}/textos/{secao}/aprovar", headers=h).json()
    assert {t["status"] for t in d["versao"]["textos"].values()} == {"aprovado"}
    assert [p for p in d["pendencias"] if p["nivel"] == "erro"] == []

    prev = c.get(f"/demonstrativos/{did}/previa.pdf", headers=h)
    assert prev.status_code == 200 and prev.content[:4] == b"%PDF"

    d = c.post(f"/demonstrativos/{did}/aprovar", headers=h).json()
    assert d["status"] == "aprovado" and len(d["versao"]["hash_conteudo"]) == 64
    assert c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"atividade": "x"}).status_code == 409
    assert c.post(f"/demonstrativos/{did}/projecao", headers=h, json={"metodo": "uniforme"}).status_code == 409

    d = c.post(f"/demonstrativos/{did}/emitir", headers=h, json={"formatos": ["xlsx", "pdf", "xls"]}).json()
    assert d["status"] == "emitido"
    docs = {x["tipo"]: x for x in d["versao"]["documentos"]}
    assert set(docs) == {"xlsx", "pdf", "xls"}
    pdf = c.get(f"/documentos/{docs['pdf']['id']}", headers=h)
    import hashlib
    assert hashlib.sha256(pdf.content).hexdigest() == docs["pdf"]["sha256"] == pdf.headers["x-sha256"]

    # retificadora: nova versão, original preservada, justificativa exigida
    d = c.post(f"/demonstrativos/{did}/retificar", headers=h, json={"motivo": "Ajuste pedido pelo banco"}).json()
    assert d["versao_atual"] == 2 and d["versao"]["tipo"] == "retificadora" and d["status"] == "rascunho"
    assert "comentario_receita" not in d["versao"]["textos"]
    assert d["versao"]["documentos"] == []
    assert [v["tipo"] for v in d["versoes"]] == ["original", "retificadora"]
    assert any(p["campo"] == "comentario_receita" for p in d["pendencias"])
    proj = c.get(f"/demonstrativos/{did}/projecao", headers=h).json()
    assert proj["metodo"] == "uniforme" and proj["receitas_mensais"] == dist["receitas_mensais"]

    lista = c.get("/demonstrativos", headers=h).json()
    assert lista[0]["id"] == did and lista[0]["tipo"] == "retificadora"


def test_editar_texto_aprovado_volta_para_editado(preparado):
    c, h, eid, pid = preparado
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid, "profissional_id": pid}).json()["id"]
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"textos": {"clientes": "A"}})
    c.post(f"/demonstrativos/{did}/textos/clientes/aprovar", headers=h)
    d = c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"textos": {"clientes": "B"}}).json()
    assert d["versao"]["textos"]["clientes"]["status"] == "editado"


def test_validacoes_de_entrada(preparado):
    c, h, eid, pid = preparado
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    url = f"/demonstrativos/{did}/conteudo"
    assert c.put(url, headers=h, json={"itens": [{"nome": "x", "quantidade_ano": "1"}] * 7}).status_code == 422
    assert c.put(url, headers=h, json={"receitas_mensais": ["1"] * 11}).status_code == 422
    assert c.put(url, headers=h, json={"itens": [{"nome": "x", "valor_unitario": "-1"}]}).status_code == 422
    assert c.put(url, headers=h, json={"itens": [{"nome": "x", "valor_unitario": "1.001"}]}).status_code == 422
    assert c.put(url, headers=h, json={"textos": {"outra": "x"}}).status_code == 422
    assert c.post("/demonstrativos", headers=h, json={"empresa_id": 999}).status_code == 422
    assert c.post(f"/demonstrativos/{did}/emitir", headers=h, json={}).status_code == 409


def test_revisor_aprova_mas_nao_edita(preparado):
    c, h, eid, pid = preparado
    c.post("/usuarios", headers=h, json={"nome": "Rev", "email": "rev@exemplo.com.br", "senha": SENHA, "papel": "revisor"})
    rev = _token(c, "rev@exemplo.com.br")
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    assert c.put(f"/demonstrativos/{did}/conteudo", headers=rev, json={"atividade": "x"}).status_code == 403
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"textos": {"clientes": "A"}})
    assert c.post(f"/demonstrativos/{did}/textos/clientes/aprovar", headers=rev).status_code == 200

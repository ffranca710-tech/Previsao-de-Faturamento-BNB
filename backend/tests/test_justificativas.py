"""Etapa 2 (complemento): dados reais por campo, níveis sintético/técnico/completo, conferência
contra invenção e integração com o cadastro da empresa. Dados FICTÍCIOS; IA com cliente falso."""
import json

import pytest

from app import biblioteca, cnae, ia, justificativas as J
from app.models import HistoricoAlteracao, UsoIA
from tests.test_api import EMPRESA, _token, cliente  # noqa: F401  (fixture)
from tests.test_ia import Falso


@pytest.fixture
def c(cliente, monkeypatch):  # noqa: F811
    with cliente.Sessao() as s:
        cnae.importar(s)
        biblioteca.carregar_iniciais(s)
        s.commit()
    falso = Falso()
    monkeypatch.setattr(ia, "fabrica_cliente", lambda: falso)
    cliente.falso = falso
    return cliente


CANAIS = {"canais": ["loja física/balcão", "WhatsApp/telefone"], "participacao_canais": "balcão 70%, WhatsApp 30%",
          "ponto_comercial": "loja de 60 m² no Centro", "formas_pagamento": "cartão, Pix e dinheiro"}
RECURSOS = {"valor_recursos_proprios": "25.000,00", "origens": ["poupança/aplicações financeiras"],
            "disponibilidade": "já disponível em conta", "comprovacao": "extratos bancários",
            "aplicacao_recursos": "compra do estoque inicial"}


def _demonstrativo(c, h, cnae_principal="4781-4/00", secundarios=()):
    eid = c.post("/empresas", headers=h, json={**EMPRESA, "cnae_principal": cnae_principal,
                                              "cnaes_secundarios": list(secundarios)}).json()["id"]
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={
        "atividade": "Loja de roupas femininas",
        "itens": [{"nome": "Vestidos", "quantidade_ano": "300", "valor_unitario": "150"}]})
    c.post(f"/demonstrativos/{did}/projecao", headers=h, json={"metodo": "uniforme"})
    return did


def _aprovar_modelos(c, h):
    for m in c.get("/modelos?status=rascunho", headers=h).json():
        c.post(f"/modelos/{m['id']}/aprovar", headers=h)


# ---------------------------------------------------------------- questionário

def test_questionario_valida_tipos_e_opcoes():
    assert J.validar("origem_recursos", RECURSOS)["valor_recursos_proprios"] == "25000.00"
    assert J.validar("origem_recursos", {"valor_recursos_proprios": "1234.5"})["valor_recursos_proprios"] == "1234.50"
    assert J.validar("experiencia", {"anos_atividade": "8", "formacao": "  técnico   em  moda "}) == \
        {"anos_atividade": 8, "formacao": "técnico em moda"}
    assert J.validar("canais_venda", {"canais": ["WhatsApp/telefone", "loja física/balcão"], "ponto_comercial": ""}) == \
        {"canais": ["loja física/balcão", "WhatsApp/telefone"]}             # ordem da lista oficial; vazio sai
    for secao, dados, erro in [
        ("canais_venda", {"canais": ["telepatia"]}, "opções"),
        ("canais_venda", {"inventado": "x"}, "desconhecidos"),
        ("origem_recursos", {"valor_recursos_proprios": "abc"}, "inválido"),
        ("origem_recursos", {"valor_recursos_proprios": "10,555"}, "2 casas"),
        ("origem_recursos", {"disponibilidade": "talvez"}, "opções"),
        ("experiencia", {"anos_atividade": "muitos"}, "inteiro"),
        ("clientes", {"contratos": "x" * 1001}, "1000"),
        ("secao_x", {}, "desconhecida"),
    ]:
        with pytest.raises(J.InformacaoInvalida, match=erro):
            J.validar(secao, dados)


def test_variaveis_para_os_modelos():
    v = J.variaveis({"canais_venda": J.validar("canais_venda", CANAIS),
                     "origem_recursos": J.validar("origem_recursos", RECURSOS),
                     "experiencia": {"anos_atividade": 1}})
    assert v["canais"] == "loja física/balcão e WhatsApp/telefone"
    assert v["valor_recursos_proprios"] == "R$ 25.000,00" and v["anos_atividade"] == "1 ano"


@pytest.mark.parametrize("texto, esperado", [
    ("Vendas de R$ 45.000,00, 70% no balcão e 30% no WhatsApp.", []),
    ("Recursos de R$ 25.000,00 já disponíveis.", []),
    ("Atende 15 clientes fixos.", ["15"]),
    ("Contrato de R$ 1.200,00 com a prefeitura.", ["R$ 1.200,00"]),
    ("Empresa fundada em 2019.", ["2019"]),
    ("No 12º mês e no mês 3, [preencher: 2020 ou outro ano].", []),
    ("Crescimento de 5% ao mês.", ["5%"]),
])
def test_conferencia_de_numeros_sem_fonte(texto, esperado):
    pacote = {"total_produtos": "45000.00", "informacoes_da_secao": {"Participação": "balcão 70%, WhatsApp 30%",
                                                                     "Valor": "R$ 25.000,00"}}
    assert J.numeros_sem_fonte(texto, pacote) == esperado


# ---------------------------------------------------------------- API: dados, modelos e níveis

def test_informacoes_gravadas_com_historico_e_validacao(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    q = c.get("/justificativas/questionarios", headers=h).json()
    assert set(q["secoes"]) == {"canais_venda", "clientes", "experiencia", "origem_recursos", "comentario_receita"}
    assert q["niveis"] == {"sintetico": "Sintético", "tecnico": "Técnico", "completo": "Completo"}
    r = c.put(f"/demonstrativos/{did}/informacoes/canais_venda", headers=h, json=CANAIS)
    assert r.status_code == 200, r.text
    assert r.json()["versao"]["informacoes"]["canais_venda"]["participacao_canais"] == "balcão 70%, WhatsApp 30%"
    assert c.put(f"/demonstrativos/{did}/informacoes/canais_venda", headers=h,
                 json={"canais": ["telepatia"]}).status_code == 422
    c.put(f"/demonstrativos/{did}/informacoes/canais_venda", headers=h, json={**CANAIS, "formas_pagamento": "só Pix"})
    with c.Sessao() as s:
        hist = s.query(HistoricoAlteracao).filter_by(entidade="informacao_secao", acao="alterar").all()
        assert hist and hist[0].motivo == "Dados informados: canais_venda" and "só Pix" in hist[0].valor_novo


@pytest.mark.parametrize("nivel, titulo", [("sintetico", "Canais (sintético, com dados informados)"),
                                           ("tecnico", "Canais (técnico, com dados informados)"),
                                           ("completo", "Canais (completo, com dados informados)")])
def test_modelo_preenchido_com_dados_reais_em_cada_nivel(c, nivel, titulo):
    h = _token(c)
    did = _demonstrativo(c, h)
    _aprovar_modelos(c, h)
    sug = c.get(f"/demonstrativos/{did}/modelos", params={"secao": "canais_venda", "nivel_texto": nivel},
                headers=h).json()
    assert titulo in [s["modelo"]["titulo"] for s in sug]
    assert all(s["modelo"]["nivel_texto"] == nivel for s in sug)
    assert next(s for s in sug if s["modelo"]["titulo"] == titulo)["lacunas"]   # sem dados: lacunas, nada inventado
    c.put(f"/demonstrativos/{did}/informacoes/canais_venda", headers=h,
          json={**CANAIS, "canais_detalhes": "entrega no bairro"})
    s = next(x for x in c.get(f"/demonstrativos/{did}/modelos", params={"secao": "canais_venda",
             "nivel_texto": nivel}, headers=h).json() if x["modelo"]["titulo"] == titulo)
    assert s["lacunas"] == [] and "loja física/balcão e WhatsApp/telefone" in s["texto_preenchido"]
    d = c.post(f"/demonstrativos/{did}/textos/canais_venda/usar-modelo/{s['modelo']['id']}", headers=h).json()
    assert d["versao"]["textos"]["canais_venda"]["nivel"] == nivel
    r = c.post(f"/demonstrativos/{did}/textos/canais_venda/aprovar", headers=h)
    assert r.status_code == 200 and r.json()["versao"]["textos"]["canais_venda"]["status"] == "aprovado"


def test_niveis_tem_tamanhos_crescentes():
    cap = 480
    assert J.limite("canais_venda", "sintetico", cap) < J.limite("canais_venda", "tecnico", cap) \
        < J.limite("canais_venda", "completo", cap) <= cap


# ---------------------------------------------------------------- IA

def test_ia_recebe_dados_da_secao_nivel_e_cnaes_do_cadastro(c):
    h = _token(c)
    did = _demonstrativo(c, h, secundarios=["4782-2/01"])
    c.put(f"/demonstrativos/{did}/informacoes/origem_recursos", headers=h, json=RECURSOS)
    c.falso.resposta = {"texto": "Os recursos próprios de R$ 25.000,00 vêm da poupança e estão disponíveis.",
                        "fatos_usados": ["valor"], "lacunas": []}
    r = c.post(f"/demonstrativos/{did}/textos/origem_recursos/gerar-ia", headers=h, json={"nivel": "sintetico"})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["nivel"] == "sintetico" and corpo["verificacao"]["numeros_sem_fonte"] == []
    assert corpo["demonstrativo"]["versao"]["textos"]["origem_recursos"]["nivel"] == "sintetico"
    pacote = json.loads(c.falso.chamadas[0]["messages"][0]["content"].split("\n", 1)[1])
    assert pacote["informacoes_da_secao"]["Valor dos recursos próprios (R$)"] == "R$ 25.000,00"
    assert pacote["informacoes_da_secao"]["Origem dos recursos"] == ["poupança/aplicações financeiras"]
    assert "SINTÉTICO" in pacote["nivel_texto"] and pacote["limite_caracteres"] == 192
    assert pacote["atividades_secundarias"] == ["Comércio varejista de calçados"]   # do cadastro
    assert pacote["cnae_divisao"].upper().startswith("COMÉRCIO VAREJISTA")
    assert "SOMENTE" in c.falso.chamadas[0]["system"] and "informacoes_da_secao" in c.falso.chamadas[0]["system"]
    enviado = json.dumps(c.falso.chamadas[0], ensure_ascii=False, default=str)
    assert EMPRESA["razao_social"] not in enviado and EMPRESA["representantes"][0]["nome"] not in enviado
    with c.Sessao() as s:
        uso = s.query(UsoIA).one()
        assert uso.nivel == "sintetico" and uso.verificacao["sem_dados_da_secao"] is False


def test_numero_inventado_pela_ia_e_apontado(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    c.put(f"/demonstrativos/{did}/informacoes/clientes", headers=h,
          json={"publico": ["consumidor final (pessoa física)"], "area_atuacao": "Centro e bairros vizinhos"})
    c.falso.resposta = {"texto": "A empresa atende 350 clientes e tem contrato de R$ 80.000,00 com a prefeitura.",
                        "fatos_usados": [], "lacunas": []}
    corpo = c.post(f"/demonstrativos/{did}/textos/clientes/gerar-ia", headers=h, json={"nivel": "completo"}).json()
    assert corpo["verificacao"]["numeros_sem_fonte"] == ["350", "R$ 80.000,00"]
    uso = c.get(f"/demonstrativos/{did}/uso-ia", headers=h).json()[0]
    assert uso["verificacao"]["numeros_sem_fonte"] == ["350", "R$ 80.000,00"] and uso["nivel"] == "completo"


def test_sem_dados_da_secao_a_verificacao_avisa(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    corpo = c.post(f"/demonstrativos/{did}/textos/experiencia/gerar-ia", headers=h, json={}).json()
    assert corpo["nivel"] == "tecnico" and corpo["verificacao"]["sem_dados_da_secao"] is True
    pacote = json.loads(c.falso.chamadas[0]["messages"][0]["content"].split("\n", 1)[1])
    assert pacote["informacoes_da_secao"] == {}
    assert c.post(f"/demonstrativos/{did}/textos/experiencia/gerar-ia", headers=h,
                  json={"nivel": "enorme"}).status_code == 422


def test_dados_pessoais_no_questionario_nao_vao_para_a_ia(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    c.put(f"/demonstrativos/{did}/informacoes/experiencia", headers=h,
          json={"experiencia_anterior": "gerente de loja por 6 anos (contato 529.982.247-25, fulano@exemplo.com.br)"})
    c.post(f"/demonstrativos/{did}/textos/experiencia/gerar-ia", headers=h, json={})
    enviado = json.dumps(c.falso.chamadas[0], ensure_ascii=False)
    assert "529.982.247-25" not in enviado and "fulano@exemplo.com.br" not in enviado
    assert "gerente de loja por 6 anos" in enviado


def test_retificadora_leva_os_dados_informados(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    c.put(f"/demonstrativos/{did}/informacoes/origem_recursos", headers=h, json=RECURSOS)
    with c.Sessao() as s:
        from app.demonstrativo import servico
        from app.models import Demonstrativo
        d = s.get(Demonstrativo, did)
        d.status = "emitido"
        servico.retificar(d, 1)
        s.commit()
        v = servico.versao_atual(d)
        assert v.tipo == "retificadora" and servico.informacoes(v)["origem_recursos"]["valor_recursos_proprios"] == "25000.00"

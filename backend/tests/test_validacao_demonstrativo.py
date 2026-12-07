from decimal import Decimal as D

from app.calculo.motor import Item
from app.demonstrativo.dados import Representante
from app.validacao.demonstrativo import linhas_estimadas, validar
from tests.conftest import dados_ficticios


def erros(d):
    return {p.campo for p in validar(d) if p.nivel == "erro"}


def test_dados_completos_sao_validos():
    assert erros(dados_ficticios()) == set()


def test_totais_diferentes_bloqueiam_sem_motivo():
    d = dados_ficticios(receitas_mensais=[D("1000")] * 12)
    assert "receitas_mensais" in erros(d)
    d.motivo_diferenca = "Receita do primeiro ano limitada pela capacidade instalada."
    assert "receitas_mensais" not in erros(d)


def test_campos_e_documentos():
    d = dados_ficticios(cliente_documento="11.444.777/0001-62", tipo="", data_demonstrativo=None,
                        representantes=[Representante("X", "111.111.111-11")] * 6, atividade=" ")
    assert {"cliente_documento", "tipo", "data_demonstrativo", "representantes",
            "representantes[1].cpf", "atividade"} <= erros(d)
    assert "cliente_documento" in erros(dados_ficticios(cliente_documento="11444777000161"))


def test_limite_de_itens_e_meses():
    d = dados_ficticios(itens=[Item("x", 1, 1)] * 7)
    assert "itens" in erros(d)
    assert "receitas_mensais" in erros(dados_ficticios(receitas_mensais=[D(1)] * 11 + [None]))


def test_retificadora_exige_justificativa():
    d = dados_ficticios(tipo="retificadora")
    d.textos["comentario_receita"] = ""
    assert "comentario_receita" in erros(d)


def test_texto_longo_gera_aviso_e_nao_erro():
    d = dados_ficticios()
    d.textos["canais_venda"] = "palavra " * 200
    pend = validar(d)
    assert [p.campo for p in pend if p.nivel == "aviso"] == ["canais_venda"]
    assert erros(d) == set()


def test_estimativa_de_linhas():
    assert linhas_estimadas("a " * 10, 10) == 2
    assert linhas_estimadas("x" * 25, 10) == 3
    assert linhas_estimadas("um\ndois", 10) == 2


def test_nome_longo_gera_aviso():
    d = dados_ficticios(cliente_nome="EMPRESA COM UM NOME MUITO LONGO QUE NAO CABE NA CELULA LTDA")
    assert [p.campo for p in validar(d) if p.nivel == "aviso"] == ["cliente_nome"]

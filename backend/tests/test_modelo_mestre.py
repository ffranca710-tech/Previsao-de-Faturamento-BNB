"""Prova de fidelidade: o modelo mestre é idêntico ao original do BNB, exceto
células de entrada (vazias) e as 3 correções aprovadas."""
import json

import openpyxl
import pytest

from app.excel.assinatura import assinatura
from app.excel.mapa import PASTA_MODELOS, carregar_mapa

MAPA = carregar_mapa()


@pytest.fixture(scope="module")
def modelo():
    return openpyxl.load_workbook(MAPA.arquivo_modelo)


@pytest.fixture(scope="module")
def ass_original():
    return json.loads((PASTA_MODELOS / "assinatura_original_2021-08-02.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def ass_modelo(modelo):
    return json.loads(json.dumps(assinatura(modelo[MAPA.aba], set(MAPA.celulas_de_entrada())),
                                 ensure_ascii=False, sort_keys=True))


def test_aba_unica(modelo):
    assert modelo.sheetnames == ["Demonstrativo de Receitas"]


@pytest.mark.parametrize("parte", ["mesclagens", "larguras", "alturas", "linhas_ocultas",
                                   "impressao", "protegida", "comentarios"])
def test_estrutura_identica(ass_original, ass_modelo, parte):
    assert ass_modelo[parte] == ass_original[parte]


def test_celulas_identicas_exceto_correcoes(ass_original, ass_modelo):
    correcoes = MAPA.correcoes()
    formatos = MAPA.formatos_autorizados()
    diferencas = []
    for ref, orig in ass_original["celulas"].items():
        mod = ass_modelo["celulas"][ref]
        if ref in correcoes:
            assert orig.get("valor") == correcoes[ref]["original"]
            assert mod.get("valor") == correcoes[ref]["corrigido"]
            orig, mod = {**orig, "valor": None}, {**mod, "valor": None}
            if correcoes[ref].get("estilo_de"):  # estilo copiado da célula irmã
                orig = {**ass_original["celulas"][correcoes[ref]["estilo_de"]], "valor": None}
        if ref in formatos:  # formato autorizado pelo responsável (registrado no mapa)
            assert orig["fmt"] == formatos[ref]["original"] and mod["fmt"] == formatos[ref]["corrigido"]
            orig = {**orig, "fmt": mod["fmt"]}
        if orig != mod:
            diferencas.append(ref)
    assert diferencas == []
    assert len(ass_original["celulas"]) == 91 * 15


def test_entradas_vazias_e_desbloqueadas(modelo):
    ws = modelo[MAPA.aba]
    for ref in MAPA.celulas_de_entrada():
        assert ws[ref].value is None, ref
        assert ws[ref].protection.locked is False, ref


def test_formulas_do_modelo(modelo):
    ws = modelo[MAPA.aba]
    for ref, formula in MAPA.dados["formulas_esperadas"].items():
        assert ws[ref].value == formula
    for linha in MAPA.dados["listas"]["itens"]["linhas"]:
        assert ws[f"M{linha}"].value == f'=IF(AND(J{linha}="",K{linha}=""),"",J{linha}*K{linha})'


def test_sem_vinculo_externo_nem_macros(modelo):
    assert "CmbAgencia" not in modelo.defined_names
    assert not modelo._external_links
    assert modelo.vba_archive is None


def test_impressao_a4_uma_pagina(ass_modelo):
    imp = ass_modelo["impressao"]
    assert imp["area"] == "'Demonstrativo de Receitas'!$C$2:$N$91"
    assert imp["papel"] == 9 and imp["orientacao"] == "portrait"
    assert imp["ajustar_pagina"] and imp["ajustar_largura"] == 1 and imp["ajustar_altura"] == 1

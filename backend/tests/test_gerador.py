"""Etapa 2: geração do Excel e do PDF com a regra de impressão da macro Impr_Dem."""
import hashlib
import re
import shutil
import subprocess
from decimal import Decimal as D

import openpyxl
import pytest

from app.calculo.motor import Item
from app.demonstrativo.dados import Representante
from app.excel.gerador import gerar
from app.validacao.demonstrativo import DemonstrativoInvalido
from tests.conftest import dados_ficticios

pytestmark = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice não instalado")
SEMPRE = [33, 34, 35, 46, 47, 48, 49, 50, 51, 52, 53, 55, 56]   # indicador fixo 0 no modelo


def _texto_pdf(caminho):
    return subprocess.run(["pdftotext", "-layout", str(caminho), "-"], capture_output=True, text=True).stdout


def test_um_representante_tres_itens(tmp_path):
    r = gerar(dados_ficticios(), tmp_path, formatos=("xlsx", "pdf", "xls"))
    # sem 2º a 5º representante, itens 4 a 6 e as assinaturas correspondentes
    assert r.linhas_ocultas == sorted(SEMPRE + [18, 19, 20, 21, 29, 30, 31, 81, 82, 83, 84, 85, 86, 87, 88])
    assert r.total_produtos == r.total_meses == D("1040000.00")
    for a in r.arquivos.values():
        assert a.sha256 == hashlib.sha256(a.caminho.read_bytes()).hexdigest()

    ws = openpyxl.load_workbook(r.arquivos["xlsx"].caminho)["Demonstrativo de Receitas"]
    assert ws.protection.sheet
    assert ws["M26"].value.startswith("=IF(")                      # fórmulas vivas
    assert [r_ for r_ in range(15, 91) if ws.row_dimensions[r_].hidden] == r.linhas_ocultas

    txt = _texto_pdf(r.arquivos["pdf"].caminho)
    info = subprocess.run(["pdfinfo", str(r.arquivos["pdf"].caminho)], capture_output=True, text=True).stdout
    assert re.search(r"^Pages:\s+1$", info, re.M) and "A4" in info
    assert "EMPRESA EXEMPLO LTDA" in txt and "1.040.000,00" in txt and "1,040,000.00" not in txt
    assert "Representante: REPRESENTANTE UM - CPF: 529.982.247-25" in txt
    assert "Obs: Caso a empresa" not in txt                        # linha 33 oculta como na macro
    assert "JUSTIFICATIVA PARA O AJUSTE" not in txt                # 46 a 53 sempre ocultas


def test_quatro_representantes_correcoes_b20_b83_b85(tmp_path):
    reps = [Representante(f"REPRESENTANTE {n}", "529.982.247-25") for n in ("UM", "DOIS", "TRES", "QUATRO")]
    r = gerar(dados_ficticios(representantes=reps), tmp_path, formatos=("pdf",))
    for linha in (18, 19, 20, 79, 80, 81, 82, 83, 84, 85, 86):
        assert linha not in r.linhas_ocultas, linha
    assert {21, 87, 88} <= set(r.linhas_ocultas)
    txt = _texto_pdf(r.arquivos["pdf"].caminho)
    assert "REPRESENTANTE QUATRO" in txt and "Representante: REPRESENTANTE TRES" in txt


def test_retificadora_troca_rotulo(tmp_path):
    r = gerar(dados_ficticios(tipo="retificadora"), tmp_path, formatos=("pdf",))
    assert "Justificativa para o Ajuste das Receitas" in _texto_pdf(r.arquivos["pdf"].caminho)


def test_invalido_nao_gera_arquivo(tmp_path):
    with pytest.raises(DemonstrativoInvalido) as e:
        gerar(dados_ficticios(receitas_mensais=[D("1")] * 12), tmp_path)
    assert any(p.campo == "receitas_mensais" for p in e.value.pendencias)
    assert list(tmp_path.iterdir()) == []


def test_seis_itens_com_centavos(tmp_path):
    itens = [Item(f"Item {i}", D("3"), D("1234.57") + i) for i in range(6)]
    total = sum(i.valor_total for i in itens)
    from app.calculo.motor import distribuir_uniforme
    r = gerar(dados_ficticios(itens=itens, receitas_mensais=distribuir_uniforme(total)[0]), tmp_path,
              formatos=("xlsx",))
    assert r.total_produtos == total and not {26, 27, 28, 29, 30, 31} & set(r.linhas_ocultas)

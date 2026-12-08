"""Teste visual: o PDF gerado pelo sistema a partir dos dados do exemplo do BNB tem que
ser igual, pixel a pixel, ao PDF da planilha original impressa com a regra da macro.
Requer ORIGINAL_BNB_XLS (a planilha tem dados de cliente e não vai para o repositório)."""
import shutil
import subprocess
import tempfile
from pathlib import Path

import openpyxl
import pytest
from PIL import Image, ImageChops

from app.calculo.motor import Item
from app.demonstrativo.dados import DadosDemonstrativo, Representante
from app.excel import libreoffice
from app.excel.gerador import gerar
from app.excel.mapa import carregar_mapa
from app.excel.recalculo import recalcular
from scripts.preparar_modelo import converter_para_xlsx

pytestmark = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice não instalado")
MAPA = carregar_mapa()


def _dados_do_original(ws) -> DadosDemonstrativo:
    v = lambda ref: ws[ref].value  # noqa: E731
    reps = [Representante(v(f"D{l}"), v(f"L{l}")) for l in range(17, 22) if v(f"D{l}")]
    itens = [Item(v(f"D{l}"), v(f"J{l}"), v(f"K{l}")) for l in range(26, 32) if v(f"D{l}")]
    meses = [v(c) for c in MAPA.dados["listas"]["receitas_mensais"]["celulas"]]
    textos = {k: v(MAPA.dados["campos"][k]["celula"]) for k in
              ("comentario_receita", "canais_venda", "clientes", "experiencia", "origem_recursos")}
    return DadosDemonstrativo(
        tipo="original" if v("F7") else "retificadora", cliente_nome=v("D11"), cliente_documento=v("D12"),
        data_demonstrativo=v("K11"), municipio_uf=v("K12"), atividade=v("D13"), profissional=v("H14"),
        representantes=reps, itens=itens, receitas_mensais=meses, textos=textos)


def _png(pdf: Path, saida: Path) -> Image.Image:
    subprocess.run(["pdftoppm", "-r", "100", "-png", "-singlefile", str(pdf), str(saida)], check=True)
    return Image.open(f"{saida}.png").convert("RGB")


def test_pdf_gerado_igual_ao_original_impresso_pela_macro(original_xls, tmp_path):
    ref_xlsx = converter_para_xlsx(original_xls, tmp_path / "original.xlsx")
    ws_valores = openpyxl.load_workbook(ref_xlsx, data_only=True)[MAPA.aba]
    dados = _dados_do_original(ws_valores)

    # Referência: o próprio arquivo do BNB, com as linhas que a macro Impr_Dem oculta.
    wb = openpyxl.load_workbook(ref_xlsx)
    ws = wb[MAPA.aba]
    indicadores = recalcular(ref_xlsx, [f"B{r}" for r in range(15, 91)], MAPA.aba)
    for r in range(15, 91):  # reimplementação independente do laço da macro
        ws.row_dimensions[r].hidden = indicadores[f"B{r}"] in (0, None, "") or 46 <= r <= 53
    MAPA.aplicar_formatos_autorizados(ws)   # única mudança visual autorizada: data K11 em dia/mês/ano
    ref_impressa = tmp_path / "referencia.xlsx"
    wb.save(ref_impressa)
    with tempfile.TemporaryDirectory() as perfil:
        subprocess.run(["soffice", libreoffice.perfil(perfil), "--headless", "--convert-to", "pdf",
                        "--outdir", str(tmp_path), str(ref_impressa)], check=True, capture_output=True)

    gerado = gerar(dados, tmp_path / "gerado", formatos=("pdf",), validar_antes=False)
    a = _png(tmp_path / "referencia.pdf", tmp_path / "a")
    b = _png(gerado.arquivos["pdf"].caminho, tmp_path / "b")
    assert a.size == b.size
    assert ImageChops.difference(a, Image.new("RGB", a.size, "white")).getbbox()  # página não está em branco
    diferenca = ImageChops.difference(a, b)
    assert diferenca.getbbox() is None, f"pixels diferentes em {diferenca.getbbox()}"

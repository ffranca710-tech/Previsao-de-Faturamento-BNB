"""Etapa 5: arquivos Excel e PDF — reabertos e conferidos, editáveis, prévia e downloads."""
import hashlib
import io
import shutil
import zipfile
from datetime import date
from decimal import Decimal as D

import openpyxl
import pytest

from app.calculo.motor import Item
from app.demonstrativo.dados import Representante
from app.excel import conferencia
from app.excel.gerador import gerar
from app.excel.mapa import carregar_mapa
from app.excel.recalculo import recalcular
from tests.conftest import dados_ficticios
from tests.test_api import _token, cliente  # noqa: F401  (fixture)
from tests.test_api_demonstrativo import CONTEUDO, TEXTOS, preparado  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice não instalado")
MAPA = carregar_mapa()

CHEIO = dict(
    representantes=[Representante(f"REPRESENTANTE {n}", c) for n, c in
                    zip(("UM", "DOIS", "TRÊS", "QUATRO", "CINCO"),
                        ("529.982.247-25", "111.444.777-35", "390.533.447-05", "123.456.789-09", "987.654.321-00"))],
    itens=[Item(f"Produto {i}", D(10 * i), D("1234.56")) for i in range(1, 7)],
    data_demonstrativo=date(2027, 3, 5),
)


def _receitas(itens):
    total = sum(i.valor_total for i in itens)
    base = (total / 12).quantize(D("0.01"))
    return [base] * 11 + [total - base * 11]


@pytest.mark.parametrize("tipo", ["original", "retificadora"])
def test_arquivos_exportados_reabertos_e_conferidos(tmp_path, tipo):
    dados = dados_ficticios(tipo=tipo, **CHEIO, receitas_mensais=_receitas(CHEIO["itens"]))
    r = gerar(dados, tmp_path, formatos=("xlsx", "pdf", "xls"))
    c = r.conferencia
    assert c.ok, [v for v in c.itens if not v.ok]
    resumo = c.resumo()
    assert set(resumo["por_arquivo"]) == {"xlsx", "pdf", "xls"} and resumo["total"] >= 70
    grupos = {(v.arquivo, v.grupo) for v in c.itens}
    for g in [("xlsx", "Fórmulas"), ("xlsx", "Valores e campos"), ("xlsx", "Formatação"), ("xlsx", "Impressão"),
              ("xlsx", "Edição"), ("xlsx", "Cálculo"), ("pdf", "Impressão"), ("pdf", "Campos e valores"),
              ("pdf", "Apresentação"), ("xls", "Cálculo")]:
        assert g in grupos, g
    textos = " | ".join(v.verificacao for v in c.itens)
    assert "Data do demonstrativo (dia/mês/ano)" in textos and "Representante 5 e CPF" in textos
    assert "Valor total do item 6 (M31)" in textos


def test_excel_editavel_com_formulas_vivas(tmp_path):
    """O usuário muda um mês no Excel exportado e o total do modelo (D45) recalcula."""
    dados = dados_ficticios()
    r = gerar(dados, tmp_path, formatos=("xlsx",))
    caminho = r.arquivos["xlsx"].caminho
    wb = openpyxl.load_workbook(caminho)
    ws = wb[MAPA.aba]
    assert not ws["D39"].protection.locked and ws["D45"].protection.locked     # campo livre, fórmula protegida
    assert ws["D45"].value == "=SUM(D39:D44)+SUM(H39:H44)" and ws["M26"].value.startswith("=IF(")
    ws["D39"].value = float(ws["D39"].value) + 1000
    ws["J26"].value = 31                                                         # quantidade do item 1: 30 -> 31
    editado = tmp_path / "editado.xlsx"
    wb.save(editado)
    calc = recalcular(editado, ["D45", "M26"], MAPA.aba)
    assert round(calc["D45"], 2) == float(r.total_meses + 1000)
    assert round(calc["M26"], 2) == 31 * 7000


def test_conferencia_reprova_arquivo_adulterado(tmp_path):
    dados = dados_ficticios()
    r = gerar(dados, tmp_path, formatos=("xlsx", "pdf"))
    wb = openpyxl.load_workbook(r.arquivos["xlsx"].caminho)
    ws = wb[MAPA.aba]
    ws["D45"].value = 123                     # fórmula trocada por número
    ws["D11"].value = "OUTRO CLIENTE"         # campo diferente do demonstrativo
    ws.protection.sheet = False               # proteção removida
    ws.print_area = "C2:N60"                  # área de impressão alterada
    ruim = tmp_path / "adulterado.xlsx"
    wb.save(ruim)
    (tmp_path / "ruim.pdf").write_bytes(b"%PDF-1.4 corrompido")
    c = conferencia.conferir_arquivos({"xlsx": ruim, "pdf": tmp_path / "ruim.pdf"}, dados, MAPA, r.linhas_ocultas)
    falhas = {v.verificacao for v in c.itens if not v.ok}
    assert not c.ok
    assert "D45 = =SUM(D39:D44)+SUM(H39:H44)" in falhas
    assert any(f.startswith("Área de impressão") for f in falhas)
    assert "Fórmulas e textos do modelo protegidos" in falhas
    assert any("campos com o valor do demonstrativo" in f for f in falhas)
    assert "Arquivo reabre" in falhas                                          # PDF corrompido
    with pytest.raises(conferencia.ArquivoReprovado, match="reprovado"):
        raise conferencia.ArquivoReprovado(c)


def test_metadados_nao_herdam_autor_do_arquivo_de_origem(tmp_path):
    from pypdf import PdfReader
    r = gerar(dados_ficticios(), tmp_path, formatos=("xlsx", "pdf"))
    assert openpyxl.load_workbook(r.arquivos["xlsx"].caminho).properties.creator.startswith("Sistema")
    assert str(PdfReader(str(r.arquivos["pdf"].caminho)).metadata["/Author"]).startswith("Sistema")


# ---------------------------------------------------------------- prévia e downloads (API)

def _pronto(c, h, eid, pid):
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    c.put(f"/demonstrativos/{did}/profissional/{pid}", headers=h)
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json=CONTEUDO)
    c.post(f"/demonstrativos/{did}/projecao", headers=h, json={"metodo": "constante"})
    for secao in TEXTOS:
        c.post(f"/demonstrativos/{did}/textos/{secao}/aprovar", headers=h)
    return did


def test_previa_antes_da_emissao(preparado):  # noqa: F811
    c, h, eid, pid = preparado
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    assert c.get(f"/demonstrativos/{did}/previa/pdf", headers=h).status_code == 404       # ainda não gerada
    # Prévia de rascunho incompleto: gera e mostra pendências, sem bloquear.
    p = c.post(f"/demonstrativos/{did}/previa", headers=h).json()
    assert p["pendencias"] and p["pronta_para_emitir"] is False

    did = _pronto(c, h, eid, pid)
    p = c.post(f"/demonstrativos/{did}/previa", headers=h).json()
    assert p["pronta_para_emitir"] and p["conferencia"]["ok"] and p["conferencia"]["total"] > 50
    pdf = c.get(f"/demonstrativos/{did}/previa/pdf", headers=h)
    png = c.get(f"/demonstrativos/{did}/previa/png", headers=h)
    xlsx = c.get(f"/demonstrativos/{did}/previa/xlsx", headers=h)
    assert pdf.content[:4] == b"%PDF" and png.content[:8] == b"\x89PNG\r\n\x1a\n" and xlsx.content[:2] == b"PK"
    assert "PREVIA_demonstrativo" in xlsx.headers["content-disposition"]
    ws = openpyxl.load_workbook(io.BytesIO(xlsx.content))[MAPA.aba]
    assert ws["D45"].value == "=SUM(D39:D44)+SUM(H39:H44)" and ws["F7"].value == "X"
    d = c.get(f"/demonstrativos/{did}", headers=h).json()
    assert d["versao"]["documentos"] == []                                           # prévia não é emissão


def test_emissao_downloads_e_pacote(preparado):  # noqa: F811
    c, h, eid, pid = preparado
    did = _pronto(c, h, eid, pid)
    c.post(f"/demonstrativos/{did}/aprovar", headers=h)
    d = c.post(f"/demonstrativos/{did}/emitir", headers=h, json={"formatos": ["xlsx", "pdf", "xls"]}).json()
    docs = d["versao"]["documentos"]
    assert {x["tipo"] for x in docs} == {"xlsx", "pdf", "xls"}
    assert all(x["conferencia_ok"] and x["verificacoes"] > 0 for x in docs)
    pdf = next(x for x in docs if x["tipo"] == "pdf")
    conf = c.get(f"/documentos/{pdf['id']}/conferencia", headers=h).json()
    assert conf["ok"] and {i["arquivo"] for i in conf["itens"]} == {"pdf", "xlsx"}

    # Retificadora emitida: a lista traz as duas versões.
    c.post(f"/demonstrativos/{did}/retificar", headers=h, json={"motivo": "Ajuste pedido pelo banco"})
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"textos": {"comentario_receita": "Ajuste de teste."}})
    c.post(f"/demonstrativos/{did}/textos/comentario_receita/aprovar", headers=h)
    for secao in TEXTOS:
        c.post(f"/demonstrativos/{did}/textos/{secao}/aprovar", headers=h)
    assert c.post(f"/demonstrativos/{did}/aprovar", headers=h).status_code == 200
    c.post(f"/demonstrativos/{did}/emitir", headers=h, json={"formatos": ["pdf"]})
    lista = c.get(f"/demonstrativos/{did}/documentos", headers=h).json()
    assert [(x["versao"], x["versao_tipo"], x["tipo"]) for x in lista][0] == (2, "retificadora", "pdf")
    assert {x["versao"] for x in lista} == {1, 2} and all(x["tamanho"] > 0 for x in lista)

    z = c.get(f"/demonstrativos/{did}/versoes/1/pacote.zip", headers=h)
    assert z.status_code == 200 and "attachment" in z.headers["content-disposition"]
    arq = zipfile.ZipFile(io.BytesIO(z.content))
    nomes = set(arq.namelist())
    assert {"composicao.json", "conferencia.json", "LEIA-ME.txt"} <= nomes and len(nomes) == 6
    leia = arq.read("LEIA-ME.txt").decode()
    for x in docs:
        nome = next(n for n in nomes if n.endswith("." + x["tipo"]))
        assert hashlib.sha256(arq.read(nome)).hexdigest() == x["sha256"] and x["sha256"] in leia
    assert c.get(f"/demonstrativos/{did}/versoes/9/pacote.zip", headers=h).status_code == 404

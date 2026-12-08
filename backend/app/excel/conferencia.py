"""Conferência dos arquivos exportados (Etapa 5).

Depois de gerar, os arquivos são REABERTOS do disco e conferidos de forma independente do
gerador. Se alguma verificação falhar, o arquivo não é entregue.

Excel (.xlsx):
  - abre, tem a aba do modelo e nada mais;
  - fórmulas do modelo presentes, célula a célula (total D45, valor total M26:M31, indicadores da
    coluna B, local/data, rodapés de assinatura);
  - campos preenchidos com exatamente os valores do demonstrativo (texto, data e números);
  - formatação, bordas, mesclagens, larguras, alturas, área e configuração de impressão iguais ao
    modelo (conteúdo institucional) e proteção da planilha com só os campos editáveis liberados;
  - linhas ocultas na impressão = regra da macro Impr_Dem;
  - recálculo pelo LibreOffice do arquivo salvo confere com o motor de cálculo, ao centavo;
  - recalcula ao abrir no Excel; metadados do arquivo sem dados do arquivo de origem.
PDF:
  - 1 página A4 retrato, fontes incorporadas;
  - texto da página contém cada campo preenchido, cada valor no padrão brasileiro e a declaração.
Excel 97 (.xls), se pedido:
  - reaberto (convertido de volta), com os mesmos valores e o mesmo total.
"""
from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import openpyxl

from app.calculo.formato import reais
from app.calculo.motor import CENTAVO, conferir
from app.demonstrativo.dados import DadosDemonstrativo
from app.excel import institucional, libreoffice
from app.excel.mapa import MapaCelulas
from app.excel.recalculo import recalcular

A4 = (595.3, 841.9)          # pontos


class ArquivoReprovado(Exception):
    def __init__(self, conferencia: "Conferencia"):
        self.conferencia = conferencia
        falhas = [f"{v.arquivo}: {v.verificacao} ({v.detalhe})" for v in conferencia.itens if not v.ok]
        super().__init__("Arquivo exportado reprovado na conferência: " + "; ".join(falhas[:5]))


@dataclass
class Verificacao:
    arquivo: str
    grupo: str
    verificacao: str
    ok: bool
    detalhe: str = ""


@dataclass
class Conferencia:
    itens: list[Verificacao] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(v.ok for v in self.itens)

    def add(self, arquivo, grupo, verificacao, ok, detalhe=""):
        self.itens.append(Verificacao(arquivo, grupo, verificacao, bool(ok), detalhe))

    def resumo(self) -> dict:
        por_arquivo: dict[str, dict] = {}
        for v in self.itens:
            r = por_arquivo.setdefault(v.arquivo, {"total": 0, "ok": 0})
            r["total"] += 1
            r["ok"] += v.ok
        return {"ok": self.ok, "total": len(self.itens), "aprovadas": sum(v.ok for v in self.itens),
                "por_arquivo": por_arquivo, "itens": [asdict(v) for v in self.itens]}


def _texto(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()


def _igual(esperado, lido) -> bool:
    if esperado is None or esperado == "":
        return lido in (None, "")
    if isinstance(esperado, date) and not isinstance(esperado, datetime):
        return isinstance(lido, datetime) and lido.date() == esperado or lido == esperado
    if isinstance(esperado, (Decimal, int, float)):
        try:
            return Decimal(str(lido)).quantize(CENTAVO) == Decimal(str(esperado)).quantize(CENTAVO)
        except Exception:  # noqa: BLE001
            return False
    return str(esperado) == str(lido)


def _esperados(dados: DadosDemonstrativo, mapa: MapaCelulas) -> dict[str, object]:
    """Célula -> valor que tem de estar no arquivo."""
    p = dados.para_planilha()
    saida = {cfg["celula"]: p.get(nome) for nome, cfg in mapa.dados["campos"].items()}
    listas = mapa.dados["listas"]
    for nome in ("representantes", "itens"):
        cfg = listas[nome]
        registros = p.get(nome) or []
        for i, linha in enumerate(cfg["linhas"]):
            reg = registros[i] if i < len(registros) else {}
            for chave, col in cfg["colunas"].items():
                saida[f"{col['coluna']}{linha}"] = reg.get(chave)
    for ref, v in zip(listas["receitas_mensais"]["celulas"], p.get("receitas_mensais") or [None] * 12):
        saida[ref] = v
    return saida


def conferir_xlsx(c: Conferencia, caminho: Path, dados: DadosDemonstrativo, mapa: MapaCelulas,
                  linhas_ocultas: list[int]):
    nome = "xlsx"
    try:
        wb = openpyxl.load_workbook(caminho)
    except Exception as e:  # noqa: BLE001
        c.add(nome, "Abertura", "Arquivo reabre", False, str(e))
        return
    c.add(nome, "Abertura", "Arquivo reabre sem erro", True)
    c.add(nome, "Abertura", "Aba única do modelo", wb.sheetnames == [mapa.aba], ", ".join(wb.sheetnames))
    ws = wb[mapa.aba]
    modelo = openpyxl.load_workbook(mapa.arquivo_modelo)[mapa.aba]

    # Fórmulas: toda fórmula do modelo continua no arquivo, idêntica.
    formulas = {cel.coordinate: cel.value for linha in modelo.iter_rows() for cel in linha
                if isinstance(cel.value, str) and cel.value.startswith("=")}
    faltando = [ref for ref, f in formulas.items() if ws[ref].value != f]
    c.add(nome, "Fórmulas", f"{len(formulas)} fórmulas do modelo mantidas", not faltando, ", ".join(faltando[:10]))
    for ref, f in mapa.dados["formulas_esperadas"].items():
        c.add(nome, "Fórmulas", f"{ref} = {f}", ws[ref].value == f, str(ws[ref].value))

    # Campos preenchidos.
    divergentes = [f"{ref}: esperado {v!r}, lido {ws[ref].value!r}" for ref, v in _esperados(dados, mapa).items()
                   if not _igual(v, ws[ref].value)]
    c.add(nome, "Valores e campos", f"{len(_esperados(dados, mapa))} campos com o valor do demonstrativo",
          not divergentes, "; ".join(divergentes[:5]))
    numeros_texto = [ref for ref in mapa.dados["listas"]["receitas_mensais"]["celulas"] if isinstance(ws[ref].value, str)]
    c.add(nome, "Valores e campos", "Valores gravados como número (não texto)", not numeros_texto, ", ".join(numeros_texto))

    # Formatação, bordas, mesclagens, área de impressão: conteúdo institucional = modelo.
    dif = institucional.diferencas(institucional.do_modelo(mapa)[0], institucional.assinatura_institucional(ws, mapa))
    c.add(nome, "Formatação", "Formatação, bordas, fontes, cores e alinhamento iguais ao modelo",
          not [d for d in dif if ":" in d], "; ".join(dif[:5]))
    c.add(nome, "Formatação", f"{len(modelo.merged_cells.ranges)} células mescladas mantidas",
          sorted(map(str, ws.merged_cells.ranges)) == sorted(map(str, modelo.merged_cells.ranges)))
    c.add(nome, "Impressão", f"Área de impressão {mapa.dados['area_impressao']}",
          str(ws.print_area).replace("$", "").endswith(mapa.dados["area_impressao"]), str(ws.print_area))
    ps = ws.page_setup
    c.add(nome, "Impressão", "A4, retrato, 1 página de largura e altura",
          str(ps.paperSize) == "9" and ps.orientation == "portrait" and ps.fitToWidth in (1, None) and ps.fitToHeight in (1, None)
          and bool(ws.sheet_properties.pageSetUpPr and ws.sheet_properties.pageSetUpPr.fitToPage),
          f"papel {ps.paperSize}, {ps.orientation}")
    c.add(nome, "Impressão", "Margens, larguras e alturas iguais ao modelo",
          not [d for d in dif if d in ("larguras", "alturas", "impressao")], "; ".join(dif))
    ocultas = sorted(r for r in range(15, 91) if ws.row_dimensions[r].hidden)
    c.add(nome, "Impressão", "Linhas ocultas pela regra da macro Impr_Dem", ocultas == linhas_ocultas,
          f"{len(ocultas)} linhas")

    # Edição: planilha protegida como o original, campos de preenchimento liberados.
    bloqueadas = [ref for ref in mapa.celulas_de_entrada() if ws[ref].protection.locked]
    c.add(nome, "Edição", "Campos de preenchimento editáveis (desbloqueados)", not bloqueadas, ", ".join(bloqueadas[:5]))
    c.add(nome, "Edição", "Fórmulas e textos do modelo protegidos", bool(ws.protection.sheet))
    c.add(nome, "Cálculo", "Excel recalcula ao abrir", bool(wb.calculation.fullCalcOnLoad))

    # Recálculo independente do arquivo salvo.
    conf = conferir(dados.itens, dados.receitas_mensais)
    linhas_itens = mapa.dados["listas"]["itens"]["linhas"]
    calc = recalcular(caminho, ["D45"] + [f"M{l}" for l in linhas_itens], mapa.aba)
    lido = lambda ref: Decimal(str(round(calc[ref] or 0, 2))).quantize(CENTAVO)  # noqa: E731
    c.add(nome, "Cálculo", f"Total dos 12 meses (D45) = {reais(conf.total_meses)}", lido("D45") == conf.total_meses,
          f"recalculado {reais(lido('D45'))}")
    for linha, item in zip(linhas_itens, dados.itens):
        c.add(nome, "Cálculo", f"Valor total do item {linha - linhas_itens[0] + 1} (M{linha}) = {reais(item.valor_total)}",
              lido(f"M{linha}") == item.valor_total, f"recalculado {reais(lido(f'M{linha}'))}")
    soma = sum((lido(f"M{l}") for l in linhas_itens if calc[f"M{l}"] not in (None, "")), Decimal(0))
    c.add(nome, "Cálculo", f"Total dos produtos = {reais(conf.total_produtos)}", soma == conf.total_produtos,
          f"recalculado {reais(soma)}")
    autor = wb.properties.creator or ""
    c.add(nome, "Metadados", "Autor do arquivo é o sistema (sem dados do arquivo de origem)",
          autor.startswith("Sistema"), autor)


def _fontes_incorporadas(pagina) -> list[tuple[str, bool]]:
    saida = []
    for f in (pagina["/Resources"].get("/Font") or {}).values():
        f = f.get_object()
        d = f.get("/FontDescriptor")
        if d is None and "/DescendantFonts" in f:
            d = f["/DescendantFonts"][0].get_object().get("/FontDescriptor")
        d = d.get_object() if d is not None else {}
        saida.append((str(f.get("/BaseFont")), any(k in d for k in ("/FontFile", "/FontFile2", "/FontFile3"))))
    return saida


def conferir_pdf(c: Conferencia, caminho: Path, dados: DadosDemonstrativo):
    from pypdf import PdfReader
    nome = "pdf"
    try:
        r = PdfReader(str(caminho))
    except Exception as e:  # noqa: BLE001
        c.add(nome, "Abertura", "Arquivo reabre", False, str(e))
        return
    c.add(nome, "Abertura", "Arquivo reabre sem erro", True)
    c.add(nome, "Impressão", "Uma única página", len(r.pages) == 1, f"{len(r.pages)} página(s)")
    caixa = r.pages[0].mediabox
    tam = (float(caixa.width), float(caixa.height))
    c.add(nome, "Impressão", "Página A4 retrato (210 × 297 mm)", abs(tam[0] - A4[0]) < 2 and abs(tam[1] - A4[1]) < 2,
          f"{tam[0]:.0f} × {tam[1]:.0f} pt")
    fontes = _fontes_incorporadas(r.pages[0])
    c.add(nome, "Apresentação", "Fontes incorporadas no PDF", fontes and all(x[1] for x in fontes),
          ", ".join(n for n, _ in fontes))
    texto = _texto(r.pages[0].extract_text())

    def tem(rotulo, valor):
        v = _texto(valor)
        c.add(nome, "Campos e valores", rotulo, v in texto, v[:60])

    tem("Nome do cliente", dados.cliente_nome)
    tem("CNPJ/CPF", dados.cliente_documento)
    if dados.data_demonstrativo:
        tem("Data do demonstrativo (dia/mês/ano)", dados.data_demonstrativo.strftime("%d/%m/%Y"))
    tem("Município-UF", dados.municipio_uf)
    tem("Atividade", dados.atividade)
    tem("Profissional habilitado", dados.profissional)
    for i, rep in enumerate(dados.representantes, 1):
        tem(f"Representante {i} e CPF", f"{rep.nome} CPF: {rep.cpf}")
    for i, it in enumerate(dados.itens, 1):
        tem(f"Item {i}: nome", it.nome)
        tem(f"Item {i}: valor total", reais(it.valor_total))
    for m, v in enumerate(dados.receitas_mensais, 1):
        if v is not None:
            tem(f"Receita do mês {m}", reais(Decimal(str(v))))
    conf = conferir(dados.itens, dados.receitas_mensais)
    tem("Total dos 12 meses", f"TOTAL {reais(conf.total_meses)}")
    for secao, t in dados.textos.items():
        if t:
            tem(f"Texto: {secao}", t[:50])
    tem("Tipo marcado", "X Original" if dados.tipo == "original" else "Original X Retificadora")
    tem("Declaração do modelo", "Declaro(amos), por este meio, para todos os fins de direito")
    autor = str((r.metadata or {}).get("/Author") or "")
    c.add(nome, "Metadados", "Autor do PDF é o sistema (sem dados do arquivo de origem)",
          autor.startswith("Sistema"), autor)


def conferir_xls(c: Conferencia, caminho: Path, dados: DadosDemonstrativo, mapa: MapaCelulas):
    nome = "xls"
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as perfil:
        try:
            subprocess.run(["soffice", libreoffice.perfil(perfil), "--headless", "--convert-to", "xlsx",
                            "--outdir", tmp, str(caminho)], check=True, capture_output=True, timeout=180)
            wb = openpyxl.load_workbook(Path(tmp) / f"{caminho.stem}.xlsx", data_only=True)
        except Exception as e:  # noqa: BLE001
            c.add(nome, "Abertura", "Arquivo reabre", False, str(e))
            return
    c.add(nome, "Abertura", "Arquivo reabre sem erro (Excel 97-2003)", True)
    ws = wb[mapa.aba]
    divergentes = [ref for ref, v in _esperados(dados, mapa).items() if not _igual(v, ws[ref].value)]
    c.add(nome, "Valores e campos", "Campos com o valor do demonstrativo", not divergentes, ", ".join(divergentes[:5]))
    conf = conferir(dados.itens, dados.receitas_mensais)
    d45 = Decimal(str(round(ws["D45"].value or 0, 2))).quantize(CENTAVO)
    c.add(nome, "Cálculo", f"Total dos 12 meses (D45) = {reais(conf.total_meses)}", d45 == conf.total_meses, reais(d45))


def conferir_arquivos(arquivos: dict, dados: DadosDemonstrativo, mapa: MapaCelulas,
                      linhas_ocultas: list[int]) -> Conferencia:
    c = Conferencia()
    if "xlsx" in arquivos:
        conferir_xlsx(c, arquivos["xlsx"], dados, mapa, linhas_ocultas)
    if "pdf" in arquivos:
        conferir_pdf(c, arquivos["pdf"], dados)
    if "xls" in arquivos:
        conferir_xls(c, arquivos["xls"], dados, mapa)
    return c

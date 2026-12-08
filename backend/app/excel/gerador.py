"""Gerador do documento final (Etapa 2): Excel e PDF fiéis ao modelo do BNB.

Fluxo, espelhando a macro Impr_Dem do original:
 1. valida o demonstrativo (erros bloqueiam);
 2. preenche o modelo mestre só nas células de entrada;
 3. o LibreOffice recalcula o arquivo (equivale ao "Calculate" da macro);
 4. confere os totais recalculados com o motor Python, ao centavo;
 5. oculta as linhas 15 a 90 cujo indicador na coluna B vale 0, e sempre 46 a 53;
 6. salva o .xlsx final (protegido, fórmulas vivas) e converte para PDF (e .xls, se pedido);
 7. devolve os arquivos com SHA-256 para registro de emissão.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from app.excel import libreoffice

import openpyxl

from app.calculo.motor import CENTAVO, conferir
from app.demonstrativo.dados import DadosDemonstrativo
from app.excel import conferencia as conf_arquivos
from app.excel import institucional
from app.excel.mapa import MapaCelulas, carregar_mapa
from app.excel.preencher import preencher
from app.excel.recalculo import recalcular
from app.validacao.demonstrativo import Pendencia, exigir_valido


class DivergenciaCalculo(Exception):
    pass


@dataclass
class Arquivo:
    caminho: Path
    sha256: str


@dataclass
class ResultadoGeracao:
    arquivos: dict[str, Arquivo]
    linhas_ocultas: list[int]
    total_produtos: Decimal
    total_meses: Decimal
    avisos: list[Pendencia] = field(default_factory=list)
    versao_modelo: str = ""
    impressao_digital: str = ""
    conferencia: "conf_arquivos.Conferencia | None" = None


def _sha(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def _soffice(destino: Path, arquivo: Path, filtro: str) -> Path:
    with tempfile.TemporaryDirectory() as perfil:
        subprocess.run(["soffice", libreoffice.perfil(perfil), "--headless",
                        "--convert-to", filtro, "--outdir", str(destino), str(arquivo)],
                       check=True, capture_output=True, timeout=180)
    return destino / f"{arquivo.stem}.{filtro.split(':')[0]}"


def linhas_a_ocultar(indicadores: dict[int, object], mapa: MapaCelulas) -> list[int]:
    """Regra da macro Impr_Dem: oculta linhas com indicador 0 e as sempre ocultas."""
    regra = mapa.dados["visibilidade_impressao"]
    ini, fim = regra["faixa_avaliada"]
    ocultas = {r for r in range(ini, fim + 1) if indicadores.get(r) in (0, 0.0, None, "")}
    return sorted(ocultas | set(regra["sempre_ocultas"]))


def gerar(dados: DadosDemonstrativo, destino: Path, nome: str = "demonstrativo",
          formatos: tuple[str, ...] = ("xlsx", "pdf"), mapa: MapaCelulas | None = None,
          validar_antes: bool = True, autorizadas: set[str] | None = None,
          propriedades: dict[str, str] | None = None, conferir_saida: bool = True,
          exigir_conferencia: bool = True) -> ResultadoGeracao:
    """validar_antes=False existe só para a prévia e o teste de fidelidade com dados históricos do BNB.
    autorizadas: impressões digitais do conteúdo institucional autorizadas por administrador.
    propriedades: metadados do arquivo (título, assunto, palavras-chave, descrição); não aparecem na página."""
    mapa = mapa or carregar_mapa()
    digital = institucional.conferir_modelo(mapa, autorizadas)
    referencia, _ = institucional.do_modelo(mapa)
    avisos = [p for p in exigir_valido(dados) if p.nivel == "aviso"] if validar_antes else []
    destino.mkdir(parents=True, exist_ok=True)
    regra = mapa.dados["visibilidade_impressao"]
    col = regra["coluna_indicador"]
    ini, fim = regra["faixa_avaliada"]

    wb = preencher(dados.para_planilha(), mapa)
    ws = wb[mapa.aba]
    institucional.conferir_documento(ws, mapa, referencia)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rascunho = tmp / "rascunho.xlsx"
        wb.save(rascunho)
        linhas_itens = mapa.dados["listas"]["itens"]["linhas"]
        celulas = [f"{col}{r}" for r in range(ini, fim + 1)] + [f"M{l}" for l in linhas_itens] + ["D45"]
        calc = recalcular(rascunho, celulas, mapa.aba)

    # Dupla checagem: o arquivo não sai se o Excel/LibreOffice calcular diferente do motor.
    conf = conferir(dados.itens, dados.receitas_mensais)
    lido = lambda ref: Decimal(str(round(calc[ref] or 0, 2))).quantize(CENTAVO)  # noqa: E731
    if lido("D45") != conf.total_meses:
        raise DivergenciaCalculo(f"D45: planilha {lido('D45')} x motor {conf.total_meses}")
    total_planilha = sum((lido(f"M{l}") for l in linhas_itens if calc[f"M{l}"] not in (None, "")), Decimal(0))
    if total_planilha != conf.total_produtos:
        raise DivergenciaCalculo(f"Produtos: planilha {total_planilha} x motor {conf.total_produtos}")

    ocultas = linhas_a_ocultar({r: calc[f"{col}{r}"] for r in range(ini, fim + 1)}, mapa)
    for r in range(ini, fim + 1):
        ws.row_dimensions[r].hidden = r in ocultas
    wb.calculation.fullCalcOnLoad = True           # Excel recalcula ao abrir
    institucional.conferir_documento(ws, mapa, referencia)   # de novo, já com as linhas ocultas
    # Metadados: nunca herdar autor/último editor do arquivo de origem do modelo.
    wb.properties.creator = "Sistema de Demonstrativo de Receitas Projetadas"
    wb.properties.lastModifiedBy = "Sistema de Demonstrativo de Receitas Projetadas"
    for chave, valor in (propriedades or {}).items():
        setattr(wb.properties, chave, valor[:1000])

    arquivos: dict[str, Arquivo] = {}
    xlsx = destino / f"{nome}.xlsx"
    wb.save(xlsx)
    arquivos["xlsx"] = Arquivo(xlsx, _sha(xlsx))
    if "pdf" in formatos:
        pdf = _soffice(destino, xlsx, "pdf")
        arquivos["pdf"] = Arquivo(pdf, _sha(pdf))
    if "xls" in formatos:
        with tempfile.TemporaryDirectory() as tmp:
            xls = _soffice(Path(tmp), xlsx, "xls:MS Excel 97")
            final = destino / f"{nome}.xls"
            shutil.move(xls, final)
        arquivos["xls"] = Arquivo(final, _sha(final))
    conferido = None
    if conferir_saida:   # reabre cada arquivo do disco e confere cálculos, valores, campos e impressão
        conferido = conf_arquivos.conferir_arquivos({k: a.caminho for k, a in arquivos.items()}, dados, mapa, ocultas)
        if exigir_conferencia and not conferido.ok:
            for a in arquivos.values():
                a.caminho.unlink(missing_ok=True)
            raise conf_arquivos.ArquivoReprovado(conferido)
    if "xlsx" not in formatos:
        xlsx.unlink()
        del arquivos["xlsx"]
    return ResultadoGeracao(arquivos, ocultas, conf.total_produtos, conf.total_meses, avisos,
                            mapa.dados["versao_modelo"], digital, conferido)

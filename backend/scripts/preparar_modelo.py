"""Gera o modelo mestre .xlsx a partir da planilha original do BNB (.xls).

Uso:
    python -m scripts.preparar_modelo CAMINHO/original.xls

Passos (todos auditáveis):
 1. Remove a criptografia padrão de proteção do .xls (senha pública do Excel
    "VelvetSweatshop", usada quando o arquivo só tem proteção de planilha).
 2. Converte para .xlsx com o LibreOffice em modo headless.
 3. Grava a ASSINATURA estrutural do original (estilos, fórmulas, mesclagens,
    dimensões, impressão), sem os valores das células de entrada.
 4. Limpa as células de entrada (as mesmas da macro Limpar_Campos).
 5. Aplica as correções documentadas no mapa de células.
 6. Remove o vínculo externo órfão CmbAgencia.
 7. Salva modelos_bnb/modelo_bnb_<versão>.xlsx e o SHA-256 dele.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from copy import copy
from pathlib import Path

import msoffcrypto
import openpyxl

from app.excel.assinatura import assinatura
from app.excel.mapa import PASTA_MODELOS, carregar_mapa

SENHA_PADRAO_EXCEL = "VelvetSweatshop"


def converter_para_xlsx(original: Path, destino: Path) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        decifrado = tmp / "original.xls"
        with original.open("rb") as f:
            arq = msoffcrypto.OfficeFile(f)
            if arq.is_encrypted():
                arq.load_key(password=SENHA_PADRAO_EXCEL)
                with decifrado.open("wb") as out:
                    arq.decrypt(out)
            else:
                shutil.copy(original, decifrado)
        subprocess.run(
            ["soffice", "--headless", "--calc", "--convert-to", "xlsx", "--outdir", str(tmp), str(decifrado)],
            check=True, capture_output=True, timeout=180,
        )
        shutil.copy(tmp / "original.xlsx", destino)
    return destino


def preparar(original: Path) -> dict:
    mapa = carregar_mapa()
    PASTA_MODELOS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        convertido = converter_para_xlsx(original, Path(tmp) / "convertido.xlsx")
        wb = openpyxl.load_workbook(convertido)
        ws = wb[mapa.aba]
        entradas = set(mapa.celulas_de_entrada())

        assin = assinatura(ws, entradas)
        (PASTA_MODELOS / "assinatura_original_2021-08-02.json").write_text(
            json.dumps(assin, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")

        for ref in entradas:
            ws[ref].value = None
        for ref, corr in mapa.correcoes().items():
            atual = ws[ref].value
            if atual != corr["original"]:
                raise RuntimeError(f"{ref}: esperado {corr['original']!r} no original, encontrado {atual!r}")
            ws[ref].value = corr["corrigido"]
            if corr.get("estilo_de"):
                ws[ref]._style = copy(ws[corr["estilo_de"]]._style)

        for ref, fmt in mapa.formatos_autorizados().items():
            if ws[ref].number_format != fmt["original"]:
                raise RuntimeError(f"{ref}: formato esperado {fmt['original']!r}, encontrado {ws[ref].number_format!r}")
        mapa.aplicar_formatos_autorizados(ws)

        if "CmbAgencia" in wb.defined_names:
            del wb.defined_names["CmbAgencia"]
        wb._external_links = []

        destino = mapa.arquivo_modelo
        wb.save(destino)

    sha = hashlib.sha256(destino.read_bytes()).hexdigest()
    (destino.with_suffix(".sha256")).write_text(f"{sha}  {destino.name}\n")
    return {"modelo": str(destino), "sha256": sha}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(json.dumps(preparar(Path(sys.argv[1])), indent=2))

"""Recalcula uma planilha com o LibreOffice headless e devolve os valores calculados.

Usado na dupla checagem: o motor Python calcula, o LibreOffice recalcula o
arquivo gerado, e os dois resultados precisam ser idênticos ao centavo.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import openpyxl

from app.excel import libreoffice


def recalcular(xlsx: Path, celulas: list[str], aba: str) -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        entrada = tmp / "entrada" / "arquivo.xlsx"
        entrada.parent.mkdir()
        shutil.copy(xlsx, entrada)
        perfil = tmp / "perfil"
        subprocess.run(
            ["soffice", libreoffice.perfil(perfil), "--headless", "--calc",
             "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", str(tmp), str(entrada)],
            check=True, capture_output=True, timeout=180,
        )
        wb = openpyxl.load_workbook(tmp / "arquivo.xlsx", data_only=True)
        ws = wb[aba]
        return {c: ws[c].value for c in celulas}

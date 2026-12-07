"""Assinatura estrutural de uma planilha: tudo o que define o layout do modelo BNB.

A assinatura não guarda valores digitados nas células de entrada, apenas o estilo
delas, para poder ser publicada sem dados de clientes.
"""
from __future__ import annotations

from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

LINHAS = range(1, 92)      # 1..91 (área de impressão vai até a 91)
COLUNAS = range(1, 16)     # A..O


def _cor(c):
    if c is None:
        return None
    return c.rgb if isinstance(c.rgb, str) else f"theme:{c.theme}"


def _estilo(cel) -> dict:
    f, a, b, p = cel.font, cel.alignment, cel.border, cel.protection
    return {
        "fmt": cel.number_format,
        "fonte": [f.name, float(f.sz or 0), bool(f.b), bool(f.i), _cor(f.color)],
        "preench": [cel.fill.fill_type, _cor(cel.fill.fgColor) if cel.fill.fill_type else None],
        "alinh": [a.horizontal, a.vertical, bool(a.wrap_text)],
        "borda": [b.left.style, b.right.style, b.top.style, b.bottom.style],
        "bloq": [bool(p.locked), bool(p.hidden)],
    }


def assinatura(ws: Worksheet, celulas_entrada: set[str]) -> dict:
    celulas = {}
    for r in LINHAS:
        for c in COLUNAS:
            ref = f"{get_column_letter(c)}{r}"
            cel = ws[ref]
            item = _estilo(cel)
            if ref not in celulas_entrada:
                v = cel.value
                item["valor"] = v.isoformat() if hasattr(v, "isoformat") else v
            celulas[ref] = item
    ps, pm = ws.page_setup, ws.page_margins
    return {
        "celulas": celulas,
        "mesclagens": sorted(str(m) for m in ws.merged_cells.ranges),
        "larguras": {get_column_letter(c): round(ws.column_dimensions[get_column_letter(c)].width or 0, 2)
                     for c in COLUNAS},
        "alturas": {r: ws.row_dimensions[r].height for r in LINHAS},
        "linhas_ocultas": sorted(r for r in LINHAS if ws.row_dimensions[r].hidden),
        "impressao": {
            "area": ws.print_area,
            "orientacao": ps.orientation,
            "papel": ps.paperSize,
            "ajustar_largura": ps.fitToWidth,
            "ajustar_altura": ps.fitToHeight,
            "ajustar_pagina": bool(ws.sheet_properties.pageSetUpPr and ws.sheet_properties.pageSetUpPr.fitToPage),
            "centralizar_h": bool(ws.print_options.horizontalCentered),
            "grade": bool(ws.print_options.gridLines),
            "margens": [round(x, 4) for x in (pm.left, pm.right, pm.top, pm.bottom, pm.header, pm.footer)],
        },
        "protegida": bool(ws.protection.sheet),
        "comentarios": {f"{get_column_letter(c)}{r}": ws.cell(r, c).comment.text.strip()
                        for r in LINHAS for c in COLUNAS if ws.cell(r, c).comment},
    }

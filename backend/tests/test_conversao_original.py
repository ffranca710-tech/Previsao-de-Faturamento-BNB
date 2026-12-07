"""Compara o .xls original (lido direto, sem conversão) com o .xlsx convertido pelo
LibreOffice. Prova que a conversão não alterou layout nem conteúdo.
Requer ORIGINAL_BNB_XLS (a planilha tem dados de cliente e não vai para o repositório)."""
import tempfile
from pathlib import Path

import msoffcrypto
import openpyxl
import xlrd
from openpyxl.utils import get_column_letter

from scripts.preparar_modelo import SENHA_PADRAO_EXCEL, converter_para_xlsx


def _abrir_xls(caminho: Path, tmp: Path):
    dec = tmp / "dec.xls"
    with caminho.open("rb") as f:
        o = msoffcrypto.OfficeFile(f)
        o.load_key(password=SENHA_PADRAO_EXCEL)
        with dec.open("wb") as out:
            o.decrypt(out)
    return xlrd.open_workbook(str(dec), formatting_info=True)


def test_conversao_preserva_original(original_xls):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        bk = _abrir_xls(original_xls, tmp)
        sh = bk.sheet_by_index(0)
        wb = openpyxl.load_workbook(converter_para_xlsx(original_xls, tmp / "c.xlsx"), data_only=True)
        ws = wb.active
        assert bk.sheet_names() == wb.sheetnames

        # células escondidas sob uma mesclagem (só a âncora é desenhada)
        sob_mesclagem = {(r, c) for r1, r2, c1, c2 in sh.merged_cells for r in range(r1, r2)
                         for c in range(c1, c2) if (r, c) != (r1, c1)}
        dif = []
        for r in range(91):
            for c in range(15):
                ref = f"{get_column_letter(c + 1)}{r + 1}"
                a = sh.cell(r, c)
                b = ws[ref]
                va = a.value if a.ctype not in (0, 6) else None
                if a.ctype == 3:  # data
                    va = xlrd.xldate.xldate_as_datetime(a.value, bk.datemode)
                vb = b.value
                if isinstance(va, float) and va.is_integer() and isinstance(vb, int):
                    vb = float(vb)
                if va == "" and vb is None:
                    va = None
                if va != vb:
                    dif.append((ref, "valor", va, vb))
                xf = bk.xf_list[a.xf_index]
                fonte = bk.font_list[xf.font_index]
                if a.ctype not in (0, 6):  # fonte só importa em células com conteúdo
                    if (fonte.name, fonte.height / 20, bool(fonte.bold)) != (b.font.name, float(b.font.sz), bool(b.font.b)):
                        dif.append((ref, "fonte"))
                    cor = bk.colour_map.get(fonte.colour_index)
                    rgb_b = b.font.color.rgb if b.font.color is not None and isinstance(b.font.color.rgb, str) else None
                    if cor and cor != (0, 0, 0) and rgb_b != "FF%02X%02X%02X" % cor:
                        dif.append((ref, "cor_fonte", cor, rgb_b))
                fundo = None
                if xf.background.fill_pattern == 1:
                    rgb = bk.colour_map.get(xf.background.pattern_colour_index)
                    fundo = "FF%02X%02X%02X" % rgb if rgb else None
                fundo_b = b.fill.fgColor.rgb if b.fill.fill_type == "solid" else None
                # ctype 0 = célula inexistente no arquivo. Colunas A e O ficam fora da impressão: o LibreOffice
                # perde o cinza de A76:A91 e O76:O91 (diferença conhecida, documentada, não impressa).
                if a.ctype != 0 and 1 <= c <= 13 and (r, c) not in sob_mesclagem and fundo != fundo_b:
                    dif.append((ref, "preenchimento", fundo, fundo_b))
                if bool(xf.protection.cell_locked) != bool(b.protection.locked):
                    dif.append((ref, "bloqueio"))
        assert dif == []

        mescl_xls = sorted(f"{get_column_letter(c1 + 1)}{r1 + 1}:{get_column_letter(c2)}{r2}"
                           for r1, r2, c1, c2 in sh.merged_cells if r1 < 91)
        mescl_xlsx = sorted(str(m) for m in ws.merged_cells.ranges)
        assert mescl_xls == mescl_xlsx

        for r in range(91):
            if r in sh.rowinfo_map:
                assert abs(sh.rowinfo_map[r].height / 20 - (ws.row_dimensions[r + 1].height or 0)) < 0.1, r + 1
                assert bool(sh.rowinfo_map[r].hidden) == bool(ws.row_dimensions[r + 1].hidden), r + 1

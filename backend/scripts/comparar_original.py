"""Comparação entre a planilha original do BNB e o documento gerado pelo sistema (Etapa 4).

Uso:  python -m scripts.comparar_original "<planilha original .xls>" <pasta de saída>

Produz, sem gravar nenhum dado de cliente do arquivo original:
  1. comparacao-em-branco.png      original (após a macro Limpar_Campos) | gerado | pixels diferentes
  2. comparacao-preenchida.txt     mesmos dados do exemplo do BNB nos dois: contagem de pixels diferentes
                                   (as imagens não são salvas, porque o exemplo tem dados de cliente)
  3. exemplo-original.png / exemplo-retificadora.png   documento gerado com dados FICTÍCIOS
  4. comparacao-original-x-retificadora.png            o que muda entre os dois tipos
  5. comparacao-celulas.txt        conteúdo institucional célula a célula (texto, fórmula, estilo, mesclagem)
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import openpyxl
from PIL import Image, ImageChops, ImageDraw, ImageFont

from app.calculo import projecao
from app.calculo.motor import Item
from app.demonstrativo.dados import DadosDemonstrativo, Representante
from app.excel import institucional, libreoffice
from app.excel.gerador import gerar
from app.excel.mapa import carregar_mapa
from app.excel.preencher import preencher
from app.excel.recalculo import recalcular
from scripts.preparar_modelo import converter_para_xlsx

MAPA = carregar_mapa()
DPI = 100


def _pdf(xlsx: Path, pasta: Path) -> Path:
    with tempfile.TemporaryDirectory() as perfil:
        subprocess.run(["soffice", libreoffice.perfil(perfil), "--headless", "--convert-to", "pdf",
                        "--outdir", str(pasta), str(xlsx)], check=True, capture_output=True, timeout=180)
    return pasta / f"{xlsx.stem}.pdf"


def _png(pdf: Path) -> Image.Image:
    saida = pdf.with_suffix("")
    subprocess.run(["pdftoppm", "-r", str(DPI), "-png", "-singlefile", str(pdf), str(saida)], check=True)
    return Image.open(f"{saida}.png").convert("RGB")


def _imprimir_como_macro(xlsx: Path, destino: Path, aplicar_formatos: bool = False) -> Path:
    """Aplica a regra da macro Impr_Dem (oculta linhas com indicador 0 na coluna B e sempre 46-53)."""
    wb = openpyxl.load_workbook(xlsx)
    ws = wb[MAPA.aba]
    if aplicar_formatos:
        MAPA.aplicar_formatos_autorizados(ws)
    ind = recalcular(xlsx, [f"B{r}" for r in range(15, 91)], MAPA.aba)
    for r in range(15, 91):
        ws.row_dimensions[r].hidden = ind[f"B{r}"] in (0, None, "") or 46 <= r <= 53
    wb.save(destino)
    return destino


def _diferenca(a: Image.Image, b: Image.Image) -> tuple[Image.Image, int]:
    """Fundo = documento gerado clareado; vermelho = pixel diferente."""
    dif = ImageChops.difference(a, b).convert("L").point(lambda x: 255 if x > 0 else 0)
    n = dif.histogram()[255]
    base = Image.blend(b, Image.new("RGB", b.size, "white"), 0.75)
    base.paste(Image.new("RGB", b.size, (220, 0, 0)), mask=dif)
    return base, n


def _lado_a_lado(paineis: list[tuple[str, Image.Image]], destino: Path):
    fonte = ImageFont.load_default(size=22)
    margem, topo = 20, 50
    w = sum(p.width for _, p in paineis) + margem * (len(paineis) + 1)
    h = max(p.height for _, p in paineis) + topo + margem
    img = Image.new("RGB", (w, h), (244, 244, 242))
    d = ImageDraw.Draw(img)
    x = margem
    for titulo, p in paineis:
        d.text((x, 14), titulo, fill=(29, 29, 31), font=fonte)
        img.paste(p, (x, topo))
        d.rectangle([x - 1, topo - 1, x + p.width, topo + p.height], outline=(160, 160, 160))
        x += p.width + margem
    img.save(destino, optimize=True)


def exemplo_ficticio(tipo: str) -> DadosDemonstrativo:
    """Empresa, pessoas e números INVENTADOS para demonstração (CNPJ/CPF de teste)."""
    itens = [Item("Refeições no balcão (prato feito)", D("9600"), D("22.50")),
             Item("Marmitas por encomenda", D("4800"), D("18.00")),
             Item("Bebidas e sobremesas", D("7200"), D("6.50"))]
    total = sum(i.valor_total for i in itens)
    meses = projecao.rampa(total, D("60"), 4).receitas
    textos = {
        "comentario_receita": ("Projeção com implantação gradual: o 1º mês rende 60% de um mês normal e a "
                               "receita estabiliza no 4º mês, quando a clientela do bairro estiver formada.")
        if tipo == "original" else "Ajuste das receitas após revisão da capacidade da cozinha: o 1º mês passa a "
                                   "60% de um mês normal, com estabilização no 4º mês.",
        "canais_venda": "Venda no balcão (70%) e encomendas por WhatsApp com retirada no local (30%). "
                        "Pagamento em dinheiro, Pix e cartão.",
        "clientes": "Trabalhadores do comércio e escritórios do bairro, com almoço de segunda a sábado.",
        "experiencia": "A sócia-administradora trabalhou 8 anos como cozinheira em restaurante do mesmo ramo.",
        "origem_recursos": "R$ 40.000,00 de recursos próprios das sócias, já disponíveis em conta.",
    }
    return DadosDemonstrativo(
        tipo=tipo, cliente_nome="RESTAURANTE EXEMPLO LTDA (FICTÍCIO)", cliente_documento="11.444.777/0001-61",
        data_demonstrativo=date(2026, 12, 8), municipio_uf="FORTALEZA - CE",
        atividade="Restaurantes e similares (CNAE 5611-2/01)", profissional="CONTADORA EXEMPLO - CRC/CE 000000/O-0",
        representantes=[Representante("SÓCIA EXEMPLO UM", "529.982.247-25"),
                        Representante("SÓCIA EXEMPLO DOIS", "111.444.777-35")],
        itens=itens, receitas_mensais=meses, textos=textos)


def main(original_xls: Path, saida: Path):
    saida.mkdir(parents=True, exist_ok=True)
    relatorio = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        orig = converter_para_xlsx(original_xls, tmp / "original.xlsx")

        # 1. Em branco: original após Limpar_Campos x modelo do sistema sem preenchimento.
        wb = openpyxl.load_workbook(orig)
        ws = wb[MAPA.aba]
        for ref in MAPA.celulas_de_entrada():          # mesmas células que a macro Limpar_Campos limpa
            ws[ref].value = None
        wb.save(tmp / "original_branco.xlsx")
        preencher({}, MAPA).save(tmp / "gerado_branco.xlsx")
        a = _png(_pdf(_imprimir_como_macro(tmp / "original_branco.xlsx", tmp / "orig_b.xlsx"), tmp))
        b = _png(_pdf(_imprimir_como_macro(tmp / "gerado_branco.xlsx", tmp / "ger_b.xlsx"), tmp))
        dif, n = _diferenca(a, b)
        _lado_a_lado([("Original BNB (Limpar_Campos)", a), ("Gerado pelo sistema", b),
                      (f"Pixels diferentes: {n}", dif)], saida / "comparacao-em-branco.png")
        relatorio.append(f"Em branco: {a.width}x{a.height} px a {DPI} dpi; pixels diferentes = {n}")

        # 2. Preenchido com os dados do exemplo do próprio arquivo do BNB (sem salvar imagens).
        from tests.test_fidelidade_visual import _dados_do_original
        dados = _dados_do_original(openpyxl.load_workbook(orig, data_only=True)[MAPA.aba])
        ref_macro = _png(_pdf(_imprimir_como_macro(orig, tmp / "ref_macro.xlsx"), tmp))
        ref = _png(_pdf(_imprimir_como_macro(orig, tmp / "ref.xlsx", aplicar_formatos=True), tmp))
        ger = gerar(dados, tmp / "g", formatos=("pdf",), validar_antes=False)
        gpng = _png(ger.arquivos["pdf"].caminho)
        _, n2 = _diferenca(ref, gpng)
        _, n2_data = _diferenca(ref_macro, gpng)
        (saida / "comparacao-preenchida.txt").write_text(
            "Mesmos dados do exemplo que vem na planilha do BNB, impressos pela regra da macro Impr_Dem (original)\n"
            "e pelo gerador do sistema. Imagens não salvas: o exemplo tem dados de cliente.\n"
            f"Tamanho da página: {ref.width}x{ref.height} px a {DPI} dpi ({ref.width * ref.height} pixels)\n"
            f"Pixels diferentes, com a data K11 em dia/mês/ano (formato autorizado em 08/12/2026): {n2}\n"
            f"Pixels diferentes contra a impressão do original sem essa mudança: {n2_data} (só a data K11)\n"
            f"Linhas ocultas pelo gerador: {ger.linhas_ocultas}\n", encoding="utf-8")
        relatorio.append(f"Preenchido (dados do exemplo BNB): pixels diferentes = {n2} de {ref.width * ref.height}; "
                         f"sem a mudança autorizada da data: {n2_data}")

        # 3 e 4. Exemplo fictício: original e retificadora.
        imgs = {}
        for tipo in ("original", "retificadora"):
            r = gerar(exemplo_ficticio(tipo), tmp / tipo, nome=f"exemplo-{tipo}", formatos=("xlsx", "pdf"))
            imgs[tipo] = _png(r.arquivos["pdf"].caminho)
            imgs[tipo].save(saida / f"exemplo-{tipo}.png", optimize=True)
            for ext in ("pdf", "xlsx"):
                (saida / f"exemplo-{tipo}.{ext}").write_bytes(r.arquivos[ext].caminho.read_bytes())
        dif, n3 = _diferenca(imgs["original"], imgs["retificadora"])
        _lado_a_lado([("Gerado: Original", imgs["original"]), ("Gerado: Retificadora", imgs["retificadora"]),
                      ("O que muda (vermelho)", dif)], saida / "comparacao-original-x-retificadora.png")
        relatorio.append(f"Original x retificadora (fictício): pixels diferentes = {n3}")

        # 5. Célula a célula: conteúdo institucional do original x modelo do sistema.
        ass_orig = institucional.assinatura_institucional(openpyxl.load_workbook(orig)[MAPA.aba], MAPA)
        ass_sis = institucional.referencia(MAPA)
        difs = institucional.diferencas(ass_orig, ass_sis, limite=500)
        textos = institucional.textos_institucionais(MAPA)
        linhas = [f"Células comparadas: {len(ass_sis['celulas'])} (A1:O91), textos/fórmulas institucionais impressos: {len(textos)}",
                  f"Mesclagens: {len(ass_sis['mesclagens'])} | larguras de coluna, alturas de linha e impressão comparadas",
                  f"Diferenças: {len(difs)}"] + [f"  - {x}" for x in difs]
        correcoes = {c['celula']: c for c in MAPA.dados['correcoes_aplicadas']}
        linhas += ["", "Correções aprovadas no diagnóstico (coluna B, fora da área impressa):"]
        linhas += [f"  - {k}: {v['original']} -> {v['corrigido']} ({v['motivo']})" for k, v in correcoes.items()]
        linhas += ["", "Formatos autorizados pelo responsável:"]
        linhas += [f"  - {k}: {v['original']} -> {v['corrigido']} ({v['motivo']} Autorizado por {v['autorizado_por']} "
                   f"em {v['autorizado_em']}.)" for k, v in MAPA.formatos_autorizados().items()]
        (saida / "comparacao-celulas.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
        relatorio.append(f"Célula a célula: {len(difs)} diferença(s): {', '.join(difs) or 'nenhuma'}")
    (saida / "resumo.json").write_text(json.dumps(relatorio, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(relatorio))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

"""Demonstração da Etapa 2 com DADOS FICTÍCIOS: gera .xlsx, PDF e .xls finais.

Uso: python -m scripts.demonstrar_etapa2 PASTA_SAIDA
"""
from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from app.calculo.motor import Item, distribuir_uniforme
from app.demonstrativo.dados import DadosDemonstrativo, Representante
from app.excel.gerador import gerar
from app.validacao.demonstrativo import DemonstrativoInvalido

AVISO = "(DADOS FICTÍCIOS DE DEMONSTRAÇÃO)"


def exemplo() -> DadosDemonstrativo:
    itens = [Item("Serviço A", D("120"), D("350")), Item("Serviço B", D("80"), D("1200.50")),
             Item("Produto C", D("500"), D("45.90"))]
    total = sum(i.valor_total for i in itens)
    return DadosDemonstrativo(
        tipo="original", cliente_nome=f"EMPRESA EXEMPLO LTDA {AVISO}", cliente_documento="11.444.777/0001-61",
        data_demonstrativo=date(2026, 12, 7), municipio_uf="FORTALEZA - CE",
        atividade="Atividade de demonstração", profissional="PROFISSIONAL DE TESTE - CRC/CE 000000/O-0",
        representantes=[Representante("REPRESENTANTE UM", "529.982.247-25"),
                        Representante("REPRESENTANTE DOIS", "529.982.247-25")],
        itens=itens, receitas_mensais=distribuir_uniforme(total)[0],
        textos={"comentario_receita": f"Texto de demonstração {AVISO}. Distribuição uniforme da receita anual.",
                "canais_venda": f"Texto de demonstração {AVISO}.", "clientes": f"Texto de demonstração {AVISO}.",
                "experiencia": f"Texto de demonstração {AVISO}.",
                "origem_recursos": f"Texto de demonstração {AVISO}."})


def main(saida: Path):
    linhas = ["# Etapa 2 · Demonstração do gerador", ""]
    try:
        gerar(DadosDemonstrativo(**{**exemplo().__dict__, "receitas_mensais": [D("1000")] * 12}), saida / "bloqueado")
    except DemonstrativoInvalido as e:
        linhas += ["Tentativa com meses que não fecham com os produtos: **bloqueada**.",
                   *[f"- {p.campo}: {p.mensagem}" for p in e.pendencias if p.nivel == "erro"], ""]
    r = gerar(exemplo(), saida, nome="etapa2_demonstrativo", formatos=("xlsx", "pdf", "xls"))
    linhas += [f"Modelo BNB: versão {r.versao_modelo}",
               f"Total dos produtos: {r.total_produtos} · Total dos 12 meses: {r.total_meses}",
               f"Linhas ocultas na impressão (regra da macro Impr_Dem): {r.linhas_ocultas}", "",
               "| Arquivo | SHA-256 |", "| --- | --- |",
               *[f"| {a.caminho.name} | `{a.sha256}` |" for a in r.arquivos.values()]]
    if r.avisos:
        linhas += ["", "Avisos:", *[f"- {a.campo}: {a.mensagem}" for a in r.avisos]]
    (saida / "etapa2_relatorio.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n".join(linhas))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "saidas"))

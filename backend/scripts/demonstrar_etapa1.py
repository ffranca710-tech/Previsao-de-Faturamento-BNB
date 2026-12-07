"""Demonstração da Etapa 1: preenche o modelo mestre com DADOS FICTÍCIOS de teste,
recalcula no LibreOffice e compara com o motor Python.

Uso: python -m scripts.demonstrar_etapa1 PASTA_SAIDA
"""
from __future__ import annotations

import subprocess
import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from app.calculo.motor import Item, conferir, distribuir_uniforme
from app.excel.mapa import carregar_mapa
from app.excel.preencher import preencher, salvar
from app.excel.recalculo import recalcular

ITENS = [("Serviço A (fictício)", "30", "7000"), ("Serviço B (fictício)", "50", "15000"),
         ("Serviço C (fictício)", "10", "8000"), ("Serviço D (fictício)", "20", "20000"),
         ("Serviço E (fictício)", "20", "3000"), ("Serviço F (fictício)", "60", "5000")]


def main(saida: Path):
    saida.mkdir(parents=True, exist_ok=True)
    mapa = carregar_mapa()
    itens = [Item(*i) for i in ITENS]
    total = sum(i.valor_total for i in itens)
    meses, memoria = distribuir_uniforme(total)
    dados = {
        "tipo_original": "X", "cliente_nome": "EMPRESA EXEMPLO LTDA (DADOS FICTÍCIOS)",
        "cliente_documento": "11.444.777/0001-61", "data_demonstrativo": date(2026, 12, 7),
        "municipio_uf": "FORTALEZA - CE", "atividade": "Atividade de teste",
        "profissional": "PROFISSIONAL DE TESTE - CRC/CE 000000/O-0",
        "representantes": [{"nome": "REPRESENTANTE DE TESTE 1", "cpf": "529.982.247-25"},
                           {"nome": "REPRESENTANTE DE TESTE 2", "cpf": "529.982.247-25"},
                           {"nome": "REPRESENTANTE DE TESTE 3", "cpf": "529.982.247-25"},
                           {"nome": "REPRESENTANTE DE TESTE 4", "cpf": "529.982.247-25"}],
        "itens": [{"nome": n, "quantidade_ano": D(q), "valor_unitario": D(v)} for n, q, v in ITENS],
        "receitas_mensais": meses,
    }
    arq = saida / "etapa1_modelo_preenchido.xlsx"
    salvar(preencher(dados), arq)
    linhas = mapa.dados["listas"]["itens"]["linhas"]
    lo = recalcular(arq, [f"M{l}" for l in linhas] + ["D45", "B20", "B83", "B85", "C86"], mapa.aba)
    conf = conferir(itens, meses)

    rel = ["# Etapa 1 · Dupla checagem motor Python x LibreOffice", "",
           "| Célula | Motor Python | LibreOffice | Igual |", "| --- | --- | --- | --- |"]
    for it, l in zip(itens, linhas):
        v = D(str(round(lo[f"M{l}"], 2))).quantize(D("0.01"))
        rel.append(f"| M{l} | {it.valor_total} | {v} | {'sim' if v == it.valor_total else 'NÃO'} |")
    v = D(str(round(lo["D45"], 2))).quantize(D("0.01"))
    rel.append(f"| D45 | {conf.total_meses} | {v} | {'sim' if v == conf.total_meses else 'NÃO'} |")
    rel += ["", f"Total dos produtos: {conf.total_produtos} · Total dos 12 meses: {conf.total_meses} · "
            f"Diferença: {conf.diferenca} · Confere: {'sim' if conf.confere else 'não'}", "",
            "Correções do modelo, recalculadas pelo LibreOffice (4 representantes preenchidos):",
            f"- B20 (linha do 4º representante visível) = {lo['B20']}",
            f"- B83 (assinatura do 3º) = {lo['B83']} · B85 (assinatura do 4º) = {lo['B85']}",
            f"- C86 = {lo['C86']!r}", "", "Memória de cálculo da distribuição mensal:"]
    rel += [f"- Mês {m.mes}: {m.formula}" for m in memoria]
    (saida / "etapa1_relatorio.md").write_text("\n".join(rel) + "\n", encoding="utf-8")
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(saida), str(arq)],
                   check=True, capture_output=True, timeout=180)
    print("\n".join(rel))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "saidas"))

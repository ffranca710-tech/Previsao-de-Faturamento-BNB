"""Monta a tabela de subclasses CNAE 2.3 usada pelo sistema, conferindo duas transcrições independentes.

Uso:  python -m scripts.montar_cnae HIERARQUIA_OCA.csv LISTA_FMS.csv [COMPLEMENTO.csv] > dados/cnae/cnae_2_3_subclasses.csv

- HIERARQUIA_OCA.csv: l10n_br_fiscal.cnae.csv do projeto OCA/l10n-brazil (código, nome, pai; inclui seções a classes).
- LISTA_FMS.csv: transcrição CNAE 2.3 com Seção, Divisão, Grupo, Classe, Subclasse, Denominação.
- COMPLEMENTO.csv (opcional): linhas "codigo,descricao" para subclasses ausentes nas duas fontes,
  cada uma justificada no FONTE.md.

O script para com erro se as duas fontes divergirem em qualquer código ou denominação,
ou se a hierarquia (subclasse -> classe -> grupo -> divisão -> seção) não fechar.
"""
from __future__ import annotations

import csv
import re
import sys

SUB = re.compile(r"^(\d{2})(\d{2})-(\d)/(\d{2})$")


def _n(s: str) -> str:
    return " ".join(s.split())


def montar(oca_path, fms_path, compl_path=None):
    oca = list(csv.DictReader(open(oca_path, encoding="utf-8")))
    nomes = {r["code"]: _n(r["name"]) for r in oca}
    a = {c: n for c, n in nomes.items() if SUB.match(c)}
    fms = {r["Subclasse"]: (_n(r["Denominação"]), r) for r in csv.DictReader(open(fms_path, encoding="utf-8"))
           if SUB.match(r["Subclasse"])}
    b = {c: n for c, (n, _) in fms.items()}
    if set(a) != set(b):
        raise SystemExit(f"Códigos divergentes: {sorted(set(a) ^ set(b))}")
    dif = [c for c in a if a[c].casefold() != b[c].casefold()]
    if dif:
        raise SystemExit(f"Denominações divergentes: {dif}")
    secao_de_divisao = {r["code"]: r["parent_id:id"].removeprefix("cnae_").upper()
                        for r in oca if re.fullmatch(r"\d{2}", r["code"])}
    if compl_path:
        for codigo, desc in csv.reader(open(compl_path, encoding="utf-8")):
            if codigo in a:
                raise SystemExit(f"Complemento repete código existente: {codigo}")
            a[codigo] = _n(desc)
    linhas = []
    for codigo in sorted(a):
        d1, d2, dv, _ = SUB.match(codigo).groups()
        divisao, grupo, classe = d1, f"{d1}.{d2[0]}", f"{d1}.{d2}-{dv}"
        for nivel in (divisao, grupo, classe):
            if nivel not in nomes:
                raise SystemExit(f"Hierarquia incompleta para {codigo}: falta {nivel}")
        if codigo in fms:
            r = fms[codigo][1]
            if (r["Divisão"], r["Grupo"], r["Classe"]) != (divisao, grupo, classe):
                raise SystemExit(f"Hierarquia divergente entre as fontes em {codigo}")
        secao = secao_de_divisao[divisao]
        linhas.append({"codigo": codigo, "descricao": a[codigo], "classe": f"{d1}{d2}-{dv}",
                       "classe_descricao": nomes[classe], "grupo": grupo, "grupo_descricao": nomes[grupo],
                       "divisao": divisao, "divisao_descricao": nomes[divisao],
                       "secao": secao, "secao_descricao": nomes[secao]})
    return linhas


if __name__ == "__main__":
    linhas = montar(*sys.argv[1:4])
    w = csv.DictWriter(sys.stdout, fieldnames=list(linhas[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(linhas)
    print(f"{len(linhas)} subclasses", file=sys.stderr)

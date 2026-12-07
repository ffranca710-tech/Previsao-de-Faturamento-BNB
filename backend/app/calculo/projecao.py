"""Projetor Financeiro de 12 meses (Módulo 3).

Todos os métodos repartem um TOTAL ANUAL nos 12 meses por pesos:

    receita_m = arredondar(total × peso_m / Σ pesos)    para m = 1..11
    receita_12 = total − Σ receita_1..11                (fecha o total ao centavo)

O que muda entre os métodos é só o peso de cada mês. Cada mês gera um passo de memória de
cálculo com a fórmula aplicada, para auditoria.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext

from app.calculo.motor import MESES, ZERO, Numero, PassoMemoria, arredondar, dec

UM = Decimal(1)
METODOS = ("uniforme", "rampa", "crescimento", "sazonal", "manual")


class ParametroInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Projecao:
    metodo: str
    total: Decimal
    pesos: list[Decimal]
    receitas: list[Decimal]
    memoria: list[PassoMemoria]
    descricao: str


def _fmt(x: Decimal) -> str:
    return format(x.normalize(), "f") if x == x.to_integral() else format(x.quantize(Decimal("0.000001")).normalize(), "f")


def repartir(total: Numero, pesos: list[Decimal], metodo: str, descricao: str) -> Projecao:
    total = arredondar(dec(total) or ZERO)
    if total < 0:
        raise ParametroInvalido("O total anual não pode ser negativo.")
    if len(pesos) != MESES or any(p < 0 for p in pesos) or sum(pesos) <= 0:
        raise ParametroInvalido("São necessários 12 pesos não negativos com soma maior que zero.")
    soma = sum(pesos)
    with localcontext() as ctx:
        ctx.prec = 40
        receitas = [arredondar(total * p / soma) for p in pesos[:-1]]
    ultimo = total - sum(receitas, ZERO)
    if ultimo < 0:  # só aconteceria com pesos degenerados; nunca entregar mês negativo
        raise ParametroInvalido("Pesos geram arredondamento inconsistente; revise os parâmetros.")
    receitas.append(ultimo)
    memoria = [PassoMemoria(m + 1, f"{total} × {_fmt(pesos[m])} / {_fmt(soma)} = {receitas[m]} (arredondado)", receitas[m])
               for m in range(MESES - 1)]
    memoria.append(PassoMemoria(12, f"{total} − soma dos meses 1 a 11 ({sum(receitas[:-1], ZERO)}) = {ultimo} "
                                    "(fecha o total)", ultimo))
    return Projecao(metodo, total, pesos, receitas, memoria, descricao)


def uniforme(total: Numero) -> Projecao:
    return repartir(total, [UM] * MESES, "uniforme", "Mesmo valor em todos os meses.")


def rampa(total: Numero, percentual_inicial: Numero, meses_ate_estabilizar: int) -> Projecao:
    """Crescimento linear: o mês 1 rende `percentual_inicial`% de um mês estabilizado e a receita
    sobe em linha reta até 100% no mês `meses_ate_estabilizar`. Típico de empresa em implantação."""
    p0 = dec(percentual_inicial)
    if p0 is None or not (0 < p0 <= 100):
        raise ParametroInvalido("O percentual inicial deve estar entre 0 (exclusive) e 100.")
    n = int(meses_ate_estabilizar)
    if not 1 <= n <= MESES:
        raise ParametroInvalido("Meses até estabilizar: de 1 a 12.")
    inicio = p0 / 100
    pesos = []
    for m in range(1, MESES + 1):
        if n == 1 or m >= n:
            pesos.append(UM)
        else:
            pesos.append(inicio + (UM - inicio) * Decimal(m - 1) / Decimal(n - 1))
    return repartir(total, pesos, "rampa",
                    f"Começa em {_fmt(p0)}% de um mês normal e cresce em linha reta até 100% no mês {n}.")


def crescimento(total: Numero, taxa_mensal: Numero) -> Projecao:
    """Crescimento composto: cada mês rende `taxa_mensal`% a mais que o anterior."""
    g = dec(taxa_mensal)
    if g is None or not (Decimal(-50) < g <= 100):
        raise ParametroInvalido("A taxa mensal deve estar entre -50% e 100%.")
    fator = UM + g / 100
    pesos = [fator ** m for m in range(MESES)]
    return repartir(total, pesos, "crescimento", f"Cada mês rende {_fmt(g)}% a mais que o anterior (crescimento composto).")


def sazonal(total: Numero, fatores: list[Numero], fonte: str) -> Projecao:
    """Distribui pelo perfil de sazonalidade informado (12 fatores relativos, ex.: 1,0 = mês médio)."""
    pesos = [dec(f) for f in fatores]
    if len(pesos) != MESES or any(p is None for p in pesos):
        raise ParametroInvalido("A sazonalidade precisa de 12 fatores.")
    return repartir(total, pesos, "sazonal", f"Perfil de sazonalidade cadastrado. Fonte: {fonte}.")


def manual(valores: list[Numero]) -> Projecao:
    """Valores digitados pelo usuário: só confere e documenta, não redistribui."""
    receitas = [arredondar(dec(v) or ZERO) for v in valores]
    if len(receitas) != MESES or any(r < 0 for r in receitas):
        raise ParametroInvalido("Informe 12 valores não negativos.")
    total = sum(receitas, ZERO)
    memoria = [PassoMemoria(m + 1, f"Informado pelo usuário: {r}", r) for m, r in enumerate(receitas)]
    return Projecao("manual", total, receitas, receitas, memoria, "Valores mensais informados pelo usuário.")

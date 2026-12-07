"""Motor de cálculo do demonstrativo.

Reproduz as fórmulas do modelo BNB com aritmética decimal exata (sem ponto
flutuante) e arredondamento comercial (meio para cima) em 2 casas.

Fórmulas do modelo reproduzidas:
  M26:M31  =IF(AND(J="",K=""),"",J*K)        -> valor_total_item
  D45      =SUM(D39:D44)+SUM(H39:H44)        -> total_meses
Regras novas, aprovadas no diagnóstico:
  total_produtos = soma de M26:M31
  conferência    = total_meses - total_produtos (deve ser 0, ou justificada)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Iterable, Sequence

from app.calculo.formato import reais

CENTAVO = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_ITENS = 6
MESES = 12

Numero = Decimal | int | str | None


def dec(valor: Numero) -> Decimal | None:
    """Converte para Decimal. None ou "" representam célula vazia."""
    if valor is None or (isinstance(valor, str) and valor.strip() == ""):
        return None
    if isinstance(valor, float):
        raise TypeError("Use Decimal, int ou str. float é recusado para não perder centavos.")
    try:
        return Decimal(str(valor).strip())
    except InvalidOperation as e:
        raise ValueError(f"Valor numérico inválido: {valor!r}") from e


def arredondar(valor: Decimal) -> Decimal:
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def valor_total_item(quantidade: Numero, valor_unitario: Numero) -> Decimal | None:
    """=IF(AND(J="",K=""),"",J*K). Uma célula vazia vale 0 quando a outra está preenchida."""
    q, v = dec(quantidade), dec(valor_unitario)
    if q is None and v is None:
        return None
    return arredondar((q or ZERO) * (v or ZERO))


@dataclass(frozen=True)
class Item:
    nome: str
    quantidade_ano: Numero
    valor_unitario: Numero

    @property
    def valor_total(self) -> Decimal | None:
        return valor_total_item(self.quantidade_ano, self.valor_unitario)


def total_produtos(itens: Sequence[Item]) -> Decimal:
    if len(itens) > MAX_ITENS:
        raise ValueError(f"O modelo BNB aceita no máximo {MAX_ITENS} itens.")
    return arredondar(sum((i.valor_total or ZERO for i in itens), ZERO))


def total_meses(receitas: Sequence[Numero]) -> Decimal:
    """=SUM(D39:D44)+SUM(H39:H44). Meses vazios contam como zero, como no SUM do Excel."""
    if len(receitas) != MESES:
        raise ValueError(f"São exigidos {MESES} meses, recebidos {len(receitas)}.")
    return arredondar(sum((dec(r) or ZERO for r in receitas), ZERO))


@dataclass
class Conferencia:
    total_produtos: Decimal
    total_meses: Decimal
    diferenca: Decimal = field(init=False)

    def __post_init__(self):
        self.diferenca = self.total_meses - self.total_produtos

    @property
    def confere(self) -> bool:
        return self.diferenca == ZERO


def conferir(itens: Sequence[Item], receitas: Sequence[Numero]) -> Conferencia:
    return Conferencia(total_produtos(itens), total_meses(receitas))


@dataclass(frozen=True)
class PassoMemoria:
    mes: int
    formula: str
    resultado: Decimal


def distribuir_uniforme(total_anual: Numero) -> tuple[list[Decimal], list[PassoMemoria]]:
    """Divide o total em 12 meses iguais. O centavo que sobra do arredondamento vai
    para o mês 12, para a soma fechar exatamente no total."""
    total = arredondar(dec(total_anual) or ZERO)
    base = arredondar(total / MESES)
    meses = [base] * (MESES - 1)
    ultimo = total - base * (MESES - 1)
    meses.append(ultimo)
    memoria = [PassoMemoria(m + 1, f"{reais(total)} / 12 = {reais(base)} (arredondado)", base) for m in range(MESES - 1)]
    memoria.append(PassoMemoria(12, f"{reais(total)} - 11 x {reais(base)} = {reais(ultimo)} (fecha o total)", ultimo))
    return meses, memoria


def soma(valores: Iterable[Decimal]) -> Decimal:
    return arredondar(sum(valores, ZERO))

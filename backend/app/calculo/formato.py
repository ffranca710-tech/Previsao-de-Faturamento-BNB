"""Formatação brasileira para textos exibidos (memória de cálculo, avisos).

Só apresentação: os cálculos continuam em Decimal. Ponto separa o milhar e
vírgula separa os centavos, como no documento do banco: 269.604,00.
"""
from __future__ import annotations

from decimal import Decimal


def reais(valor: Decimal | int | str) -> str:
    """1234567.8 -> '1.234.567,80'"""
    texto = f"{Decimal(str(valor)):,.2f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def numero(valor: Decimal | int | str, casas: int = 6) -> str:
    """Fator ou percentual sem zeros sobrando: 1.05 -> '1,05'; 12 -> '12'."""
    x = Decimal(str(valor))
    x = x.normalize() if x == x.to_integral() else x.quantize(Decimal(1).scaleb(-casas)).normalize()
    inteiro, _, frac = format(x, "f").partition(".")
    sinal = "-" if inteiro.startswith("-") else ""
    inteiro = f"{int(inteiro.lstrip('-')):,}".replace(",", ".")
    return f"{sinal}{inteiro},{frac}" if frac else f"{sinal}{inteiro}"

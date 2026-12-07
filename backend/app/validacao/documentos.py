"""Validação de CNPJ, CPF e datas no padrão brasileiro."""
from __future__ import annotations

import re
from datetime import date, datetime

_SO_DIGITOS = re.compile(r"\D")


def digitos(texto: str) -> str:
    return _SO_DIGITOS.sub("", texto or "")


def _dv(numeros: str, pesos: list[int]) -> int:
    resto = sum(int(n) * p for n, p in zip(numeros, pesos)) % 11
    return 0 if resto < 2 else 11 - resto


def cpf_valido(cpf: str) -> bool:
    d = digitos(cpf)
    if len(d) != 11 or d == d[0] * 11:
        return False
    dv1 = _dv(d[:9], list(range(10, 1, -1)))
    dv2 = _dv(d[:10], list(range(11, 1, -1)))
    return d[9:] == f"{dv1}{dv2}"


def cnpj_valido(cnpj: str) -> bool:
    d = digitos(cnpj)
    if len(d) != 14 or d == d[0] * 14:
        return False
    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    p2 = [6] + p1
    return d[12:] == f"{_dv(d[:12], p1)}{_dv(d[:13], p2)}"


def formatar_cpf(cpf: str) -> str:
    d = digitos(cpf)
    if len(d) != 11:
        raise ValueError("CPF deve ter 11 dígitos.")
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"


def formatar_cnpj(cnpj: str) -> str:
    d = digitos(cnpj)
    if len(d) != 14:
        raise ValueError("CNPJ deve ter 14 dígitos.")
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def tipo_documento(doc: str) -> str | None:
    """Retorna 'CNPJ', 'CPF' ou None se não for um documento válido."""
    if cnpj_valido(doc):
        return "CNPJ"
    if cpf_valido(doc):
        return "CPF"
    return None


def formatar_documento(doc: str) -> str:
    tipo = tipo_documento(doc)
    if tipo == "CNPJ":
        return formatar_cnpj(doc)
    if tipo == "CPF":
        return formatar_cpf(doc)
    raise ValueError("Documento inválido: informe um CNPJ ou CPF com dígitos verificadores corretos.")


def data_br(texto: str) -> date:
    """Lê uma data em dd/mm/aaaa (formato pedido no comentário da célula J11 do modelo)."""
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date()
    except (ValueError, AttributeError) as e:
        raise ValueError(f"Data inválida: {texto!r}. Use dd/mm/aaaa.") from e


def formatar_data_br(d: date) -> str:
    return d.strftime("%d/%m/%Y")

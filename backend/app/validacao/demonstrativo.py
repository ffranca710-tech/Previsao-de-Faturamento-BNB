"""Validação de um demonstrativo antes da emissão.

Erros bloqueiam a geração do documento. Avisos são mostrados, mas não bloqueiam.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from app.calculo.formato import reais
from app.calculo.motor import MAX_ITENS, conferir
from app.demonstrativo.dados import DadosDemonstrativo
from app.validacao.documentos import cpf_valido, formatar_documento, tipo_documento

TEXTOS = ("comentario_receita", "canais_venda", "clientes", "experiencia", "origem_recursos")


@dataclass(frozen=True)
class Pendencia:
    nivel: str        # erro | aviso
    campo: str
    mensagem: str


class DemonstrativoInvalido(Exception):
    def __init__(self, pendencias: list[Pendencia]):
        self.pendencias = pendencias
        super().__init__("; ".join(f"{p.campo}: {p.mensagem}" for p in pendencias if p.nivel == "erro"))


# Capacidade aproximada das caixas de texto mescladas (Trebuchet MS 12), calibrada com o
# exemplo preenchido do próprio BNB. É estimativa: por isso gera AVISO, não erro.
# Lacuna deixada por modelo da biblioteca: precisa ser trocada por dado real antes de aprovar.
LACUNA = re.compile(r"\[preencher:[^\]]*\]", re.IGNORECASE)

CAPACIDADE = {  # campo: (caracteres por linha, linhas visíveis)
    "comentario_receita": (60, 8),
    "canais_venda": (120, 4), "clientes": (120, 4), "experiencia": (120, 4), "origem_recursos": (120, 4),
}


# Campos de uma linha só: caracteres que cabem na célula mesclada (estimativa, gera aviso).
CAPACIDADE_LINHA = {"cliente_nome": 46, "atividade": 105, "profissional": 62, "municipio_uf": 28}


def linhas_estimadas(texto: str, por_linha: int) -> int:
    """Quebra de linha por palavras, como o Excel faz numa célula com quebra automática."""
    total = 0
    for paragrafo in texto.splitlines() or [""]:
        linhas, atual = 1, 0
        for palavra in paragrafo.split():
            tam = len(palavra)
            if atual and atual + 1 + tam > por_linha:
                linhas, atual = linhas + 1, 0
            if tam > por_linha:                       # palavra maior que a linha
                linhas += math.ceil(tam / por_linha) - 1
                tam = tam % por_linha or por_linha
            atual += (1 if atual else 0) + tam
        total += linhas
    return total


def validar(d: DadosDemonstrativo) -> list[Pendencia]:
    p: list[Pendencia] = []
    erro = lambda campo, msg: p.append(Pendencia("erro", campo, msg))  # noqa: E731
    aviso = lambda campo, msg: p.append(Pendencia("aviso", campo, msg))  # noqa: E731

    if d.tipo not in ("original", "retificadora"):
        erro("tipo", "Marque Original ou Retificadora (apenas um).")
    for campo in ("cliente_nome", "municipio_uf", "atividade", "profissional"):
        if not (getattr(d, campo) or "").strip():
            erro(campo, "Campo obrigatório.")
    if not tipo_documento(d.cliente_documento or ""):
        erro("cliente_documento", "CNPJ ou CPF inválido.")
    elif d.cliente_documento != formatar_documento(d.cliente_documento):
        erro("cliente_documento", "Use o documento formatado (ex.: 00.000.000/0000-00).")
    if d.data_demonstrativo is None:
        erro("data_demonstrativo", "Informe a data do demonstrativo.")
    for campo, limite in CAPACIDADE_LINHA.items():
        valor = getattr(d, campo) or ""
        if len(valor) > limite:
            aviso(campo, f"Com {len(valor)} caracteres o texto pode ser cortado na célula do modelo "
                         f"(cabem cerca de {limite}).")
    if " - " not in (d.municipio_uf or ""):
        aviso("municipio_uf", "Use o formato do modelo: MUNICÍPIO - UF.")

    if not d.representantes:
        erro("representantes", "Informe ao menos um representante da empresa.")
    if len(d.representantes) > 5:
        erro("representantes", "O modelo BNB aceita no máximo 5 representantes.")
    for i, r in enumerate(d.representantes, 1):
        if not r.nome.strip():
            erro(f"representantes[{i}].nome", "Nome obrigatório.")
        if not cpf_valido(r.cpf):
            erro(f"representantes[{i}].cpf", "CPF inválido.")

    if not d.itens:
        erro("itens", "Informe ao menos um produto ou serviço.")
    if len(d.itens) > MAX_ITENS:
        erro("itens", f"O modelo aceita {MAX_ITENS} itens. Agrupe por tipo, como pede a observação do BNB.")
    for i, it in enumerate(d.itens, 1):
        if not it.nome.strip():
            erro(f"itens[{i}].nome", "Nome obrigatório.")
        if it.valor_total is None or it.valor_total <= 0:
            erro(f"itens[{i}]", "Quantidade e valor unitário devem ser positivos.")

    if len(d.receitas_mensais) != 12:
        erro("receitas_mensais", "São exigidos 12 meses.")
    elif any(v is None for v in d.receitas_mensais):
        erro("receitas_mensais", "Preencha os 12 meses (use 0 quando não houver receita).")
    elif d.itens and len(d.itens) <= MAX_ITENS:
        c = conferir(d.itens, d.receitas_mensais)
        if not c.confere and not (d.motivo_diferenca or "").strip():
            erro("receitas_mensais", f"A soma dos 12 meses ({reais(c.total_meses)}) difere do total dos produtos "
                                     f"({reais(c.total_produtos)}) em {reais(c.diferenca)}. Ajuste ou registre o motivo.")

    if d.tipo == "retificadora" and not (d.textos.get("comentario_receita") or "").strip():
        erro("comentario_receita", "Na retificadora este quadro é a Justificativa para o Ajuste das Receitas.")
    for campo in TEXTOS:
        texto = (d.textos.get(campo) or "").strip()
        if not texto:
            erro(campo, "Texto obrigatório.")
            continue
        faltando = LACUNA.findall(texto)
        if faltando:
            erro(campo, f"Complete {len(faltando)} lacuna(s) [preencher: ...] com dados reais do cliente.")
        por_linha, max_linhas = CAPACIDADE[campo]
        n = linhas_estimadas(texto, por_linha)
        if n > max_linhas:
            aviso(campo, f"O texto ocupa cerca de {n} linhas e a caixa do modelo mostra {max_linhas}. "
                         "O Excel corta o excesso na impressão.")
    return p


def exigir_valido(d: DadosDemonstrativo) -> list[Pendencia]:
    pend = validar(d)
    if any(x.nivel == "erro" for x in pend):
        raise DemonstrativoInvalido(pend)
    return pend


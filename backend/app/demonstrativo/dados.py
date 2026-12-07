"""Dados de um demonstrativo, no formato que o gerador entende."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.calculo.motor import Item


@dataclass
class Representante:
    nome: str
    cpf: str


@dataclass
class DadosDemonstrativo:
    tipo: str                                   # "original" | "retificadora"
    cliente_nome: str
    cliente_documento: str
    data_demonstrativo: date | None
    municipio_uf: str
    atividade: str
    profissional: str
    representantes: list[Representante] = field(default_factory=list)
    itens: list[Item] = field(default_factory=list)
    receitas_mensais: list[Decimal | None] = field(default_factory=lambda: [None] * 12)
    textos: dict[str, str] = field(default_factory=dict)   # comentario_receita, canais_venda, ...
    motivo_diferenca: str | None = None          # obrigatório se meses ≠ produtos

    def para_planilha(self) -> dict:
        """Converte para o dicionário de campos do mapa de células."""
        d = {
            "tipo_original": "X" if self.tipo == "original" else None,
            "tipo_retificadora": "X" if self.tipo == "retificadora" else None,
            "cliente_nome": self.cliente_nome, "cliente_documento": self.cliente_documento,
            "data_demonstrativo": self.data_demonstrativo, "municipio_uf": self.municipio_uf,
            "atividade": self.atividade, "profissional": self.profissional,
            "representantes": [{"nome": r.nome, "cpf": r.cpf} for r in self.representantes],
            "itens": [{"nome": i.nome, "quantidade_ano": i.quantidade_ano, "valor_unitario": i.valor_unitario}
                      for i in self.itens],
            "receitas_mensais": list(self.receitas_mensais),
        }
        d.update(self.textos)
        return d

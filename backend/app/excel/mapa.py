"""Leitura do mapa de células versionado do modelo BNB."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PASTA_EXCEL = Path(__file__).resolve().parent
PASTA_MODELOS = PASTA_EXCEL.parent.parent / "modelos_bnb"
VERSAO_PADRAO = "2021-08-02"


@dataclass(frozen=True)
class MapaCelulas:
    dados: dict

    @property
    def aba(self) -> str:
        return self.dados["aba"]

    @property
    def arquivo_modelo(self) -> Path:
        return PASTA_MODELOS / self.dados["arquivo_modelo"]

    def celulas_de_entrada(self) -> list[str]:
        """Todas as células que o sistema pode preencher (âncoras de mesclagem)."""
        celulas = [c["celula"] for c in self.dados["campos"].values()]
        listas = self.dados["listas"]
        for nome in ("representantes", "itens"):
            lista = listas[nome]
            for linha in lista["linhas"]:
                for col in lista["colunas"].values():
                    celulas.append(f"{col['coluna']}{linha}")
        celulas.extend(listas["receitas_mensais"]["celulas"])
        return celulas

    def correcoes(self) -> dict[str, dict]:
        return {c["celula"]: c for c in self.dados["correcoes_aplicadas"]}


@lru_cache
def carregar_mapa(versao: str = VERSAO_PADRAO) -> MapaCelulas:
    caminho = PASTA_EXCEL / f"mapa_celulas_{versao}.json"
    return MapaCelulas(json.loads(caminho.read_text(encoding="utf-8")))

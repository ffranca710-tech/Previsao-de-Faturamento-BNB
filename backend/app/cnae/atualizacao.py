"""Atualização da tabela CNAE a partir de arquivo oficial do IBGE, em duas fases:

1. `analisar` compara o arquivo com o banco sem gravar nada (prévia): novos, alterados,
   desativados, reativados e o impacto nas empresas, modelos de texto e sazonalidades;
2. `aplicar` grava a análise e registra a atualização em CnaeAtualizacao (quem, quando,
   arquivo, SHA-256 e o detalhe de cada mudança).

Nada é apagado: subclasse que sai da tabela oficial fica inativa (não pode ser escolhida
em cadastro novo), mas empresas e demonstrativos antigos continuam válidos e auditáveis.
Diferença só de maiúsculas/acentos na descrição não conta como alteração (a API do IBGE
publica em caixa alta; a planilha, em caixa normal).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cnae import CAMPOS, TabelaInvalida, normalizar, so_digitos
from app.models import (CnaeAtualizacao, CnaeSubclasse, EmpresaCnae, ModeloJustificativa, SazonalidadeCnae)

MINIMO_COMPLETA = 1000          # a CNAE 2.3 tem 1.332 subclasses; menos que isso não é tabela completa
HIERARQUIA = [c for c in CAMPOS if c != "codigo"]


@dataclass
class Analise:
    registros: list[dict]
    modo: str
    total: int = 0
    novos: list[str] = field(default_factory=list)
    alterados: list[dict] = field(default_factory=list)       # {codigo, campos: {campo: [antes, depois]}}
    desativados: list[str] = field(default_factory=list)
    reativados: list[str] = field(default_factory=list)
    enriquecidos: list[str] = field(default_factory=list)     # ganharam atividades/observações
    impacto: dict = field(default_factory=dict)

    @property
    def mudou(self) -> bool:
        return bool(self.novos or self.alterados or self.desativados or self.reativados or self.enriquecidos)

    def resumo(self) -> dict:
        return {"modo": self.modo, "total": self.total, "novos": len(self.novos), "alterados": len(self.alterados),
                "desativados": len(self.desativados), "reativados": len(self.reativados),
                "enriquecidos": len(self.enriquecidos), "impacto": self.impacto,
                "exemplos": {"novos": self.novos[:20], "alterados": self.alterados[:20],
                             "desativados": self.desativados[:50], "reativados": self.reativados[:20]}}


def _igual(a: str | None, b: str | None) -> bool:
    return normalizar(a or "") == normalizar(b or "")


def texto_busca(r: dict) -> str:
    partes = [r["codigo"], so_digitos(r["codigo"]), r["descricao"], r.get("classe_descricao") or "",
              r.get("grupo_descricao") or "", r.get("divisao_descricao") or "", *(r.get("atividades") or [])]
    return normalizar(" ".join(partes))


def analisar(sessao: Session, registros: list[dict], modo: str = "completa") -> Analise:
    if modo not in ("completa", "parcial"):
        raise TabelaInvalida("Modo deve ser 'completa' ou 'parcial'.")
    if modo == "completa" and len(registros) < MINIMO_COMPLETA:
        raise TabelaInvalida(f"O arquivo tem só {len(registros)} subclasses; uma tabela completa tem mais de "
                             f"{MINIMO_COMPLETA}. Para acrescentar ou corrigir poucas subclasses, use o modo parcial.")
    a = Analise(registros=registros, modo=modo, total=len(registros))
    atuais = {s.codigo: s for s in sessao.scalars(select(CnaeSubclasse))}
    no_arquivo = set()
    for r in registros:
        c = r["codigo"]
        no_arquivo.add(c)
        s = atuais.get(c)
        if s is None:
            a.novos.append(c)
            continue
        dif = {k: [getattr(s, k), r[k]] for k in HIERARQUIA if not _igual(getattr(s, k), r[k])}
        if dif:
            a.alterados.append({"codigo": c, "campos": dif})
        if not s.ativo:
            a.reativados.append(c)
        if (r.get("atividades") and r["atividades"] != s.atividades) or \
           (r.get("observacoes") and r["observacoes"] != s.observacoes):
            a.enriquecidos.append(c)
    if modo == "completa":
        a.desativados = sorted(c for c, s in atuais.items() if s.ativo and c not in no_arquivo)
    if a.desativados:
        alvo = set(a.desativados)
        empresas = sorted({e for e, c in sessao.execute(select(EmpresaCnae.empresa_id, EmpresaCnae.codigo))
                           if c in alvo})
        modelos = [m.id for m in sessao.scalars(select(ModeloJustificativa)) if m.codigo_cnae in alvo]
        sazon = [z.id for z in sessao.scalars(select(SazonalidadeCnae)) if z.codigo_cnae in alvo]
        a.impacto = {"empresas": empresas, "modelos_texto": modelos, "sazonalidades": sazon}
    return a


def aplicar(sessao: Session, a: Analise, *, origem: str, formato: str, nome_arquivo: str | None, sha256: str,
            versao_tabela: str, usuario_id: int | None = None, motivo: str | None = None) -> CnaeAtualizacao:
    atuais = {s.codigo: s for s in sessao.scalars(select(CnaeSubclasse))}
    alterados = {x["codigo"] for x in a.alterados}
    for r in a.registros:
        s = atuais.get(r["codigo"])
        if s is None:
            s = CnaeSubclasse(codigo=r["codigo"], **{k: r[k] for k in HIERARQUIA})
            sessao.add(s)
        elif r["codigo"] in alterados:
            for k in HIERARQUIA:
                if not _igual(getattr(s, k), r[k]):
                    setattr(s, k, r[k])
        if r.get("atividades"):
            s.atividades = r["atividades"]
        if r.get("observacoes"):
            s.observacoes = r["observacoes"]
        s.ativo = True
        s.versao_tabela = versao_tabela
        s.busca = texto_busca({**{k: getattr(s, k) for k in CAMPOS}, "atividades": s.atividades})
    for c in a.desativados:
        atuais[c].ativo = False
    reg = CnaeAtualizacao(
        usuario_id=usuario_id, origem=origem, nome_arquivo=nome_arquivo, formato=formato, sha256=sha256,
        versao_tabela=versao_tabela, modo=a.modo, total=a.total, novos=len(a.novos), alterados=len(a.alterados),
        desativados=len(a.desativados), reativados=len(a.reativados), enriquecidos=len(a.enriquecidos),
        detalhe={"novos": a.novos, "alterados": a.alterados, "desativados": a.desativados,
                 "reativados": a.reativados, "impacto": a.impacto}, motivo=motivo)
    sessao.add(reg)
    sessao.flush()
    return reg

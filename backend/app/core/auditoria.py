"""Histórico de alterações automático.

Todo INSERT, UPDATE e DELETE de entidades auditadas gera linhas em
historico_alteracao, campo a campo, com o usuário da requisição atual.
Senhas nunca são registradas.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models import HistoricoAlteracao



def definir_contexto(sessao: Session, usuario_id: int | None = None, motivo: str | None = None) -> None:
    """Grava quem está alterando e por quê. Fica na própria sessão do banco, que é
    única por requisição (um ContextVar se perderia entre as threads do FastAPI)."""
    if usuario_id is not None:
        sessao.info["usuario_id"] = usuario_id
    sessao.info["motivo"] = motivo

# A tabela CNAE é auditada em lote por CnaeAtualizacao (cada carga guarda o que mudou).
NAO_AUDITADAS = {"historico_alteracao", "uso_ia", "cnae_subclasse", "cnae_atualizacao"}
CAMPOS_SIGILOSOS = {"senha_hash"}


def _txt(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return format(v, "f")
    return str(v)


def _chave(obj) -> str:
    return ",".join(str(v) for v in inspect(obj).identity or ("?",))


def _registros(sessao: Session, obj, acao: str) -> list[HistoricoAlteracao]:
    estado = inspect(obj)
    base = dict(entidade=obj.__tablename__, entidade_id=_chave(obj), acao=acao,
                usuario_id=sessao.info.get("usuario_id"), motivo=sessao.info.get("motivo"))
    regs = []
    for attr in estado.mapper.column_attrs:
        nome = attr.key
        if nome in CAMPOS_SIGILOSOS:
            continue
        if acao == "criar":
            novo = getattr(obj, nome)
            if novo is not None:
                regs.append(HistoricoAlteracao(campo=nome, valor_novo=_txt(novo), **base))
        elif acao == "alterar":
            hist = estado.attrs[nome].history
            if hist.has_changes():
                antes = hist.deleted[0] if hist.deleted else None
                depois = hist.added[0] if hist.added else None
                if _txt(antes) != _txt(depois):
                    regs.append(HistoricoAlteracao(campo=nome, valor_anterior=_txt(antes),
                                                   valor_novo=_txt(depois), **base))
        elif acao == "excluir":
            regs.append(HistoricoAlteracao(campo=nome, valor_anterior=_txt(getattr(obj, nome)), **base))
    return regs


def _auditada(obj) -> bool:
    return hasattr(obj, "__tablename__") and obj.__tablename__ not in NAO_AUDITADAS


@event.listens_for(Session, "before_flush")
def _antes(sessao: Session, *_):
    for obj in list(sessao.dirty):
        if _auditada(obj) and sessao.is_modified(obj):
            sessao.add_all(_registros(sessao, obj, "alterar"))
    sessao.info.setdefault("auditoria_novos", []).extend(o for o in sessao.new if _auditada(o))


@event.listens_for(Session, "persistent_to_deleted")
def _excluido(sessao: Session, obj):
    # Pega também exclusões em cascata (ex.: representante removido da lista da empresa).
    if _auditada(obj):
        sessao.info.setdefault("auditoria_excluidos", []).append(obj)


@event.listens_for(Session, "after_flush_postexec")
def _depois(sessao: Session, *_):
    # Inserções só têm id depois do flush; o commit faz um novo flush com estes registros.
    for obj in sessao.info.pop("auditoria_novos", []):
        sessao.add_all(_registros(sessao, obj, "criar"))
    for obj in sessao.info.pop("auditoria_excluidos", []):
        sessao.add_all(_registros(sessao, obj, "excluir"))


@event.listens_for(HistoricoAlteracao, "before_update")
@event.listens_for(HistoricoAlteracao, "before_delete")
def _imutavel(*_):
    raise PermissionError("O histórico de alterações é somente inserção.")

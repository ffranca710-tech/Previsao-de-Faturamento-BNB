"""Painel: números do sistema inteiro, lidos do banco (Etapa 6).

Nada aqui é estimado: cada número é contagem ou soma de valores gravados. Valores em R$
saem como texto com 2 casas (Decimal), como no resto da API. A receita projetada considera
a versão atual de cada demonstrativo (a retificadora substitui a original).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import (CnaeSubclasse, Demonstrativo, DemonstrativoVersao, DocumentoGerado, Empresa,
                        HistoricoAlteracao, UsoIA, Usuario)

ZERO = Decimal("0.00")
STATUS = ("rascunho", "em_revisao", "aprovado", "emitido")
NOMES_METODO = {"uniforme": "Constante", "rampa": "Implantação gradual", "crescimento": "Progressiva",
                "sazonal": "Sazonal", "personalizada": "Personalizada", "manual": "Digitada mês a mês"}
NOMES_ENTIDADE = {"empresa": "Empresa", "empresa_cnae": "CNAE da empresa", "representante": "Representante",
                  "demonstrativo": "Demonstrativo", "demonstrativo_versao": "Versão do demonstrativo",
                  "texto_secao": "Justificativa", "item_produto": "Produto/serviço", "receita_mensal": "Receita mensal",
                  "documento_gerado": "Documento emitido", "usuario": "Usuário", "profissional": "Profissional",
                  "modelo_justificativa": "Modelo de justificativa", "sistema": "Sistema"}


def _txt(v: Decimal | None) -> str:
    return format((v or ZERO).quantize(Decimal("0.01")), "f")


def _mes(d: date | datetime) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _ultimos_meses(hoje: date, n: int = 12) -> list[str]:
    meses, a, m = [], hoje.year, hoje.month
    for _ in range(n):
        meses.append(f"{a:04d}-{m:02d}")
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    return meses[::-1]


def _contagem(c: Counter, nomes: dict[str, str] | None = None) -> list[dict]:
    return [{"chave": k, "nome": (nomes or {}).get(k, k), "quantidade": n} for k, n in c.most_common()]


def calcular(sessao: Session, hoje: date | None = None) -> dict:
    hoje = hoje or datetime.now(timezone.utc).date()
    empresas = sessao.scalars(select(Empresa)).all()
    demonstrativos = sessao.scalars(select(Demonstrativo).options(
        selectinload(Demonstrativo.versoes).selectinload(DemonstrativoVersao.receitas),
        selectinload(Demonstrativo.versoes).selectinload(DemonstrativoVersao.textos),
        selectinload(Demonstrativo.versoes).selectinload(DemonstrativoVersao.cenarios),
        selectinload(Demonstrativo.empresa))).all()
    docs = sessao.execute(select(DocumentoGerado, DemonstrativoVersao.demonstrativo_id, DemonstrativoVersao.numero)
                          .join(DemonstrativoVersao, DocumentoGerado.versao_id == DemonstrativoVersao.id)).all()

    por_status = Counter({s: 0 for s in STATUS})
    atuais: list[tuple[Demonstrativo, DemonstrativoVersao]] = []
    retificadoras = 0
    for d in demonstrativos:
        por_status[d.status] += 1
        v = next((x for x in d.versoes if x.numero == d.versao_atual), None)
        if v is not None:
            atuais.append((d, v))
        retificadoras += sum(1 for x in d.versoes if x.tipo == "retificadora")

    # Receitas projetadas: soma dos 12 meses da versão atual; separadas por situação.
    soma_todos = sum((v.total_meses or ZERO for _, v in atuais), ZERO)
    emitidos = [(d, v) for d, v in atuais if d.status == "emitido"]
    soma_emitidos = sum((v.total_meses or ZERO for _, v in emitidos), ZERO)
    com_valor = [v.total_meses for _, v in atuais if v.total_meses]
    media = (sum(com_valor, ZERO) / len(com_valor)) if com_valor else ZERO
    maior = max(com_valor, default=ZERO)

    # Receita projetada por mês do calendário (mês de referência de cada linha), só emitidos.
    por_mes_ref: dict[str, Decimal] = defaultdict(lambda: ZERO)
    por_mes_num = [ZERO] * 12          # mês 1 a 12 do demonstrativo (quando não há mês de referência)
    sem_referencia = 0
    for _, v in emitidos:
        if not any(r.mes_referencia for r in v.receitas):
            sem_referencia += 1
        for r in v.receitas:
            if r.receita_prevista is not None and 1 <= r.mes <= 12:
                por_mes_num[r.mes - 1] += r.receita_prevista
            if r.mes_referencia and r.receita_prevista is not None:
                por_mes_ref[_mes(r.mes_referencia)] += r.receita_prevista
    meses_ref = sorted(por_mes_ref)

    # Emissões: versões com documento gerado, pelo mês da primeira geração.
    primeira: dict[int, datetime] = {}
    arquivos = Counter()
    conferidos = Counter()
    for doc, _did, _n in docs:
        arquivos[doc.tipo] += 1
        if doc.conferencia is not None:
            conferidos["aprovados" if doc.conferencia.get("ok") else "reprovados"] += 1
        else:
            conferidos["sem_conferencia"] += 1
        if doc.versao_id not in primeira or doc.gerado_em < primeira[doc.versao_id]:
            primeira[doc.versao_id] = doc.gerado_em
    janela = _ultimos_meses(hoje)
    emissoes = Counter(_mes(t) for t in primeira.values())

    metodos, cenarios, niveis, origens, cnaes = Counter(), Counter(), Counter(), Counter(), Counter()
    for d, v in atuais:
        if v.cenarios:
            c = v.cenarios[0]
            metodos[c.metodo] += 1
            if c.cenario:
                cenarios[c.cenario] += 1
        for t in v.textos:
            origens[t.origem] += 1
            if t.nivel:
                niveis[t.nivel] += 1
        codigo = v.cnae or d.empresa.cnae_principal      # mesma regra do gerador: sem CNAE próprio, o da empresa
        if codigo:
            cnaes[codigo] += 1
    descricoes = dict(sessao.execute(select(CnaeSubclasse.codigo, CnaeSubclasse.descricao)
                                     .where(CnaeSubclasse.codigo.in_(list(cnaes)))).all()) if cnaes else {}

    ia = sessao.execute(select(func.count(UsoIA.id), func.coalesce(func.sum(UsoIA.tokens), 0))).one()
    nomes = {u.id: u.nome for u in sessao.scalars(select(Usuario))}
    recentes = sessao.scalars(select(HistoricoAlteracao).where(
        or_(HistoricoAlteracao.campo.in_(("id", "backup")),
            and_(HistoricoAlteracao.campo == "status", HistoricoAlteracao.acao != "criar")),
        HistoricoAlteracao.entidade.in_(("empresa", "demonstrativo", "demonstrativo_versao", "documento_gerado",
                                         "usuario", "sistema")))
                              .order_by(HistoricoAlteracao.id.desc()).limit(12)).all()

    ultimos_emitidos = sorted(((primeira[v.id], d, v) for d, v in atuais if v.id in primeira),
                              key=lambda x: x[0], reverse=True)[:8]
    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "empresas": {"total": len(empresas), "ativas": sum(1 for e in empresas if e.ativa),
                     "inativas": sum(1 for e in empresas if not e.ativa),
                     "com_demonstrativo": len({d.empresa_id for d in demonstrativos})},
        "demonstrativos": {"total": len(demonstrativos), "por_status": dict(por_status),
                           "emitidos": por_status["emitido"], "retificadoras": retificadoras,
                           "versoes_emitidas": len(primeira), "arquivos": dict(arquivos),
                           "conferencia": dict(conferidos)},
        "receitas": {"soma_versoes_atuais": _txt(soma_todos), "soma_emitidos": _txt(soma_emitidos),
                     "media_por_demonstrativo": _txt(media), "maior": _txt(maior),
                     "por_mes_referencia": [{"mes": m, "valor": _txt(por_mes_ref[m])} for m in meses_ref],
                     "por_mes_do_demonstrativo": [_txt(x) for x in por_mes_num],
                     "emitidos_sem_mes_de_referencia": sem_referencia,
                     "regra": "Soma dos 12 meses da versão atual de cada demonstrativo; a retificadora substitui a original."},
        "emissoes_por_mes": [{"mes": m, "quantidade": emissoes.get(m, 0)} for m in janela],
        "indicadores": {
            "metodos": _contagem(metodos, NOMES_METODO),
            "cenarios": _contagem(cenarios),
            "niveis_texto": _contagem(niveis),
            "origem_textos": _contagem(origens, {"manual": "Digitado", "biblioteca": "Biblioteca", "ia": "IA (aprovado por pessoa)"}),
            "cnaes": [{"codigo": k, "descricao": descricoes.get(k), "quantidade": n} for k, n in cnaes.most_common(8)],
            "ia": {"chamadas": int(ia[0]), "tokens": int(ia[1])},
        },
        "ultimos_emitidos": [{"demonstrativo_id": d.id, "empresa": d.empresa.razao_social, "versao": v.numero,
                              "tipo": v.tipo, "total_meses": _txt(v.total_meses), "emitido_em": t.isoformat()}
                             for t, d, v in ultimos_emitidos],
        "atividade_recente": [{"data_hora": h.data_hora.isoformat() if h.data_hora else None,
                               "entidade": NOMES_ENTIDADE.get(h.entidade, h.entidade), "entidade_id": h.entidade_id,
                               "acao": h.acao, "campo": h.campo, "valor_novo": h.valor_novo if h.campo != "id" else None,
                               "usuario": nomes.get(h.usuario_id), "motivo": h.motivo} for h in recentes],
    }


def historico_empresa(sessao: Session, empresa_id: int) -> dict:
    """Demonstrativos da empresa, com todas as versões, documentos e alterações de cada um."""
    e = sessao.get(Empresa, empresa_id)
    nomes = {u.id: u.nome for u in sessao.scalars(select(Usuario))}
    ds = sessao.scalars(select(Demonstrativo).where(Demonstrativo.empresa_id == empresa_id)
                        .options(selectinload(Demonstrativo.versoes)).order_by(Demonstrativo.id)).all()
    vids = [v.id for d in ds for v in d.versoes]
    docs: dict[int, list[DocumentoGerado]] = defaultdict(list)
    if vids:
        for doc in sessao.scalars(select(DocumentoGerado).where(DocumentoGerado.versao_id.in_(vids))
                                  .order_by(DocumentoGerado.id)):
            docs[doc.versao_id].append(doc)
    alteracoes = Counter()
    ultima: dict[str, datetime] = {}
    if ds:
        for ent, ident, quando in sessao.execute(
                select(HistoricoAlteracao.entidade, HistoricoAlteracao.entidade_id, HistoricoAlteracao.data_hora)
                .where(((HistoricoAlteracao.entidade == "demonstrativo") & HistoricoAlteracao.entidade_id.in_([str(d.id) for d in ds]))
                       | ((HistoricoAlteracao.entidade == "demonstrativo_versao") & HistoricoAlteracao.entidade_id.in_([str(i) for i in vids])))):
            alteracoes[(ent, ident)] += 1
            chave = f"{ent}:{ident}"
            if quando and (chave not in ultima or quando > ultima[chave]):
                ultima[chave] = quando
    saida = []
    for d in ds:
        versoes = []
        for v in d.versoes:
            versoes.append({
                "numero": v.numero, "tipo": v.tipo, "atual": v.numero == d.versao_atual,
                "data_demonstrativo": v.data_demonstrativo.isoformat() if v.data_demonstrativo else None,
                "atividade": v.atividade, "cnae": v.cnae, "total_produtos": _txt(v.total_produtos) if v.total_produtos is not None else None,
                "total_meses": _txt(v.total_meses) if v.total_meses is not None else None,
                "hash_conteudo": v.hash_conteudo, "criado_em": v.criado_em.isoformat() if v.criado_em else None,
                "criado_por": nomes.get(v.criado_por), "alteracoes": alteracoes[("demonstrativo_versao", str(v.id))],
                "documentos": [{"id": doc.id, "tipo": doc.tipo, "sha256": doc.sha256, "gerado_em": doc.gerado_em.isoformat(),
                                "gerado_por": nomes.get(doc.gerado_por), "versao_modelo_bnb": doc.versao_modelo_bnb,
                                "conferencia_ok": None if doc.conferencia is None else bool(doc.conferencia.get("ok"))}
                               for doc in docs[v.id]],
            })
        saida.append({"id": d.id, "status": d.status, "versao_atual": d.versao_atual,
                      "criado_em": d.criado_em.isoformat() if d.criado_em else None,
                      "alteracoes": alteracoes[("demonstrativo", str(d.id))] + sum(x["alteracoes"] for x in versoes),
                      "versoes": versoes})
    atuais = [next((v for v in d["versoes"] if v["atual"]), None) for d in saida]
    soma = sum((Decimal(v["total_meses"]) for v in atuais if v and v["total_meses"]), ZERO)
    return {"empresa": {"id": e.id, "razao_social": e.razao_social, "documento": e.documento, "ativa": e.ativa},
            "resumo": {"demonstrativos": len(saida), "emitidos": sum(1 for d in saida if d["status"] == "emitido"),
                       "versoes": sum(len(d["versoes"]) for d in saida),
                       "retificadoras": sum(1 for d in saida for v in d["versoes"] if v["tipo"] == "retificadora"),
                       "documentos": sum(len(v["documentos"]) for d in saida for v in d["versoes"]),
                       "receita_projetada_versoes_atuais": _txt(soma)},
            "demonstrativos": saida}

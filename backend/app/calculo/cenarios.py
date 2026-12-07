"""Cenários, indicadores e capacidade operacional do Projetor de 12 meses (Etapa 3).

Tudo em Decimal, arredondamento comercial em 2 casas e memória de cálculo por passo.

Cenário = premissas sobre os produtos do demonstrativo:
    quantidade_c = arredondar(quantidade × (1 + variação_quantidade/100))
    preço_c      = arredondar(preço × (1 + variação_preço/100))
    total_item_c = arredondar(quantidade_c × preço_c)          (mesma fórmula M26:M31 do modelo)
    total_c      = Σ total_item_c
e o total do cenário é repartido nos 12 meses pelo método escolhido (ver projecao.py).

Indicadores, a partir das 12 receitas r1..r12 (total T = Σ r):
    acumulado_m   = r1 + ... + rm                (acumulado_12 = T)
    média mensal  = arredondar(T / 12)
    anual         = T
    participação  = r_m / T × 100
    1º semestre   = Σ r1..r6 / T × 100 ; 2º semestre = 100 − 1º semestre
    amplitude     = maior − menor
    desvio padrão = √(Σ (r_m − T/12)² / 12)  (populacional) ; CV = desvio / (T/12) × 100
    mês de 50%    = primeiro m com acumulado_m ≥ T/2
    variação 1→12 = (r12 − r1) / r1 × 100  (sem valor se r1 = 0)

Capacidade operacional (por produto que tem capacidade mensal informada), supondo que cada
produto acompanha a curva da receita (mix constante — premissa registrada na memória):
    quantidade_m  = quantidade_ano × r_m / T
    utilização_m  = quantidade_m / capacidade_mensal × 100      (> 100% = acima da capacidade)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, localcontext

from app.calculo.formato import numero, reais
from app.calculo.motor import MESES, ZERO, Numero, PassoMemoria, arredondar, dec

CEM = Decimal(100)
CENARIOS = ("conservador", "realista", "otimista")
NOMES_CENARIO = {"conservador": "Conservador", "realista": "Realista", "otimista": "Otimista"}
# Ponto de partida editável. Não é dado do cliente: o usuário ajusta e grava as premissas dele.
PREMISSAS_PADRAO = {
    "conservador": {"variacao_quantidade": Decimal("-15"), "variacao_preco": ZERO},
    "realista": {"variacao_quantidade": ZERO, "variacao_preco": ZERO},
    "otimista": {"variacao_quantidade": Decimal("10"), "variacao_preco": ZERO},
}
LIMITE_PICO = Decimal(3)        # mês acima de 3× a média mensal gera aviso de coerência


def _pct(parte: Decimal, total: Decimal) -> Decimal | None:
    if total == 0:
        return None
    with localcontext() as c:
        c.prec = 40
        return arredondar(parte / total * CEM)


# ---------------------------------------------------------------- indicadores

@dataclass
class Indicadores:
    receitas: list[Decimal]
    acumulado: list[Decimal]
    participacao: list[Decimal | None]
    total_anual: Decimal
    media_mensal: Decimal
    maior_mes: int
    maior_valor: Decimal
    menor_mes: int
    menor_valor: Decimal
    amplitude: Decimal
    desvio_padrao: Decimal
    coeficiente_variacao: Decimal | None
    primeiro_semestre: Decimal
    segundo_semestre: Decimal
    pct_primeiro_semestre: Decimal | None
    pct_segundo_semestre: Decimal | None
    mes_metade: int | None
    variacao_mes1_mes12: Decimal | None
    meses_sem_receita: list[int]
    memoria: list[str] = field(default_factory=list)


def indicadores(receitas: list[Numero]) -> Indicadores:
    r = [arredondar(dec(x) or ZERO) for x in receitas]
    if len(r) != MESES:
        raise ValueError("São exigidos 12 meses.")
    if any(x < 0 for x in r):
        raise ValueError("Receita mensal negativa.")
    acumulado, s = [], ZERO
    for x in r:
        s += x
        acumulado.append(s)
    total = s
    with localcontext() as c:
        c.prec = 40
        media_exata = total / MESES
        var = sum(((x - media_exata) ** 2 for x in r), Decimal(0)) / MESES
        desvio = arredondar(var.sqrt()) if var else ZERO
        cv = arredondar(var.sqrt() / media_exata * CEM) if media_exata else None
    media = arredondar(media_exata)
    maior = max(range(MESES), key=lambda i: (r[i], -i))
    menor = min(range(MESES), key=lambda i: (r[i], i))
    s1 = sum(r[:6], ZERO)
    s2 = total - s1
    p1 = _pct(s1, total)
    metade = next((m + 1 for m in range(MESES) if total > 0 and acumulado[m] * 2 >= total), None)
    variacao = _pct(r[11] - r[0], r[0]) if r[0] else None
    mem = [
        f"Total anual = soma dos 12 meses = {reais(total)}",
        f"Média mensal = {reais(total)} / 12 = {reais(media)}",
        f"Maior mês = mês {maior + 1} ({reais(r[maior])}); menor mês = mês {menor + 1} ({reais(r[menor])}); "
        f"amplitude = {reais(r[maior] - r[menor])}",
        f"1º semestre = {reais(s1)}" + (f" ({numero(p1)}% do ano)" if p1 is not None else ""),
        f"2º semestre = {reais(total)} − {reais(s1)} = {reais(s2)}" + (f" ({numero(CEM - p1)}% do ano)" if p1 is not None else ""),
        f"Desvio padrão = √(Σ(receita − média)² / 12) = {reais(desvio)}"
        + (f"; coeficiente de variação = desvio / média × 100 = {numero(cv)}%" if cv is not None else ""),
    ]
    if metade:
        mem.append(f"Metade do ano ({reais(total / 2)}) é atingida no mês {metade}: acumulado {reais(acumulado[metade - 1])}")
    if variacao is not None:
        mem.append(f"Variação mês 1 → mês 12 = ({reais(r[11])} − {reais(r[0])}) / {reais(r[0])} × 100 = {numero(variacao)}%")
    return Indicadores(
        receitas=r, acumulado=acumulado, participacao=[_pct(x, total) for x in r], total_anual=total,
        media_mensal=media, maior_mes=maior + 1, maior_valor=r[maior], menor_mes=menor + 1, menor_valor=r[menor],
        amplitude=r[maior] - r[menor], desvio_padrao=desvio, coeficiente_variacao=cv,
        primeiro_semestre=s1, segundo_semestre=s2, pct_primeiro_semestre=p1,
        pct_segundo_semestre=(CEM - p1) if p1 is not None else None, mes_metade=metade,
        variacao_mes1_mes12=variacao, meses_sem_receita=[m + 1 for m in range(MESES) if r[m] == 0], memoria=mem)


# ---------------------------------------------------------------- capacidade operacional

@dataclass
class CapacidadeItem:
    nome: str
    capacidade_mensal: Decimal
    quantidade_ano: Decimal
    quantidades: list[Decimal]
    utilizacao: list[Decimal]
    meses_acima: list[int]
    maior_utilizacao: Decimal
    memoria: list[str]


@dataclass(frozen=True)
class ItemCenario:
    nome: str
    quantidade_ano: Decimal | None
    valor_unitario: Decimal | None
    capacidade_mensal: Decimal | None = None


def capacidade(itens: list[ItemCenario], receitas: list[Numero]) -> list[CapacidadeItem]:
    r = [dec(x) or ZERO for x in receitas]
    total = sum(r, ZERO)
    saida = []
    for it in itens:
        cap = dec(it.capacidade_mensal)
        q = dec(it.quantidade_ano) or ZERO
        if not cap or cap <= 0:
            continue
        with localcontext() as c:
            c.prec = 40
            qtds = [arredondar(q * x / total) if total else ZERO for x in r]
            uso = [arredondar(qm / cap * CEM) for qm in qtds]
        acima = [m + 1 for m in range(MESES) if uso[m] > CEM]
        pico = max(range(MESES), key=lambda i: uso[i])
        mem = [f"Quantidade no mês = {numero(q)} × receita do mês / {reais(total)} (o produto acompanha a curva da receita)",
               f"Utilização = quantidade no mês / capacidade de {numero(cap)} por mês × 100",
               f"Pico: mês {pico + 1}, {numero(qtds[pico])} unidades = {numero(uso[pico])}% da capacidade"]
        saida.append(CapacidadeItem(it.nome, cap, q, qtds, uso, acima, uso[pico], mem))
    return saida


# ---------------------------------------------------------------- cenários

@dataclass
class ResultadoCenario:
    nome: str
    variacao_quantidade: Decimal
    variacao_preco: Decimal
    itens: list[dict]
    total: Decimal
    memoria: list[str]


def aplicar_premissas(nome: str, itens: list[ItemCenario], variacao_quantidade: Numero,
                      variacao_preco: Numero) -> ResultadoCenario:
    vq, vp = dec(variacao_quantidade) or ZERO, dec(variacao_preco) or ZERO
    if not (Decimal(-100) < vq <= Decimal(500)) or not (Decimal(-100) < vp <= Decimal(500)):
        raise ValueError("Variações devem ficar entre -100% (exclusive) e +500%.")
    fq, fp = 1 + vq / CEM, 1 + vp / CEM
    linhas, mem, total = [], [], ZERO
    for it in itens:
        q, p = dec(it.quantidade_ano) or ZERO, dec(it.valor_unitario) or ZERO
        qc, pc = arredondar(q * fq), arredondar(p * fp)
        tc = arredondar(qc * pc)
        total += tc
        linhas.append({"nome": it.nome, "quantidade_ano": qc, "valor_unitario": pc, "valor_total": tc,
                       "capacidade_mensal": it.capacidade_mensal})
        mem.append(f"{it.nome}: quantidade {numero(q)} × (1 {'+' if vq >= 0 else '−'} {numero(abs(vq))}%) = {numero(qc)}; "
                   f"preço {reais(p)} × (1 {'+' if vp >= 0 else '−'} {numero(abs(vp))}%) = {reais(pc)}; "
                   f"total {numero(qc)} × {reais(pc)} = {reais(tc)}")
    mem.append(f"Total do cenário = {reais(total)}")
    return ResultadoCenario(nome, vq, vp, linhas, total, mem)


def avisos_coerencia(ind: Indicadores, total_produtos: Decimal, caps: list[CapacidadeItem]) -> list[dict]:
    """Conferências entre faturamento dos produtos, receitas mensais e capacidade."""
    a = []
    dif = ind.total_anual - total_produtos
    if dif != 0:
        a.append({"nivel": "erro", "mensagem": f"Soma dos 12 meses ({reais(ind.total_anual)}) difere do faturamento "
                                                 f"dos produtos ({reais(total_produtos)}) em {reais(dif)}."})
    if ind.meses_sem_receita and ind.total_anual > 0:
        a.append({"nivel": "aviso", "mensagem": "Meses sem receita: " + ", ".join(map(str, ind.meses_sem_receita))
                  + ". Explique no comentário (ex.: implantação, entressafra)."})
    if ind.media_mensal > 0 and ind.maior_valor > ind.media_mensal * LIMITE_PICO:
        a.append({"nivel": "aviso", "mensagem": f"O mês {ind.maior_mes} ({reais(ind.maior_valor)}) passa de "
                                                  f"{numero(LIMITE_PICO)}× a média mensal ({reais(ind.media_mensal)})."})
    for c in caps:
        if c.meses_acima:
            a.append({"nivel": "erro", "mensagem": f"{c.nome}: a quantidade projetada passa a capacidade de "
                                                     f"{numero(c.capacidade_mensal)} por mês nos meses "
                                                     + ", ".join(map(str, c.meses_acima))
                                                     + f" (pico de {numero(c.maior_utilizacao)}%)."})
    return a


def projetar_cenario(nome: str, itens: list[ItemCenario], variacao_quantidade: Numero, variacao_preco: Numero,
                     repartir) -> dict:
    """`repartir(total) -> Projecao` aplica o método do cenário ao total calculado."""
    rc = aplicar_premissas(nome, itens, variacao_quantidade, variacao_preco)
    p = repartir(rc.total)
    ind = indicadores(p.receitas)
    caps = capacidade([ItemCenario(x["nome"], x["quantidade_ano"], x["valor_unitario"], x["capacidade_mensal"])
                       for x in rc.itens], p.receitas)
    return {"cenario": rc, "projecao": p, "indicadores": ind, "capacidade": caps,
            "avisos": avisos_coerencia(ind, rc.total, caps)}


def memoria_texto(passos: list[PassoMemoria]) -> list[str]:
    return [f"Mês {m.mes}: {m.formula}" for m in passos]

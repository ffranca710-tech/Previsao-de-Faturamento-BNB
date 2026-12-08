"""Regras do ciclo de vida do demonstrativo (Módulo 1).

rascunho --aprovar--> aprovado --emitir--> emitido --retificar--> nova versão (rascunho)
    ^                    |
    +------reabrir-------+
Uma versão emitida nunca é alterada: a retificadora cria a versão seguinte.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session, object_session

from app.calculo import projecao as proj
from app.calculo.motor import Item, conferir
from app.config import config
from app.demonstrativo.dados import DadosDemonstrativo, Representante
from app.excel.gerador import gerar
from app.models import (SECOES, CenarioProjecao, Demonstrativo, DemonstrativoVersao, DocumentoGerado,
                        InformacaoSecao, ItemProduto, MemoriaCalculo, PremissaCenario, ReceitaMensal, SazonalidadeCnae,
                        TextoSecao)
from app.validacao.demonstrativo import LACUNA, Pendencia, validar


class TransicaoInvalida(Exception):
    pass


def versao_atual(d: Demonstrativo) -> DemonstrativoVersao:
    return next(v for v in d.versoes if v.numero == d.versao_atual)


def criar(sessao: Session, empresa_id: int, profissional_id: int | None, usuario_id: int) -> Demonstrativo:
    d = Demonstrativo(empresa_id=empresa_id, profissional_id=profissional_id, status="rascunho", versao_atual=1)
    v = DemonstrativoVersao(numero=1, tipo="original", criado_por=usuario_id)
    v.receitas = [ReceitaMensal(mes=m) for m in range(1, 13)]
    d.versoes.append(v)
    sessao.add(d)
    return d


def exigir_editavel(d: Demonstrativo):
    if d.status != "rascunho":
        raise TransicaoInvalida(f"O demonstrativo está '{d.status}'. Reabra (se aprovado) ou retifique (se emitido).")


def salvar_conteudo(d: Demonstrativo, conteudo: dict) -> DemonstrativoVersao:
    exigir_editavel(d)
    v = versao_atual(d)
    for campo in ("data_demonstrativo", "atividade", "cnae", "motivo_diferenca"):
        if campo in conteudo:
            setattr(v, campo, conteudo[campo])
    if "itens" in conteudo:
        v.itens.clear()
        sessao = object_session(v)
        if sessao is not None:
            sessao.flush()   # apaga as linhas antigas antes de inserir (ordem é única por versão)
        for ordem, it in enumerate(conteudo["itens"], 1):
            item = Item(it["nome"], it.get("quantidade_ano"), it.get("valor_unitario"))
            v.itens.append(ItemProduto(ordem=ordem, nome=it["nome"], quantidade_ano=it.get("quantidade_ano"),
                                       valor_unitario=it.get("valor_unitario"), valor_total=item.valor_total,
                                       capacidade_mensal=it.get("capacidade_mensal")))
    if "receitas_mensais" in conteudo:
        valores = conteudo["receitas_mensais"]
        por_mes = {r.mes: r for r in v.receitas}
        for mes in range(1, 13):
            if mes not in por_mes:
                por_mes[mes] = ReceitaMensal(mes=mes)
                v.receitas.append(por_mes[mes])
            por_mes[mes].receita_prevista = valores[mes - 1]
        cenario = v.cenarios[0] if v.cenarios else None
        projetado = [m.resultado for m in cenario.memoria] if cenario else None
        if projetado != list(valores):
            # Valores alterados à mão: a memória passa a registrar a digitação do usuário.
            v.cenarios.clear()
            if all(x is not None for x in valores):
                _registrar(v, proj.manual(valores), {}, None)
    if "textos" in conteudo:
        atuais = {t.secao: t for t in v.textos}
        for secao, texto in conteudo["textos"].items():
            if secao not in SECOES:
                raise ValueError(f"Seção desconhecida: {secao}")
            t = atuais.get(secao)
            if t is None:
                v.textos.append(TextoSecao(secao=secao, texto=texto, origem="manual", status="editado"))
            elif t.texto != texto:
                t.texto, t.status, t.aprovado_por, t.aprovado_em = texto, "editado", None, None
    atualizar_totais(v)
    return v


def atualizar_totais(v: DemonstrativoVersao):
    itens = [Item(i.nome, i.quantidade_ano, i.valor_unitario) for i in v.itens]
    meses = [r.receita_prevista for r in sorted(v.receitas, key=lambda r: r.mes)]
    c = conferir(itens, meses if len(meses) == 12 else [None] * 12)
    v.total_produtos, v.total_meses = c.total_produtos, c.total_meses


def aprovar_texto(d: Demonstrativo, secao: str, usuario_id: int) -> TextoSecao:
    exigir_editavel(d)
    t = next((t for t in versao_atual(d).textos if t.secao == secao), None)
    if t is None or not t.texto.strip():
        raise TransicaoInvalida("Não há texto nesta seção para aprovar.")
    if LACUNA.search(t.texto):
        raise TransicaoInvalida("O texto ainda tem lacunas [preencher: ...]. Troque-as por dados reais do cliente.")
    t.status, t.aprovado_por, t.aprovado_em = "aprovado", usuario_id, datetime.now(timezone.utc)
    return t


def dados_para_documento(d: Demonstrativo) -> DadosDemonstrativo:
    v, e, p = versao_atual(d), d.empresa, d.profissional
    return DadosDemonstrativo(
        tipo=v.tipo, cliente_nome=e.razao_social.upper(), cliente_documento=e.documento,
        data_demonstrativo=v.data_demonstrativo, municipio_uf=e.municipio_uf, atividade=v.atividade or "",
        profissional=p.texto_modelo if p else "",
        representantes=[Representante(r.nome.upper(), r.cpf) for r in e.representantes],
        itens=[Item(i.nome, i.quantidade_ano, i.valor_unitario) for i in v.itens],
        receitas_mensais=[r.receita_prevista for r in sorted(v.receitas, key=lambda r: r.mes)],
        textos={t.secao: t.texto for t in v.textos}, motivo_diferenca=v.motivo_diferenca)


def pendencias(d: Demonstrativo) -> list[Pendencia]:
    p = validar(dados_para_documento(d))
    p.extend(pendencias_projecao(versao_atual(d)))
    if not d.profissional_id:
        p.append(Pendencia("erro", "profissional", "Selecione o profissional habilitado."))
    textos = {t.secao: t for t in versao_atual(d).textos}
    for secao in SECOES:
        t = textos.get(secao)
        if t and t.texto.strip() and t.status != "aprovado":
            p.append(Pendencia("erro", secao, "Texto ainda não aprovado."))
    return p


def _hash_conteudo(dados: DadosDemonstrativo) -> str:
    def conv(o):
        if isinstance(o, Decimal):
            return format(o, "f")
        if hasattr(o, "isoformat"):
            return o.isoformat()
        if hasattr(o, "__dict__"):
            return o.__dict__
        return str(o)
    return hashlib.sha256(json.dumps(dados, default=conv, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def aprovar(d: Demonstrativo) -> DemonstrativoVersao:
    exigir_editavel(d)
    erros = [p for p in pendencias(d) if p.nivel == "erro"]
    if erros:
        raise TransicaoInvalida("Corrija as pendências antes de aprovar: " +
                                "; ".join(f"{p.campo}: {p.mensagem}" for p in erros))
    v = versao_atual(d)
    v.hash_conteudo = _hash_conteudo(dados_para_documento(d))
    d.status = "aprovado"
    return v


def reabrir(d: Demonstrativo):
    if d.status != "aprovado":
        raise TransicaoInvalida("Só um demonstrativo aprovado (ainda não emitido) pode ser reaberto.")
    d.status = "rascunho"
    versao_atual(d).hash_conteudo = None


def emitir(sessao: Session, d: Demonstrativo, usuario_id: int, formatos: tuple[str, ...]) -> list[DocumentoGerado]:
    if d.status != "aprovado":
        raise TransicaoInvalida("Aprove o demonstrativo antes de emitir.")
    v = versao_atual(d)
    dados = dados_para_documento(d)
    if _hash_conteudo(dados) != v.hash_conteudo:
        raise TransicaoInvalida("Os dados mudaram depois da aprovação (ex.: cadastro da empresa). Reabra e aprove de novo.")
    pasta = Path(config().pasta_documentos) / f"demonstrativo-{d.id}" / f"v{v.numero}"
    nome = f"demonstrativo_{d.id}_v{v.numero}_{v.tipo}"
    comp = composicao(sessao, d)
    resultado = gerar(dados, pasta, nome=nome, formatos=formatos, autorizadas=autorizacoes_modelo(sessao),
                      propriedades=propriedades_arquivo(comp))
    comp["modelo"]["impressao_digital"] = resultado.impressao_digital
    resumo = resultado.conferencia.resumo() if resultado.conferencia else None
    docs = [DocumentoGerado(versao_id=v.id, tipo=tipo, caminho=str(a.caminho), sha256=a.sha256,
                            versao_modelo_bnb=resultado.versao_modelo.replace("/", "-")[:10], gerado_por=usuario_id,
                            composicao=comp, conferencia=_conferencia_do_arquivo(resumo, tipo))
            for tipo, a in resultado.arquivos.items()]
    sessao.add_all(docs)
    d.status = "emitido"
    return docs


def retificar(d: Demonstrativo, usuario_id: int) -> DemonstrativoVersao:
    if d.status != "emitido":
        raise TransicaoInvalida("Só um demonstrativo emitido pode ser retificado.")
    ant = versao_atual(d)
    nova = DemonstrativoVersao(numero=ant.numero + 1, tipo="retificadora", criado_por=usuario_id,
                               data_demonstrativo=ant.data_demonstrativo, atividade=ant.atividade, cnae=ant.cnae)
    nova.itens = [ItemProduto(ordem=i.ordem, nome=i.nome, quantidade_ano=i.quantidade_ano,
                              valor_unitario=i.valor_unitario, valor_total=i.valor_total,
                              capacidade_mensal=i.capacidade_mensal) for i in ant.itens]
    nova.premissas = [PremissaCenario(nome=x.nome, variacao_quantidade=x.variacao_quantidade,
                                      variacao_preco=x.variacao_preco, metodo=x.metodo,
                                      parametros=dict(x.parametros or {}), justificativa=x.justificativa)
                      for x in ant.premissas]
    nova.receitas = [ReceitaMensal(mes=r.mes, receita_prevista=r.receita_prevista, mes_referencia=r.mes_referencia)
                     for r in ant.receitas]
    nova.cenarios = [CenarioProjecao(metodo=c.metodo, parametros=dict(c.parametros), mes_inicial=c.mes_inicial,
                                     cenario=c.cenario,
                                     memoria=[MemoriaCalculo(mes=m.mes, formula=m.formula, entradas=dict(m.entradas),
                                                             resultado=m.resultado) for m in c.memoria])
                     for c in ant.cenarios]
    # O quadro J39 vira "Justificativa para o Ajuste das Receitas": começa vazio, para ser escrito.
    nova.textos = [TextoSecao(secao=t.secao, texto=t.texto, origem=t.origem, status="editado", nivel=t.nivel)
                   for t in ant.textos if t.secao != "comentario_receita"]
    nova.informacoes = [InformacaoSecao(secao=i.secao, dados=dict(i.dados)) for i in ant.informacoes]
    d.versoes.append(nova)
    d.versao_atual = nova.numero
    d.status = "rascunho"
    atualizar_totais(nova)
    return nova


def calcular_projecao(sessao: Session, metodo: str, parametros: dict, total) -> proj.Projecao:
    """Monta a projeção pelo método escolhido. Sazonalidade só a partir de perfil cadastrado e aprovado."""
    metodo = proj.normalizar_metodo(metodo)
    if metodo == "personalizada":
        return proj.personalizada(total, parametros.get("percentuais") or [])
    if metodo == "uniforme":
        return proj.uniforme(total)
    if metodo == "rampa":
        return proj.rampa(total, parametros.get("percentual_inicial"), parametros.get("meses_ate_estabilizar", 0))
    if metodo == "crescimento":
        return proj.crescimento(total, parametros.get("taxa_mensal"))
    if metodo == "sazonal":
        perfil = sessao.get(SazonalidadeCnae, parametros.get("sazonalidade_id") or 0)
        if not perfil or not perfil.aprovado_por:
            raise proj.ParametroInvalido("Escolha um perfil de sazonalidade cadastrado e aprovado.")
        return proj.sazonal(total, perfil.fatores, perfil.fonte)
    if metodo == "manual":
        return proj.manual(parametros.get("valores") or [])
    raise proj.ParametroInvalido(f"Método desconhecido. Use: {', '.join(proj.METODOS)}.")


def _registrar(v: DemonstrativoVersao, p: proj.Projecao, parametros: dict, mes_inicial, cenario: str | None = None):
    v.cenarios.clear()
    v.cenarios.append(CenarioProjecao(
        metodo=p.metodo, cenario=cenario, parametros={**parametros, "total_anual": format(p.total, "f"), "descricao": p.descricao},
        mes_inicial=mes_inicial,
        memoria=[MemoriaCalculo(mes=m.mes, formula=m.formula, resultado=m.resultado,
                                entradas={"peso": format(p.pesos[m.mes - 1], "f")}) for m in p.memoria]))


def aplicar_projecao(d: Demonstrativo, p: proj.Projecao, parametros: dict, mes_inicial=None,
                     cenario: str | None = None) -> DemonstrativoVersao:
    exigir_editavel(d)
    v = versao_atual(d)
    por_mes = {r.mes: r for r in v.receitas}
    for mes in range(1, 13):
        r = por_mes.get(mes) or ReceitaMensal(mes=mes)
        if mes not in por_mes:
            v.receitas.append(r)
        r.receita_prevista = p.receitas[mes - 1]
        r.mes_referencia = _somar_meses(mes_inicial, mes - 1) if mes_inicial else None
    _registrar(v, p, parametros, mes_inicial, cenario)
    atualizar_totais(v)
    return v


def _somar_meses(d, n):
    from datetime import date
    total = d.month - 1 + n
    return date(d.year + total // 12, total % 12 + 1, 1)


def contexto_biblioteca(sessao: Session, d: Demonstrativo) -> dict[str, str]:
    """Só dados já cadastrados: nada é inventado para preencher um modelo."""
    from app import cnae
    v = versao_atual(d)
    codigo = v.cnae or d.empresa.cnae_principal or ""
    sub = cnae.obter(sessao, codigo)
    from app import justificativas
    return {"empresa": d.empresa.razao_social, "municipio_uf": d.empresa.municipio_uf,
            "atividade": v.atividade or "", "cnae": codigo, "cnae_descricao": sub.descricao if sub else "",
            **justificativas.variaveis(informacoes(v))}


def informacoes(v: DemonstrativoVersao) -> dict[str, dict]:
    return {i.secao: dict(i.dados) for i in v.informacoes}


def salvar_informacoes(d: Demonstrativo, secao: str, dados: dict) -> dict:
    """Grava os dados reais de um campo (questionário). O histórico registra cada mudança."""
    from app import justificativas
    from app.models import InformacaoSecao
    exigir_editavel(d)
    limpos = justificativas.validar(secao, dados)
    v = versao_atual(d)
    atual = next((i for i in v.informacoes if i.secao == secao), None)
    if atual is None:
        v.informacoes.append(InformacaoSecao(secao=secao, dados=limpos))
    elif atual.dados != limpos:
        atual.dados = limpos
    return limpos


def usar_modelo(sessao: Session, d: Demonstrativo, modelo) -> TextoSecao:
    from app import biblioteca
    exigir_editavel(d)
    if modelo.status != "aprovado":
        raise TransicaoInvalida("Só modelos aprovados da biblioteca podem ser usados.")
    v = versao_atual(d)
    texto = biblioteca.preencher(modelo.texto, contexto_biblioteca(sessao, d))
    t = next((t for t in v.textos if t.secao == modelo.secao), None)
    if t is None:
        t = TextoSecao(secao=modelo.secao, texto=texto)
        v.textos.append(t)
    t.texto, t.origem, t.status, t.aprovado_por, t.aprovado_em = texto, "biblioteca", "sugerido", None, None
    t.nivel = modelo.nivel_texto
    return t


def dados_para_ia(sessao: Session, d: Demonstrativo) -> dict:
    """Só dados do negócio. Razão social, CNPJ/CPF e representantes ficam de fora."""
    v = versao_atual(d)
    ctx = contexto_biblioteca(sessao, d)
    cenario = v.cenarios[0] if v.cenarios else None
    f = lambda x: format(x, "f") if x is not None else None  # noqa: E731
    from app import cnae as tabela
    secundarios = [c.descricao for c in d.empresa.cnaes if c.tipo == "secundario" and c.descricao]
    sub = tabela.obter(sessao, ctx["cnae"]) if ctx["cnae"] else None
    return {
        "tipo": v.tipo, "atividade": v.atividade or "", "cnae": ctx["cnae"] or None,
        "cnae_divisao": sub.divisao_descricao if sub else None,
        "atividades_secundarias": secundarios,
        "cnae_descricao": ctx["cnae_descricao"] or None, "municipio_uf": d.empresa.municipio_uf,
        "itens": [{"nome": i.nome, "quantidade_ano": f(i.quantidade_ano), "valor_unitario": f(i.valor_unitario),
                   "valor_total": f(i.valor_total)} for i in v.itens],
        "total_produtos": f(v.total_produtos), "total_meses": f(v.total_meses),
        "receitas_mensais": [f(r.receita_prevista) for r in sorted(v.receitas, key=lambda r: r.mes)],
        "projecao": {"metodo": cenario.metodo, "descricao": cenario.parametros.get("descricao")} if cenario else None,
        "motivo_diferenca": v.motivo_diferenca,
    }


def gerar_texto_ia(sessao: Session, d: Demonstrativo, secao: str, instrucoes: str | None, usuario_id: int,
                   nivel: str = "tecnico"):
    """Gera RASCUNHO com IA para uma seção, no nível pedido, a partir só dos dados informados.
    Confere os números do texto contra o pacote enviado e registra tudo em UsoIA."""
    from app import biblioteca, ia, justificativas
    from app.models import UsoIA
    exigir_editavel(d)
    if secao not in SECOES:
        raise ValueError(f"Seção desconhecida: {secao}")
    if nivel not in justificativas.NIVEIS_TEXTO:
        raise ValueError(f"Nível desconhecido: {nivel}")
    v = versao_atual(d)
    dados = dados_para_ia(sessao, d)
    info = informacoes(v).get(secao, {})
    ctx = {**contexto_biblioteca(sessao, d), "empresa": "a empresa"}
    aplic = biblioteca.aplicaveis(sessao, dados["cnae"], secao)
    aplic = sorted(aplic, key=lambda m: m.nivel_texto != nivel)        # mesmo nível primeiro, mantendo a ordem
    modelos = [biblioteca.preencher(m.texto, ctx) for m in aplic[:2]]
    atual = next((t for t in v.textos if t.secao == secao), None)
    pacote = ia.montar_pacote(secao, dados, atual.texto if atual else "", modelos, instrucoes,
                              informacoes=justificativas.para_ia(info) if info else {}, nivel=nivel)
    r = ia.gerar(pacote)
    r.verificacao = {"numeros_sem_fonte": justificativas.numeros_sem_fonte(r.texto, pacote),
                     "lacunas": ia.lacunas_no_texto(r.texto), "caracteres": len(r.texto),
                     "limite": pacote["limite_caracteres"], "sem_dados_da_secao": not info}
    if atual is None:
        atual = TextoSecao(secao=secao, texto=r.texto)
        v.textos.append(atual)
    atual.texto, atual.origem, atual.status, atual.aprovado_por, atual.aprovado_em = r.texto, "ia", "sugerido", None, None
    atual.nivel = nivel
    uso = UsoIA(versao_id=v.id, secao=secao, modelo=r.modelo, usuario_id=usuario_id, tokens=r.tokens, nivel=nivel,
                prompt_resumo=json.dumps(pacote, ensure_ascii=False), resposta=r.resposta_bruta,
                verificacao=r.verificacao)
    sessao.add(uso)
    return r


# ---------------------------------------------------------------- cenários e indicadores (Etapa 3)

def _itens_cenario(v: DemonstrativoVersao) -> list:
    from app.calculo.cenarios import ItemCenario
    return [ItemCenario(i.nome, i.quantidade_ano, i.valor_unitario, i.capacidade_mensal) for i in v.itens]


def metodo_base(v: DemonstrativoVersao) -> tuple[str, dict]:
    """Método da projeção gravada no demonstrativo. Valores digitados à mão viram participações
    personalizadas (a mesma curva, aplicada ao total de cada cenário). Sem projeção: constante."""
    c = v.cenarios[0] if v.cenarios else None
    if c is None:
        return "uniforme", {}
    if c.metodo == "manual":
        return "personalizada", {"percentuais": [format(m.resultado, "f") for m in c.memoria]}
    return c.metodo, {k: x for k, x in c.parametros.items() if k not in ("total_anual", "descricao")}


def premissas(v: DemonstrativoVersao) -> dict[str, dict]:
    from app.calculo import cenarios as cen
    gravadas = {x.nome: x for x in v.premissas}
    saida = {}
    for nome in cen.CENARIOS:
        x = gravadas.get(nome)
        if x:
            saida[nome] = {"variacao_quantidade": x.variacao_quantidade, "variacao_preco": x.variacao_preco,
                           "metodo": x.metodo, "parametros": dict(x.parametros or {}),
                           "justificativa": x.justificativa, "padrao": False}
        else:
            saida[nome] = {**cen.PREMISSAS_PADRAO[nome], "metodo": None, "parametros": {}, "justificativa": None,
                           "padrao": True}
    return saida


def salvar_premissa(d: Demonstrativo, nome: str, dados: dict) -> PremissaCenario:
    from app.calculo import cenarios as cen
    exigir_editavel(d)
    if nome not in cen.CENARIOS:
        raise ValueError(f"Cenário desconhecido: {nome}")
    if dados.get("metodo"):
        dados["metodo"] = proj.normalizar_metodo(dados["metodo"])
        if dados["metodo"] == "manual":
            raise proj.ParametroInvalido("Num cenário use um método que reparte o total (não 'valores informados').")
    v = versao_atual(d)
    x = next((x for x in v.premissas if x.nome == nome), None)
    if x is None:
        x = PremissaCenario(nome=nome)
        v.premissas.append(x)
    x.variacao_quantidade = dados.get("variacao_quantidade") or Decimal(0)
    x.variacao_preco = dados.get("variacao_preco") or Decimal(0)
    x.metodo = dados.get("metodo") or None
    x.parametros = dados.get("parametros") or {}
    x.justificativa = dados.get("justificativa") or None
    return x


def calcular_cenarios(sessao: Session, d: Demonstrativo) -> list[dict]:
    """Os 3 cenários sobre os produtos atuais, cada um com projeção, indicadores e capacidade."""
    from app.calculo import cenarios as cen
    v = versao_atual(d)
    itens = _itens_cenario(v)
    base_metodo, base_param = metodo_base(v)
    saida = []
    for nome, pr in premissas(v).items():
        metodo = pr["metodo"] or base_metodo
        param = pr["parametros"] if pr["metodo"] else base_param
        r = cen.projetar_cenario(nome, itens, pr["variacao_quantidade"], pr["variacao_preco"],
                                 lambda total, m=metodo, pa=param: calcular_projecao(sessao, m, pa, total))
        r.update(nome=nome, premissas=pr, metodo=metodo, parametros=param)
        saida.append(r)
    return saida


def aplicar_cenario(sessao: Session, d: Demonstrativo, nome: str, mes_inicial=None) -> DemonstrativoVersao:
    """Grava nos 12 meses a projeção do cenário. Só se o total do cenário for o faturamento dos produtos:
    o demonstrativo nunca fica com meses que não fecham com os produtos por causa de uma premissa."""
    r = next((x for x in calcular_cenarios(sessao, d) if x["nome"] == nome), None)
    if r is None:
        raise ValueError(f"Cenário desconhecido: {nome}")
    v = versao_atual(d)
    if r["cenario"].total != (v.total_produtos or 0):
        from app.calculo.formato import reais
        raise TransicaoInvalida(
            f"O cenário {nome} soma {reais(r['cenario'].total)} e os produtos do demonstrativo somam "
            f"{reais(v.total_produtos or 0)}. Para usar este cenário no documento, ajuste quantidades/preços "
            "dos produtos (ou zere as variações do cenário).")
    p = r["projecao"]
    return aplicar_projecao(d, p, {**r["parametros"], "cenario": nome}, mes_inicial, cenario=nome)


def pendencias_projecao(v: DemonstrativoVersao) -> list[Pendencia]:
    """Capacidade operacional (erro) e coerência da curva mensal (aviso), com os meses gravados."""
    from app.calculo import cenarios as cen
    meses = [r.receita_prevista for r in sorted(v.receitas, key=lambda r: r.mes)]
    if len(meses) != 12 or any(x is None for x in meses) or not v.itens:
        return []
    ind = cen.indicadores(meses)
    caps = cen.capacidade(_itens_cenario(v), meses)
    saida = []
    for a in cen.avisos_coerencia(ind, ind.total_anual, caps):   # diferença produtos x meses já é validada antes
        campo = "capacidade" if "capacidade" in a["mensagem"] else "receitas_mensais"
        saida.append(Pendencia(a["nivel"], campo, a["mensagem"]))
    return saida


# ---------------------------------------------------------------- composição do documento (Etapa 4)

def autorizacoes_modelo(sessao: Session) -> set[str]:
    from sqlalchemy import select
    from app.models import AutorizacaoModelo
    return set(sessao.scalars(select(AutorizacaoModelo.impressao_digital)))


def composicao(sessao: Session, d: Demonstrativo) -> dict:
    """De onde vem cada parte do documento BNB: cadastro, CNAE, produtos, projeção/cenário,
    justificativas (nível, origem, aprovação) e conteúdo institucional. Gravada em cada emissão."""
    from app import cnae as tabela
    from app.calculo import projecao as pj
    from app.excel.mapa import carregar_mapa
    from app.models import Usuario
    v, e, p = versao_atual(d), d.empresa, d.profissional
    f = lambda x: format(x, "f") if x is not None else None  # noqa: E731
    codigo = v.cnae or e.cnae_principal or ""
    sub = tabela.obter(sessao, codigo) if codigo else None
    c = v.cenarios[0] if v.cenarios else None
    premissa = next((x for x in v.premissas if c and x.nome == c.cenario), None)
    nomes = {}
    def nome_usuario(uid):
        if uid and uid not in nomes:
            u = sessao.get(Usuario, uid)
            nomes[uid] = u.nome if u else None
        return nomes.get(uid)
    textos = {t.secao: t for t in v.textos}
    mapa = carregar_mapa()
    return {
        "tipo": {"valor": v.tipo, "versao": v.numero, "celula": "F7" if v.tipo == "original" else "H7",
                 "fonte": "Demonstrativo"},
        "identificacao": {
            "cliente": e.razao_social.upper(), "documento": e.documento, "municipio_uf": e.municipio_uf,
            "data": v.data_demonstrativo.isoformat() if v.data_demonstrativo else None,
            "atividade": v.atividade or "", "profissional": p.texto_modelo if p else None,
            "fonte": "Cadastro da empresa e do profissional; atividade e data do demonstrativo",
            "celulas": "D11, D12, K11, K12, D13, H14"},
        "cnae": {"codigo": codigo or None, "descricao": sub.descricao if sub else None,
                 "secundarios": [{"codigo": x.codigo, "descricao": x.descricao} for x in e.cnaes if x.tipo == "secundario"],
                 "fonte": "Tabela CNAE/IBGE e cadastro da empresa (orienta modelos de texto e sazonalidade)"},
        "representantes": {"quantidade": len(e.representantes), "fonte": "Cadastro da empresa",
                           "celulas": "D17:L21 e assinaturas"},
        "produtos": {"itens": [{"nome": i.nome, "quantidade_ano": f(i.quantidade_ano), "valor_unitario": f(i.valor_unitario),
                                "valor_total": f(i.valor_total)} for i in v.itens],
                     "total": f(v.total_produtos), "fonte": "Produtos do demonstrativo", "celulas": "D26:M31"},
        "receitas": {"meses": [f(r.receita_prevista) for r in sorted(v.receitas, key=lambda r: r.mes)],
                     "total": f(v.total_meses), "diferenca_produtos": f((v.total_meses or 0) - (v.total_produtos or 0)),
                     "metodo": c.metodo if c else None, "nome_metodo": pj.NOMES.get(c.metodo) if c else None,
                     "descricao": c.parametros.get("descricao") if c else None,
                     "cenario": c.cenario if c else None,
                     "premissas": {"variacao_quantidade": f(premissa.variacao_quantidade),
                                   "variacao_preco": f(premissa.variacao_preco),
                                   "justificativa": premissa.justificativa} if premissa else None,
                     "fonte": "Projetor de 12 meses" if c else "Digitado", "celulas": "D39:D44, H39:H44 (total D45)"},
        "justificativas": {s_: ({"nivel": t.nivel, "origem": t.origem, "status": t.status,
                                 "aprovado_por": nome_usuario(t.aprovado_por),
                                 "aprovado_em": t.aprovado_em.isoformat() if t.aprovado_em else None,
                                 "caracteres": len(t.texto)} if (t := textos.get(s_)) else None)
                           for s_ in SECOES},
        "institucional": {"fonte": "Modelo BNB, sem alteração", "versao": mapa.dados["versao_modelo"],
                          "itens": "Títulos, declaração, observações, campos de local/data e assinaturas"},
        "modelo": {"versao": mapa.dados["versao_modelo"], "impressao_digital": None},
    }


def propriedades_arquivo(comp: dict) -> dict[str, str]:
    """Metadados do .xlsx/PDF (não aparecem na página): identificam composição sem mexer no modelo."""
    r, cn = comp["receitas"], comp["cnae"]
    niveis = ", ".join(f"{k}: {v['nivel'] or '-'}" for k, v in comp["justificativas"].items() if v)
    projecao = (f"{r['nome_metodo']}" + (f" (cenário {r['cenario']})" if r["cenario"] else "")) if r["metodo"] else "digitada"
    return {
        "title": "Demonstrativo de Receitas Projetadas",
        "subject": f"{comp['tipo']['valor'].capitalize()} v{comp['tipo']['versao']} - {comp['identificacao']['cliente']}",
        "keywords": f"CNAE {cn['codigo'] or '-'}; projeção {projecao}; textos {niveis}",
        "description": f"Gerado sobre o modelo BNB {comp['modelo']['versao']} sem alteração do conteúdo institucional. "
                       f"Projeção: {projecao}. Justificativas: {niveis}.",
        "creator": "Sistema de Demonstrativo de Receitas Projetadas",
    }


# ---------------------------------------------------------------- arquivos exportados (Etapa 5)

def _conferencia_do_arquivo(resumo: dict | None, tipo: str) -> dict | None:
    """Verificações do próprio arquivo; o PDF leva também as da planilha que o originou."""
    if not resumo:
        return None
    tipos = {tipo, "xlsx"} if tipo == "pdf" else {tipo}
    itens = [i for i in resumo["itens"] if i["arquivo"] in tipos]
    return {"ok": all(i["ok"] for i in itens), "total": len(itens), "aprovadas": sum(i["ok"] for i in itens),
            "itens": itens}


def pasta_previa(d: Demonstrativo) -> Path:
    return Path(config().pasta_documentos) / "previas" / f"demonstrativo-{d.id}"


def gerar_previa(sessao: Session, d: Demonstrativo) -> dict:
    """Prévia antes da emissão: .xlsx, .pdf e imagem da página, conferidos como na emissão,
    mas sem bloquear (o demonstrativo pode estar incompleto) e sem registrar emissão."""
    import shutil
    import subprocess
    import tempfile
    from app.excel import libreoffice
    pasta = pasta_previa(d)
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    dados = dados_para_documento(d)
    r = gerar(dados, pasta, nome="previa", formatos=("xlsx", "pdf"), validar_antes=False,
              autorizadas=autorizacoes_modelo(sessao), propriedades=propriedades_arquivo(composicao(sessao, d)),
              exigir_conferencia=False)
    filtro = 'png:draw_png_Export:{"PixelWidth":{"type":"long","value":"1588"},"PixelHeight":{"type":"long","value":"2246"}}'
    with tempfile.TemporaryDirectory() as perfil:
        subprocess.run(["soffice", libreoffice.perfil(perfil), "--headless", "--convert-to", filtro,
                        "--outdir", str(pasta), str(r.arquivos["pdf"].caminho)], check=True, capture_output=True,
                       timeout=180)
    erros = [p.__dict__ for p in pendencias(d) if p.nivel == "erro"]
    resumo = r.conferencia.resumo()
    info = {"versao": versao_atual(d).numero, "tipo": versao_atual(d).tipo,
            "gerada_em": datetime.now(timezone.utc).isoformat(), "conferencia": resumo, "pendencias": erros,
            "arquivos": ["pdf", "xlsx", "png"], "pronta_para_emitir": not erros and resumo["ok"]}
    (pasta / "previa.json").write_text(json.dumps(info, ensure_ascii=False, default=str), encoding="utf-8")
    return info

"""Justificativas empresariais (Módulo 2): dados reais por campo, níveis de texto e conferência.

Os quatro campos do modelo do BNB (canais de venda, clientes, experiência, origem dos recursos)
têm um questionário próprio. O que o usuário informa ali é a ÚNICA fonte de fatos do campo:
a IA e os modelos da biblioteca usam esses dados e deixam lacuna [preencher: ...] para o resto.

Níveis de texto (o mesmo fato, com mais ou menos detalhe):
- sintetico: 1 a 2 frases com o essencial;
- tecnico: linguagem de análise de crédito, objetiva, com os números informados;
- completo: todos os fatos informados, até o limite da caixa do modelo.

Conferência contra invenção: todo número que a IA escreve (R$, %, anos, quantidades) tem de
existir nos dados enviados. O que não existir é apontado ao usuário antes da aprovação.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from app.calculo.formato import reais

NIVEIS_TEXTO = {
    "sintetico": {"rotulo": "Sintético", "fracao": 0.40,
                  "instrucao": "Nível SINTÉTICO: 1 a 2 frases curtas, só o essencial da seção."},
    "tecnico": {"rotulo": "Técnico", "fracao": 0.75,
                "instrucao": "Nível TÉCNICO: linguagem de análise de crédito, objetiva, citando os números e "
                             "dados informados que sustentam a seção."},
    "completo": {"rotulo": "Completo", "fracao": 0.90,
                 "instrucao": "Nível COMPLETO: use todos os fatos informados para a seção, com detalhe, "
                              "sem passar do limite de caracteres."},
}
NIVEL_PADRAO = "tecnico"

# Campos de cada questionário: chave, rótulo, tipo (texto | multipla | opcao | moeda | inteiro) e opções.
QUESTIONARIOS: dict[str, list[dict[str, Any]]] = {
    "canais_venda": [
        {"chave": "canais", "rotulo": "Canais de venda usados", "tipo": "multipla", "opcoes": [
            "loja física/balcão", "site próprio/loja virtual", "marketplaces", "redes sociais", "WhatsApp/telefone",
            "aplicativos de entrega", "venda direta/porta a porta", "representantes comerciais",
            "atacado/distribuidores", "licitações/vendas ao governo"]},
        {"chave": "participacao_canais", "rotulo": "Participação de cada canal nas vendas", "tipo": "texto",
         "ajuda": "Ex.: balcão 70%, WhatsApp 30%"},
        {"chave": "ponto_comercial", "rotulo": "Ponto comercial e estrutura de atendimento", "tipo": "texto"},
        {"chave": "formas_pagamento", "rotulo": "Formas de pagamento e prazos oferecidos", "tipo": "texto"},
        {"chave": "canais_detalhes", "rotulo": "Outras informações sobre as vendas", "tipo": "texto"},
    ],
    "clientes": [
        {"chave": "publico", "rotulo": "Tipo de cliente", "tipo": "multipla", "opcoes": [
            "consumidor final (pessoa física)", "empresas", "órgãos públicos", "produtores rurais", "revendedores"]},
        {"chave": "perfil_clientes", "rotulo": "Perfil dos clientes", "tipo": "texto"},
        {"chave": "area_atuacao", "rotulo": "Área de atuação (bairros, municípios, região)", "tipo": "texto"},
        {"chave": "carteira_atual", "rotulo": "Clientes atuais (quantidade, frequência)", "tipo": "texto"},
        {"chave": "contratos", "rotulo": "Contratos, pedidos ou fornecimentos já firmados", "tipo": "texto",
         "ajuda": "Só o que existir de fato: com quem, objeto, valor e prazo"},
        {"chave": "mercado", "rotulo": "Mercado consumidor e concorrência", "tipo": "texto"},
    ],
    "experiencia": [
        {"chave": "anos_atividade", "rotulo": "Anos de experiência na atividade", "tipo": "inteiro"},
        {"chave": "tempo_empresa", "rotulo": "Tempo de funcionamento da empresa", "tipo": "texto",
         "ajuda": "Ex.: em operação desde 2019; empresa nova"},
        {"chave": "formacao", "rotulo": "Formação e cursos dos sócios", "tipo": "texto"},
        {"chave": "experiencia_anterior", "rotulo": "Experiência anterior (empregos, negócios)", "tipo": "texto"},
        {"chave": "equipe", "rotulo": "Equipe e qualificação", "tipo": "texto"},
        {"chave": "certificacoes", "rotulo": "Licenças, registros e certificações", "tipo": "texto"},
    ],
    "origem_recursos": [
        {"chave": "valor_recursos_proprios", "rotulo": "Valor dos recursos próprios (R$)", "tipo": "moeda"},
        {"chave": "origens", "rotulo": "Origem dos recursos", "tipo": "multipla", "opcoes": [
            "poupança/aplicações financeiras", "lucros acumulados da empresa", "venda de bem",
            "aporte dos sócios", "capital de giro próprio"]},
        {"chave": "disponibilidade", "rotulo": "Disponibilidade", "tipo": "opcao", "opcoes": [
            "já disponível em conta", "disponível até a contratação", "aportado ao longo da implantação"]},
        {"chave": "comprovacao", "rotulo": "Como os recursos são comprovados", "tipo": "texto",
         "ajuda": "Ex.: extratos bancários, declaração de IR, contrato de venda do bem"},
        {"chave": "aplicacao_recursos", "rotulo": "Em que os recursos próprios serão aplicados", "tipo": "texto"},
    ],
    "comentario_receita": [
        {"chave": "motivos_sazonalidade", "rotulo": "Por que as vendas variam ao longo do ano", "tipo": "texto"},
        {"chave": "premissas", "rotulo": "Premissas da projeção (ticket médio, nº de vendas, base histórica)",
         "tipo": "texto"},
    ],
}
CAMPOS = {c["chave"]: (secao, c) for secao, lista in QUESTIONARIOS.items() for c in lista}
LIMITE_TEXTO = 1000


class InformacaoInvalida(ValueError):
    pass


def validar(secao: str, dados: dict) -> dict:
    """Confere tipos e opções. Devolve só os campos preenchidos, normalizados."""
    if secao not in QUESTIONARIOS:
        raise InformacaoInvalida(f"Seção desconhecida: {secao}")
    campos = {c["chave"]: c for c in QUESTIONARIOS[secao]}
    desconhecidos = sorted(set(dados) - set(campos))
    if desconhecidos:
        raise InformacaoInvalida(f"Campos desconhecidos em {secao}: {', '.join(desconhecidos)}")
    saida: dict[str, Any] = {}
    for chave, valor in dados.items():
        c = campos[chave]
        if valor in (None, "", []):
            continue
        tipo = c["tipo"]
        if tipo == "texto":
            v = " ".join(str(valor).split())
            if len(v) > LIMITE_TEXTO:
                raise InformacaoInvalida(f"{c['rotulo']}: até {LIMITE_TEXTO} caracteres.")
            saida[chave] = v
        elif tipo == "multipla":
            if not isinstance(valor, list) or any(v not in c["opcoes"] for v in valor):
                raise InformacaoInvalida(f"{c['rotulo']}: escolha entre as opções da lista.")
            saida[chave] = [o for o in c["opcoes"] if o in valor]
        elif tipo == "opcao":
            if valor not in c["opcoes"]:
                raise InformacaoInvalida(f"{c['rotulo']}: escolha uma das opções.")
            saida[chave] = valor
        elif tipo == "moeda":
            try:
                v = Decimal(str(valor).replace(".", "").replace(",", ".") if "," in str(valor) else str(valor))
            except InvalidOperation:
                raise InformacaoInvalida(f"{c['rotulo']}: valor inválido.") from None
            if v < 0 or v != v.quantize(Decimal("0.01")):
                raise InformacaoInvalida(f"{c['rotulo']}: valor positivo com até 2 casas decimais.")
            saida[chave] = format(v.quantize(Decimal("0.01")), "f")
        elif tipo == "inteiro":
            try:
                v = int(str(valor))
            except ValueError:
                raise InformacaoInvalida(f"{c['rotulo']}: informe um número inteiro.") from None
            if not 0 <= v <= 100:
                raise InformacaoInvalida(f"{c['rotulo']}: entre 0 e 100.")
            saida[chave] = v
    return saida


def _lista(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def como_texto(chave: str, valor: Any) -> str:
    """Valor pronto para entrar numa frase (modelos da biblioteca)."""
    _, c = CAMPOS[chave]
    if c["tipo"] == "multipla":
        return _lista(list(valor))
    if c["tipo"] == "moeda":
        return f"R$ {reais(valor)}"
    if c["tipo"] == "inteiro":
        return f"{valor} ano" if int(valor) == 1 else f"{valor} anos"
    return str(valor)


def variaveis(informacoes: dict[str, dict]) -> dict[str, str]:
    """{{campo}} disponíveis nos modelos a partir das informações de todas as seções."""
    return {k: como_texto(k, v) for dados in informacoes.values() for k, v in dados.items()}


def para_ia(dados: dict) -> dict:
    """Valores legíveis para a IA (moeda em R$ 1.234,56); a lista de campos é fechada pelo questionário."""
    return {CAMPOS[k][1]["rotulo"]: como_texto(k, v) if CAMPOS[k][1]["tipo"] in ("moeda",) else v
            for k, v in dados.items()}


def limite(secao: str, nivel: str, capacidade: int) -> int:
    return int(capacidade * NIVEIS_TEXTO[nivel]["fracao"])


# ---------------------------------------------------------------- conferência contra invenção

_NUMERO = re.compile(r"(?<![\w/.-])(?:R\$\s*)?\d{1,3}(?:\.\d{3})+(?:,\d+)?%?|(?<![\w/.-])(?:R\$\s*)?\d+(?:,\d+)?%?")
_ORDINAL = re.compile(r"^\d+[ºª°]$")


def _normal(n: str) -> str:
    """'R$ 1.234,50' -> '1234.5'; '30%' -> '30'; '2019' -> '2019'."""
    t = n.replace("R$", "").replace("%", "").strip()
    if "," in t or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):
        t = t.replace(".", "").replace(",", ".")
    try:
        return format(Decimal(t).normalize(), "f")
    except InvalidOperation:
        return t


def numeros(texto: str) -> list[str]:
    return [m.group(0).strip() for m in _NUMERO.finditer(texto or "")]


def numeros_do_pacote(pacote: Any) -> set[str]:
    achados: set[str] = set()

    def visitar(x):
        if isinstance(x, dict):
            for k, v in x.items():
                visitar(k)
                visitar(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                visitar(v)
        elif isinstance(x, (int, float, Decimal)) and not isinstance(x, bool):
            achados.add(_normal(str(x)))
        elif isinstance(x, str):
            if re.fullmatch(r"-?\d+(\.\d+)?", x.strip()):
                achados.add(_normal(x.strip()))
            for n in numeros(x):
                achados.add(_normal(n))
            # códigos CNAE e datas também valem como fonte dos seus pedaços
            for n in re.findall(r"\d+", x):
                achados.add(_normal(n))
    visitar(pacote)
    return achados


def numeros_sem_fonte(texto: str, pacote: dict) -> list[str]:
    """Números do texto que não aparecem em nenhum dado enviado. Pequenos ordinais (1 a 12, meses
    e posições) e lacunas ficam de fora."""
    base = numeros_do_pacote(pacote)
    sem_lacunas = re.sub(r"\[preencher:[^\]]*\]", "", texto or "", flags=re.I)
    suspeitos = []
    for n in numeros(sem_lacunas):
        v = _normal(n)
        if v in base or (re.fullmatch(r"\d+", v) and int(v) <= 12 and "R$" not in n and "%" not in n):
            continue
        if n not in suspeitos:
            suspeitos.append(n)
    return suspeitos

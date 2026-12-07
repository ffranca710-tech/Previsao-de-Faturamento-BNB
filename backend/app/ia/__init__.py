"""Textos com IA (Etapa 6) via API Claude.

Regras:
- A IA só escreve RASCUNHO: o texto entra como "sugerido" e precisa ser revisado e aprovado.
- Nunca enviar dado pessoal: o pacote enviado é montado só com campos da lista abaixo, sem razão
  social, CNPJ/CPF ou representantes; textos livres passam por um filtro que remove documentos,
  e-mails e telefones. O pacote exato fica gravado em UsoIA para auditoria.
- Não inventar fatos: o que não estiver no pacote volta como lacuna [preencher: ...], que impede
  a aprovação do texto até ser trocada por dado real.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from app.config import config
from app.validacao.demonstrativo import CAPACIDADE, LACUNA

TITULOS = {
    "comentario_receita": "Comentários sobre a Receita Prevista (Sazonalidade, outros aspectos)",
    "canais_venda": "Canais de venda (Balcão, Internet, Outros)",
    "clientes": "Clientes (Potenciais, Contratos de Fornecimentos, Outros)",
    "experiencia": "Conhecimento e experiências anteriores na atividade",
    "origem_recursos": "Origem e disponibilidade dos recursos próprios a serem aportados no empreendimento",
}
TITULO_RETIFICADORA = "Justificativa para o Ajuste das Receitas"

_FILTROS = [
    (re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"), "[documento removido]"),   # CNPJ
    (re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "[documento removido]"),           # CPF
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[e-mail removido]"),
    (re.compile(r"(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}\b"), "[telefone removido]"),
]

SISTEMA = """Você redige seções do "Demonstrativo de Receitas Projetadas" do Banco do Nordeste, \
documento assinado por profissional habilitado e entregue ao banco junto com um pedido de crédito.

Regras obrigatórias:
1. Use somente os fatos do pacote de dados. Não invente números, nomes, contratos, clientes, \
experiência, prazos, percentuais ou origem de recursos.
2. Quando a seção precisar de um fato que não está no pacote, escreva uma lacuna no formato \
[preencher: descrição curta do dado], para o profissional completar.
3. Português formal e objetivo, terceira pessoa, sem markdown, sem listas, sem títulos. \
Valores em reais no formato R$ 1.234,56.
4. Respeite o limite de caracteres informado: a caixa do modelo do banco corta o excesso na impressão.
5. Se houver texto atual ou modelo da biblioteca, aproveite a estrutura e os fatos deles.
6. Em "fatos_usados", liste cada fato do pacote que aparece no texto; em "lacunas", explique cada lacuna.
7. Os fatos próprios da seção (canais, clientes, contratos, experiência, formação, recursos e sua origem) vêm SOMENTE de "informacoes_da_secao", que o usuário preencheu. Não deduza esses fatos da atividade, do CNAE, dos produtos ou dos modelos: se não estiverem informados, escreva a lacuna. Nunca cite cliente, contrato, valor, prazo, curso, ano ou percentual que não esteja no pacote.
8. Siga o nível pedido em "nivel_texto" (sintético, técnico ou completo) e o limite de caracteres dele."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "texto": {"type": "string"},
        "fatos_usados": {"type": "array", "items": {"type": "string"}},
        "lacunas": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["texto", "fatos_usados", "lacunas"],
    "additionalProperties": False,
}


class IAIndisponivel(Exception):
    pass


class IARecusou(Exception):
    pass


@dataclass
class Resultado:
    texto: str
    fatos_usados: list[str]
    lacunas: list[str]
    modelo: str
    tokens: int | None
    pacote: dict
    resposta_bruta: str
    verificacao: dict = field(default_factory=dict)


def limpar(texto: str | None) -> str:
    """Remove documentos, e-mails e telefones de texto livre antes de enviar."""
    t = texto or ""
    for padrao, troca in _FILTROS:
        t = padrao.sub(troca, t)
    return t


def limite_caracteres(secao: str) -> int:
    por_linha, linhas = CAPACIDADE[secao]
    return int(por_linha * linhas * 0.9)


def montar_pacote(secao: str, dados: dict[str, Any], texto_atual: str, modelos: list[str],
                  instrucoes: str | None, informacoes: dict | None = None, nivel: str = "tecnico") -> dict:
    """Pacote enviado à IA: lista fechada de campos, nada de razão social, CNPJ, CPF ou representantes."""
    from app import justificativas
    limpo = lambda x: limpar(x) if isinstance(x, str) else [limpar(i) for i in x] if isinstance(x, list) else x  # noqa: E731
    return {
        "secao": TITULO_RETIFICADORA if dados.get("tipo") == "retificadora" and secao == "comentario_receita"
        else TITULOS[secao],
        "limite_caracteres": justificativas.limite(secao, nivel, int(limite_caracteres(secao) / 0.9)),
        "nivel_texto": justificativas.NIVEIS_TEXTO[nivel]["instrucao"],
        "informacoes_da_secao": {k: limpo(v) for k, v in (informacoes or {}).items()},
        "tipo_demonstrativo": dados.get("tipo"),
        "atividade": limpar(dados.get("atividade")),
        "cnae": dados.get("cnae"),
        "cnae_descricao": dados.get("cnae_descricao"),
        "cnae_divisao": dados.get("cnae_divisao"),
        "atividades_secundarias": dados.get("atividades_secundarias") or [],
        "municipio_uf": dados.get("municipio_uf"),
        "produtos_servicos": [{"nome": limpar(i["nome"]), "quantidade_ano": i["quantidade_ano"],
                               "valor_unitario": i["valor_unitario"], "valor_total": i["valor_total"]}
                              for i in dados.get("itens", [])],
        "total_produtos": dados.get("total_produtos"),
        "receitas_mensais": dados.get("receitas_mensais"),
        "total_meses": dados.get("total_meses"),
        "projecao": dados.get("projecao"),
        "motivo_diferenca": limpar(dados.get("motivo_diferenca")),
        "texto_atual": limpar(texto_atual),
        "modelos_biblioteca": [limpar(m) for m in modelos],
        "orientacao_do_usuario": limpar(instrucoes),
    }


def _cliente_padrao():
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise IAIndisponivel("IA desligada: defina ANTHROPIC_API_KEY no servidor para gerar textos.")
    import anthropic
    return anthropic.Anthropic()


class ClienteSimulado:
    """Só para teste de tela e demonstração sem chave (DRP_IA_SIMULADA=1). Não chama a internet.
    Devolve um texto marcado como SIMULAÇÃO, montado só com fatos do pacote e lacunas."""

    def __init__(self):
        from types import SimpleNamespace
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        from types import SimpleNamespace
        pacote = json.loads(kw["messages"][0]["content"].split("\n", 1)[1])
        produtos = ", ".join(p["nome"] for p in pacote["produtos_servicos"]) or "[preencher: produtos]"
        texto = (f"(SIMULAÇÃO) A atividade de {pacote['atividade'] or '[preencher: atividade]'} em "
                 f"{pacote['municipio_uf']} prevê vender {produtos}, totalizando R$ {pacote['total_produtos']} "
                 f"no ano. [preencher: dado específico da seção]")
        resposta = {"texto": texto, "fatos_usados": ["atividade", "municipio_uf", "produtos_servicos", "total_produtos"],
                    "lacunas": ["dado específico da seção"]}
        return SimpleNamespace(stop_reason="end_turn", model="simulacao", content=[SimpleNamespace(
            type="text", text=json.dumps(resposta, ensure_ascii=False))],
            usage=SimpleNamespace(input_tokens=0, output_tokens=0))


def _fabrica_inicial():
    if os.environ.get("DRP_IA_SIMULADA") == "1":
        return ClienteSimulado()
    return _cliente_padrao()


# Testes trocam esta fábrica por um cliente falso; nenhuma chamada real acontece nos testes.
fabrica_cliente: Callable[[], Any] = _fabrica_inicial


def habilitada() -> bool:
    try:
        fabrica_cliente()
        return True
    except IAIndisponivel:
        return False


def gerar(pacote: dict) -> Resultado:
    import anthropic
    cfg = config()
    cliente = fabrica_cliente()
    try:
        r = cliente.beta.messages.create(
            model=cfg.ia_modelo,
            max_tokens=4000,
            system=SISTEMA,
            messages=[{"role": "user", "content":
                       "Redija a seção indicada a partir deste pacote de dados (JSON):\n"
                       + json.dumps(pacote, ensure_ascii=False, indent=1)}],
            output_config={"effort": cfg.ia_esforco, "format": {"type": "json_schema", "schema": ESQUEMA}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as e:
        raise IAIndisponivel("Chave da API Claude inválida.") from e
    except anthropic.RateLimitError as e:
        raise IAIndisponivel("Limite de uso da API Claude atingido. Tente de novo em alguns minutos.") from e
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
        raise IAIndisponivel(f"API Claude indisponível no momento ({type(e).__name__}).") from e
    if r.stop_reason == "refusal":
        raise IARecusou("A IA recusou este pedido. Escreva o texto manualmente ou use a biblioteca.")
    if r.stop_reason == "max_tokens":
        raise IAIndisponivel("A resposta da IA veio incompleta. Tente de novo.")
    bruto = next((b.text for b in r.content if b.type == "text"), "")
    try:
        dados = json.loads(bruto)
        texto = " ".join(str(dados["texto"]).split())
    except (ValueError, KeyError, TypeError) as e:
        raise IAIndisponivel("Resposta da IA em formato inesperado. Tente de novo.") from e
    texto = limpar(texto)   # nunca devolver algo com cara de documento pessoal
    if not texto:
        raise IAIndisponivel("A IA devolveu um texto vazio. Tente de novo.")
    uso = getattr(r, "usage", None)
    tokens = (uso.input_tokens + uso.output_tokens) if uso else None
    return Resultado(texto=texto, fatos_usados=list(dados.get("fatos_usados") or []),
                     lacunas=list(dados.get("lacunas") or []), modelo=getattr(r, "model", cfg.ia_modelo),
                     tokens=tokens, pacote=pacote, resposta_bruta=bruto)


def lacunas_no_texto(texto: str) -> list[str]:
    return LACUNA.findall(texto)

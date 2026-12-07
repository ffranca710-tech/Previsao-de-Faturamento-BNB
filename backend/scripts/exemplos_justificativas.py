"""Exemplos REAIS da IA para as justificativas, em atividades econômicas diferentes, com DADOS FICTÍCIOS.

Uso:  ANTHROPIC_API_KEY=... python -m scripts.exemplos_justificativas SAIDA.md
Percorre o fluxo inteiro pela API, como na tela: cadastro da empresa (CNAE principal e secundários),
demonstrativo, produtos e projeção, dados reais de cada campo, geração pela IA no nível pedido,
conferência de números e aprovação. Grava um relatório em Markdown com os textos e as conferências.
A chave da API vem só do ambiente; nada dela é gravado.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

EMPRESAS = [
    {
        "titulo": "Loja de roupas femininas (comércio varejista)",
        "empresa": {"razao_social": "Moda Exemplo Comércio de Roupas Ltda", "documento": "11444777000161",
                    "municipio": "Juazeiro do Norte", "uf": "CE", "cnae_principal": "4781-4/00",
                    "cnaes_secundarios": ["4782-2/01"]},
        "atividade": "Comércio varejista de roupas femininas, calçados e acessórios",
        "itens": [{"nome": "Vestidos", "quantidade_ano": "720", "valor_unitario": "129.90"},
                  {"nome": "Blusas", "quantidade_ano": "1440", "valor_unitario": "59.90"},
                  {"nome": "Sandálias", "quantidade_ano": "480", "valor_unitario": "89.90"}],
        "dados": {
            "canais_venda": {"canais": ["loja física/balcão", "redes sociais", "WhatsApp/telefone"],
                             "participacao_canais": "balcão 65%, WhatsApp 25%, Instagram 10%",
                             "ponto_comercial": "loja de 60 m² na rua principal do Centro, com provador e vitrine",
                             "formas_pagamento": "Pix, dinheiro, cartão de débito e crédito em até 3 vezes sem juros"},
            "clientes": {"publico": ["consumidor final (pessoa física)"],
                         "perfil_clientes": "mulheres de 20 a 50 anos, renda média",
                         "area_atuacao": "Juazeiro do Norte, Crato e Barbalha",
                         "carteira_atual": "cerca de 400 clientes cadastradas no WhatsApp da loja"},
            "experiencia": {"anos_atividade": 9, "tempo_empresa": "loja em funcionamento desde 2021",
                            "experiencia_anterior": "a sócia foi vendedora e depois gerente de loja de confecções por 6 anos",
                            "formacao": "curso técnico em vendas pelo SENAC"},
            "origem_recursos": {"valor_recursos_proprios": "18000.00",
                                "origens": ["lucros acumulados da empresa"],
                                "disponibilidade": "já disponível em conta",
                                "comprovacao": "extratos da conta da empresa",
                                "aplicacao_recursos": "reforma do provador e compra de estoque de verão"},
        },
        "niveis": {"canais_venda": ["sintetico", "tecnico", "completo"], "clientes": ["tecnico"],
                   "experiencia": ["tecnico"], "origem_recursos": ["tecnico"]},
    },
    {
        "titulo": "Salão de beleza (serviços pessoais)",
        "empresa": {"razao_social": "Studio Exemplo Beleza Ltda", "documento": "11222333000181",
                    "municipio": "Fortaleza", "uf": "CE", "cnae_principal": "9602-5/01",
                    "cnaes_secundarios": ["9602-5/02", "4772-5/00"]},
        "atividade": "Salão de beleza: cabelo, manicure e estética facial",
        "itens": [{"nome": "Cortes e escovas", "quantidade_ano": "2400", "valor_unitario": "60.00"},
                  {"nome": "Manicure e pedicure", "quantidade_ano": "1800", "valor_unitario": "45.00"},
                  {"nome": "Coloração", "quantidade_ano": "500", "valor_unitario": "180.00"}],
        "dados": {
            "canais_venda": {"canais": ["loja física/balcão", "WhatsApp/telefone", "redes sociais"],
                             "ponto_comercial": "salão com 4 cadeiras e 2 mesas de manicure no bairro Aldeota",
                             "formas_pagamento": "Pix e cartão"},
            "clientes": {"publico": ["consumidor final (pessoa física)"],
                         "area_atuacao": "bairros Aldeota, Meireles e Dionísio Torres",
                         "carteira_atual": "cerca de 250 clientes atendidas por mês, a maioria com retorno mensal"},
            "experiencia": {"anos_atividade": 12,
                            "formacao": "cursos de cabeleireira e colorimetria no SENAC; curso de design de sobrancelhas",
                            "equipe": "a sócia, 2 cabeleireiras e 2 manicures com experiência"},
            "origem_recursos": {"valor_recursos_proprios": "12500.00", "origens": ["poupança/aplicações financeiras"],
                                "disponibilidade": "disponível até a contratação",
                                "comprovacao": "extrato de poupança da sócia"},
        },
        "niveis": {"canais_venda": ["sintetico"], "clientes": ["sintetico"],
                   "experiencia": ["completo"], "origem_recursos": ["sintetico"]},
    },
    {
        "titulo": "Cultivo de hortaliças (agricultura familiar)",
        "empresa": {"razao_social": "Sítio Exemplo Hortaliças", "documento": "52998224725",
                    "municipio": "Guaraciaba do Norte", "uf": "CE", "cnae_principal": "0121-1/01",
                    "cnaes_secundarios": []},
        "atividade": "Cultivo de hortaliças folhosas (alface, coentro e cebolinha) com irrigação por gotejamento",
        "itens": [{"nome": "Alface (unidade)", "quantidade_ano": "36000", "valor_unitario": "1.50"},
                  {"nome": "Coentro (maço)", "quantidade_ano": "24000", "valor_unitario": "1.20"},
                  {"nome": "Cebolinha (maço)", "quantidade_ano": "18000", "valor_unitario": "1.20"}],
        "dados": {
            "canais_venda": {"canais": ["venda direta/porta a porta", "atacado/distribuidores"],
                             "participacao_canais": "feira livre 40%, CEASA de Tianguá 60%"},
            # sem contratos informados: a IA não pode citar contrato nenhum
            "clientes": {"publico": ["consumidor final (pessoa física)", "revendedores"],
                         "area_atuacao": "Guaraciaba do Norte e Tianguá"},
            "experiencia": {"anos_atividade": 15,
                            "experiencia_anterior": "produtor desde jovem no sítio da família"},
            "origem_recursos": {},   # nada informado: tudo deve voltar como lacuna
        },
        "niveis": {"canais_venda": ["completo"], "clientes": ["completo"],
                   "experiencia": ["sintetico"], "origem_recursos": ["tecnico"]},
    },
]
NOME_NIVEL = {"sintetico": "Sintético", "tecnico": "Técnico", "completo": "Completo"}
TITULO = {"canais_venda": "Canais de venda", "clientes": "Clientes potenciais e mercado consumidor",
          "experiencia": "Conhecimento e experiências anteriores", "origem_recursos": "Origem e disponibilidade de recursos próprios"}


def principal(saida: Path) -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Defina ANTHROPIC_API_KEY.")
    tmp = Path(tempfile.mkdtemp(prefix="drp_exemplos_"))
    os.environ.update(DRP_DATABASE_URL=f"sqlite:///{tmp / 'ex.db'}", DRP_PASTA_DOCUMENTOS=str(tmp / "docs"),
                      DRP_ADMIN_EMAIL="admin@exemplo.com.br", DRP_ADMIN_SENHA="senha-demonstracao-123",
                      DRP_IA_SIMULADA="0")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, capture_output=True)
    from fastapi.testclient import TestClient
    from app.calculo.formato import reais
    from app.justificativas import CAMPOS, como_texto
    from app.main import app

    linhas = ["# Exemplos reais de justificativas geradas pela IA", "",
              "Dados de empresas FICTÍCIOS. Cada texto foi gerado pela API Claude pelo fluxo normal do sistema "
              "(cadastro, demonstrativo, dados reais do campo, geração no nível pedido, conferência e aprovação).", ""]
    total_tokens = 0
    with TestClient(app) as c:
        tok = c.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": "senha-demonstracao-123"})
        h = {"Authorization": f"Bearer {tok.json()['access_token']}"}

        def ok(r, codigo=200):
            assert r.status_code == codigo, f"{r.request.method} {r.request.url}: {r.status_code} {r.text}"
            return r.json()

        for ex in EMPRESAS:
            e = ok(c.post("/empresas", headers=h, json=ex["empresa"]), 201)
            did = ok(c.post("/demonstrativos", headers=h, json={"empresa_id": e["id"]}), 201)["id"]
            ok(c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"atividade": ex["atividade"],
                                                                          "itens": ex["itens"]}))
            d = ok(c.post(f"/demonstrativos/{did}/projecao", headers=h, json={"metodo": "uniforme"}))
            cnaes = "; ".join(f"{x['codigo']} {x['descricao']} ({x['tipo']})" for x in e["cnaes"])
            linhas += [f"## {ex['titulo']}", "", f"- CNAEs do cadastro: {cnaes}",
                       f"- Município: {e['municipio_uf']} · Receita anual dos produtos: R$ {reais(d['versao']['total_produtos'])}", ""]
            for secao, niveis in ex["niveis"].items():
                dados = ex["dados"].get(secao, {})
                if dados:
                    ok(c.put(f"/demonstrativos/{did}/informacoes/{secao}", headers=h, json=dados))
                linhas += [f"### {TITULO[secao]}", "",
                           "Dados informados: " + ("; ".join(f"{CAMPOS[k][1]['rotulo']}: {como_texto(k, v)}"
                                                             for k, v in dados.items()) or "nenhum"), ""]
                for nivel in niveis:
                    r = ok(c.post(f"/demonstrativos/{did}/textos/{secao}/gerar-ia", headers=h, json={"nivel": nivel}))
                    texto = r["demonstrativo"]["versao"]["textos"][secao]["texto"]
                    v = r["verificacao"]
                    total_tokens += ok(c.get(f"/demonstrativos/{did}/uso-ia", headers=h))[0]["tokens"] or 0
                    situacao = []
                    if v["numeros_sem_fonte"]:
                        situacao.append(f"números sem fonte: {', '.join(v['numeros_sem_fonte'])}")
                    if v["lacunas"]:
                        situacao.append(f"{len(v['lacunas'])} lacuna(s) para o profissional completar")
                    aprovado = "não aprovável até completar"
                    if not v["lacunas"]:
                        a = c.post(f"/demonstrativos/{did}/textos/{secao}/aprovar", headers=h)
                        aprovado = "aprovado" if a.status_code == 200 else f"aprovação recusada ({a.status_code})"
                    linhas += [f"**{NOME_NIVEL[nivel]}** ({v['caracteres']} de {v['limite']} caracteres · "
                               f"{'; '.join(situacao) or 'conferência sem apontamentos'} · {aprovado})", "",
                               f"> {texto}", ""]
                    print(f"{ex['titulo'][:30]} | {secao} | {nivel} | {v['caracteres']} car. | {situacao or 'ok'}")
    linhas += ["---", f"Total de tokens usados nos exemplos: {total_tokens:,}".replace(",", ".")]
    saida.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"Relatório: {saida}")


if __name__ == "__main__":
    principal(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("exemplos_justificativas.md"))

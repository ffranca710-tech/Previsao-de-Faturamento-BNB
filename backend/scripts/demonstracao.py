"""Demonstração completa com DADOS FICTÍCIOS: do cadastro ao PDF emitido, só pela API.

Uso:  python -m scripts.demonstracao PASTA_SAIDA
Cria um banco SQLite temporário, sobe a API em memória e percorre o fluxo inteiro:
cadastros, CNAE, sazonalidade aprovada, produtos, projeção sazonal, textos da biblioteca
completados, aprovação, emissão (.xlsx e PDF) e retificadora.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def principal(saida: Path) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="drp_demo_"))
    os.environ.update(DRP_DATABASE_URL=f"sqlite:///{tmp / 'demo.db'}", DRP_PASTA_DOCUMENTOS=str(tmp / "docs"),
                      DRP_ADMIN_EMAIL="admin@exemplo.com.br", DRP_ADMIN_SENHA="senha-demonstracao-123",
                      DRP_IA_SIMULADA="0")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, capture_output=True)
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as c:
        tok = c.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": "senha-demonstracao-123"})
        h = {"Authorization": f"Bearer {tok.json()['access_token']}"}

        def ok(r, codigo=200):
            assert r.status_code == codigo, f"{r.request.method} {r.request.url}: {r.status_code} {r.text}"
            return r.json() if r.content else None

        passo = lambda t: print(f"- {t}")  # noqa: E731
        cnae = ok(c.get("/cnae", params={"q": "loja de roupas"}, headers=h))[0]
        passo(f"CNAE encontrado pela busca 'loja de roupas': {cnae['codigo']} {cnae['descricao']}")
        eid = ok(c.post("/empresas", headers=h, json={
            "razao_social": "Moda Exemplo Comércio de Roupas Ltda", "documento": "11444777000161",
            "municipio": "Juazeiro do Norte", "uf": "CE", "cnae_principal": cnae["codigo"],
            "representantes": [{"nome": "Maria Exemplo da Silva", "cpf": "52998224725"}]}), 201)["id"]
        pid = ok(c.post("/profissionais", headers=h, json={"nome": "José Contador Exemplo", "conselho": "CRC",
                                                            "registro": "000000/O-0", "uf": "CE"}), 201)["id"]
        passo("Empresa e profissional cadastrados (dados fictícios)")

        saz = ok(c.post("/sazonalidades", headers=h, json={
            "codigo_cnae": cnae["codigo"], "fonte": "Exemplo fictício para demonstração do sistema",
            "fatores": ["0.85", "0.80", "0.90", "0.95", "1.10", "1.00", "0.95", "0.95", "0.95", "1.00", "1.10", "1.45"]}), 201)
        ok(c.post(f"/sazonalidades/{saz['id']}/aprovar", headers=h))
        for m in ok(c.get("/modelos", params={"status": "rascunho"}, headers=h)):
            ok(c.post(f"/modelos/{m['id']}/aprovar", headers=h))
        passo("Perfil de sazonalidade e modelos da biblioteca aprovados")

        did = ok(c.post("/demonstrativos", headers=h, json={"empresa_id": eid, "profissional_id": pid}), 201)["id"]
        ok(c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={
            "data_demonstrativo": "2026-12-07", "atividade": "Comércio varejista de roupas femininas e acessórios",
            "itens": [{"nome": "Vestidos", "quantidade_ano": "720", "valor_unitario": "129.90"},
                      {"nome": "Blusas", "quantidade_ano": "1440", "valor_unitario": "59.90"},
                      {"nome": "Calças", "quantidade_ano": "600", "valor_unitario": "99.90"},
                      {"nome": "Acessórios", "quantidade_ano": "1200", "valor_unitario": "24.90"}]}))
        d = ok(c.post(f"/demonstrativos/{did}/projecao", headers=h,
                      json={"metodo": "sazonal", "sazonalidade_id": saz["id"], "mes_inicial": "2027-01-01"}))
        passo(f"Produtos: total R$ {d['versao']['total_produtos']}; projeção sazonal aplicada "
              f"(soma dos meses R$ {d['versao']['total_meses']}, diferença {d['versao']['diferenca']})")

        reais = {"base da estimativa, ex.: capacidade de atendimento, contratos, histórico":
                 "venda média de 330 peças por mês, conforme o movimento observado em loja similar no mesmo bairro",
                 "comportamento mensal, ex.: crescimento gradual na implantação ou meses de maior movimento":
                 "maior movimento em maio (Dia das Mães) e em dezembro (Natal), conforme o perfil de sazonalidade cadastrado"}
        for secao in ("comentario_receita", "canais_venda", "clientes", "experiencia", "origem_recursos"):
            sug = ok(c.get(f"/demonstrativos/{did}/modelos", params={"secao": secao}, headers=h))[0]
            d = ok(c.post(f"/demonstrativos/{did}/textos/{secao}/usar-modelo/{sug['modelo']['id']}", headers=h))
            texto = d["versao"]["textos"][secao]["texto"]
            texto = re.sub(r"\[preencher: ([^\]]*)\]", lambda m: reais.get(m.group(1), f"(dado fictício: {m.group(1).split(',')[0]})"), texto)
            ok(c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"textos": {secao: texto}}))
            ok(c.post(f"/demonstrativos/{did}/textos/{secao}/aprovar", headers=h))
        passo("5 textos montados a partir da biblioteca, lacunas completadas e aprovados")

        d = ok(c.get(f"/demonstrativos/{did}", headers=h))
        erros = [p for p in d["pendencias"] if p["nivel"] == "erro"]
        assert not erros, erros
        ok(c.post(f"/demonstrativos/{did}/aprovar", headers=h))
        d = ok(c.post(f"/demonstrativos/{did}/emitir", headers=h, json={"formatos": ["xlsx", "pdf"]}))
        saida.mkdir(parents=True, exist_ok=True)
        for doc in d["versao"]["documentos"]:
            r = c.get(f"/documentos/{doc['id']}", headers=h)
            destino = saida / f"demonstrativo_exemplo_v1.{doc['tipo']}"
            destino.write_bytes(r.content)
            passo(f"Emitido {destino.name} · SHA-256 {doc['sha256'][:16]}…")
        d = ok(c.post(f"/demonstrativos/{did}/retificar", headers=h, json={"motivo": "Demonstração de retificadora"}))
        passo(f"Retificadora criada: versão {d['versao_atual']} ({d['versao']['tipo']}); original preservada")
        hist = ok(c.get(f"/demonstrativos/{did}/historico", headers=h, params={"limite": 2000}))
        passo(f"Histórico: {len(hist)} registros de alteração com usuário, data e motivo")


if __name__ == "__main__":
    principal(Path(sys.argv[1] if len(sys.argv) > 1 else "demonstracao"))

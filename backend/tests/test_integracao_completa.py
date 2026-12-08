"""Etapa 6: teste de integração de todos os módulos, de ponta a ponta, pela API.

cadastro → CNAE → biblioteca de justificativas e IA (simulada) → projetor e cenários → prévia →
aprovação → emissão conferida (Excel/PDF/XLS) → retificadora → painel → histórico da empresa →
cópia de segurança → alterações → restauração → tudo de volta, inclusive os arquivos (SHA-256).
Dados fictícios. Roda em SQLite e, com DRP_TESTE_DATABASE_URL, no PostgreSQL.
"""
import hashlib
import io
import json
import shutil
import zipfile
from decimal import Decimal as D

import pytest

from tests.test_api import EMPRESA, SENHA, _token, cliente  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice não instalado")

TEXTOS = {"comentario_receita": "Receita com implantação gradual nos quatro primeiros meses de operação.",
          "canais_venda": "Venda no balcão da loja (70%) e por WhatsApp (30%), com Pix e cartão.",
          "clientes": "Moradores e trabalhadores do bairro, pessoas físicas.",
          "experiencia": "A sócia trabalha no ramo há oito anos.",
          "origem_recursos": "Recursos próprios das sócias, já disponíveis em conta."}
CANAIS = {"canais": ["loja física/balcão", "WhatsApp/telefone"], "participacao_canais": "balcão 70%, WhatsApp 30%",
          "ponto_comercial": "loja de 60 m² no Centro", "formas_pagamento": "cartão, Pix e dinheiro"}
ITENS = [{"nome": "Consulta", "quantidade_ano": "600", "valor_unitario": "150", "capacidade_mensal": "80"},
         {"nome": "Exame simples", "quantidade_ano": "240", "valor_unitario": "95.50"}]


@pytest.fixture
def ambiente(cliente, tmp_path, monkeypatch):  # noqa: F811
    from app.config import config
    monkeypatch.setattr(config(), "pasta_documentos", str(tmp_path / "documentos"))
    monkeypatch.setattr(config(), "pasta_backups", str(tmp_path / "backups"))
    monkeypatch.setenv("DRP_IA_SIMULADA", "1")
    adm = _token(cliente)
    for nome, papel in (("Contadora", "contador"), ("Revisor", "revisor")):
        r = cliente.post("/usuarios", headers=adm, json={"nome": nome, "email": f"{papel}@exemplo.com.br",
                                                         "senha": SENHA, "papel": papel})
        assert r.status_code == 201, r.text
    return cliente, adm, _token(cliente, "contador@exemplo.com.br"), _token(cliente, "revisor@exemplo.com.br")


def _ok(r, codigo=200):
    assert r.status_code == codigo, r.text
    return r.json()


def _emitir_e_conferir(c, h, did, formatos=("xlsx", "pdf", "xls")):
    d = _ok(c.post(f"/demonstrativos/{did}/emitir", headers=h, json={"formatos": list(formatos)}))
    assert d["status"] == "emitido"
    docs = {x["tipo"]: x for x in d["versao"]["documentos"]}
    assert set(docs) == set(formatos)
    for doc in docs.values():
        conf = _ok(c.get(f"/documentos/{doc['id']}/conferencia", headers=h))
        assert conf["ok"] is True, conf
        arq = c.get(f"/documentos/{doc['id']}", headers=h)
        assert hashlib.sha256(arq.content).hexdigest() == doc["sha256"]
    return d, docs


def test_todos_os_modulos_integrados_com_backup_e_restauracao(ambiente):
    c, adm, cont, rev = ambiente

    # 1. Cadastro e CNAE oficial: principal + secundário, busca por atividade.
    busca = _ok(c.get("/cnae", headers=cont, params={"q": "atividade médica ambulatorial"}))
    assert any(x["codigo"] == "8630-5/01" for x in busca)
    empresa = _ok(c.post("/empresas", headers=cont, json={
        **EMPRESA, "cnae_principal": "8630-5/01", "cnaes_secundarios": ["8640-2/02"]}), 201)
    eid = empresa["id"]
    assert [x["codigo"] for x in empresa["cnaes"]] == ["8630-5/01", "8640-2/02"]
    pid = _ok(c.post("/profissionais", headers=adm, json={"nome": "Profissional Teste", "conselho": "CRC",
                                                         "registro": "000000/O-0", "uf": "CE"}), 201)["id"]
    outra = _ok(c.post("/empresas", headers=cont, json={
        **EMPRESA, "razao_social": "Segunda Empresa Ltda", "documento": "11222333000181",
        "cnae_principal": "4781-4/00"}), 201)["id"]

    # 2. Demonstrativo: produtos com capacidade, dados reais do questionário.
    did = _ok(c.post("/demonstrativos", headers=cont, json={"empresa_id": eid, "profissional_id": pid}), 201)["id"]
    d = _ok(c.put(f"/demonstrativos/{did}/conteudo", headers=cont, json={
        "data_demonstrativo": "2027-01-15", "atividade": "Clínica médica ambulatorial", "itens": ITENS}))
    assert d["versao"]["total_produtos"] == "112920.00"                  # 600×150 + 240×95,50
    _ok(c.put(f"/demonstrativos/{did}/informacoes/canais_venda", headers=cont, json=CANAIS))

    # 3. Biblioteca de justificativas: modelo aprovado por revisor e usado no demonstrativo.
    m = _ok(c.post("/modelos", headers=cont, json={
        "codigo_cnae": "86", "secao": "clientes", "titulo": "Clientes da saúde",
        "texto": "Atendimento a pacientes de {{municipio_uf}}."}), 201)
    _ok(c.post(f"/modelos/{m['id']}/aprovar", headers=rev))
    d = _ok(c.post(f"/demonstrativos/{did}/textos/clientes/usar-modelo/{m['id']}", headers=cont))
    assert d["versao"]["textos"]["clientes"]["origem"] == "biblioteca"

    # 4. IA (simulada, sem internet): rascunho com lacuna não aprova; revisado pela pessoa, aprova.
    r = _ok(c.post(f"/demonstrativos/{did}/textos/canais_venda/gerar-ia", headers=cont, json={"nivel": "sintetico"}))
    assert r["lacunas"]
    assert c.post(f"/demonstrativos/{did}/textos/canais_venda/aprovar", headers=rev).status_code in (409, 422)

    # 5. Projetor: premissas do cenário realista com implantação gradual, aplicado aos meses.
    _ok(c.put(f"/demonstrativos/{did}/cenarios/realista", headers=cont, json={
        "metodo": "implantacao_gradual", "percentual_inicial": "60", "meses_ate_estabilizar": 4,
        "justificativa": "Início de operação"}))
    cen = _ok(c.get(f"/demonstrativos/{did}/cenarios", headers=cont))
    assert {x["nome"] for x in cen["cenarios"]} == {"conservador", "realista", "otimista"}
    assert c.post(f"/demonstrativos/{did}/cenarios/otimista/aplicar", headers=cont, json={}).status_code == 409
    d = _ok(c.post(f"/demonstrativos/{did}/cenarios/realista/aplicar", headers=cont, json={"mes_inicial": "2027-02-01"}))
    meses = [D(x) for x in d["versao"]["receitas_mensais"]]
    assert sum(meses) == D("112920.00") and meses[0] < meses[11] and d["versao"]["diferenca"] == "0.00"

    # 6. Textos revisados e aprovados pelo revisor (o revisor aprova, não edita).
    _ok(c.put(f"/demonstrativos/{did}/conteudo", headers=cont, json={"textos": TEXTOS}))
    for secao in TEXTOS:
        _ok(c.post(f"/demonstrativos/{did}/textos/{secao}/aprovar", headers=rev))

    # 7. Prévia antes da emissão (xlsx, pdf e imagem), conferida.
    p = _ok(c.post(f"/demonstrativos/{did}/previa", headers=cont))
    assert p["conferencia"]["ok"] is True
    assert c.get(f"/demonstrativos/{did}/previa/png", headers=cont).content[:8] == b"\x89PNG\r\n\x1a\n"

    # 8. Aprovação e emissão; arquivos reabertos e conferidos; pacote da versão.
    assert _ok(c.post(f"/demonstrativos/{did}/aprovar", headers=rev))["status"] == "aprovado"
    d, docs_v1 = _emitir_e_conferir(c, cont, did)
    comp = _ok(c.get(f"/documentos/{docs_v1['pdf']['id']}/composicao", headers=cont))
    assert comp["receitas"]["cenario"] == "realista" and comp["cnae"]["codigo"] == "8630-5/01"
    assert comp["justificativas"]["clientes"]["origem"] == "biblioteca"
    pacote = zipfile.ZipFile(io.BytesIO(c.get(f"/demonstrativos/{did}/versoes/1/pacote.zip", headers=cont).content))
    assert {"composicao.json", "conferencia.json"} <= set(pacote.namelist())

    # 9. Retificadora: original preservada, nova versão com quantidade ajustada e nova emissão.
    d = _ok(c.post(f"/demonstrativos/{did}/retificar", headers=cont, json={"motivo": "Ajuste pedido pelo banco"}))
    assert d["versao_atual"] == 2 and d["versao"]["tipo"] == "retificadora"
    itens = [dict(ITENS[0], quantidade_ano="660"), ITENS[1]]
    _ok(c.put(f"/demonstrativos/{did}/conteudo", headers=cont, json={"itens": itens, "textos": {
        "comentario_receita": "Retificação: 60 consultas a mais no ano, pedido do banco."}}))
    _ok(c.post(f"/demonstrativos/{did}/cenarios/realista/aplicar", headers=cont, json={"mes_inicial": "2027-02-01"}))
    for secao in TEXTOS:
        _ok(c.post(f"/demonstrativos/{did}/textos/{secao}/aprovar", headers=rev))
    _ok(c.post(f"/demonstrativos/{did}/aprovar", headers=rev))
    d, docs_v2 = _emitir_e_conferir(c, cont, did, ("xlsx", "pdf"))
    assert d["versao"]["total_meses"] == "121920.00"                    # 660×150 + 240×95,50
    todas = _ok(c.get(f"/demonstrativos/{did}/documentos", headers=cont))
    assert {(x["versao"], x["tipo"]) for x in todas} == {(1, "xlsx"), (1, "pdf"), (1, "xls"), (2, "xlsx"), (2, "pdf")}

    # Uma segunda empresa com rascunho, para o painel separar as situações.
    _ok(c.post("/demonstrativos", headers=cont, json={"empresa_id": outra}), 201)

    # 10. Painel.
    pn = _ok(c.get("/painel", headers=rev))
    assert pn["empresas"] == {"total": 2, "ativas": 2, "inativas": 0, "com_demonstrativo": 2}
    assert pn["demonstrativos"]["total"] == 2 and pn["demonstrativos"]["emitidos"] == 1
    assert pn["demonstrativos"]["por_status"]["rascunho"] == 1 and pn["demonstrativos"]["retificadoras"] == 1
    assert pn["demonstrativos"]["versoes_emitidas"] == 2
    assert pn["demonstrativos"]["arquivos"] == {"xlsx": 2, "pdf": 2, "xls": 1}
    assert pn["demonstrativos"]["conferencia"] == {"aprovados": 5}
    assert pn["receitas"]["soma_emitidos"] == "121920.00"               # só a retificadora conta
    assert pn["receitas"]["soma_versoes_atuais"] == "121920.00"         # o rascunho ainda não tem valores
    por_mes = pn["receitas"]["por_mes_referencia"]
    assert len(por_mes) == 12 and por_mes[0]["mes"] == "2027-02" and sum(D(x["valor"]) for x in por_mes) == D("121920.00")
    assert sum(x["quantidade"] for x in pn["emissoes_por_mes"]) == 2
    ind = pn["indicadores"]
    assert ind["metodos"][0]["chave"] == "rampa" and ind["cenarios"][0] == {"chave": "realista", "nome": "realista", "quantidade": 1}
    assert ind["cnaes"][0]["codigo"] == "8630-5/01" and ind["cnaes"][0]["descricao"]
    assert ind["ia"]["chamadas"] == 1
    assert pn["ultimos_emitidos"][0]["versao"] == 2 and pn["ultimos_emitidos"][0]["tipo"] == "retificadora"

    # 11. Histórico da empresa: versões, documentos e alterações.
    he = _ok(c.get(f"/empresas/{eid}/demonstrativos", headers=rev))
    assert he["resumo"] == {"demonstrativos": 1, "emitidos": 1, "versoes": 2, "retificadoras": 1, "documentos": 5,
                            "receita_projetada_versoes_atuais": "121920.00"}
    v1, v2 = he["demonstrativos"][0]["versoes"]
    assert v1["tipo"] == "original" and not v1["atual"] and v1["total_meses"] == "112920.00"
    assert v2["tipo"] == "retificadora" and v2["atual"] and all(x["conferencia_ok"] for x in v2["documentos"])
    assert he["demonstrativos"][0]["alteracoes"] > 0
    cad = _ok(c.get(f"/empresas/{eid}/historico", headers=rev))
    assert any(x["entidade"] == "empresa_cnae" for x in cad)
    assert c.get("/empresas/999/demonstrativos", headers=rev).status_code == 404

    # 12. Cópia de segurança (só administrador).
    assert c.post("/backups", headers=cont, json={}).status_code == 403
    copia = _ok(c.post("/backups", headers=adm, json={"motivo": "Antes do teste de alteração"}), 201)
    nome = copia["nome"]
    assert copia["manifesto"]["tabelas"]["empresa"] == 2 and copia["manifesto"]["documentos"] == 5
    assert _ok(c.get(f"/backups/{nome}/conferir", headers=adm))["ok"] is True
    pn_antes = _ok(c.get("/painel", headers=adm))
    he_antes = _ok(c.get(f"/empresas/{eid}/demonstrativos", headers=adm))

    # 13. Alterações depois da cópia: empresa nova, empresa editada, arquivo emitido apagado do disco.
    nova = _ok(c.post("/empresas", headers=cont, json={**EMPRESA, "razao_social": "Empresa Depois da Copia",
                                                       "documento": "11444777000242"}), 201)["id"]
    _ok(c.put(f"/empresas/{eid}", headers=cont, json={**EMPRESA, "razao_social": "Nome Trocado Ltda",
                                                       "cnae_principal": "8630-5/01", "motivo": "teste"}))
    from app.config import config
    from pathlib import Path
    pdf_v2 = next(Path(config().pasta_documentos).rglob("*.pdf"))
    pdf_v2.unlink()
    assert _ok(c.get("/painel", headers=adm))["empresas"]["total"] == 3

    # 14. Restauração: confirmação e motivo exigidos; cópia automática antes; tudo volta.
    r = c.post(f"/backups/{nome}/restaurar", headers=adm, json={"confirmacao": "sim", "motivo": "Teste de restauração"})
    assert r.status_code == 422
    assert c.post(f"/backups/{nome}/restaurar", headers=cont,
                  json={"confirmacao": "RESTAURAR", "motivo": "Teste de restauração"}).status_code == 403
    res = _ok(c.post(f"/backups/{nome}/restaurar", headers=adm,
                     json={"confirmacao": "RESTAURAR", "motivo": "Teste de restauração completa"}))
    assert res["restaurado"] == nome and "antes-da-restauracao" in res["copia_anterior"]
    adm = _token(c)                                                       # usuários vieram da cópia
    pn_depois = _ok(c.get("/painel", headers=adm))
    for chave in ("empresas", "demonstrativos", "receitas", "indicadores", "ultimos_emitidos", "emissoes_por_mes"):
        assert pn_depois[chave] == pn_antes[chave], chave
    assert _ok(c.get(f"/empresas/{eid}", headers=adm))["razao_social"] == "Empresa Exemplo Ltda"
    assert c.get(f"/empresas/{nova}", headers=adm).status_code == 404
    assert _ok(c.get(f"/empresas/{eid}/demonstrativos", headers=adm)) == he_antes
    for doc in _ok(c.get(f"/demonstrativos/{did}/documentos", headers=adm)):     # arquivos de volta, íntegros
        arq = c.get(f"/documentos/{doc['id']}", headers=adm)
        assert arq.status_code == 200 and hashlib.sha256(arq.content).hexdigest() == doc["sha256"]
    hist = _ok(c.get("/historico/sistema/backup", headers=adm))
    assert hist[-1]["acao"] == "restaurar" and hist[-1]["valor_novo"] == nome
    assert "Teste de restauração completa" in hist[-1]["motivo"]
    # Depois de restaurar, o sistema segue funcionando: nova empresa recebe id novo, sem colisão.
    assert _ok(c.post("/empresas", headers=adm, json={**EMPRESA, "documento": "11444777000323"}), 201)["id"] > outra

    # 15. A cópia automática guardou o estado de antes (com a empresa nova) e pode ser restaurada.
    lista = _ok(c.get("/backups", headers=adm))["copias"]
    anterior = next(x for x in lista if x["nome"] == res["copia_anterior"])
    assert anterior["tabelas"]["empresa"] == 3 and anterior["tipo"] == "antes-da-restauracao"
    _ok(c.post(f"/backups/{anterior['nome']}/restaurar", headers=adm,
               json={"confirmacao": "RESTAURAR", "motivo": "Desfazer a restauração do teste"}))
    adm = _token(c)
    assert _ok(c.get(f"/empresas/{nova}", headers=adm))["razao_social"] == "Empresa Depois da Copia"
    assert _ok(c.get(f"/empresas/{eid}", headers=adm))["razao_social"] == "Nome Trocado Ltda"

    # 16. Envio de uma cópia (ex.: de outro computador): só aceita pacote íntegro.
    conteudo = c.get(f"/backups/{nome}", headers=adm).content
    enviada = _ok(c.post("/backups/enviar", headers=adm, files={"arquivo": ("copia.zip", conteudo, "application/zip")}), 201)
    assert enviada["nome"].endswith("-enviado.zip") and enviada["manifesto"]["tabelas"]["empresa"] == 2


def _pacote_adulterado(conteudo: bytes, trocar: dict[str, bytes]) -> bytes:
    entrada = zipfile.ZipFile(io.BytesIO(conteudo))
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as z:
        for nome in entrada.namelist():
            z.writestr(nome, trocar.pop(nome, entrada.read(nome)))
        for nome, dados in trocar.items():
            z.writestr(nome, dados)
    return saida.getvalue()


def test_copia_adulterada_ou_perigosa_e_recusada(ambiente):
    c, adm, cont, _ = ambiente
    _ok(c.post("/empresas", headers=cont, json=EMPRESA), 201)
    nome = _ok(c.post("/backups", headers=adm, json={}), 201)["nome"]
    original = c.get(f"/backups/{nome}", headers=adm).content
    casos = {
        "valor trocado": {"dados/empresa.json": b"[]"},
        "arquivo a mais": {"documentos/../../fora.txt": b"x"},
        "sem manifesto": {"manifesto.json": b"{}"},
    }
    for caso, troca in casos.items():
        r = c.post("/backups/enviar", headers=adm, files={"arquivo": ("x.zip", _pacote_adulterado(original, dict(troca)), "application/zip")})
        assert r.status_code == 422, caso
    r = c.post("/backups/enviar", headers=adm, files={"arquivo": ("x.zip", b"nao e zip", "application/zip")})
    assert r.status_code == 422 and "zip" in r.json()["detail"]
    assert c.get("/backups/..%2Fsegredo.zip", headers=adm).status_code in (404, 422)
    assert c.get("/backups/drp-backup-nao-existe.zip", headers=adm).status_code == 404
    assert c.get("/backups", headers=cont).status_code == 403
    # Nenhuma cópia recusada ficou guardada.
    assert [x["nome"] for x in _ok(c.get("/backups", headers=adm))["copias"]] == [nome]


def test_restauracao_recusa_versao_de_banco_diferente(ambiente, monkeypatch):
    c, adm, _, _ = ambiente
    from app import backup
    nome = _ok(c.post("/backups", headers=adm, json={}), 201)["nome"]
    monkeypatch.setattr(backup, "versao_banco", lambda _s: "9999_futura")
    r = c.post(f"/backups/{nome}/restaurar", headers=adm, json={"confirmacao": "RESTAURAR", "motivo": "Teste de versão"})
    assert r.status_code == 409 and "versão de banco" in r.json()["detail"]


def test_retencao_so_apaga_copias_automaticas(ambiente):
    c, adm, _, _ = ambiente
    from app import backup
    from app.config import config
    manual = _ok(c.post("/backups", headers=adm, json={}), 201)["nome"]
    fabrica = c.Sessao
    nomes = [backup.automatico(fabrica) for _ in range(4)]
    assert all(nomes)
    restantes = [x["nome"] for x in backup.listar()]
    assert manual in restantes
    assert sum(1 for n in restantes if "automatico" in n) == min(4, config().backup_retencao)
    apagadas = backup.aplicar_retencao(2)
    assert len(apagadas) == 2 and manual in [x["nome"] for x in backup.listar()]
    manifesto = json.loads(zipfile.ZipFile(backup.caminho(restantes[0])).read("manifesto.json"))
    assert manifesto["sistema_versao"] and manifesto["tabelas"]["usuario"] == 3

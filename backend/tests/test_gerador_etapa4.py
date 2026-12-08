"""Etapa 4: gerador integrado — conteúdo institucional protegido, composição do documento
(cadastro, CNAE, justificativas por nível, cenário da projeção) e original/retificadora."""
import shutil
import subprocess
from io import BytesIO

import openpyxl
import pytest

from app.excel import institucional, mapa as modulo_mapa
from app.excel.gerador import gerar
from app.excel.mapa import carregar_mapa
from app.excel.preencher import preencher
from tests.conftest import dados_ficticios
from tests.test_api import SENHA, _token, cliente  # noqa: F401  (fixture)
from tests.test_api_demonstrativo import CONTEUDO, TEXTOS, preparado  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice não instalado")
MAPA = carregar_mapa()


def _modelo_alterado(tmp_path, monkeypatch, celula="C2", texto="TEXTO INSTITUCIONAL ALTERADO"):
    """Copia o modelo mestre, muda uma célula institucional e aponta o sistema para a cópia."""
    pasta = tmp_path / "modelos"
    pasta.mkdir()
    wb = openpyxl.load_workbook(MAPA.arquivo_modelo)
    ws = wb[MAPA.aba]
    alvo = next(t["celula"] for t in institucional.textos_institucionais(MAPA) if not t["formula"]) if celula == "C2" else celula
    ws[alvo].value = texto
    wb.save(pasta / MAPA.dados["arquivo_modelo"])
    monkeypatch.setattr(modulo_mapa, "PASTA_MODELOS", pasta)
    return alvo


# ---------------------------------------------------------------- conteúdo institucional

def test_modelo_integro_e_referencia_versionada():
    _, h = institucional.do_modelo(MAPA)
    assert h == MAPA.dados["impressao_digital_institucional"]
    assert institucional.impressao_digital(institucional.referencia(MAPA)) == h
    textos = institucional.textos_institucionais(MAPA)
    assert len(textos) > 50 and all(t["celula"] not in MAPA.celulas_de_entrada() for t in textos)
    assert any(t["texto"].startswith("Declaro(amos)") for t in textos)      # declaração preservada


@pytest.mark.parametrize("tipo", ["original", "retificadora"])
def test_documento_gerado_mantem_todo_conteudo_institucional(tmp_path, tipo):
    r = gerar(dados_ficticios(tipo=tipo), tmp_path, formatos=("xlsx",),
              propriedades={"title": "Demonstrativo de Receitas Projetadas", "keywords": "cenário realista"})
    wb = openpyxl.load_workbook(r.arquivos["xlsx"].caminho)
    ws = wb[MAPA.aba]
    assert institucional.diferencas(institucional.referencia(MAPA), institucional.assinatura_institucional(ws, MAPA)) == []
    assert r.impressao_digital == MAPA.dados["impressao_digital_institucional"]
    assert wb.properties.keywords == "cenário realista"                  # metadado não mexe na página
    assert (ws["F7"].value, ws["H7"].value) == (("X", None) if tipo == "original" else (None, "X"))
    for t in institucional.textos_institucionais(MAPA):                    # célula a célula, igual ao modelo
        assert str(ws[t["celula"]].value) == t["texto"], t["celula"]


def test_escrever_em_celula_institucional_e_detectado():
    referencia = institucional.referencia(MAPA)
    wb = preencher(dados_ficticios().para_planilha(), MAPA)
    ws = wb[MAPA.aba]
    institucional.conferir_documento(ws, MAPA, referencia)                 # preenchimento normal passa
    ws["D90"].value = "Outro texto"                                        # fórmula do rodapé do profissional
    with pytest.raises(institucional.ConteudoInstitucionalAlterado, match="D90"):
        institucional.conferir_documento(ws, MAPA, referencia)


def test_modelo_alterado_sem_autorizacao_bloqueia_geracao(tmp_path, monkeypatch):
    alvo = _modelo_alterado(tmp_path, monkeypatch)
    with pytest.raises(institucional.ConteudoInstitucionalAlterado, match="não foi autorizado"):
        gerar(dados_ficticios(), tmp_path / "saida", formatos=("xlsx",))
    assert not (tmp_path / "saida").exists() or not list((tmp_path / "saida").iterdir())
    _, h = institucional.do_modelo(MAPA)
    assert any(d.startswith(f"{alvo}:") for d in institucional.diferencas(institucional.referencia(MAPA),
                                                                           institucional.do_modelo(MAPA)[0]))
    r = gerar(dados_ficticios(), tmp_path / "saida", formatos=("xlsx",), autorizadas={h})   # autorizado: gera
    assert r.impressao_digital == h


# ---------------------------------------------------------------- integração e composição (API)

def _demonstrativo_completo(c, h, pid, eid, monkeypatch):
    monkeypatch.setenv("DRP_IA_SIMULADA", "1")
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    c.put(f"/demonstrativos/{did}/profissional/{pid}", headers=h)
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json=CONTEUDO)
    c.put(f"/demonstrativos/{did}/cenarios/realista", headers=h,
          json={"metodo": "implantacao_gradual", "percentual_inicial": "60", "meses_ate_estabilizar": 4,
                "justificativa": "Início de operação"})
    r = c.post(f"/demonstrativos/{did}/cenarios/realista/aplicar", headers=h, json={})
    assert r.status_code == 200, r.text
    r = c.post(f"/demonstrativos/{did}/textos/canais_venda/gerar-ia", headers=h, json={"nivel": "sintetico"})
    assert r.status_code == 200, r.text
    # o rascunho da IA é revisado pelo usuário (lacunas trocadas por dados reais) e então aprovado
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={"textos": {"canais_venda": TEXTOS["canais_venda"]}})
    for secao in TEXTOS:
        assert c.post(f"/demonstrativos/{did}/textos/{secao}/aprovar", headers=h).status_code == 200
    return did


def test_composicao_integra_cadastro_cnae_justificativas_e_cenario(preparado, monkeypatch, tmp_path):  # noqa: F811
    c, h, eid, pid = preparado
    did = _demonstrativo_completo(c, h, pid, eid, monkeypatch)
    comp = c.get(f"/demonstrativos/{did}/composicao", headers=h).json()
    assert comp["tipo"]["valor"] == "original" and comp["tipo"]["celula"] == "F7"
    assert comp["identificacao"]["cliente"].isupper() and comp["identificacao"]["profissional"]
    assert comp["cnae"]["codigo"] == "8690-9/01" and comp["cnae"]["descricao"]
    assert comp["receitas"]["cenario"] == "realista" and comp["receitas"]["nome_metodo"] == "Implantação gradual"
    assert comp["receitas"]["premissas"]["justificativa"] == "Início de operação"
    assert comp["receitas"]["diferenca_produtos"] == "0.00"
    canais = comp["justificativas"]["canais_venda"]
    assert canais["nivel"] == "sintetico" and canais["origem"] == "ia" and canais["status"] == "aprovado"
    assert canais["aprovado_por"] and comp["justificativas"]["clientes"]["origem"] == "manual"
    assert comp["modelo"]["integro"] is True and comp["modelo"]["autorizado"] is True

    d = c.post(f"/demonstrativos/{did}/aprovar", headers=h).json()
    assert d["status"] == "aprovado", d
    d = c.post(f"/demonstrativos/{did}/emitir", headers=h, json={"formatos": ["xlsx", "pdf"]}).json()
    docs = {x["tipo"]: x for x in d["versao"]["documentos"]}
    gravada = c.get(f"/documentos/{docs['pdf']['id']}/composicao", headers=h).json()
    assert gravada["receitas"]["cenario"] == "realista" and gravada["justificativas"]["canais_venda"]["nivel"] == "sintetico"
    assert gravada["modelo"]["impressao_digital"] == MAPA.dados["impressao_digital_institucional"]
    xlsx = c.get(f"/documentos/{docs['xlsx']['id']}", headers=h)
    props = openpyxl.load_workbook(BytesIO(xlsx.content)).properties
    assert "cenário realista" in props.keywords and "canais_venda: sintetico" in props.keywords
    pdf = c.get(f"/documentos/{docs['pdf']['id']}", headers=h)
    arq = tmp_path / "emitido.pdf"
    arq.write_bytes(pdf.content)
    info = subprocess.run(["pdfinfo", str(arq)], capture_output=True, text=True).stdout
    assert "Demonstrativo de Receitas Projetadas" in info and "Original v1" in info

    # Retificadora: nova versão marca H7 e registra a composição da retificadora.
    d = c.post(f"/demonstrativos/{did}/retificar", headers=h, json={"motivo": "Ajuste pedido pelo banco"}).json()
    comp = c.get(f"/demonstrativos/{did}/composicao", headers=h).json()
    assert comp["tipo"] == {"valor": "retificadora", "versao": 2, "celula": "H7", "fonte": "Demonstrativo"}
    assert comp["receitas"]["cenario"] == "realista"                      # cenário e premissas copiados
    assert comp["justificativas"]["comentario_receita"] is None           # vira justificativa do ajuste


def test_modelo_bnb_alterado_bloqueia_e_admin_autoriza(preparado, tmp_path, monkeypatch):  # noqa: F811
    c, h, eid, pid = preparado
    s = c.get("/modelo-bnb", headers=h).json()
    assert s["integro"] and s["autorizado"] and s["diferencas"] == [] and len(s["textos"]) > 50
    assert c.post("/modelo-bnb/autorizar", headers=h, json={"motivo": "Nada mudou, não deve gravar"}).status_code == 409

    did = _demonstrativo_completo(c, h, pid, eid, monkeypatch)
    alvo = _modelo_alterado(tmp_path, monkeypatch)
    s = c.get("/modelo-bnb", headers=h).json()
    assert not s["integro"] and not s["autorizado"] and any(x.startswith(alvo) for x in s["diferencas"])
    r = c.get(f"/demonstrativos/{did}/previa.pdf", headers=h)
    assert r.status_code == 409 and "não foi autorizado" in r.json()["detail"]

    # Só administrador autoriza, com motivo, e a autorização fica registrada.
    c.post("/usuarios", headers=h, json={"nome": "Contador", "email": "contador@exemplo.com.br",
                                         "senha": SENHA, "papel": "contador"})
    hc = _token(c, "contador@exemplo.com.br")
    assert c.post("/modelo-bnb/autorizar", headers=hc, json={"motivo": "Tentativa sem permissão"}).status_code == 403
    assert c.post("/modelo-bnb/autorizar", headers=h, json={"motivo": "curto"}).status_code == 422
    s = c.post("/modelo-bnb/autorizar", headers=h, json={"motivo": "Nova versão do modelo publicada pelo BNB"}).json()
    assert s["autorizado"] and not s["integro"] and s["autorizacoes"][0]["autorizado_por"]
    assert any(x.startswith(alvo) for x in s["autorizacoes"][0]["diferencas"])
    r = c.get(f"/demonstrativos/{did}/previa.pdf", headers=h)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"

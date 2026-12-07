"""Etapa 1 (complemento): CNAEs principal e secundários da empresa, categorias, pesquisa por
atividade e atualização da tabela CNAE pelo arquivo oficial do IBGE. Dados de empresa FICTÍCIOS."""
import io
import json
from unittest import mock

import openpyxl
import pytest

from app import cnae
from app.cnae import atualizacao
from app.models import CnaeAtualizacao, CnaeSubclasse, Usuario
from app.core.seguranca import gerar_hash
from tests.test_api import EMPRESA, SENHA, _token, cliente  # noqa: F401  (fixture)


@pytest.fixture
def c(cliente):  # noqa: F811
    with cliente.Sessao() as s:
        cnae.importar(s)
        s.commit()
    return cliente


def _json_ibge(linhas, maiusculas=True, atividades=None):
    """Monta o JSON no formato da API do IBGE (servicodados /api/v2/cnae/subclasses)."""
    up = (lambda t: t.upper()) if maiusculas else (lambda t: t)
    saida = []
    for r in linhas:
        cod = cnae.so_digitos(r["codigo"])
        saida.append({
            "id": cod, "descricao": up(r["descricao"]),
            "classe": {"id": cnae.so_digitos(r["classe"]), "descricao": up(r["classe_descricao"]),
                       "grupo": {"id": cnae.so_digitos(r["grupo"]), "descricao": up(r["grupo_descricao"]),
                                 "divisao": {"id": r["divisao"], "descricao": up(r["divisao_descricao"]),
                                             "secao": {"id": r["secao"], "descricao": up(r["secao_descricao"])}}},
                       "observacoes": ["Esta classe compreende - teste"]},
            "atividades": (atividades or {}).get(r["codigo"], []), "observacoes": []})
    return json.dumps(saida, ensure_ascii=False).encode()


TABELA = cnae.ler_tabela()


# ---------------------------------------------------------------- leitura dos arquivos oficiais

def test_le_json_da_api_do_ibge_e_converte_codigos():
    formato, regs = cnae.ler_arquivo("subclasses.json", _json_ibge(TABELA[:3]))
    assert formato == "ibge_json" and len(regs) == 3
    r = regs[0]
    assert r["codigo"] == TABELA[0]["codigo"] and r["classe"] == TABELA[0]["classe"]
    assert r["grupo"] == TABELA[0]["grupo"] and r["secao"] == "A"
    assert r["observacoes"] == ["Esta classe compreende - teste"]


def test_le_planilha_estrutura_detalhada_do_ibge():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["CNAE 2.3 - Subclasses - Estrutura detalhada"])
    ws.append(["Seção", "Divisão", "Grupo", "Classe", "Subclasse", "Denominação"])
    ws.append(["G", None, None, None, None, "COMÉRCIO; REPARAÇÃO DE VEÍCULOS AUTOMOTORES E MOTOCICLETAS"])
    ws.append([None, "47", None, None, None, "COMÉRCIO VAREJISTA"])
    ws.append([None, None, "47.8", None, None, "Comércio varejista de produtos novos não especificados"])
    ws.append([None, None, None, "47.81-4", None, "Comércio varejista de artigos do vestuário e acessórios"])
    ws.append([None, None, None, None, "4781-4/00", "Comércio varejista de artigos do vestuário e acessórios"])
    buf = io.BytesIO()
    wb.save(buf)
    formato, regs = cnae.ler_arquivo("CNAE_Subclasses_2_3_Estrutura_Detalhada.xlsx", buf.getvalue())
    assert formato == "ibge_xlsx"
    assert regs == [{"codigo": "4781-4/00", "descricao": "Comércio varejista de artigos do vestuário e acessórios",
                     "secao": "G", "divisao": "47", "grupo": "47.8", "classe": "4781-4",
                     "secao_descricao": "COMÉRCIO; REPARAÇÃO DE VEÍCULOS AUTOMOTORES E MOTOCICLETAS",
                     "divisao_descricao": "COMÉRCIO VAREJISTA",
                     "grupo_descricao": "Comércio varejista de produtos novos não especificados",
                     "classe_descricao": "Comércio varejista de artigos do vestuário e acessórios"}]


@pytest.mark.parametrize("conteudo, erro", [
    (b"[]", "nenhuma subclasse"),
    (b'[{"id": "123"}]', "formato da API"),
    (b"{nao e json", "JSON inválido"),
    (b"codigo,descricao\n1,a\n", "CSV sem as colunas"),
])
def test_arquivo_invalido_e_recusado(conteudo, erro):
    with pytest.raises(cnae.TabelaInvalida, match=erro):
        cnae.ler_arquivo("x", conteudo)


def test_hierarquia_errada_no_json_e_recusada():
    errado = json.loads(_json_ibge(TABELA[:1]))
    errado[0]["classe"]["id"] = "99999"
    with pytest.raises(cnae.TabelaInvalida, match="Hierarquia"):
        cnae.ler_arquivo("x.json", json.dumps(errado).encode())


# ---------------------------------------------------------------- prévia e aplicação

def test_atualizacao_completa_com_arquivo_do_ibge(c):
    alvo = "9602-5/01"                                     # cabeleireiros, manicure e pedicure
    linhas = [r for r in TABELA if r["codigo"] != "0111-3/01"]          # uma subclasse saiu da tabela
    linhas = [dict(r, descricao="Descrição nova de teste") if r["codigo"] == "0112-1/01" else r for r in linhas]
    dados = _json_ibge(linhas, atividades={alvo: ["SALÃO DE BELEZA", "MANICURE; SERVIÇOS DE"]})
    with c.Sessao() as s:
        _, regs = cnae.ler_arquivo("x.json", dados)
        a = atualizacao.analisar(s, regs, "completa")
        # caixa alta da API não conta como alteração; só a descrição realmente diferente
        assert [x["codigo"] for x in a.alterados] == ["0112-1/01"]
        assert a.desativados == ["0111-3/01"] and a.novos == [] and alvo in a.enriquecidos
        assert s.get(CnaeSubclasse, "0111-3/01").ativo              # a prévia não grava nada
        reg = atualizacao.aplicar(s, a, origem="arquivo", formato="ibge_json", nome_arquivo="x.json",
                                  sha256="0" * 64, versao_tabela="2.3")
        s.commit()
        assert (reg.alterados, reg.desativados, reg.novos) == (1, 1, 0)
        assert reg.detalhe["alterados"][0]["campos"]["descricao"][1] == "DESCRIÇÃO NOVA DE TESTE"
        assert not s.get(CnaeSubclasse, "0111-3/01").ativo
        assert s.get(CnaeSubclasse, "0112-1/01").descricao == "DESCRIÇÃO NOVA DE TESTE"   # como veio do IBGE
        # pesquisa por atividade econômica (lista de atividades do IBGE)
        achado = cnae.buscar(s, "manicure")[0]
        assert achado.codigo == alvo and cnae.atividade_encontrada(achado, "manicure") == "MANICURE; SERVIÇOS DE"
        # subclasse desativada sai da pesquisa e não vale para cadastro novo
        assert not cnae.buscar(s, "0111301") and cnae.buscar(s, "0111301", incluir_inativos=True)
        assert cnae.codigo_valido(s, "0111-3/01") and not cnae.codigo_valido(s, "0111-3/01", exigir_ativo=True)
        # reativação quando volta na tabela
        a2 = atualizacao.analisar(s, cnae.ler_arquivo("y.json", _json_ibge(TABELA))[1], "completa")
        assert a2.reativados == ["0111-3/01"]


def test_descricao_existente_mantem_caixa_normal(c):
    with c.Sessao() as s:
        antes = s.get(CnaeSubclasse, "4781-4/00").descricao
        a = atualizacao.analisar(s, cnae.ler_arquivo("x.json", _json_ibge(TABELA))[1], "completa")
        atualizacao.aplicar(s, a, origem="arquivo", formato="ibge_json", nome_arquivo="x.json",
                            sha256="1" * 64, versao_tabela="2.3")
        assert s.get(CnaeSubclasse, "4781-4/00").descricao == antes and not antes.isupper()


def test_modo_completo_recusa_arquivo_parcial_e_parcial_nao_desativa(c):
    poucas = _json_ibge(TABELA[:5])
    with c.Sessao() as s:
        regs = cnae.ler_arquivo("x.json", poucas)[1]
        with pytest.raises(cnae.TabelaInvalida, match="modo parcial"):
            atualizacao.analisar(s, regs, "completa")
        a = atualizacao.analisar(s, regs, "parcial")
        assert a.desativados == [] and not a.mudou or a.enriquecidos


def test_impacto_mostra_empresas_que_usam_subclasse_desativada(c):
    h = _token(c)
    eid = c.post("/empresas", headers=h, json={**EMPRESA, "cnae_principal": "0111-3/01"}).json()["id"]
    with c.Sessao() as s:
        a = atualizacao.analisar(s, cnae.ler_arquivo("x", _json_ibge(TABELA[1:]))[1], "completa")
        assert a.impacto["empresas"] == [eid]


# ---------------------------------------------------------------- categorias e pesquisa

def test_categorias_da_hierarquia_oficial(c):
    h = _token(c)
    secoes = c.get("/cnae/categorias", headers=h).json()
    assert [x["codigo"] for x in secoes] == list("ABCDEFGHIJKLMNOPQRSTU")
    assert sum(x["subclasses"] for x in secoes) == 1332
    div = c.get("/cnae/categorias", params={"nivel": "divisao", "pai": "G"}, headers=h).json()
    assert [x["codigo"] for x in div] == ["45", "46", "47"]
    grupos = c.get("/cnae/categorias", params={"nivel": "grupo", "pai": "47"}, headers=h).json()
    assert "47.8" in [x["codigo"] for x in grupos]
    classes = c.get("/cnae/categorias", params={"nivel": "classe", "pai": "47.8"}, headers=h).json()
    assert any(x["codigo"] == "4781-4" and "vestuário" in x["descricao"] for x in classes)
    assert c.get("/cnae/categorias", params={"nivel": "x"}, headers=h).status_code == 422


@pytest.mark.parametrize("q, esperado", [
    ("4781-4/00", "4781-4/00"), ("4781400", "4781-4/00"), ("47814", "4781-4/00"),
    ("comércio varejista vestuário", "4781-4/00"), ("loja de roupas", "4781-4/00"), ("salão de beleza", "9602-5/01"),
    ("CABELEIREIROS", "9602-5/01"),
])
def test_pesquisa_por_codigo_e_descricao(c, q, esperado):
    r = c.get("/cnae", params={"q": q}, headers=_token(c)).json()
    assert r[0]["codigo"] == esperado and r[0]["ativo"] is True


def test_pesquisa_com_filtros_de_secao_e_divisao(c):
    h = _token(c)
    r = c.get("/cnae", params={"q": "comércio", "secao": "G", "limite": 100}, headers=h).json()
    assert r and all(x["secao"] == "G" for x in r)
    r = c.get("/cnae", params={"divisao": "47", "limite": 100}, headers=h).json()
    assert r and all(x["divisao"] == "47" for x in r)
    det = c.get("/cnae/4781-4/00", headers=h).json()
    assert det["versao_tabela"] == "2.3" and det["empresas"] == 0 and det["ativo"]


# ---------------------------------------------------------------- empresa: cadastro, edição, validação

PRINCIPAL, SEC1, SEC2 = "4781-4/00", "4782-2/01", "9602-5/01"


def test_cadastro_com_cnae_principal_e_secundarios(c):
    h = _token(c)
    r = c.post("/empresas", headers=h, json={**EMPRESA, "nome_fantasia": "Loja Exemplo", "cnae_principal": PRINCIPAL,
                                            "cnaes_secundarios": [SEC1, SEC2], "observacoes": "Cliente fictício"})
    assert r.status_code == 201, r.text
    e = r.json()
    assert e["cnae_principal"] == PRINCIPAL and e["cnaes_secundarios"] == [SEC1, SEC2]
    assert [(x["codigo"], x["tipo"], x["ordem"]) for x in e["cnaes"]] == [
        (PRINCIPAL, "principal", 0), (SEC1, "secundario", 1), (SEC2, "secundario", 2)]
    assert e["cnaes"][0]["descricao"].startswith("Comércio varejista de artigos do vestuário")
    assert e["nome_fantasia"] == "Loja Exemplo" and e["ativa"] is True and e["criado_em"]
    assert c.get(f"/cnae/{PRINCIPAL}", headers=h).json()["empresas"] == 1


@pytest.mark.parametrize("extra, msg", [
    ({"cnae_principal": None, "cnaes_secundarios": [SEC1]}, "principal antes"),
    ({"cnae_principal": PRINCIPAL, "cnaes_secundarios": [PRINCIPAL]}, "já é o principal"),
    ({"cnae_principal": PRINCIPAL, "cnaes_secundarios": [SEC1, SEC1]}, "repetido"),
    ({"cnae_principal": PRINCIPAL, "cnaes_secundarios": ["4781-4/77"]}, "não existe"),
    ({"cnae_principal": "4781-4/77"}, "não existe"),
])
def test_validacao_dos_cnaes_da_empresa(c, extra, msg):
    r = c.post("/empresas", headers=_token(c), json={**EMPRESA, **extra})
    assert r.status_code == 422 and msg in r.text


def test_formato_de_cnae_invalido_e_limite_de_secundarios(c):
    h = _token(c)
    assert c.post("/empresas", headers=h, json={**EMPRESA, "cnaes_secundarios": ["4781400"]}).status_code == 422
    muitos = [r["codigo"] for r in TABELA[:100]]
    assert c.post("/empresas", headers=h, json={**EMPRESA, "cnae_principal": TABELA[200]["codigo"],
                                               "cnaes_secundarios": muitos}).status_code == 422


def test_edicao_troca_cnaes_exige_motivo_e_fica_no_historico(c):
    h = _token(c)
    eid = c.post("/empresas", headers=h, json={**EMPRESA, "cnae_principal": PRINCIPAL,
                                              "cnaes_secundarios": [SEC1]}).json()["id"]
    nova = {**EMPRESA, "cnae_principal": SEC2, "cnaes_secundarios": [PRINCIPAL]}
    assert c.put(f"/empresas/{eid}", headers=h, json=nova).status_code == 422          # sem motivo
    r = c.put(f"/empresas/{eid}", headers=h, json={**nova, "motivo": "Alteração do contrato social"})
    assert r.status_code == 200, r.text
    assert r.json()["cnae_principal"] == SEC2 and r.json()["cnaes_secundarios"] == [PRINCIPAL]
    hist = c.get(f"/empresas/{eid}/historico", headers=h).json()
    trocas = [(x["entidade"], x["acao"], x["campo"], x["valor_anterior"], x["valor_novo"]) for x in hist
              if x["motivo"] == "Alteração do contrato social"]
    assert ("empresa", "alterar", "cnae_principal", PRINCIPAL, SEC2) in trocas
    assert ("empresa_cnae", "excluir", "codigo", SEC1, None) in trocas            # secundário removido
    assert ("empresa_cnae", "criar", "codigo", None, SEC2) in trocas               # novo principal
    assert ("empresa_cnae", "alterar", "tipo", "principal", "secundario") in trocas
    assert all(x["usuario"] == "Admin" for x in hist)


def test_subclasse_desativada_pode_ser_mantida_mas_nao_incluida(c):
    h = _token(c)
    eid = c.post("/empresas", headers=h, json={**EMPRESA, "cnae_principal": PRINCIPAL}).json()["id"]
    with c.Sessao() as s:
        s.get(CnaeSubclasse, PRINCIPAL).ativo = False
        s.get(CnaeSubclasse, SEC1).ativo = False
        s.commit()
    base = {**EMPRESA, "cnae_principal": PRINCIPAL, "motivo": "Revisão cadastral"}
    assert c.put(f"/empresas/{eid}", headers=h, json={**base, "razao_social": "Outra Razão"}).status_code == 200
    r = c.put(f"/empresas/{eid}", headers=h, json={**base, "cnaes_secundarios": [SEC1]})
    assert r.status_code == 422 and "desativado" in r.text
    e = c.get(f"/empresas/{eid}", headers=h).json()
    assert e["cnaes"][0]["ativo"] is False                               # a tela avisa


def test_pesquisa_de_empresas_por_nome_documento_e_cnae(c):
    h = _token(c)
    c.post("/empresas", headers=h, json={**EMPRESA, "nome_fantasia": "Loja Alfa", "cnae_principal": PRINCIPAL,
                                        "cnaes_secundarios": [SEC2]})
    c.post("/empresas", headers=h, json={**EMPRESA, "razao_social": "Oficina Beta Ltda", "documento": "52998224725",
                                        "cnae_principal": "4520-0/01", "ativa": False})
    nomes = lambda **p: [e["razao_social"] for e in c.get("/empresas", params=p, headers=h).json()]  # noqa: E731
    assert nomes(q="alfa") == ["Empresa Exemplo Ltda"]
    assert nomes(q="11.444.777") == ["Empresa Exemplo Ltda"] == nomes(q="11444777")
    assert nomes(cnae="9602") == ["Empresa Exemplo Ltda"]                # pelo secundário
    assert nomes(cnae="45") == ["Oficina Beta Ltda"]
    assert nomes(incluir_inativas=False) == ["Empresa Exemplo Ltda"]


# ---------------------------------------------------------------- atualização pela API

def test_atualizacao_pela_api_previa_aplicar_e_registro(c):
    h = _token(c)
    linhas = [dict(r, descricao="Descrição revisada") if r["codigo"] == "0112-1/01" else r for r in TABELA]
    arquivo = _json_ibge(linhas, atividades={"9602-5/01": ["SALÃO DE BELEZA"]})
    r = c.post("/cnae/atualizacao/previa", headers=h, data={"modo": "completa"},
               files={"arquivo": ("subclasses.json", arquivo, "application/json")})
    assert r.status_code == 200, r.text
    p = r.json()
    assert (p["formato"], p["total"], p["alterados"], p["desativados"], p["enriquecidos"]) == \
        ("ibge_json", 1332, 1, 0, 1332)
    assert c.get("/cnae/0112-1/01", headers=h).json()["descricao"] != "Descrição revisada"   # prévia não grava
    assert c.post("/cnae/atualizacao", headers=h, json={"sha256": p["sha256"]}).status_code == 422  # sem motivo
    r = c.post("/cnae/atualizacao", headers=h,
               json={"sha256": p["sha256"], "modo": "completa", "versao_tabela": "2.3", "motivo": "Tabela oficial IBGE"})
    assert r.status_code == 200, r.text
    assert r.json()["usuario_id"] == 1 and r.json()["origem"] == "arquivo"
    assert c.get("/cnae/0112-1/01", headers=h).json()["descricao"] == "DESCRIÇÃO REVISADA"
    assert c.get("/cnae/9602-5/01", headers=h).json()["atividades"] == ["SALÃO DE BELEZA"]
    lista = c.get("/cnae/atualizacoes", headers=h).json()
    assert lista[0]["motivo"] == "Tabela oficial IBGE" and lista[0]["sha256"] == p["sha256"]
    det = c.get(f"/cnae/atualizacoes/{lista[0]['id']}", headers=h).json()
    assert det["detalhe"]["alterados"][0]["codigo"] == "0112-1/01"
    info = c.get("/cnae/tabela", headers=h).json()
    assert info["com_atividades"] == 1 and info["ultima_atualizacao"]["id"] == lista[0]["id"]
    # a mesma prévia não pode ser aplicada duas vezes
    assert c.post("/cnae/atualizacao", headers=h, json={"sha256": p["sha256"], "motivo": "de novo"}).status_code == 404


def test_atualizacao_so_para_administrador(c):
    with c.Sessao() as s:
        s.add(Usuario(nome="Contador", email="contador@exemplo.com.br", senha_hash=gerar_hash(SENHA), papel="contador"))
        s.commit()
    h = _token(c, "contador@exemplo.com.br")
    r = c.post("/cnae/atualizacao/previa", headers=h, files={"arquivo": ("a.json", b"[]", "application/json")})
    assert r.status_code == 403
    assert c.post("/cnae/atualizacao/previa-ibge", headers=h).status_code == 403
    assert c.get("/cnae/atualizacoes", headers=h).status_code == 200            # consulta é livre


def test_arquivo_invalido_na_api_devolve_erro_claro(c):
    h = _token(c)
    r = c.post("/cnae/atualizacao/previa", headers=h, data={"modo": "completa"},
               files={"arquivo": ("a.json", _json_ibge(TABELA[:10]), "application/json")})
    assert r.status_code == 422 and "modo parcial" in r.text


def test_baixar_direto_do_ibge(c):
    h = _token(c)

    class Resposta(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    with mock.patch("urllib.request.urlopen", return_value=Resposta(_json_ibge(TABELA))) as falso:
        r = c.post("/cnae/atualizacao/previa-ibge", headers=h)
    assert r.status_code == 200 and r.json()["origem"] == "ibge_api"
    assert falso.call_args[0][0] == "https://servicodados.ibge.gov.br/api/v2/cnae/subclasses"
    with mock.patch("urllib.request.urlopen", side_effect=OSError("sem internet")):
        r = c.post("/cnae/atualizacao/previa-ibge", headers=h)
    assert r.status_code == 502 and "outro computador" in r.text


def test_carga_inicial_fica_registrada(c):
    with c.Sessao() as s:
        regs = s.query(CnaeAtualizacao).all()
        assert len(regs) == 1 and regs[0].origem == "tabela_inicial" and regs[0].novos == 1332

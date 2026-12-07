"""Etapa 6: textos com IA. Nenhuma chamada real: o cliente da API é substituído por um falso."""
import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app import biblioteca, cnae, ia
from tests.test_api import EMPRESA, _token, cliente  # noqa: F401  (fixture)

CPF_REP = "52998224725"


class Falso:
    def __init__(self, resposta=None, stop_reason="end_turn", erro=None):
        self.chamadas, self.erro, self.stop_reason = [], erro, stop_reason
        self.resposta = resposta or {"texto": "A receita de R$ 213.333,30 decorre de [preencher: base da estimativa].",
                                     "fatos_usados": ["total_produtos"], "lacunas": ["base da estimativa"]}
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.chamadas.append(kw)
        if self.erro:
            raise self.erro
        return SimpleNamespace(stop_reason=self.stop_reason, model="claude-opus-5-5",
                               content=[SimpleNamespace(type="text", text=json.dumps(self.resposta, ensure_ascii=False))],
                               usage=SimpleNamespace(input_tokens=900, output_tokens=120))


@pytest.fixture
def c(cliente, monkeypatch):  # noqa: F811
    with cliente.Sessao() as s:
        cnae.importar(s)
        biblioteca.carregar_iniciais(s)
        s.commit()
    falso = Falso()
    monkeypatch.setattr(ia, "fabrica_cliente", lambda: falso)
    cliente.falso = falso
    return cliente


def _demonstrativo(c, h):
    eid = c.post("/empresas", headers=h, json={**EMPRESA, "cnae_principal": "4781-4/00"}).json()["id"]
    did = c.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    c.put(f"/demonstrativos/{did}/conteudo", headers=h, json={
        "atividade": "Loja de roupas femininas, contato fulano@exemplo.com.br ou (85) 99999-1234",
        "itens": [{"nome": "Vestidos", "quantidade_ano": "300", "valor_unitario": "150"}],
        "textos": {"clientes": "Clientes do bairro; sócio CPF 529.982.247-25."}})
    c.post(f"/demonstrativos/{did}/projecao", headers=h, json={"metodo": "uniforme"})
    return did


def test_gera_rascunho_sem_dados_pessoais(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    r = c.post(f"/demonstrativos/{did}/textos/clientes/gerar-ia", headers=h, json={"instrucoes": "Cite o CNPJ 11.444.777/0001-61"})
    assert r.status_code == 200, r.text
    corpo = r.json()
    t = corpo["demonstrativo"]["versao"]["textos"]["clientes"]
    assert t["origem"] == "ia" and t["status"] == "sugerido" and corpo["lacunas"] == ["base da estimativa"]

    kw = c.falso.chamadas[0]
    enviado = json.dumps(kw, ensure_ascii=False, default=str)
    for proibido in (EMPRESA["razao_social"], EMPRESA["documento"], "11.444.777/0001-61", CPF_REP, "529.982.247-25",
                     EMPRESA["representantes"][0]["nome"], "fulano@exemplo.com.br", "99999-1234"):
        assert proibido not in enviado, proibido
    pacote = json.loads(kw["messages"][0]["content"].split("\n", 1)[1])
    assert pacote["cnae"] == "4781-4/00" and pacote["municipio_uf"] == "FORTALEZA - CE"
    assert pacote["total_produtos"] == "45000.00" and pacote["projecao"]["metodo"] == "uniforme"
    assert "[documento removido]" in pacote["texto_atual"] and pacote["modelos_biblioteca"] == []   # modelos em rascunho
    assert kw["model"] == "claude-opus-5-5" and kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["fallbacks"] == "default"

    uso = c.get(f"/demonstrativos/{did}/uso-ia", headers=h).json()
    assert len(uso) == 1 and uso[0]["tokens"] == 1020 and uso[0]["secao"] == "clientes"
    assert CPF_REP not in uso[0]["prompt_resumo"]


def test_texto_da_ia_com_lacuna_nao_aprova(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    c.post(f"/demonstrativos/{did}/textos/comentario_receita/gerar-ia", headers=h, json={})
    r = c.post(f"/demonstrativos/{did}/textos/comentario_receita/aprovar", headers=h)
    assert r.status_code == 409 and "lacunas" in r.json()["detail"]


def test_modelos_aprovados_entram_no_pacote(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    for m in c.get("/modelos", headers=h).json():
        c.post(f"/modelos/{m['id']}/aprovar", headers=h)
    c.post(f"/demonstrativos/{did}/textos/canais_venda/gerar-ia", headers=h, json={})
    pacote = json.loads(c.falso.chamadas[-1]["messages"][0]["content"].split("\n", 1)[1])
    assert len(pacote["modelos_biblioteca"]) == 2 and "a empresa" in pacote["modelos_biblioteca"][1]
    assert EMPRESA["razao_social"] not in json.dumps(pacote, ensure_ascii=False)


def test_resposta_com_documento_e_limpa(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    c.falso.resposta = {"texto": "Sócio de CPF 529.982.247-25 com experiência.", "fatos_usados": [], "lacunas": []}
    d = c.post(f"/demonstrativos/{did}/textos/experiencia/gerar-ia", headers=h, json={}).json()["demonstrativo"]
    assert "529.982" not in d["versao"]["textos"]["experiencia"]["texto"]


def test_recusa_e_erros(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    c.falso.stop_reason = "refusal"
    r = c.post(f"/demonstrativos/{did}/textos/clientes/gerar-ia", headers=h, json={})
    assert r.status_code == 422 and "recusou" in r.json()["detail"]
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    c.falso.stop_reason = "end_turn"
    c.falso.erro = anthropic.RateLimitError("limite", response=httpx.Response(429, request=req), body=None)
    assert c.post(f"/demonstrativos/{did}/textos/clientes/gerar-ia", headers=h, json={}).status_code == 503
    # nada foi gravado nos pedidos que falharam
    assert c.get(f"/demonstrativos/{did}/uso-ia", headers=h).json() == []
    assert c.get(f"/demonstrativos/{did}", headers=h).json()["versao"]["textos"]["clientes"]["origem"] == "manual"


def test_sem_chave_a_ia_fica_desligada(cliente, monkeypatch):  # noqa: F811
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    h = _token(cliente)
    assert cliente.get("/ia/status", headers=h).json()["habilitada"] is False
    eid = cliente.post("/empresas", headers=h, json=EMPRESA).json()["id"]
    did = cliente.post("/demonstrativos", headers=h, json={"empresa_id": eid}).json()["id"]
    r = cliente.post(f"/demonstrativos/{did}/textos/clientes/gerar-ia", headers=h, json={})
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]


def test_so_em_rascunho_e_secao_valida(c):
    h = _token(c)
    did = _demonstrativo(c, h)
    assert c.post(f"/demonstrativos/{did}/textos/outra/gerar-ia", headers=h, json={}).status_code == 422


def test_filtro_de_dados_pessoais():
    t = ia.limpar("CPF 529.982.247-25, 52998224725, CNPJ 11.444.777/0001-61, a@b.com, (85) 98888-7777, 30 unidades")
    assert "529" not in t and "11.444" not in t and "a@b.com" not in t and "98888" not in t and "30 unidades" in t

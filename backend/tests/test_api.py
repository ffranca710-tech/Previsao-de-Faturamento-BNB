"""Etapa 0: API, login, papéis, validação de cadastro e histórico de alterações."""
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import app.core.auditoria  # noqa: F401
from app import cnae
from app.main import VERSAO
from app.core.seguranca import gerar_hash
from app.db import Base, criar_engine, obter_sessao
from app.main import app
from app.models import HistoricoAlteracao, Usuario

SENHA = "senha-forte-123"


@pytest.fixture
def cliente(tmp_path):
    # DRP_TESTE_DATABASE_URL permite rodar os mesmos testes no PostgreSQL.
    engine = criar_engine(os.environ.get("DRP_TESTE_DATABASE_URL") or f"sqlite:///{tmp_path / 'teste.db'}")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Sessao = sessionmaker(bind=engine, expire_on_commit=False)

    def _sessao():
        with Sessao() as s:
            yield s

    with Sessao() as s:
        s.add(Usuario(nome="Admin", email="admin@exemplo.com.br", senha_hash=gerar_hash(SENHA), papel="admin"))
        cnae.garantir_tabela(s)      # como na subida da API: a tabela oficial CNAE sempre carregada
        s.commit()
    app.dependency_overrides[obter_sessao] = _sessao
    c = TestClient(app)
    c.Sessao = Sessao
    yield c
    app.dependency_overrides.clear()


def _token(c, email="admin@exemplo.com.br", senha=SENHA):
    r = c.post("/auth/login", data={"username": email, "password": senha})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


EMPRESA = {"razao_social": "Empresa Exemplo Ltda", "documento": "11444777000161",
           "municipio": "Fortaleza", "uf": "ce", "cnae_principal": "8690-9/01",
           "representantes": [{"nome": "Fulano de Tal", "cpf": "52998224725"}]}


def test_saude(cliente):
    r = cliente.get("/saude")
    assert r.json() == {"status": "ok", "versao": VERSAO, "modelo_bnb": "02/08/2021", "modelo_presente": True}


def test_login(cliente):
    assert cliente.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": "errada-123456"}).status_code == 401
    assert cliente.get("/auth/eu").status_code == 401
    assert cliente.get("/auth/eu", headers={"Authorization": "Bearer lixo"}).status_code == 401
    assert cliente.get("/auth/eu", headers=_token(cliente)).json()["papel"] == "admin"


def test_papeis(cliente):
    adm = _token(cliente)
    r = cliente.post("/usuarios", headers=adm, json={"nome": "Revisor", "email": "rev@exemplo.com.br",
                                                       "senha": SENHA, "papel": "revisor"})
    assert r.status_code == 201
    rev = _token(cliente, "rev@exemplo.com.br")
    assert cliente.post("/empresas", headers=rev, json=EMPRESA).status_code == 403
    assert cliente.post("/usuarios", headers=rev, json={"nome": "X", "email": "x@exemplo.com.br",
                                                         "senha": SENHA, "papel": "admin"}).status_code == 403
    assert cliente.post("/usuarios", headers=adm, json={"nome": "Curta", "email": "c@exemplo.com.br",
                                                         "senha": "123", "papel": "contador"}).status_code == 422


def test_validacao_empresa(cliente):
    adm = _token(cliente)
    assert cliente.post("/empresas", headers=adm, json={**EMPRESA, "documento": "11444777000162"}).status_code == 422
    assert cliente.post("/empresas", headers=adm, json={**EMPRESA, "uf": "XX"}).status_code == 422
    assert cliente.post("/empresas", headers=adm, json={**EMPRESA, "cnae_principal": "86909"}).status_code == 422
    rep_ruim = {**EMPRESA, "representantes": [{"nome": "Fulano", "cpf": "12345678900"}]}
    assert cliente.post("/empresas", headers=adm, json=rep_ruim).status_code == 422
    seis = {**EMPRESA, "representantes": EMPRESA["representantes"] * 6}
    assert cliente.post("/empresas", headers=adm, json=seis).status_code == 422

    r = cliente.post("/empresas", headers=adm, json=EMPRESA)
    assert r.status_code == 201
    e = r.json()
    assert e["documento"] == "11.444.777/0001-61" and e["tipo_documento"] == "CNPJ"
    assert e["municipio_uf"] == "FORTALEZA - CE"
    assert e["representantes"] == [{"nome": "Fulano de Tal", "cpf": "529.982.247-25", "ordem": 1}]
    assert cliente.post("/empresas", headers=adm, json=EMPRESA).status_code == 409


def test_historico_registra_quem_quando_o_que_e_motivo(cliente):
    adm = _token(cliente)
    eid = cliente.post("/empresas", headers=adm, json=EMPRESA).json()["id"]
    r = cliente.put(f"/empresas/{eid}", headers=adm,
                    json={**EMPRESA, "razao_social": "Empresa Exemplo ME", "motivo": "Alteração contratual"})
    assert r.status_code == 200
    hist = cliente.get(f"/historico/empresa/{eid}", headers=adm).json()
    criacao = [h for h in hist if h["acao"] == "criar"]
    assert {h["campo"] for h in criacao} >= {"razao_social", "documento", "municipio", "uf"}
    alt = [h for h in hist if h["acao"] == "alterar"]
    assert len(alt) == 1
    assert alt[0] | {"data_hora": None} == {
        "entidade": "empresa", "entidade_id": str(eid), "acao": "alterar", "campo": "razao_social",
        "valor_anterior": "Empresa Exemplo Ltda", "valor_novo": "Empresa Exemplo ME",
        "usuario_id": 1, "motivo": "Alteração contratual", "data_hora": None}
    # representante sem mudança não é apagado e recriado; removido, fica no histórico
    with cliente.Sessao() as s:
        assert {h.acao for h in s.query(HistoricoAlteracao).filter_by(entidade="representante")} == {"criar"}
    cliente.put(f"/empresas/{eid}", headers=adm, json={**EMPRESA, "representantes": [], "motivo": "Saída do sócio"})
    with cliente.Sessao() as s:
        reps = s.query(HistoricoAlteracao).filter_by(entidade="representante").all()
        assert {h.acao for h in reps} == {"criar", "excluir"}
        assert {h.motivo for h in reps if h.acao == "excluir"} == {"Saída do sócio"}


def test_historico_e_imutavel_e_sem_senha(cliente):
    adm = _token(cliente)
    cliente.post("/usuarios", headers=adm, json={"nome": "C", "email": "c@exemplo.com.br", "senha": SENHA,
                                                   "papel": "contador"})
    with cliente.Sessao() as s:
        regs = s.query(HistoricoAlteracao).filter_by(entidade="usuario").all()
        assert regs and all(r.campo != "senha_hash" for r in regs)
        regs[0].valor_novo = "adulterado"
        with pytest.raises(PermissionError):
            s.commit()
        s.rollback()
        s.delete(regs[0])
        with pytest.raises(PermissionError):
            s.commit()

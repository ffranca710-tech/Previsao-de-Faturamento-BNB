"""Etapa 7: segurança para produção e gestão de usuários."""
import pytest

from app.core import seguranca
from tests.test_api import SENHA, _token, cliente  # noqa: F401  (fixture)


def test_bloqueio_apos_senhas_erradas(cliente):  # noqa: F811
    for _ in range(5):
        r = cliente.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": "errada-123456"})
        assert r.status_code == 401
    r = cliente.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": SENHA})
    assert r.status_code == 429 and "15 minutos" in r.json()["detail"]


def test_acerto_zera_contagem(cliente):  # noqa: F811
    for _ in range(4):
        cliente.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": "errada-123456"})
    _token(cliente)
    for _ in range(4):
        cliente.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": "errada-123456"})
    _token(cliente)


def test_cabecalhos_de_seguranca(cliente):  # noqa: F811
    h = _token(cliente)
    r = cliente.get("/auth/eu", headers=h)
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "SAMEORIGIN"
    assert r.headers["cache-control"] == "no-store" and r.headers["referrer-policy"] == "no-referrer"


def test_gestao_de_usuarios_e_troca_de_senha(cliente):  # noqa: F811
    h = _token(cliente)
    uid = cliente.post("/usuarios", headers=h, json={"nome": "Rev", "email": "rev@exemplo.com.br", "senha": SENHA,
                                                      "papel": "revisor"}).json()["id"]
    assert [u["email"] for u in cliente.get("/usuarios", headers=h).json()] == ["admin@exemplo.com.br", "rev@exemplo.com.br"]
    rev = _token(cliente, "rev@exemplo.com.br")
    assert cliente.get("/usuarios", headers=rev).status_code == 403
    assert cliente.post("/auth/senha", headers=rev, json={"senha_atual": "x", "senha_nova": "nova-senha-123"}).status_code == 400
    assert cliente.post("/auth/senha", headers=rev, json={"senha_atual": SENHA, "senha_nova": "nova-senha-123"}).status_code == 204
    _token(cliente, "rev@exemplo.com.br", "nova-senha-123")
    # desativar corta o acesso na hora, mesmo com sessão aberta
    assert cliente.put(f"/usuarios/{uid}", headers=h, json={"ativo": False}).json()["ativo"] is False
    assert cliente.get("/auth/eu", headers=rev).status_code == 401
    eu = cliente.get("/auth/eu", headers=h).json()["id"]
    assert cliente.put(f"/usuarios/{eu}", headers=h, json={"ativo": False}).status_code == 409
    hist = cliente.get(f"/historico/usuario/{uid}", headers=h).json()
    assert any(x["campo"] == "ativo" for x in hist) and not any(x["campo"] == "senha_hash" for x in hist)


def test_segredo_padrao_recusado_fora_do_sqlite(monkeypatch):
    cfg = seguranca.config()
    monkeypatch.setattr(cfg, "database_url", "postgresql+psycopg://x@y/z")
    monkeypatch.setattr(cfg, "jwt_segredo", seguranca.SEGREDO_PADRAO)
    with pytest.raises(RuntimeError, match="DRP_JWT_SEGREDO"):
        seguranca.conferir_configuracao()
    monkeypatch.setattr(cfg, "jwt_segredo", "curto")
    with pytest.raises(RuntimeError, match="32"):
        seguranca.conferir_configuracao()

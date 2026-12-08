"""Login e administrador inicial: os cenários que fazem a tela dizer "E-mail ou senha incorretos"."""
import logging

import pytest
from sqlalchemy import select

from app.config import Config
from app.core.seguranca import conferir_senha, gerar_hash
from app.models import HistoricoAlteracao, Usuario
from tests.test_api import SENHA, _token, cliente  # noqa: F401  (fixture)


@pytest.fixture
def subida(cliente, monkeypatch):  # noqa: F811
    """Roda garantir_admin() contra o banco do teste, com o .env simulado."""
    from app import main
    from app.config import config

    def rodar(email, senha):
        monkeypatch.setattr(config(), "admin_email", email)
        monkeypatch.setattr(config(), "admin_senha", senha)
        monkeypatch.setattr(main, "SessaoLocal", cliente.Sessao)
        main.garantir_admin()
    return rodar


def test_login_aceita_espacos_e_maiusculas_no_email(cliente):  # noqa: F811
    r = cliente.post("/auth/login", data={"username": "  Admin@Exemplo.com.BR ", "password": SENHA})
    assert r.status_code == 200


def test_motivo_da_recusa_vai_so_para_o_log(cliente, caplog):  # noqa: F811
    with caplog.at_level(logging.WARNING, logger="drp.login"):
        r1 = cliente.post("/auth/login", data={"username": "ninguem@exemplo.com.br", "password": "x" * 12})
        r2 = cliente.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": "errada-123456"})
    assert r1.json()["detail"] == r2.json()["detail"] == "E-mail ou senha incorretos."   # a tela não revela qual
    assert "e-mail não cadastrado" in caplog.text and "senha não confere" in caplog.text
    assert "errada-123456" not in caplog.text                                         # senha nunca vai ao log


def test_admin_inicial_criado_uma_vez_e_senha_do_env_nao_sobrescreve(cliente, subida, caplog):  # noqa: F811
    subida(" Dono@Escritorio.com.br ", "primeira-senha-123")
    assert cliente.post("/auth/login", data={"username": "dono@escritorio.com.br", "password": "primeira-senha-123"}).status_code == 200
    # Mudou a senha no .env depois: o banco não muda (dados preservados) e o log explica a causa.
    with caplog.at_level(logging.WARNING, logger="drp.login"):
        subida("dono@escritorio.com.br", "outra-senha-456")
    assert "não é a senha gravada" in caplog.text and "scripts.admin senha" in caplog.text
    assert cliente.post("/auth/login", data={"username": "dono@escritorio.com.br", "password": "outra-senha-456"}).status_code == 401
    with cliente.Sessao() as s:
        assert len(s.scalars(select(Usuario)).all()) == 2


def test_aviso_quando_nao_ha_administrador(cliente, subida, caplog):  # noqa: F811
    with cliente.Sessao() as s:
        s.scalar(select(Usuario)).ativo = False
        s.commit()
    with caplog.at_level(logging.WARNING, logger="drp.login"):
        subida(None, None)
    assert "Não há administrador ativo" in caplog.text


def test_env_do_windows_com_fim_de_linha(monkeypatch):
    monkeypatch.setenv("DRP_ADMIN_SENHA", "senha-com-dez-123\r")
    monkeypatch.setenv("DRP_ADMIN_EMAIL", " Voce@Exemplo.com.br\r")
    cfg = Config(_env_file=None)
    assert cfg.admin_senha == "senha-com-dez-123" and cfg.admin_email == "voce@exemplo.com.br"


def test_env_da_raiz_e_lido_mesmo_rodando_de_dentro_de_backend(tmp_path, monkeypatch):
    raiz_env = tmp_path / ".env"
    raiz_env.write_text("DRP_ADMIN_EMAIL=raiz@exemplo.com.br\nDRP_ADMIN_SENHA='senha$com$cifrao'\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DRP_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("DRP_ADMIN_SENHA", raising=False)
    cfg = Config(_env_file=(raiz_env, tmp_path / "nao-existe.env"))
    assert cfg.admin_email == "raiz@exemplo.com.br" and cfg.admin_senha == "senha$com$cifrao"
    from app import config as modulo
    assert modulo.ARQUIVOS_ENV[0].name == ".env" and modulo.ARQUIVOS_ENV[0].parent.name != "backend"


def test_script_redefine_senha_sem_apagar_dados(cliente, monkeypatch, capsys):  # noqa: F811
    from scripts import admin
    monkeypatch.setattr(admin, "SessaoLocal", cliente.Sessao)
    senhas = iter(["nova-senha-forte-1", "nova-senha-forte-1"])
    monkeypatch.setattr(admin.getpass, "getpass", lambda _p="": next(senhas))
    with cliente.Sessao() as s:
        s.scalar(select(Usuario)).ativo = False
        s.commit()
    assert admin.main(["senha", "ADMIN@exemplo.com.br"]) == 0
    assert "redefinida" in capsys.readouterr().out
    assert cliente.post("/auth/login", data={"username": "admin@exemplo.com.br", "password": "nova-senha-forte-1"}).status_code == 200
    with cliente.Sessao() as s:
        u = s.scalar(select(Usuario))
        assert u.ativo and u.senha_hash.startswith("$argon2") and "nova-senha" not in u.senha_hash
        hist = s.scalars(select(HistoricoAlteracao).where(HistoricoAlteracao.entidade == "usuario")).all()
        assert any("scripts.admin" in (h.motivo or "") for h in hist)
        assert not any("senha" in (h.campo or "") for h in hist)                 # hash nunca vai ao histórico


def test_script_cria_admin_e_recusa_duplicado(cliente, monkeypatch, capsys):  # noqa: F811
    from scripts import admin
    monkeypatch.setattr(admin, "SessaoLocal", cliente.Sessao)
    monkeypatch.setattr(admin.getpass, "getpass", lambda _p="": "senha-do-dono-123")
    assert admin.main(["criar", "dono@escritorio.com.br", "Dono"]) == 0
    assert admin.main(["criar", "Dono@Escritorio.com.br"]) == 1
    h = _token(cliente, "dono@escritorio.com.br", "senha-do-dono-123")
    assert cliente.get("/auth/eu", headers=h).json()["papel"] == "admin"
    monkeypatch.setattr(admin.sys.stdin, "isatty", lambda: False)
    assert admin.main(["diagnostico"]) == 0
    saida = capsys.readouterr().out
    assert "dono@escritorio.com.br · admin · ativo" in saida and "$argon2" not in saida


def test_hash_argon2_ida_e_volta():
    h = gerar_hash("uma-senha-qualquer")
    assert h.startswith("$argon2id$") and conferir_senha("uma-senha-qualquer", h) and not conferir_senha("outra", h)

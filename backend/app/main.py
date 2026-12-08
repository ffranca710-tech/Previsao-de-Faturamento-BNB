from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

import app.core.auditoria  # noqa: F401  (registra o histórico automático)
from app.api.biblioteca import rotas as biblioteca_rotas
from app.api.demonstrativos import rotas as demonstrativos
from app.api.rotas import api, auth
from app.api.sistema import rotas as sistema_rotas
from app.core.seguranca import conferir_configuracao
from app.config import config
from app.core.seguranca import gerar_hash
from app.db import SessaoLocal
from app.excel.mapa import carregar_mapa
from app.models import Usuario

from app.versao import VERSAO  # noqa: E402


def garantir_admin():
    """Primeiro administrador a partir do .env (DRP_ADMIN_EMAIL/DRP_ADMIN_SENHA).

    Só CRIA o usuário quando o e-mail ainda não existe: mudar a senha no .env depois não troca a
    senha gravada (para isso: python -m scripts.admin senha EMAIL). Os avisos abaixo vão para o
    log da API e dizem exatamente o que está errado quando o login não entra."""
    import logging
    from sqlalchemy import func
    from app.config import onde_esta_env
    from app.core.seguranca import conferir_senha
    log = logging.getLogger("drp.login")
    cfg = config()
    email = (cfg.admin_email or "").strip().lower()
    with SessaoLocal() as s:
        if email and cfg.admin_senha:
            u = s.scalar(select(Usuario).where(func.lower(Usuario.email) == email))
            if u is None and len(cfg.admin_senha) < 10:
                log.warning("DRP_ADMIN_SENHA tem menos de 10 caracteres: administrador %s NÃO foi criado.", email)
            elif u is None:
                s.add(Usuario(nome="Administrador", email=email,
                              senha_hash=gerar_hash(cfg.admin_senha), papel="admin"))
                s.commit()
                log.warning("Administrador inicial criado: %s", email)
            elif not conferir_senha(cfg.admin_senha, u.senha_hash):
                log.warning("DRP_ADMIN_SENHA não é a senha gravada para %s. O .env só cria o administrador na "
                            "primeira subida. Entre com a senha antiga ou redefina: "
                            "docker compose exec api python -m scripts.admin senha %s", u.email, u.email)
            elif not u.ativo:
                log.warning("O administrador %s está INATIVO. Reative: python -m scripts.admin senha %s", u.email, u.email)
        elif email or cfg.admin_senha:
            log.warning("Defina DRP_ADMIN_EMAIL e DRP_ADMIN_SENHA juntos (falta um deles); administrador não criado.")
        if not s.scalar(select(func.count(Usuario.id)).where(Usuario.papel == "admin", Usuario.ativo.is_(True))):
            log.warning("Não há administrador ativo, então ninguém consegue entrar. Arquivo .env lido: %s. Crie com: "
                        "docker compose exec api python -m scripts.admin criar SEU_EMAIL \"Seu Nome\"", onde_esta_env())


def garantir_biblioteca():
    """Na primeira subida: importa a tabela CNAE 2.3 e os modelos iniciais (como rascunho)."""
    from app import biblioteca, cnae
    with SessaoLocal() as s:
        cnae.garantir_tabela(s)
        if biblioteca.carregar_iniciais(s):
            s.commit()


async def copias_automaticas(horas: int):
    """Cópia de segurança automática a cada `horas` (DRP_BACKUP_AUTOMATICO_HORAS)."""
    import asyncio

    from app import backup
    while True:
        await asyncio.sleep(horas * 3600)
        await asyncio.to_thread(backup.automatico, SessaoLocal)


@asynccontextmanager
async def ciclo(_app: FastAPI):
    import asyncio
    conferir_configuracao()
    garantir_admin()
    garantir_biblioteca()
    horas = config().backup_automatico_horas
    tarefa = asyncio.create_task(copias_automaticas(horas)) if horas > 0 else None
    yield
    if tarefa:
        tarefa.cancel()


app = FastAPI(title="Sistema Inteligente de Demonstrativo de Receitas Projetadas", version=VERSAO, lifespan=ciclo)


@app.middleware("http")
async def cabecalhos_de_seguranca(request, call_next):
    resposta = await call_next(request)
    resposta.headers.setdefault("X-Content-Type-Options", "nosniff")
    resposta.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resposta.headers.setdefault("Referrer-Policy", "no-referrer")
    resposta.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith(("/demonstrativos", "/documentos", "/usuarios", "/auth", "/empresas", "/backups", "/painel")):
        resposta.headers.setdefault("Cache-Control", "no-store")
    return resposta


app.include_router(auth)
app.include_router(api)
app.include_router(demonstrativos)
app.include_router(biblioteca_rotas)
app.include_router(sistema_rotas)


@app.get("/saude", tags=["sistema"])
def saude():
    mapa = carregar_mapa()
    return {"status": "ok", "versao": VERSAO, "modelo_bnb": mapa.dados["versao_modelo"],
            "modelo_presente": mapa.arquivo_modelo.exists()}


# Telas (frontend React compilado). Em desenvolvimento use `npm run dev` na pasta frontend.
_telas = Path(config().pasta_frontend)
if (_telas / "index.html").exists():
    app.mount("/app", StaticFiles(directory=_telas, html=True), name="telas")

    @app.get("/", include_in_schema=False)
    def inicio():
        return RedirectResponse("/app/")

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
    cfg = config()
    if not (cfg.admin_email and cfg.admin_senha):
        return
    with SessaoLocal() as s:
        if not s.scalar(select(Usuario).where(Usuario.email == cfg.admin_email.lower())):
            s.add(Usuario(nome="Administrador", email=cfg.admin_email.lower(),
                          senha_hash=gerar_hash(cfg.admin_senha), papel="admin"))
            s.commit()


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

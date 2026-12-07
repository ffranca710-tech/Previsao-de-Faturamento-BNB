from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import select

import app.core.auditoria  # noqa: F401  (registra o histórico automático)
from app.api.rotas import api, auth
from app.config import config
from app.core.seguranca import gerar_hash
from app.db import SessaoLocal
from app.excel.mapa import carregar_mapa
from app.models import Usuario

VERSAO = "0.1.0"


def garantir_admin():
    cfg = config()
    if not (cfg.admin_email and cfg.admin_senha):
        return
    with SessaoLocal() as s:
        if not s.scalar(select(Usuario).where(Usuario.email == cfg.admin_email.lower())):
            s.add(Usuario(nome="Administrador", email=cfg.admin_email.lower(),
                          senha_hash=gerar_hash(cfg.admin_senha), papel="admin"))
            s.commit()


@asynccontextmanager
async def ciclo(_app: FastAPI):
    garantir_admin()
    yield


app = FastAPI(title="Sistema Inteligente de Demonstrativo de Receitas Projetadas", version=VERSAO, lifespan=ciclo)
app.include_router(auth)
app.include_router(api)


@app.get("/saude", tags=["sistema"])
def saude():
    mapa = carregar_mapa()
    return {"status": "ok", "versao": VERSAO, "modelo_bnb": mapa.dados["versao_modelo"],
            "modelo_presente": mapa.arquivo_modelo.exists()}

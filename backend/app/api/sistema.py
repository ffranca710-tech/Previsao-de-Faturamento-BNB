"""Etapa 6: painel, histórico por empresa e cópias de segurança."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import backup, painel
from app.api.deps import SessaoDep, UsuarioDep, exigir_papel
from app.config import config
from app.models import Empresa, Usuario

rotas = APIRouter(tags=["painel e sistema"])
AdminDep = Annotated[Usuario, Depends(exigir_papel("admin"))]


@rotas.get("/painel")
def obter_painel(sessao: SessaoDep, _: UsuarioDep):
    return painel.calcular(sessao)


@rotas.get("/empresas/{empresa_id}/demonstrativos")
def demonstrativos_da_empresa(empresa_id: int, sessao: SessaoDep, _: UsuarioDep):
    """Histórico da empresa: todos os demonstrativos, versões (original e retificadoras) e documentos."""
    if not sessao.get(Empresa, empresa_id):
        raise HTTPException(404, "Empresa não encontrada.")
    return painel.historico_empresa(sessao, empresa_id)


class NovaCopia(BaseModel):
    motivo: str | None = Field(default=None, max_length=500)


class Restauracao(BaseModel):
    confirmacao: str
    motivo: str = Field(min_length=10, max_length=500)


@rotas.get("/backups")
def listar_backups(_: AdminDep):
    cfg = config()
    return {"copias": backup.listar(), "automatico_horas": cfg.backup_automatico_horas,
            "retencao": cfg.backup_retencao}


@rotas.post("/backups", status_code=201)
def criar_backup(dados: NovaCopia, sessao: SessaoDep, u: AdminDep):
    r = backup.criar(sessao, "manual", u.id, dados.motivo)
    return {"nome": r.nome, "manifesto": {k: v for k, v in r.manifesto.items() if k != "arquivos"}}


@rotas.post("/backups/enviar", status_code=201)
def enviar_backup(sessao: SessaoDep, u: AdminDep, arquivo: UploadFile = File(...)):
    try:
        r = backup.receber(sessao, arquivo.file, u.id)
    except backup.BackupInvalido as e:
        raise HTTPException(422, str(e))
    return {"nome": r.nome, "manifesto": {k: v for k, v in r.manifesto.items() if k != "arquivos"}}


def _caminho(nome: str):
    try:
        return backup.caminho(nome)
    except backup.BackupInvalido as e:
        raise HTTPException(422, str(e))
    except FileNotFoundError:
        raise HTTPException(404, "Cópia não encontrada.")


@rotas.get("/backups/{nome}")
def baixar_backup(nome: str, _: AdminDep):
    return FileResponse(_caminho(nome), media_type="application/zip", filename=nome)


@rotas.get("/backups/{nome}/conferir")
def conferir_backup(nome: str, _: AdminDep):
    try:
        m = backup.ler_manifesto(_caminho(nome))
    except backup.BackupInvalido as e:
        return {"ok": False, "erro": str(e)}
    return {"ok": True, "arquivos_conferidos": len(m["arquivos"]),
            "manifesto": {k: v for k, v in m.items() if k != "arquivos"}}


@rotas.post("/backups/{nome}/restaurar")
def restaurar_backup(nome: str, dados: Restauracao, sessao: SessaoDep, u: AdminDep):
    if dados.confirmacao != "RESTAURAR":
        raise HTTPException(422, 'Digite RESTAURAR (em maiúsculas) para confirmar.')
    _caminho(nome)
    try:
        return backup.restaurar(sessao, nome, u.id, dados.motivo)
    except backup.BackupInvalido as e:
        raise HTTPException(409, str(e))

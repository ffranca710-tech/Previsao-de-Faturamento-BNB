"""Cópias de segurança e recuperação feitas pelo próprio sistema (Etapa 6).

Formato portátil (.zip), independente do banco (PostgreSQL ou SQLite):

    manifesto.json            versão do sistema e do banco, quem fez, quando, por quê,
                              linhas por tabela e SHA-256 de cada arquivo do pacote
    dados/<tabela>.json       todas as linhas de todas as tabelas (inclusive o histórico)
    documentos/<caminho>      os arquivos emitidos (xlsx, pdf, xls); as prévias ficam fora

Restaurar:
  1. confere o pacote inteiro (SHA-256 de cada arquivo, versão do banco igual à atual);
  2. faz uma cópia automática do estado atual ("antes-da-restauracao");
  3. troca o conteúdo de todas as tabelas numa única transação (se algo falhar, nada muda);
  4. repõe os documentos e registra a restauração no histórico de alterações.

Os scripts scripts/backup.sh e scripts/restaurar.sh (pg_dump do banco inteiro) continuam
valendo para o servidor; os dois métodos se complementam.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import shutil
import tempfile
import threading
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path, PurePosixPath

from sqlalchemy import Date, DateTime, Numeric, inspect, select, text
from sqlalchemy.orm import Session

from app.config import config
from app.db import Base
from app.models import HistoricoAlteracao, Usuario
from app.versao import VERSAO

log = logging.getLogger("drp.backup")
FORMATO = "drp-backup"
VERSAO_FORMATO = 1
TIPOS = ("manual", "automatico", "antes-da-restauracao", "enviado")
PASTAS_FORA = ("previas",)          # prévias são refeitas a qualquer momento
_trava = threading.Lock()


class BackupInvalido(ValueError):
    pass


@dataclass
class Resultado:
    nome: str
    caminho: Path
    manifesto: dict


def pasta() -> Path:
    p = Path(config().pasta_backups)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _pasta_documentos() -> Path:
    return Path(config().pasta_documentos).resolve()


def _sha(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def _json(v):
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    raise TypeError(f"Valor sem conversão para JSON: {type(v).__name__}")


def versao_banco(sessao: Session) -> str | None:
    """Revisão do Alembic (None quando o banco foi criado sem Alembic, como nos testes)."""
    if not inspect(sessao.get_bind()).has_table("alembic_version"):
        return None
    return sessao.execute(text("select version_num from alembic_version")).scalar()


def _documentos() -> list[tuple[str, Path]]:
    raiz = _pasta_documentos()
    if not raiz.exists():
        return []
    saida = []
    for arq in sorted(raiz.rglob("*")):
        if arq.is_file() and not arq.is_symlink():
            rel = arq.relative_to(raiz).as_posix()
            if rel.split("/", 1)[0] not in PASTAS_FORA and not rel.startswith(".restaurando-"):
                saida.append((rel, arq))
    return saida


def _nome_livre(tipo: str) -> Path:
    agora = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base = pasta() / f"drp-backup-{agora}-{tipo}"
    p, n = base.with_suffix(".zip"), 1
    while p.exists():
        n += 1
        p = Path(f"{base}-{n}.zip")
    return p


def _registrar(sessao: Session, acao: str, usuario_id: int | None, motivo: str | None,
               anterior: str | None = None, novo: str | None = None) -> None:
    if usuario_id is not None and not sessao.get(Usuario, usuario_id):
        usuario_id = None
    sessao.add(HistoricoAlteracao(entidade="sistema", entidade_id="backup", acao=acao, campo="backup",
                                  valor_anterior=anterior, valor_novo=novo, usuario_id=usuario_id, motivo=motivo))


def criar(sessao: Session, tipo: str = "manual", usuario_id: int | None = None, motivo: str | None = None,
          _travado: bool = False) -> Resultado:
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de cópia desconhecido: {tipo}")
    if not _travado:
        with _trava:
            return criar(sessao, tipo, usuario_id, motivo, _travado=True)
    sessao.flush()
    autor = sessao.get(Usuario, usuario_id) if usuario_id else None
    destino = _nome_livre(tipo)
    temporario = destino.with_suffix(".parcial")
    arquivos, tabelas = [], {}
    try:
        with zipfile.ZipFile(temporario, "w", zipfile.ZIP_DEFLATED) as z:
            for tabela in Base.metadata.sorted_tables:
                linhas = [dict(r) for r in sessao.execute(select(tabela)).mappings()]
                dados = json.dumps(linhas, default=_json, ensure_ascii=False).encode()
                nome = f"dados/{tabela.name}.json"
                z.writestr(nome, dados)
                tabelas[tabela.name] = len(linhas)
                arquivos.append({"caminho": nome, "sha256": _sha(dados), "bytes": len(dados)})
            for rel, arq in _documentos():
                dados = arq.read_bytes()
                nome = f"documentos/{rel}"
                z.writestr(nome, dados)
                arquivos.append({"caminho": nome, "sha256": _sha(dados), "bytes": len(dados)})
            manifesto = {
                "formato": FORMATO, "versao_formato": VERSAO_FORMATO, "sistema_versao": VERSAO,
                "versao_banco": versao_banco(sessao), "criado_em": datetime.now(timezone.utc).isoformat(),
                "criado_por": autor.nome if autor else "Sistema", "tipo": tipo, "motivo": motivo,
                "pasta_documentos_origem": str(_pasta_documentos()), "tabelas": tabelas,
                "documentos": sum(1 for a in arquivos if a["caminho"].startswith("documentos/")),
                "arquivos": arquivos,
            }
            z.writestr("manifesto.json", json.dumps(manifesto, ensure_ascii=False, indent=2))
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)
    _registrar(sessao, "backup", usuario_id, motivo or f"Cópia {tipo}", novo=destino.name)
    sessao.commit()
    log.info("Cópia de segurança criada: %s", destino.name)
    return Resultado(destino.name, destino, manifesto)


def _rel_seguro(nome: str) -> str:
    p = PurePosixPath(nome)
    if p.is_absolute() or ".." in p.parts or "\\" in nome or not p.parts:
        raise BackupInvalido(f"Caminho não permitido no pacote: {nome}")
    return p.as_posix()


def ler_manifesto(caminho: Path, conferir: bool = True) -> dict:
    """Lê o manifesto e, com conferir=True, confere o SHA-256 de cada arquivo do pacote."""
    try:
        with zipfile.ZipFile(caminho) as z:
            try:
                manifesto = json.loads(z.read("manifesto.json"))
            except KeyError:
                raise BackupInvalido("O pacote não tem manifesto.json: não é uma cópia deste sistema.")
            if manifesto.get("formato") != FORMATO or manifesto.get("versao_formato") != VERSAO_FORMATO:
                raise BackupInvalido("Formato de cópia desconhecido.")
            if conferir:
                listados = {}
                for a in manifesto.get("arquivos", []):
                    listados[_rel_seguro(a["caminho"])] = a
                presentes = {n for n in z.namelist() if not n.endswith("/")} - {"manifesto.json"}
                if presentes != set(listados):
                    raise BackupInvalido("O pacote tem arquivos a mais ou a menos que o manifesto.")
                for nome, a in listados.items():
                    if _sha(z.read(nome)) != a["sha256"]:
                        raise BackupInvalido(f"Arquivo alterado ou corrompido no pacote: {nome}")
                for tabela in Base.metadata.sorted_tables:
                    if f"dados/{tabela.name}.json" not in listados:
                        raise BackupInvalido(f"Falta a tabela {tabela.name} no pacote.")
    except zipfile.BadZipFile:
        raise BackupInvalido("O arquivo não é um .zip válido.")
    return manifesto


def listar() -> list[dict]:
    saida = []
    for p in sorted(pasta().glob("drp-backup-*.zip"), reverse=True):
        try:
            m = ler_manifesto(p, conferir=False)
            saida.append({"nome": p.name, "bytes": p.stat().st_size, "criado_em": m.get("criado_em"),
                          "criado_por": m.get("criado_por"), "tipo": m.get("tipo"), "motivo": m.get("motivo"),
                          "sistema_versao": m.get("sistema_versao"), "versao_banco": m.get("versao_banco"),
                          "tabelas": m.get("tabelas", {}), "documentos": m.get("documentos", 0)})
        except BackupInvalido as e:
            saida.append({"nome": p.name, "bytes": p.stat().st_size, "erro": str(e)})
    return saida


def caminho(nome: str) -> Path:
    if "/" in nome or "\\" in nome or not nome.startswith("drp-backup-") or not nome.endswith(".zip"):
        raise BackupInvalido("Nome de cópia inválido.")
    p = pasta() / nome
    if not p.exists():
        raise FileNotFoundError(nome)
    return p


def receber(sessao: Session, conteudo: bytes | io.BufferedIOBase, usuario_id: int | None) -> Resultado:
    """Guarda um pacote enviado pelo usuário (ex.: de outro computador), só se estiver íntegro."""
    destino = _nome_livre("enviado")
    temporario = destino.with_suffix(".parcial")
    try:
        with open(temporario, "wb") as f:
            if isinstance(conteudo, bytes):
                f.write(conteudo)
            else:
                shutil.copyfileobj(conteudo, f)
        manifesto = ler_manifesto(temporario)
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)
    _registrar(sessao, "enviar", usuario_id, f"Cópia enviada (original de {manifesto.get('criado_em')})",
               novo=destino.name)
    sessao.commit()
    return Resultado(destino.name, destino, manifesto)


def _conversor(coluna):
    tipo = coluna.type
    if isinstance(tipo, DateTime):
        return lambda v: None if v is None else datetime.fromisoformat(v)
    if isinstance(tipo, Date):
        return lambda v: None if v is None else date.fromisoformat(v)
    if isinstance(tipo, Numeric):
        return lambda v: None if v is None else Decimal(v)
    return lambda v: v


def _ajustar_sequencias(sessao: Session) -> None:
    if sessao.get_bind().dialect.name != "postgresql":
        return
    for tabela in Base.metadata.sorted_tables:
        if "id" in tabela.c and tabela.c.id.primary_key:
            sessao.execute(text(
                f"select setval(pg_get_serial_sequence('{tabela.name}', 'id'), "
                f"coalesce((select max(id) from {tabela.name}), 0) + 1, false)"))


def restaurar(sessao: Session, nome: str, usuario_id: int | None, motivo: str) -> dict:
    """Volta o sistema inteiro (banco + documentos) ao estado da cópia `nome`."""
    if not motivo or len(motivo.strip()) < 10:
        raise BackupInvalido("Informe o motivo da restauração (pelo menos 10 caracteres).")
    with _trava:
        origem = caminho(nome)
        manifesto = ler_manifesto(origem)
        atual = versao_banco(sessao)
        if manifesto.get("versao_banco") != atual:
            raise BackupInvalido(
                f"A cópia é da versão de banco {manifesto.get('versao_banco') or 'sem Alembic'} e o sistema está na "
                f"{atual or 'sem Alembic'}. Instale a mesma versão do sistema da cópia, restaure e depois atualize.")
        quem = sessao.get(Usuario, usuario_id).nome if usuario_id and sessao.get(Usuario, usuario_id) else "Sistema"
        seguranca = criar(sessao, "antes-da-restauracao", usuario_id,
                          f"Automática antes de restaurar {nome}", _travado=True)

        raiz = _pasta_documentos()
        raiz.mkdir(parents=True, exist_ok=True)
        preparo = Path(tempfile.mkdtemp(prefix=".restaurando-", dir=raiz))
        try:
            with zipfile.ZipFile(origem) as z:
                docs = [a["caminho"] for a in manifesto["arquivos"] if a["caminho"].startswith("documentos/")]
                for nome_zip in docs:
                    alvo = (preparo / _rel_seguro(nome_zip)[len("documentos/"):]).resolve()
                    if preparo.resolve() not in alvo.parents:
                        raise BackupInvalido(f"Caminho não permitido no pacote: {nome_zip}")
                    alvo.parent.mkdir(parents=True, exist_ok=True)
                    alvo.write_bytes(z.read(nome_zip))
                dados = {t.name: json.loads(z.read(f"dados/{t.name}.json")) for t in Base.metadata.sorted_tables}

            pasta_origem = manifesto.get("pasta_documentos_origem") or ""
            for linha in dados.get("documento_gerado", []):
                c = linha.get("caminho") or ""
                if pasta_origem and c.startswith(pasta_origem.rstrip("/") + "/"):
                    linha["caminho"] = str(raiz / c[len(pasta_origem.rstrip("/")) + 1:])

            # Banco: uma transação só. Comandos diretos (não passam pelo histórico automático).
            sessao.expunge_all()
            try:
                for tabela in reversed(Base.metadata.sorted_tables):
                    sessao.execute(tabela.delete())
                for tabela in Base.metadata.sorted_tables:
                    linhas = dados[tabela.name]
                    if not linhas:
                        continue
                    conv = {c.name: _conversor(c) for c in tabela.columns}
                    prontas = [{k: conv[k](v) for k, v in linha.items() if k in conv} for linha in linhas]
                    for i in range(0, len(prontas), 500):
                        sessao.execute(tabela.insert(), prontas[i:i + 500])
                _ajustar_sequencias(sessao)
                _registrar(sessao, "restaurar", usuario_id, f"{motivo.strip()} (restaurado por {quem})",
                           anterior=seguranca.nome, novo=nome)
                sessao.commit()
            except Exception:
                sessao.rollback()
                raise

            # Documentos: repõe os da cópia; os que não estavam nela saem (estão na cópia automática).
            atuais = {rel for rel, _ in _documentos()}
            novos = {p.relative_to(preparo).as_posix() for p in preparo.rglob("*") if p.is_file()}
            for rel in atuais - novos:
                (raiz / rel).unlink(missing_ok=True)
            for rel in novos:
                alvo = raiz / rel
                alvo.parent.mkdir(parents=True, exist_ok=True)
                os.replace(preparo / rel, alvo)
        finally:
            shutil.rmtree(preparo, ignore_errors=True)
    sessao.expire_all()
    log.warning("Sistema restaurado da cópia %s (cópia do estado anterior: %s)", nome, seguranca.nome)
    return {"restaurado": nome, "copia_anterior": seguranca.nome, "tabelas": manifesto["tabelas"],
            "documentos": manifesto.get("documentos", 0)}


def aplicar_retencao(manter: int | None = None) -> list[str]:
    """Apaga as cópias automáticas mais antigas, mantendo as `manter` mais recentes.
    Cópias manuais, enviadas e as feitas antes de restaurar nunca são apagadas aqui."""
    manter = config().backup_retencao if manter is None else manter
    automaticas = sorted(pasta().glob("drp-backup-*-automatico*.zip"), reverse=True)
    apagadas = []
    for p in automaticas[max(manter, 1):]:
        p.unlink(missing_ok=True)
        apagadas.append(p.name)
    return apagadas


def automatico(fabrica_sessao) -> str | None:
    """Uma rodada da cópia automática (chamada pelo agendador da API)."""
    try:
        with fabrica_sessao() as s:
            r = criar(s, "automatico", None, "Cópia automática programada")
        aplicar_retencao()
        return r.nome
    except Exception:          # a cópia automática nunca derruba a API; fica no log
        log.exception("Falha na cópia automática")
        return None

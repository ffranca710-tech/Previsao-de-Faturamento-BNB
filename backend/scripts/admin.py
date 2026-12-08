"""Administrador: diagnóstico, criação do primeiro administrador e redefinição de senha.

Roda no próprio servidor (quem tem acesso ao servidor já tem acesso ao banco), sem desligar o
login e sem apagar nada. A senha é digitada sem aparecer na tela e gravada só como hash Argon2.

Com Docker (na pasta do docker-compose.yml):
    docker compose exec api python -m scripts.admin diagnostico
    docker compose exec api python -m scripts.admin senha voce@seudominio.com.br
    docker compose exec api python -m scripts.admin criar voce@seudominio.com.br "Seu Nome"

Sem Docker (na pasta backend):
    python -m scripts.admin diagnostico

`senha` redefine a senha e reativa o usuário (o bloqueio por tentativas some ao reiniciar a API).
`criar` cria um administrador; se o e-mail já existir, recusa (use `senha`).
`diagnostico` mostra a configuração de login (nunca mostra senhas nem hashes) e testa, se você
quiser, uma senha digitada contra o banco.
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import func, select

import app.core.auditoria  # noqa: F401  (registra o histórico automático)
from app.config import config, onde_esta_env
from app.core.auditoria import definir_contexto
from app.core.seguranca import conferir_senha, gerar_hash
from app.db import SessaoLocal
from app.models import Usuario


def _ler_senha() -> str:
    while True:
        s1 = getpass.getpass("Nova senha (mínimo 10 caracteres, não aparece na tela): ")
        if len(s1) < 10:
            print("A senha precisa ter pelo menos 10 caracteres.")
            continue
        if getpass.getpass("Repita a nova senha: ") != s1:
            print("As duas senhas não conferem. Tente de novo.")
            continue
        return s1


def _url_sem_senha(url: str) -> str:
    if "@" in url and "://" in url:
        esquema, resto = url.split("://", 1)
        cred, host = resto.rsplit("@", 1)
        return f"{esquema}://{cred.split(':', 1)[0]}:***@{host}"
    return url


def diagnostico(testar: bool = True) -> int:
    cfg = config()
    print(f"Banco: {_url_sem_senha(cfg.database_url)}")
    print(f"Arquivo .env lido: {onde_esta_env() or 'nenhum (só variáveis de ambiente)'}")
    print(f"DRP_ADMIN_EMAIL: {cfg.admin_email or '(vazio)'}")
    print(f"DRP_ADMIN_SENHA: {'definida, ' + str(len(cfg.admin_senha)) + ' caracteres' if cfg.admin_senha else '(vazia)'}")
    with SessaoLocal() as s:
        try:
            usuarios = s.scalars(select(Usuario).order_by(Usuario.id)).all()
        except Exception as e:      # banco inacessível ou sem tabelas
            print(f"ERRO ao ler o banco: {e.__class__.__name__}: {e}")
            return 2
        print(f"Usuários no banco: {len(usuarios)}")
        for u in usuarios:
            print(f"  - {u.email} · {u.papel} · {'ativo' if u.ativo else 'INATIVO'}")
        admins = [u for u in usuarios if u.papel == "admin" and u.ativo]
        if not admins:
            print("PROBLEMA: não há administrador ativo. Crie com: python -m scripts.admin criar SEU_EMAIL \"Seu Nome\"")
        if cfg.admin_email:
            u = next((x for x in usuarios if x.email == cfg.admin_email.strip().lower()), None)
            if u is None:
                print("PROBLEMA: o e-mail de DRP_ADMIN_EMAIL não está no banco.")
            elif cfg.admin_senha and not conferir_senha(cfg.admin_senha, u.senha_hash):
                print("ATENÇÃO: DRP_ADMIN_SENHA do .env NÃO é a senha gravada no banco. O .env só cria o "
                      "administrador na primeira subida; mudar a senha no .env depois não altera o banco. "
                      "Redefina com: python -m scripts.admin senha " + u.email)
            elif cfg.admin_senha:
                print("OK: DRP_ADMIN_SENHA confere com a senha gravada no banco para esse e-mail.")
        if testar and sys.stdin.isatty():
            email = input("Testar uma senha? Digite o e-mail (ou Enter para pular): ").strip().lower()
            if email:
                u = next((x for x in usuarios if x.email == email), None)
                if u is None:
                    print("Resultado: e-mail não cadastrado.")
                else:
                    ok = conferir_senha(getpass.getpass("Senha (não aparece): "), u.senha_hash)
                    print("Resultado: senha CONFERE." if ok else "Resultado: senha NÃO confere.")
                    if not u.ativo:
                        print("Resultado: o usuário está INATIVO e não entra mesmo com a senha certa.")
    return 0


def redefinir(email: str) -> int:
    email = email.strip().lower()
    with SessaoLocal() as s:
        u = s.scalar(select(Usuario).where(Usuario.email == email))
        if u is None:
            print(f"Não há usuário com o e-mail {email}. Para criar: python -m scripts.admin criar {email} \"Nome\"")
            return 1
        senha = _ler_senha()
        definir_contexto(s, None, "Senha redefinida no servidor (scripts.admin)")
        u.senha_hash = gerar_hash(senha)
        u.ativo = True
        s.commit()
        print(f"Senha de {email} redefinida ({u.papel}). Entre na tela com ela.")
    return 0


def criar(email: str, nome: str) -> int:
    email = email.strip().lower()
    if "@" not in email:
        print("E-mail inválido.")
        return 1
    with SessaoLocal() as s:
        if s.scalar(select(Usuario).where(func.lower(Usuario.email) == email)):
            print(f"Já existe usuário com {email}. Para trocar a senha: python -m scripts.admin senha {email}")
            return 1
        senha = _ler_senha()
        definir_contexto(s, None, "Administrador criado no servidor (scripts.admin)")
        s.add(Usuario(nome=nome, email=email, senha_hash=gerar_hash(senha), papel="admin", ativo=True))
        s.commit()
        print(f"Administrador {email} criado. Entre na tela com ele.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.admin", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("diagnostico", help="mostra a configuração de login e os usuários (sem senhas)")
    a = sub.add_parser("senha", help="redefine a senha de um usuário e o reativa")
    a.add_argument("email")
    c = sub.add_parser("criar", help="cria um administrador")
    c.add_argument("email")
    c.add_argument("nome", nargs="?", default="Administrador")
    args = p.parse_args(argv)
    if args.comando == "diagnostico":
        return diagnostico()
    if args.comando == "senha":
        return redefinir(args.email)
    return criar(args.email, args.nome)


if __name__ == "__main__":
    sys.exit(main())

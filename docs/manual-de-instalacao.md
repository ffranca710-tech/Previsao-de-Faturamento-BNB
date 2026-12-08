# Manual de instalação

Sistema Inteligente de Demonstrativo de Receitas Projetadas, versão 2.0.1.

O sistema roda em Docker: um contêiner com o banco PostgreSQL 16 e outro com a aplicação
(API, telas e LibreOffice, que gera o Excel e o PDF). O mesmo pacote serve para um computador
do escritório e para um servidor.

## 1. O que é preciso

| Item | Mínimo | Observação |
| --- | --- | --- |
| Sistema | Windows 10/11, macOS 12+ ou Linux (Ubuntu 22.04+) | Em servidor, prefira Linux |
| Memória | 4 GB livres | O LibreOffice usa até 1 GB ao emitir |
| Disco | 5 GB livres | Mais o espaço das cópias de segurança |
| Programa | Docker Desktop (Windows/macOS) ou Docker Engine + Compose (Linux) | Baixe em docker.com |
| Internet | Só para instalar e, se usar a IA, para gerar textos | O resto funciona sem internet |

## 2. Instalar num computador (Windows ou macOS)

1. Instale o **Docker Desktop** (docker.com > Download) e abra-o uma vez. No Windows, aceite
   ativar o WSL 2 quando ele pedir e reinicie.
2. Descompacte o código-fonte (`drp-2.0.1-codigo-fonte.zip`) numa pasta, por exemplo
   `C:\drp` ou `~/drp`.
3. Na pasta, copie `.env.exemplo` para `.env` e abra o `.env` num editor de texto:
   - `DRP_SENHA_BANCO`: uma senha longa para o banco (ninguém digita, só o sistema usa);
   - `DRP_JWT_SEGREDO`: um texto aleatório longo. Para gerar: `python -c "import secrets; print(secrets.token_hex(32))"`;
   - `DRP_ADMIN_EMAIL` e `DRP_ADMIN_SENHA`: o primeiro administrador (senha com 10 caracteres ou mais;
     se tiver `$`, escreva entre aspas simples). Ele é criado só na primeira subida: trocar depois no
     `.env` não troca a senha (veja o manual de manutenção, seção 6.1);
   - `ANTHROPIC_API_KEY`: a chave da API Claude, se for usar textos por IA (deixe vazio para não usar);
   - `DRP_BACKUP_AUTOMATICO_HORAS` (padrão 24) e `DRP_BACKUP_RETENCAO` (padrão 14).
4. Abra o terminal na pasta (Windows: PowerShell) e rode:

   ```bash
   docker compose up -d --build
   ```

   A primeira vez demora de 5 a 15 minutos (baixa as imagens e instala o LibreOffice).
5. Acesse **http://127.0.0.1:8000** no navegador e entre com o e-mail e a senha do administrador.
   Troque a senha em **Usuários** (ou **Minha senha**). Se aparecer "E-mail ou senha incorretos",
   rode `docker compose exec api python -m scripts.admin diagnostico` e siga o que ele indicar
   (manual de manutenção, seção 6.1).
6. Confira que está tudo no ar: **http://127.0.0.1:8000/saude** deve mostrar `"status": "ok"`,
   `"versao": "2.0.1"` e `"modelo_presente": true`.

Na primeira subida o sistema cria o banco, importa a tabela CNAE 2.3 (1.332 subclasses) e
carrega os modelos iniciais da biblioteca de justificativas como rascunho.

O arquivo `.env` guarda senhas e a chave da IA: não envie por e-mail, não coloque no
repositório e não compartilhe. Ele fica só na pasta da instalação.

## 3. Instalar num servidor (Linux)

1. Instale o Docker Engine e o plugin Compose (docs.docker.com/engine/install).
2. Copie a pasta do sistema para o servidor (ex.: `/opt/drp`), crie o `.env` como no item 2.3 e
   rode `docker compose up -d --build`.
3. A aplicação escuta só em `127.0.0.1:8000` de propósito. Para outros computadores acessarem,
   coloque um proxy com HTTPS na frente. Exemplo com Caddy (certificado automático):

   ```
   demonstrativos.seudominio.com.br {
       reverse_proxy 127.0.0.1:8000
   }
   ```

   Nunca publique a porta 8000 direto na internet sem HTTPS.
4. Feche no firewall tudo, menos 80 e 443 (e o SSH).
5. Configure a cópia de segurança fora do servidor (veja o manual de manutenção, seção 1).

## 4. Usar sem Docker (desenvolvimento)

Requer Python 3.12+, Node 22+ e LibreOffice (`soffice` no PATH).

```bash
cd frontend && npm ci && npm run build && cd ..
cd backend
pip install -r requirements-dev.txt
alembic upgrade head                      # banco SQLite local (drp.db)
DRP_ADMIN_EMAIL=voce@exemplo.com.br DRP_ADMIN_SENHA=senha-com-10+ uvicorn app.main:app --reload
```

Para PostgreSQL, defina `DRP_DATABASE_URL=postgresql+psycopg://usuario:senha@host/banco`.

## 5. Configurações (`.env`)

| Variável | Para quê | Padrão |
| --- | --- | --- |
| `DRP_SENHA_BANCO` | Senha do PostgreSQL (Docker) | obrigatória |
| `DRP_JWT_SEGREDO` | Assina as sessões de login | obrigatória |
| `DRP_ADMIN_EMAIL` / `DRP_ADMIN_SENHA` | Cria o primeiro administrador se ele não existir | vazio |
| `ANTHROPIC_API_KEY` | Liga os rascunhos por IA | vazio (IA desligada) |
| `DRP_IA_MODELO` / `DRP_IA_ESFORCO` | Modelo e esforço da IA | `claude-opus-5-5` / `medium` |
| `DRP_BACKUP_AUTOMATICO_HORAS` | Intervalo da cópia automática (0 desliga) | 24 no Docker |
| `DRP_BACKUP_RETENCAO` | Quantas cópias automáticas manter | 14 |
| `DRP_JWT_MINUTOS` | Duração da sessão | 60 |

Depois de mudar o `.env`, rode `docker compose up -d` para aplicar.

## 6. Onde ficam os dados

| Volume Docker | Conteúdo |
| --- | --- |
| `dados_banco` | Banco PostgreSQL |
| `documentos` | Excel, PDF e XLS emitidos (e as prévias) |
| `backups` | Cópias de segurança feitas pela tela ou automáticas |

`docker compose down` para o sistema sem apagar os volumes. **Nunca** use `docker compose down -v`:
o `-v` apaga o banco, os documentos e as cópias.

## 7. Fonte do PDF

O modelo do BNB usa Trebuchet MS. Para o PDF sair com a mesma fonte, copie os arquivos da fonte
para a pasta `fontes/` antes do `docker compose up --build` (veja `fontes/LEIA-ME.md`). Sem ela o
LibreOffice usa uma fonte parecida.

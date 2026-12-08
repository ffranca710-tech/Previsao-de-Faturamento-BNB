# Manual de manutenção

Para quem administra a instalação. Comandos rodados na pasta do `docker-compose.yml`.

## 1. Cópias de segurança

Há dois métodos, que se complementam.

**a) Pelo sistema (menu Cópias de segurança, só administrador).** Cada cópia é um `.zip` com
todas as tabelas (empresas, CNAEs, demonstrativos, versões, justificativas, cenários, histórico,
uso da IA, usuários, tabela CNAE), todos os arquivos emitidos e um `manifesto.json` com a versão
do sistema e do banco, quem fez, quando, o motivo e o SHA-256 de cada parte. Funciona igual em
PostgreSQL e SQLite. As prévias ficam fora (o sistema refaz).

- **Fazer cópia agora:** antes de atualizar o sistema ou de mexer em muitos dados.
- **Automática:** a cada `DRP_BACKUP_AUTOMATICO_HORAS` horas (24 no Docker). Ficam as
  `DRP_BACKUP_RETENCAO` mais recentes (14); as manuais, as enviadas e as feitas antes de uma
  restauração nunca são apagadas automaticamente.
- **Baixar:** guarde uma cópia fora do servidor (outro disco, nuvem da empresa). Uma cópia que
  só existe no mesmo computador se perde junto com ele.
- **Conferir:** recalcula o SHA-256 de cada arquivo do pacote e diz se está íntegro.
- **Enviar cópia:** traz um `.zip` de outro computador. Só é aceito se o pacote estiver íntegro.

Onde ficam: volume Docker `backups` (`/dados/backups` no contêiner). Para copiar todas para fora:

```bash
docker compose cp api:/dados/backups ./copia-das-copias
```

**b) Pelo servidor (scripts).** Cópia do banco inteiro com `pg_dump` e dos documentos:

```bash
./scripts/backup.sh                   # grava em ./backups: banco-*.dump, documentos-*.tar.gz e .sha256
```

Programe no `cron` do servidor, por exemplo todo dia às 2h:
`0 2 * * * cd /opt/drp && ./scripts/backup.sh /mnt/disco-externo/drp`.

## 2. Recuperação

**Pelo sistema:** em **Cópias de segurança**, clique em **Restaurar** na cópia escolhida, informe o
motivo e digite `RESTAURAR`. O sistema:

1. confere o pacote inteiro (SHA-256) e se a versão do banco da cópia é a mesma da instalação;
2. faz sozinho uma cópia do estado atual, do tipo "Antes de restaurar" (para desfazer, restaure essa);
3. troca o conteúdo de todas as tabelas numa única transação: se algo falhar, nada muda;
4. repõe os documentos emitidos e registra a restauração no histórico (quem, quando, motivo e as
   duas cópias envolvidas). Os usuários e senhas voltam a ser os da cópia: entre de novo.

Se a cópia for de outra versão do banco, a restauração é recusada com a explicação: instale a
versão do sistema da cópia, restaure e então atualize (seção 3).

**Pelo servidor (scripts),** a partir dos arquivos do `backup.sh`:

```bash
./scripts/restaurar.sh backups/banco-AAAAMMDD-HHMMSS.dump backups/documentos-AAAAMMDD-HHMMSS.tar.gz
```

Ele pede confirmação (digite `RESTAURAR`) e substitui o banco e os documentos atuais.

**Teste de recuperação:** a cada 3 meses, restaure uma cópia numa instalação de teste (outro
computador) e confira o Painel. Cópia que nunca foi testada não é cópia.

## 3. Atualizar o sistema

1. Faça uma cópia pela tela (motivo: "antes de atualizar para a versão X").
2. Troque o código pela versão nova (descompacte por cima, mantendo o `.env`), ou `git pull`.
3. Rode `docker compose up -d --build`. Na subida, `alembic upgrade head` aplica as migrações do
   banco sozinho (de 0001 a 0007 nesta versão).
4. Confira `http://127.0.0.1:8000/saude` (versão nova) e abra o Painel.

Se algo der errado: volte o código anterior, `docker compose up -d --build` e restaure a cópia
do passo 1.

## 4. Migrações do banco

As mudanças de estrutura ficam em `backend/alembic/versions/` e são aplicadas na subida. Para
ver ou aplicar à mão:

```bash
docker compose exec api alembic current        # versão atual do banco
docker compose exec api alembic upgrade head   # aplica as pendentes
```

Nunca altere tabelas direto no banco: crie uma migração nova
(`alembic revision -m "descrição"`) e teste subindo e descendo (`upgrade head` / `downgrade -1`).

## 5. Registros (logs) e situação

```bash
docker compose ps                    # os dois serviços devem estar "running"/"healthy"
docker compose logs -f api           # erros da aplicação, cópias automáticas, restaurações
docker compose logs banco            # banco
```

Pela tela: o **Painel** mostra a atividade recente; cada demonstrativo tem o histórico completo
de alterações; cada empresa mostra o histórico do cadastro e de seus demonstrativos.

## 6. Usuários e senhas

- Papéis: **admin** (tudo, inclusive usuários, Modelo BNB e cópias), **contador** (cadastra e
  preenche), **revisor** (aprova textos, modelos e demonstrativos; não edita).
- Senha esquecida de um usuário: o administrador define uma nova em **Usuários**. Depois de 5 erros
  seguidos o login fica bloqueado por 15 minutos (reiniciar a API libera).
- Usuário que saiu da empresa: desative (não apague), para manter o histórico.

### 6.1 "E-mail ou senha incorretos" e o administrador

O `DRP_ADMIN_EMAIL`/`DRP_ADMIN_SENHA` do `.env` só **cria** o administrador na primeira subida, se
o e-mail ainda não existir. Mudar a senha no `.env` depois **não** muda a senha gravada no banco
(de propósito: o banco não é sobrescrito a cada reinício). A tela sempre diz só "E-mail ou senha
incorretos"; o motivo real fica no log da API:

```bash
docker compose logs api | grep -i "login\|admin"
```

Mensagens possíveis: "e-mail não cadastrado", "senha não confere", "usuário inativo",
"DRP_ADMIN_SENHA não é a senha gravada", "Não há administrador ativo".

Diagnóstico e correção, sem apagar nada e sem desligar o login (a senha é digitada sem aparecer e
gravada só como hash Argon2):

```bash
docker compose exec api python -m scripts.admin diagnostico            # usuários, .env lido, testa uma senha
docker compose exec api python -m scripts.admin senha voce@seudominio.com.br    # redefine e reativa
docker compose exec api python -m scripts.admin criar voce@seudominio.com.br "Seu Nome"   # novo administrador
```

Sem Docker, rode os mesmos comandos na pasta `backend` com `python -m scripts.admin ...`.

Cuidados com o `.env`: senha com `$` deve ficar entre aspas simples (`DRP_ADMIN_SENHA='abc$123456'`),
senão o Docker troca o `$...` por outro valor; senha com menos de 10 caracteres não cria o administrador.

## 7. Chave da IA

Para trocar a chave (por vazamento ou rotina): crie uma nova em console.anthropic.com > API Keys,
apague a antiga lá, coloque a nova em `ANTHROPIC_API_KEY` no `.env` e rode `docker compose up -d`.
A chave nunca vai para o banco, para os documentos, para as cópias de segurança nem para o
repositório. O consumo fica registrado por demonstrativo (tokens) e o total aparece no Painel.

## 8. Tabela CNAE

O IBGE atualiza a CNAE de tempos em tempos. Em **Tabela CNAE > Atualizar**, envie o arquivo
oficial (JSON da API de serviços do IBGE ou planilha de subclasses), confira a prévia (quantas
entram, mudam e saem) e confirme com o motivo. Códigos que saem ficam inativos (nada é apagado),
e cada atualização fica registrada. Origem da tabela atual: `backend/dados/cnae/FONTE.md`.

## 9. Modelo do BNB

O conteúdo institucional (títulos, declaração, rodapés, fórmulas) é conferido em toda emissão
contra a referência guardada. Se o BNB publicar um modelo novo, ou se for preciso mudar algo no
modelo, a emissão é bloqueada até o administrador autorizar em **Modelo BNB**, com motivo. Para
trocar o modelo, gere o novo modelo mestre com `python -m scripts.preparar_modelo arquivo.xls`
(veja `docs/arquitetura.md`) e rode os testes de fidelidade antes de usar.

## 10. Testes

Rode antes de colocar uma versão nova em uso:

```bash
cd backend
python -m pytest -q                                          # todos os testes (SQLite)
DRP_TESTE_DATABASE_URL=postgresql+psycopg://usuario@host/banco_teste python -m pytest -q   # no PostgreSQL
ORIGINAL_BNB_XLS=/caminho/original.xls python -m pytest -q   # inclui a comparação com a planilha original
cd ../frontend && npm run build && npm run test:e2e          # navegador, ponta a ponta
```

O teste `tests/test_integracao_completa.py` percorre todos os módulos (cadastro, CNAE,
justificativas, IA simulada, cenários, prévia, emissão conferida, retificadora, painel,
histórico, cópia, alteração e restauração) e confere que tudo volta, inclusive o SHA-256 dos
arquivos.

## 11. Problemas comuns

| Sintoma | Causa provável | O que fazer |
| --- | --- | --- |
| Tela não abre | Contêiner parado | `docker compose ps`; `docker compose up -d`; ver `logs api` |
| `/saude` sem `modelo_presente` | Arquivo do modelo ausente | Reinstale a pasta `backend/modelos_bnb` |
| Emissão falha com "conferência" | Arquivo exportado não bateu com o esperado | Veja o detalhe na Revisão; nada é entregue com erro. Rode os testes |
| Emissão bloqueada por "conteúdo institucional" | Modelo alterado sem autorização | Menu Modelo BNB: veja as diferenças; autorize só se a mudança for correta |
| "E-mail ou senha incorretos" | Senha do `.env` trocada depois da 1ª subida, e-mail diferente, usuário inativo | Seção 6.1 |
| Botão de IA não aparece | Falta `ANTHROPIC_API_KEY` | Seção 7 |
| Restauração recusada por versão | Cópia de outra versão do banco | Seção 2 |
| Disco cheio | Cópias acumuladas | Baixe as antigas para fora e apague-as do volume; reduza `DRP_BACKUP_RETENCAO` |
| PDF com fonte diferente | Trebuchet MS ausente | `fontes/LEIA-ME.md` |

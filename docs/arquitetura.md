# Arquitetura técnica

Sistema Inteligente de Demonstrativo de Receitas Projetadas, versão 1.0.0.

## Visão geral

```
Navegador (React)  --HTTPS/JSON-->  API FastAPI  -->  PostgreSQL 16
                                       |-- openpyxl + LibreOffice (Excel/PDF a partir do modelo BNB)
                                       |-- API Claude (rascunhos de texto, opcional)
                                       '-- pasta de documentos emitidos (volume)
```

Um único contêiner serve as telas (em `/app`) e a API. Nenhum cálculo financeiro é feito no
navegador: todo total exibido vem do servidor.

## Módulos (backend/app)

| Pasta | Módulo | Responsabilidade |
| --- | --- | --- |
| `demonstrativo/` | 1. Gerador do Demonstrativo | Ciclo rascunho → aprovado → emitido → retificadora; pendências; integração dos outros módulos |
| `biblioteca/`, `cnae/`, `justificativas/` | 2. Biblioteca por CNAE | Tabela CNAE 2.3, busca, modelos de texto versionados e aprovados por nível, questionários de dados reais por campo e conferência contra invenção |
| `calculo/` | 3. Projetor de 12 meses | Motor decimal (`motor.py`), métodos de projeção com memória de cálculo (`projecao.py`), cenários, indicadores e capacidade (`cenarios.py`) |
| `excel/` | 4. Gerador Excel/PDF | Mapa de células, preenchimento do modelo mestre, regra de impressão da macro, dupla checagem, PDF; `institucional.py` confere o conteúdo institucional (impressão digital do modelo + comparação célula a célula de cada documento contra `institucional_<versão>.json`); `conferencia.py` reabre cada arquivo exportado (.xlsx, PDF via pypdf, .xls) e confere cálculos, valores, campos, formatação e impressão antes da entrega |
| `ia/` | Textos com IA | Pacote sem dados pessoais, chamada à API Claude, filtro de saída |
| `validacao/` | Validações | CNPJ/CPF, regras do demonstrativo, capacidade das caixas de texto, lacunas |
| `core/` | Base | Senhas (Argon2), JWT, limite de tentativas, histórico automático |
| `painel.py` | Painel e histórico por empresa | Contagens e somas lidas do banco (empresas, demonstrativos por situação, documentos e conferência, receita projetada das versões atuais, emissões por mês, métodos, cenários, níveis e origem dos textos, IA, CNAEs, atividade recente); histórico dos demonstrativos de cada empresa com versões e documentos |
| `backup.py` | Cópias de segurança | Pacote .zip portátil (todas as tabelas em JSON + arquivos emitidos + manifesto com SHA-256), conferência, envio, restauração numa transação com cópia automática antes, ajuste das sequências no PostgreSQL, cópia automática programada e retenção |
| `api/` | Rotas HTTP | Cadastros, demonstrativos, projeção, biblioteca, IA, usuários, painel e cópias (`sistema.py`) |

## Como os módulos se integram

- **CNAE** da empresa ou do demonstrativo escolhe os modelos da biblioteca, os perfis de
  sazonalidade do projetor e os dados enviados à IA.
- **Projetor** grava receitas, cenário e memória de cálculo na versão; ajuste manual vira memória "informado pelo usuário". Cenários partem dos produtos da versão; só o cenário que fecha com os produtos vai para os meses. Capacidade e coerência da curva entram nas pendências do demonstrativo.
- **Textos** vêm de digitação, biblioteca ou IA (campo `origem`); todos precisam de aprovação, e
  texto com lacuna `[preencher: ...]` não aprova.
- **Pendências** (`validacao/demonstrativo.py`) juntam tudo: campos obrigatórios, totais
  (diferença exige motivo), textos aprovados, lacunas, limites do modelo. Sem erro pendente, aprova;
  aprovado grava o hash do conteúdo; emissão confere o hash e gera os arquivos com SHA-256.

## Banco de dados

Migrações Alembic em `backend/alembic/versions` (0001 esquema, 0002 biblioteca CNAE, 0003 CNAEs da empresa e atualizações da tabela, 0004 justificativas, 0005 projetor e cenários, 0006 composição e autorização do modelo, 0007 conferência dos arquivos, 0008 ajuste de `autorizacao_modelo.autorizado_em`). Tabelas principais:

- Cadastros: `usuario`, `profissional`, `empresa` (com nome fantasia, observações, situação), `representante`,
  `empresa_cnae` (um CNAE principal, ordem 0, e até 99 secundários; código ligado por chave estrangeira à tabela oficial).
- Demonstrativo: `demonstrativo`, `demonstrativo_versao`, `item_produto`, `receita_mensal`, `texto_secao`
  (com o nível do texto), `informacao_secao` (dados reais informados por campo de justificativa), `documento_gerado` (com `composicao`: de onde veio cada parte do documento, e `conferencia`: verificações feitas reabrindo o arquivo), `autorizacao_modelo` (mudanças no conteúdo institucional autorizadas por administrador).
- Projetor: `cenario_projecao` (com o cenário aplicado), `memoria_calculo`, `sazonalidade_cnae`, `premissa_cenario` (premissas dos cenários conservador/realista/otimista por versão) e `item_produto.capacidade_mensal`.
- Biblioteca: `cnae_subclasse` (hierarquia seção > divisão > grupo > classe > subclasse, atividades e notas
  do IBGE quando importadas, situação ativa/desativada), `cnae_atualizacao` (cada carga: origem, arquivo,
  SHA-256, modo, contagens e o detalhe do que mudou), `modelo_justificativa`.
- Auditoria: `historico_alteracao` (somente inserção, campo a campo, sem senha), `uso_ia` (pacote enviado,
  resposta, nível e conferência de números sem fonte).
- Modelo: `modelo_bnb`.

Valores monetários: `NUMERIC(15,2)` e `Decimal` no Python (float é recusado). Arredondamento meio
centavo para cima; o mês 12 fecha o total.

## Fidelidade ao modelo do BNB

Modelo mestre `.xlsx` convertido do original de 02/08/2021, mapa de células versionado em JSON e
assinatura estrutural do original (estilos, mesclagens, larguras, alturas, impressão, proteção) sem
dados de cliente. O gerador só escreve em células desbloqueadas, aplica a regra da macro `Impr_Dem`,
recalcula no LibreOffice e compara com o motor (diverge, não emite). Teste visual: o PDF gerado é
idêntico pixel a pixel ao original impresso pela mesma regra.

## Segurança

- Senhas Argon2 (mínimo 10 caracteres), sessão JWT (60 min); usuário desativado perde o acesso na hora.
- Papéis: `admin` (tudo), `contador` (preenche e emite), `revisor` (aprova, não edita).
  Sazonalidade e modelos da biblioteca só são aprovados por admin ou revisor.
- 5 senhas erradas em 15 minutos bloqueiam o login daquele e-mail/IP por 15 minutos.
- A API recusa subir com o segredo JWT de exemplo fora do SQLite de desenvolvimento.
- Cabeçalhos: `nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: no-referrer`, `no-store` nas rotas com dados.
- Porta publicada só em `127.0.0.1`; para acesso em rede, ponha um proxy HTTPS (Caddy, Nginx) na frente.
- IA: lista fechada de campos, sem razão social/CNPJ/CPF/representantes, filtro na ida e na volta, registro do pacote.
- Planilhas com dados de clientes ficam fora do repositório (`.gitignore`).

## Testes

| Tipo | Onde | O que cobre |
| --- | --- | --- |
| Integração completa | `test_integracao_completa.py` | Todos os módulos em sequência pela API, com 3 papéis: cadastro e CNAE, biblioteca, IA simulada, cenários e capacidade, prévia, aprovação, emissão conferida, retificadora, painel, histórico da empresa, cópia, alterações, restauração (estado e SHA-256 dos arquivos de volta) e desfazer a restauração; pacotes adulterados ou com caminho perigoso recusados; versão de banco diferente recusada; retenção das automáticas |
| Arquivos exportados | `test_arquivos_etapa5.py` | Reabertura e conferência de .xlsx, PDF e .xls (original e retificadora, 6 itens e 5 representantes), Excel editável com fórmulas vivas, arquivo adulterado reprovado, prévia, downloads e pacote .zip |
| Gerador integrado | `test_gerador_etapa4.py`, `scripts/comparar_original.py` | Conteúdo institucional preservado (original e retificadora), modelo alterado bloqueia até autorização, composição com cenário e nível dos textos; comparação visual com a planilha do BNB |
| Matemáticos | `test_projetor_etapa3.py` | Exemplos calculados à mão e propriedades em 3.000+ projeções aleatórias com semente fixa (total ao centavo, sem negativos, acumulado, semestres, capacidade) |
| Unidade e API | `backend/tests` (pytest) | Motor, projeção, validações, gerador, ciclo completo, biblioteca, IA (cliente falso), segurança |
| Fidelidade | `test_conversao_original.py`, `test_fidelidade_visual.py` | Comparação com a planilha original (exige `ORIGINAL_BNB_XLS`) |
| PostgreSQL | `DRP_TESTE_DATABASE_URL=...` | Os mesmos testes de API no PostgreSQL |
| Ponta a ponta | `frontend/e2e` (Playwright) | Do cadastro ao PDF emitido, biblioteca, projetor, IA simulada, histórico, usuários, painel, histórico da empresa, cópia e restauração pela tela |

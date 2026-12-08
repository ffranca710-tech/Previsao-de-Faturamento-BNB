# Sistema Inteligente de Demonstrativo de Receitas Projetadas

Gera o "Demonstrativo de Receitas Projetadas para Empresas em Implantação" no modelo
oficial do Banco do Nordeste (versão 02/08/2021), com cálculos auditáveis, histórico de
alterações e exportação Excel e PDF.

Documentação:
- **Manual de instalação:** `docs/manual-de-instalacao.md`
- **Manual de uso:** `docs/manual-de-uso.md`
- **Manual de manutenção:** `docs/manual-de-manutencao.md`
- **Arquitetura técnica:** `docs/arquitetura.md`
- **Diagnóstico e plano aprovados:** `docs/diagnostico.md`
- **Histórico de versões:** `CHANGELOG.md`

## Situação

| Etapa | Conteúdo | Situação |
| --- | --- | --- |
| 0 | Fundação: API, banco com migrações, login, papéis, histórico de alterações | Concluída |
| 1 | Modelo mestre .xlsx, mapa de células, motor de cálculo, validadores; banco de empresas com CNAEs principal e secundários, categorias e atualização da tabela CNAE pelo IBGE | Concluída (complemento na v1.1.0) |
| 2 | Gerador de Excel e PDF (regra de impressão da macro, proteção, validação); composição integrada, conteúdo institucional protegido, conferência dos arquivos exportados, prévia e downloads | Concluída (complemento na v1.5.0) |
| 3 | Gerador do Demonstrativo (telas e API) | Concluída |
| 4 | Projetor de 12 meses: constante, progressiva, implantação gradual, sazonal e personalizada; cenários com premissas, indicadores, gráficos e capacidade operacional | Concluída (complemento na v1.3.0) |
| 5 | Biblioteca CNAE; justificativas com dados reais por campo, níveis sintético/técnico/completo e conferência da IA | Concluída (complemento na v1.2.0) |
| 6 | Textos com IA, com aprovação | Concluída |
| 7 | Integração e entrega (segurança, usuários, histórico na tela, Docker, backup, manuais) | Concluída (v1.0.0) |
| 8 | Painel, histórico por empresa, cópias de segurança e recuperação pela tela, teste de integração completo, manuais de instalação e manutenção | Concluída (v2.0.0) |

## Como rodar

### Com Docker (recomendado)

```bash
cp .env.exemplo .env      # edite as senhas e o segredo (e a chave da IA, se for usar)
docker compose up -d --build
# Telas em http://127.0.0.1:8000  ·  documentação da API em http://127.0.0.1:8000/docs
```

Entre com o e-mail e a senha de `DRP_ADMIN_EMAIL` e `DRP_ADMIN_SENHA` do `.env` e troque a senha
em **Usuários**. Na primeira subida a API cria as tabelas, importa a CNAE 2.3 e carrega os modelos
iniciais da biblioteca (como rascunho).

Para acesso por outros computadores, publique por um proxy HTTPS (Caddy ou Nginx) na frente da
porta 8000; a porta fica presa a `127.0.0.1` de propósito.

### Cópia de segurança

Pela tela: menu **Cópias de segurança** (administrador), com cópia automática diária. Pelo servidor:

```bash
./scripts/backup.sh                    # banco + documentos emitidos em ./backups, com SHA-256
./scripts/restaurar.sh backups/banco-AAAAMMDD-HHMMSS.dump backups/documentos-AAAAMMDD-HHMMSS.tar.gz
```

### Sem Docker (desenvolvimento)

Requer Python 3.12+ e LibreOffice (`soffice` no PATH).

```bash
cd frontend && npm ci && npm run build && cd ..   # telas, servidas pela API em /app
cd backend
pip install -r requirements-dev.txt
alembic upgrade head                 # cria o banco SQLite local drp.db
DRP_ADMIN_EMAIL=voce@exemplo.com.br DRP_ADMIN_SENHA=senha-com-10+ uvicorn app.main:app --reload
```

## Testes

```bash
cd backend
python -m pytest -q
# Inclui a comparação com a planilha original do BNB (que tem dados de cliente e fica fora do repositório):
ORIGINAL_BNB_XLS=/caminho/demonstrativo_de_receitas_projetadas.xls python -m pytest -q
# Mesmos testes da API no PostgreSQL:
DRP_TESTE_DATABASE_URL=postgresql+psycopg://usuario@host/banco_teste python -m pytest -q tests/test_api.py
```

Teste de ponta a ponta no navegador (cadastro, preenchimento, aprovação e emissão):

```bash
cd frontend && npm run build && npx playwright install chromium && npm run test:e2e
```

## Como usar

1. **Empresas e profissionais:** cadastre a empresa (CNPJ/CPF validados, até 5 representantes) e o profissional habilitado.
   Ali também ficam os **perfis de sazonalidade por CNAE** (veja abaixo).
2. **Novo demonstrativo:** escolha a empresa e o profissional.
3. Preencha as etapas: identificação, produtos (até 6), receitas dos 12 meses (com o projetor),
   textos (cada um precisa ser aprovado).
4. **Revisão:** veja as pendências e a prévia do PDF, aprove e emita (.xlsx, PDF, .xls).
5. Depois de emitido, nada é alterado: para corrigir, crie uma **retificadora** (nova versão; a original fica guardada).

Todo total exibido nas telas é calculado pelo servidor.

## Projetor de 12 meses (Etapa 4)

Na etapa de receitas, simule um ou mais métodos, compare até 4 lado a lado e aplique o escolhido.
Todos repartem o **total anual** (por padrão, o total dos produtos) por pesos mensais:

    receita_m  = arredondar(total × peso_m / Σ pesos)   meses 1 a 11, meio centavo para cima
    receita_12 = total − Σ meses 1 a 11                 fecha o total ao centavo

| Método | Peso do mês m | Uso típico |
| --- | --- | --- |
| Uniforme | 1 | Receita estável |
| Rampa | sobe em linha reta de p% (mês 1) a 100% (mês n) e fica em 100% | Empresa em implantação |
| Crescimento | (1 + taxa)^(m−1) | Expansão gradual, taxa de −50% a 100% ao mês |
| Sazonal | fator do perfil aprovado | Comércio e serviços com meses fortes e fracos |
| Manual | valor digitado | Quando o cliente já tem os números |

Cada mês gera uma linha de **memória de cálculo** (fórmula, entradas e resultado), gravada com o
demonstrativo e copiada para a retificadora. Ajustar um mês à mão troca a memória por "Informado
pelo usuário". Aplicar só é possível em rascunho e entra no histórico de alterações.

**Sazonalidade:** o sistema não inventa fatores. Um perfil é cadastrado com CNAE, 12 fatores
(1,00 = mês médio) e a **fonte** dos números, e só pode ser usado depois de aprovado por um
admin ou revisor. Alterar um perfil desfaz a aprovação.

API do projetor: `POST /calculo/projetar` (simula, sem gravar), `POST /demonstrativos/{id}/projecao` (aplica),
`GET /demonstrativos/{id}/projecao` (consulta), `GET/POST/PUT /sazonalidades`, `POST /sazonalidades/{id}/aprovar`.

## Biblioteca de justificativas por CNAE (Etapa 5)

**Tabela oficial:** as 1.332 subclasses da CNAE 2.3 são importadas na primeira subida da API,
com conferência de SHA-256 e da hierarquia. Origem e conferências: `backend/dados/cnae/FONTE.md`.
O CNAE da empresa, do demonstrativo e dos perfis de sazonalidade só é aceito se existir na tabela.
A busca aceita código (`4781`, `8690-9/01`) ou palavras do dia a dia (`salão de beleza`, `loja de roupas`).

**Modelos de texto:** cada modelo vale para uma seção do demonstrativo e para um nível da CNAE:
subclasse, classe, divisão ou todas as atividades. No demonstrativo aparecem só os **aprovados**,
do mais específico ao mais geral. Para não inventar informação, um modelo só usa:
- campos do cadastro: `{{empresa}}`, `{{municipio_uf}}`, `{{atividade}}`, `{{cnae}}`, `{{cnae_descricao}}`;
- lacunas `[preencher: ...]` para fatos do cliente. Texto com lacuna **não pode ser aprovado** e
  vira pendência que bloqueia a aprovação do demonstrativo.

Alterar um modelo cria nova versão em rascunho (a anterior fica no histórico). Aprovar e arquivar
é papel de admin ou revisor. O sistema vem com 15 modelos iniciais (5 gerais e 10 para as divisões
01, 47, 56, 86 e 96), carregados como rascunho para revisão antes do uso.

API: `GET /cnae?q=`, `GET /cnae/{codigo}`, `GET /cnae/tabela`, `GET/POST/PUT /modelos`,
`POST /modelos/{id}/aprovar|arquivar`, `GET /demonstrativos/{id}/modelos?secao=`,
`POST /demonstrativos/{id}/textos/{secao}/usar-modelo/{modelo}`.

## Textos com IA (Etapa 6)

Em cada seção de texto, **Gerar rascunho com IA** pede à API Claude (modelo `claude-opus-5-5`,
configurável em `DRP_IA_MODELO`) um rascunho a partir dos dados do demonstrativo. Regras:

- **Só rascunho:** o texto entra como "Sugerido", com origem "IA", e precisa ser revisado e aprovado.
- **Sem dados pessoais:** o envio é montado com uma lista fechada de campos (atividade, CNAE,
  município-UF, produtos, totais, receitas mensais, projeção, texto atual da seção e até 2 modelos
  aprovados da biblioteca). Razão social, CNPJ/CPF e representantes **não** são enviados, e textos
  livres passam por um filtro que remove documentos, e-mails e telefones. A resposta passa pelo mesmo filtro.
- **Sem fatos inventados:** a instrução manda usar só o pacote e deixar `[preencher: ...]` no que faltar.
  A resposta é estruturada (texto, fatos usados, lacunas) e a tela mostra o que a IA usou.
- **Auditoria:** cada geração grava em `uso_ia` o pacote exato enviado, a resposta, o modelo, os
  tokens e o usuário; a tela mostra esse registro. Recusas e erros da API não gravam nada.
- **Ligar:** defina `ANTHROPIC_API_KEY` no `.env` (chave criada em console.anthropic.com). Sem a chave,
  o botão não aparece e a API responde 503. `DRP_IA_SIMULADA=1` liga um simulador local, sem internet,
  usado só no teste de tela (o texto sai marcado "(SIMULAÇÃO)").

API: `GET /ia/status`, `POST /demonstrativos/{id}/textos/{secao}/gerar-ia` (corpo opcional
`{"instrucoes": "..."}`), `GET /demonstrativos/{id}/uso-ia`.

## Fidelidade ao modelo do BNB

- `backend/modelos_bnb/modelo_bnb_2021-08-02.xlsx` é o modelo mestre, gerado por
  `python -m scripts.preparar_modelo original.xls`. O SHA-256 fica ao lado.
- `backend/app/excel/mapa_celulas_2021-08-02.json` liga cada campo do sistema à sua célula e
  documenta as correções aplicadas e o que foi removido na conversão.
- `assinatura_original_2021-08-02.json` guarda estilos, fórmulas, mesclagens, dimensões e
  impressão do original, sem dados de cliente. O teste `test_modelo_mestre.py` exige que o
  modelo mestre seja idêntico a ela, exceto pelas 3 correções aprovadas.
- Todo cálculo passa por `app/calculo/motor.py` (Decimal, arredondamento meio para cima) e é
  conferido contra o LibreOffice recalculando o arquivo (`test_recalculo.py`).

## Gerar um demonstrativo (Etapa 2)

```python
from app.excel.gerador import gerar
resultado = gerar(dados, Path("saidas"), formatos=("xlsx", "pdf", "xls"))
```

`gerar` valida (erros bloqueiam), preenche o modelo, recalcula no LibreOffice, confere os
totais com o motor ao centavo, oculta as linhas como a macro `Impr_Dem` e devolve cada
arquivo com SHA-256. Exemplo completo: `python -m scripts.demonstrar_etapa2 saidas`.

O teste `test_fidelidade_visual.py` gera o PDF com os dados do exemplo do BNB e exige que ele
seja idêntico, pixel a pixel, ao PDF da planilha original impressa pela regra da macro.

Para o PDF sair com a fonte do modelo, instale a Trebuchet MS no servidor. Sem ela o
LibreOffice usa uma fonte substituta e as quebras de linha podem mudar.

## Segurança

- Senhas com Argon2, sessão JWT de 60 minutos, papéis `admin`, `contador`, `revisor`.
- Histórico de alterações somente inserção, sem senhas, com usuário, data/hora e motivo.
- CPF e CNPJ são dados pessoais (LGPD): planilhas preenchidas nunca entram no repositório.
- A API escuta só em 127.0.0.1 no Docker Compose.

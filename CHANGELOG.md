# Histórico de versões

## 0.3.0 · 07/12/2026 · Etapa 3
- API do demonstrativo: rascunho, conteúdo, profissional, aprovação de textos, aprovação,
  reabertura, emissão com registro dos documentos, retificadora (nova versão) e prévia do PDF.
- Aprovação grava o hash do conteúdo; a emissão recusa se os dados mudaram depois.
- Telas React em 5 etapas, com prévia do PDF e download; servidas pela API em /app.
- Dockerfile único (telas + API + LibreOffice) e volume para os documentos emitidos.
- Teste de ponta a ponta no navegador (Playwright).

## 0.2.0 · 07/12/2026 · Etapa 2
- Gerador de .xlsx, PDF e .xls com SHA-256 por arquivo.
- Regra de impressão da macro Impr_Dem: oculta linhas com indicador 0 (15 a 90) e sempre 46 a 53.
- Dupla checagem obrigatória: o arquivo não sai se o recálculo divergir do motor.
- Validação antes da emissão: campos obrigatórios, CNPJ/CPF, limites do modelo, totais
  (bloqueio sem motivo registrado), justificativa da retificadora, avisos de texto cortado.
- Teste visual: PDF gerado idêntico pixel a pixel ao original impresso pela regra da macro.

## 0.1.0 · 07/12/2026 · Etapas 0 e 1
- API FastAPI com login (Argon2 + JWT), papéis e cadastro de usuários, profissionais e empresas.
- Esquema completo do banco (19 tabelas) com migração Alembic testada em SQLite e PostgreSQL 16.
- Histórico de alterações automático, campo a campo, somente inserção.
- Modelo mestre do BNB 02/08/2021 em .xlsx, mapa de células versionado e assinatura do original.
- Motor de cálculo decimal e validadores de CNPJ, CPF e data.
- Dupla checagem motor x LibreOffice.

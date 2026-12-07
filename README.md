# Sistema Inteligente de Demonstrativo de Receitas Projetadas

Gera o "Demonstrativo de Receitas Projetadas para Empresas em Implantação" no modelo
oficial do Banco do Nordeste (versão 02/08/2021), com cálculos auditáveis, histórico de
alterações e exportação Excel e PDF.

Diagnóstico e plano aprovados: ver `docs/diagnostico.md` (link para o documento completo).

## Situação

| Etapa | Conteúdo | Situação |
| --- | --- | --- |
| 0 | Fundação: API, banco com migrações, login, papéis, histórico de alterações | Concluída |
| 1 | Modelo mestre .xlsx, mapa de células, motor de cálculo, validadores | Concluída |
| 2 | Gerador de Excel e PDF (regra de impressão da macro, proteção, validação) | Concluída |
| 3 | Gerador do Demonstrativo (telas e API) | Concluída |
| 4 | Projetor de 12 meses | Próxima |
| 5 | Biblioteca CNAE | |
| 6 | Textos com IA, com aprovação | |
| 7 | Integração e entrega | |

## Como rodar

### Com Docker (recomendado)

```bash
cp .env.exemplo .env      # edite as senhas e o segredo
docker compose up --build
# Telas em http://127.0.0.1:8000  ·  documentação da API em http://127.0.0.1:8000/docs
```

Entre com o e-mail e a senha de `DRP_ADMIN_EMAIL` e `DRP_ADMIN_SENHA` do `.env`.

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

## Como usar (Etapa 3)

1. **Empresas e profissionais:** cadastre a empresa (CNPJ/CPF validados, até 5 representantes) e o profissional habilitado.
2. **Novo demonstrativo:** escolha a empresa e o profissional.
3. Preencha as etapas: identificação, produtos (até 6), receitas dos 12 meses (com botão para
   distribuir o total igualmente), textos (cada um precisa ser aprovado).
4. **Revisão:** veja as pendências e a prévia do PDF, aprove e emita (.xlsx, PDF, .xls).
5. Depois de emitido, nada é alterado: para corrigir, crie uma **retificadora** (nova versão; a original fica guardada).

Todo total exibido nas telas é calculado pelo servidor.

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

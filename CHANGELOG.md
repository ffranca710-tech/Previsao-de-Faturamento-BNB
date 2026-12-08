# Histórico de versões

## 2.0.1 · 08/12/2026 · Login: administrador inicial e diagnóstico
- Causa do "E-mail ou senha incorretos" na primeira instalação: o administrador do `.env` só é criado
  na primeira subida; trocar `DRP_ADMIN_SENHA` depois não muda a senha gravada. Sem Docker, o `.env`
  da raiz nem era lido quando a API era iniciada de dentro de `backend/` (nenhum administrador criado).
- `scripts/admin.py`: diagnóstico (usuários, `.env` lido, teste de senha), redefinir senha e criar
  administrador, com senha digitada sem eco e gravada só como hash Argon2; registro no histórico.
- Na subida, avisos no log quando a senha do `.env` não confere com o banco, quando não há
  administrador ativo, quando falta e-mail ou senha, ou a senha é curta (antes derrubava a API).
- Login recusado registra o motivo real só no log (e-mail não cadastrado, senha não confere,
  usuário inativo); e-mail aceita espaços e maiúsculas; `.env` da raiz lido também sem Docker;
  `\r` de `.env` salvo no Windows removido. Nenhuma mudança no banco.

## 2.0.0 · 08/12/2026 · Etapa 6: painel, histórico, cópias de segurança e finalização
- Painel (nova tela inicial): empresas, demonstrativos por situação, emitidos e retificadoras, documentos
  e conferência, receita projetada (versões atuais; emitidos e todos), média e maior, receita por mês e
  emissões por mês, métodos, cenários, origem e nível das justificativas, uso da IA, CNAEs mais
  frequentes, últimas emissões e atividade recente. `GET /painel`.
- Histórico por empresa: demonstrativos, versões (original e retificadoras), receita, autor, número de
  alterações e arquivos de cada versão para baixar. `GET /empresas/{id}/demonstrativos`; quadro na tela Empresas.
- Cópias de segurança pelo sistema (administrador): fazer, listar, baixar, conferir, enviar e restaurar
  (confirmação RESTAURAR e motivo; cópia automática antes; uma transação; documentos repostos; registro
  no histórico). Cópia automática programada (`DRP_BACKUP_AUTOMATICO_HORAS`, `DRP_BACKUP_RETENCAO`) e
  volume `backups` no Docker. Os scripts `backup.sh`/`restaurar.sh` continuam.
- Teste de integração de todos os módulos (`test_integracao_completa.py`) em SQLite e PostgreSQL; e2e
  ampliado. Correção achada nos testes: migração 0008 (`autorizacao_modelo.autorizado_em` obrigatório,
  como no modelo de dados).
- Manuais de instalação e de manutenção; manual de uso atualizado. Versão 2.0.0 (`app/versao.py`).

## 1.5.0 · 08/12/2026 · Etapa 5 complementada: arquivos Excel e PDF
- Conferência dos arquivos exportados: cada .xlsx, PDF e .xls é reaberto do disco e conferido
  (fórmulas, campos, valores, formatação, mesclagens, área e configuração de impressão, proteção,
  linhas ocultas, recálculo ao centavo; PDF com 1 página A4, fontes incorporadas e texto de cada campo
  e valor). Falhou, não é entregue. Resultado gravado em cada documento e mostrado na tela.
- Prévia antes da emissão: Excel, PDF e imagem da página, já conferidos, sem registrar emissão.
- Downloads: arquivos de todas as versões com tamanho e conferência; pacote .zip por versão com
  composição, conferência e LEIA-ME com SHA-256.
- Metadados dos arquivos não herdam mais o autor do arquivo de origem do modelo.
- Migração 0007; dependência nova pypdf. 7 testes novos; e2e cobre prévia, conferência e pacote.

## 1.4.1 · 08/12/2026 · Data do demonstrativo em dia/mês/ano
- K11 (data do demonstrativo) passa a ser impressa como dia/mês/ano (08/12/2026); no modelo do BNB
  saía mês/dia/ano (12/8/2026). Mudança de formato autorizada por Fernando França em 08/12/2026,
  registrada em `formatos_autorizados` do mapa de células e mostrada no menu Modelo BNB.
  A data por extenso do local/data (J76) não mudou.

## 1.4.0 · 08/12/2026 · Etapa 4 complementada: gerador integrado do demonstrativo
- Composição do documento: cada parte do documento do BNB ligada à sua origem (cadastro, CNAE,
  produtos, método e cenário da projeção com premissas, justificativas com origem, nível e
  aprovação). Mostrada na revisão, gravada em cada emissão e nas propriedades do .xlsx/PDF.
- Conteúdo institucional protegido: impressão digital do modelo e comparação célula a célula de cada
  documento gerado (original e retificadora); modelo alterado bloqueia a geração até autorização de
  administrador, com motivo e lista de diferenças (tela Modelo BNB, tabela `autorizacao_modelo`).
- Comparação com a planilha original (`scripts/comparar_original.py`): em branco e preenchido com os
  mesmos dados, 0 pixel diferente; célula a célula, só as 3 correções aprovadas (coluna B).
- Migração 0006. 7 testes novos; e2e cobre composição e tela Modelo BNB.

## 1.3.0 · 07/12/2026 · Etapa 3 complementada: projetor financeiro de 12 meses
- Métodos com os nomes pedidos: constante, progressiva, implantação gradual, sazonal e
  **personalizada** (nova: participação de cada mês em % ou pesos). Os códigos antigos continuam aceitos.
- Cenários conservador, realista e otimista por demonstrativo, com premissas configuráveis
  (variação de quantidade, variação de preço, método próprio e justificativa), gravadas com histórico
  e copiadas para a retificadora. Só o cenário que fecha com os produtos vai para os meses.
- Receitas mensais, acumuladas, média mensal e anual, e indicadores (maior/menor mês, amplitude,
  semestres, mês de 50%, variação 1→12, desvio padrão e coeficiente de variação), com memória de cálculo.
- Gráficos em SVG: barras mensais, acumulado e comparação de cenários; tabela de dados sempre ao lado.
- Capacidade mensal opcional por produto: utilização mês a mês; acima de 100% vira erro de aprovação.
  Coerência da curva: meses sem receita e mês acima de 3× a média viram aviso.
- Migração 0005. 55 testes novos (exemplos à mão e propriedades em casos aleatórios); e2e cobre cenários.

## 1.2.0 · 07/12/2026 · Etapa 2 complementada: justificativas por CNAE
- Questionário de dados reais para cada campo (canais de venda; clientes e mercado; experiência;
  origem e disponibilidade dos recursos; e premissas da receita), gravado por versão do
  demonstrativo, com histórico e cópia para a retificadora. É a única fonte de fatos do cliente.
- Níveis de texto sintético, técnico e completo na IA (instrução e limite de caracteres por nível)
  e na biblioteca (cada modelo tem nível; sugestões filtradas pelo nível escolhido).
- Modelos da biblioteca podem usar os dados informados ({{canais}}, {{publico}}, {{anos_atividade}},
  {{valor_recursos_proprios}}...); campo sem dado vira lacuna. 12 modelos gerais novos (4 campos x 3 níveis).
- IA: regra explícita de não deduzir clientes, contratos, experiência ou recursos; recebe os CNAEs
  secundários do cadastro; conferência automática de números sem fonte, mostrada antes da aprovação
  e gravada no registro de uso.
- Script de exemplos reais com a API (`scripts/exemplos_justificativas.py`).
- Migração 0004. 19 testes novos; teste de ponta a ponta cobre dados da seção, nível e modelo.

## 1.1.0 · 07/12/2026 · Etapa 1 complementada: empresas e biblioteca CNAE
- CNAE principal e até 99 secundários por empresa (tabela `empresa_cnae`, chave estrangeira para a
  tabela oficial), com validação: principal antes de secundário, sem repetição, só código oficial,
  código desativado só pode ser mantido.
- Empresa ganhou nome fantasia, observações e situação; edição exige motivo; histórico do
  cadastro (empresa, CNAEs e representantes) na tela; representante sem mudança não é recriado.
- Pesquisa de empresas por nome, documento e CNAE (principal ou secundário).
- Tabela CNAE: categorias oficiais (seção, divisão, grupo, classe), filtros por seção e divisão,
  pesquisa por atividade econômica (lista de atividades do IBGE), detalhe com notas explicativas.
- Atualização da base CNAE pelo arquivo oficial do IBGE (JSON da API ou planilha Estrutura
  Detalhada), com prévia, modo completo/parcial, desativação sem apagar e registro de cada carga.
- Tela nova "Empresas" e "Tabela CNAE"; cadastro de profissionais e sazonalidade em tela própria.
- Migração 0003. 200 testes (35 novos), também no PostgreSQL, e teste de ponta a ponta nas telas.

## 1.0.1 · 07/12/2026 · Formato brasileiro dos valores
- PDF gerado sempre com ponto no milhar e vírgula nos centavos (269.604,00), qualquer que seja o
  idioma do servidor: o LibreOffice roda com perfil fixo em pt-BR (`app/excel/libreoffice.py`).
- O .xlsx mantém o formato do modelo (#,##0.00), que o Excel brasileiro já mostra como 1.234,56.
- Valores entram na planilha sempre como número, nunca como texto dependente do idioma.
- Memória de cálculo, avisos de divergência e histórico na tela também no padrão brasileiro.

## 1.0.0 · 07/12/2026 · Etapa 7 (entrega)
- Histórico de alterações do demonstrativo na tela (inclui linhas removidas, usuário e motivo).
- Gestão de usuários pelo administrador (criar, mudar perfil, desativar) e troca da própria senha.
- Segurança: bloqueio após 5 senhas erradas em 15 min, cabeçalhos de segurança, recusa de subir
  com o segredo JWT de exemplo fora do SQLite.
- Correção: salvar produtos pela segunda vez falhava por conflito de ordem (itens antigos agora são
  apagados antes dos novos).
- Docker verificado com PostgreSQL 16 (migrações, importação da CNAE, telas, API); `.dockerignore`.
- Scripts de backup e restauração do banco e dos documentos, testados.
- Manual de uso e documentação de arquitetura.

## 0.6.0 · 07/12/2026 · Etapa 6
- Rascunhos de texto por IA (API Claude, claude-opus-5-5, saída estruturada e fallback em caso de recusa).
- Envio com lista fechada de campos do negócio; razão social, CNPJ/CPF e representantes nunca saem;
  filtro de documentos, e-mails e telefones na ida e na volta.
- Fatos ausentes viram lacunas [preencher: ...], que bloqueiam a aprovação; a tela mostra fatos usados e lacunas.
- Registro de uso da IA (pacote enviado, resposta, modelo, tokens, usuário) visível na tela.
- IA desligada sem ANTHROPIC_API_KEY; simulador local (DRP_IA_SIMULADA=1) só para testes.

## 0.5.0 · 07/12/2026 · Etapa 5
- Tabela CNAE-Subclasses 2.3 (1.332 subclasses) com hierarquia, importação idempotente,
  conferência de SHA-256 e origem documentada (duas transcrições independentes, 100% de concordância).
- Busca de CNAE por código ou palavras; CNAE inexistente é recusado em empresa, demonstrativo e sazonalidade.
- Biblioteca de modelos por seção e nível da CNAE (subclasse, classe, divisão, geral), com versões,
  aprovação por admin/revisor, arquivamento e histórico; 15 modelos iniciais em rascunho.
- Modelos usam só dados do cadastro e lacunas [preencher: ...]; texto com lacuna não pode ser aprovado.
- Telas: campo de CNAE com busca, modelos sugeridos em cada seção de texto e tela Biblioteca.
- Migração 0002 testada em SQLite e PostgreSQL 16.

## 0.4.0 · 07/12/2026 · Etapa 4
- Projetor de 12 meses: métodos uniforme, rampa, crescimento composto, sazonal e manual,
  todos por pesos, com o mês 12 fechando o total ao centavo.
- Memória de cálculo por mês gravada com o demonstrativo (cenário + memória), copiada na retificadora;
  ajuste manual passa a ser registrado como valor informado pelo usuário.
- Perfis de sazonalidade por CNAE com fonte obrigatória e aprovação por admin ou revisor;
  perfil não aprovado é recusado; alterar desfaz a aprovação.
- Tela de receitas: simular, comparar até 4 métodos lado a lado e aplicar.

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

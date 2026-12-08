# Manual de uso

Sistema Inteligente de Demonstrativo de Receitas Projetadas, versão 2.0.1. Gera o Demonstrativo
de Receitas Projetadas no modelo do Banco do Nordeste (versão 02/08/2021), em Excel e PDF.

## 1. Primeiro acesso

1. Abra o endereço do sistema (na instalação local: http://127.0.0.1:8000) e entre com o e-mail e
   a senha do administrador definidos na instalação.
2. Em **Usuários**, troque a senha do administrador e crie os usuários da equipe:
   - **Contador:** preenche, aplica projeções, gera textos e emite.
   - **Revisor:** aprova textos, modelos da biblioteca e perfis de sazonalidade; não edita.
   - **Administrador:** tudo, inclusive usuários, Modelo BNB e cópias de segurança.
3. Em **Biblioteca**, revise e aprove os modelos de texto iniciais que forem úteis (eles vêm como
   rascunho e só aparecem nos demonstrativos depois de aprovados).

Cinco senhas erradas seguidas bloqueiam o login por 15 minutos.

### 1.1 Painel (tela inicial)

Depois do login abre o **Painel**, com os números do sistema inteiro, lidos do banco (nada é estimado):

- **Empresas cadastradas:** ativas, inativas e quantas já têm demonstrativo.
- **Demonstrativos:** total, emitidos e retificadoras; situação de cada um (rascunho, em revisão,
  aprovado, emitido).
- **Documentos emitidos:** arquivos gerados (XLSX, PDF, XLS), versões emitidas e quantos arquivos
  passaram na conferência.
- **Receita projetada:** soma dos 12 meses da **versão atual** de cada demonstrativo (a retificadora
  substitui a original), dos emitidos e de todos; média e maior valor.
- **Gráficos:** receita projetada por mês do calendário (quando a projeção tem mês de início; sem ele,
  por mês 1 a 12 do demonstrativo) e emissões por mês nos últimos 12 meses. Passe o mouse numa barra
  para ver o valor exato.
- **Indicadores:** método de projeção, cenário aplicado, origem e nível das justificativas, arquivos
  por formato, uso da IA (rascunhos e tokens) e atividades (CNAE) mais frequentes.
- **Últimas emissões** (clique para abrir o demonstrativo) e **atividade recente** (quem fez o quê).

A lista de demonstrativos fica no menu **Demonstrativos**.

## 2. Cadastros

### 2.1 Empresas (menu Empresas)

- **Pesquisar:** por razão social, nome fantasia ou CNPJ/CPF, e por CNAE (código completo ou o
  começo dele, como 47 ou 4781). A pesquisa por CNAE acha o principal e os secundários.
- **Cadastrar:** razão social, nome fantasia, CNPJ ou CPF (validados), município e UF, CNAE
  principal, CNAEs secundários (até 99, como no cartão CNPJ), até 5 representantes com CPF,
  observações e situação (ativa/inativa). Os CNAEs são escolhidos na tabela oficial: digite o
  código (4781) ou palavras ("loja de roupas") e escolha na lista.
- **Regras:** sem CNAE principal não há secundário; o principal não se repete como secundário;
  nenhum código se repete; só códigos da tabela oficial. Um código desativado numa atualização
  da tabela continua na empresa que já o tinha (a tela avisa), mas não pode ser incluído de novo.
- **Editar:** clique em Editar, mude o que precisar e informe o **motivo**. O quadro
  **Histórico do cadastro** mostra cada inclusão, alteração e exclusão (empresa, CNAEs e
  representantes) com data, usuário, valor anterior, valor novo e motivo.
- **Demonstrativos, versões e documentos:** ao editar uma empresa aparece o histórico dos seus
  demonstrativos: cada versão (original e retificadoras) com data, atividade, receita de 12 meses,
  quem criou, quantas alterações foram registradas e os arquivos emitidos. Clique em XLSX, PDF ou XLS
  para baixar o arquivo daquela versão (o ✓ indica arquivo conferido; o SHA-256 aparece ao passar o mouse).

### 2.2 Tabela CNAE (menu Tabela CNAE)

- **Pesquisar** por código, descrição ou atividade, com filtro por seção.
- **Navegar** pelas categorias oficiais: seção > divisão > grupo > classe > subclasse.
- **Detalhe** da subclasse: hierarquia, quantas empresas usam o código e, quando a tabela vier do
  arquivo do IBGE, a lista de atividades e as notas "compreende / não compreende".
- **Atualizar a base (administrador):** envie o arquivo oficial do IBGE (o JSON de
  servicodados.ibge.gov.br/api/v2/cnae/subclasses ou a planilha "Estrutura Detalhada" de
  subclasses do CONCLA) ou use "Baixar do IBGE" se o servidor tiver internet. O sistema mostra a
  **prévia** (novas, alteradas, desativadas, empresas afetadas) e só grava depois que você
  confirma com um motivo. Modo **completa** desativa o que não vier no arquivo; modo **parcial**
  só inclui e corrige. Nada é apagado, e cada carga fica no **Registro das cargas** com o SHA-256
  do arquivo.

### 2.3 Profissionais e sazonalidade (menu Profissionais e sazonalidade)

- **Profissional habilitado:** nome, conselho (CRC, CRA, CORECON, CREA), registro e UF. O texto
  "NOME - CRC/UF REGISTRO" vai para o rodapé do demonstrativo.
- **Perfis de sazonalidade:** CNAE, 12 fatores (1,00 = mês médio) e a **fonte** dos números
  (histórico da empresa, estudo setorial). Só pode ser usado depois de aprovado por admin ou revisor.

## 3. Novo demonstrativo

Em **Demonstrativos**, escolha a empresa e o profissional e clique em **Novo demonstrativo**.
O preenchimento tem 5 etapas.

### 3.1 Identificação
Data do demonstrativo, atividade (como deve sair no documento) e CNAE da atividade. O CNAE define
os modelos de texto e os perfis de sazonalidade oferecidos.

### 3.2 Produtos e serviços
Até 6 linhas, como no modelo do banco: nome, quantidade por ano e valor unitário. **Salvar e
calcular** mostra o valor total de cada linha e o total geral, calculados pelo servidor.
A coluna **Capacidade por mês** é opcional e não sai no documento do BNB: é a quantidade máxima
que a empresa consegue vender ou produzir por mês. Com ela o sistema valida a capacidade
operacional da projeção (ver 3.3).

### 3.3 Receitas dos 12 meses (projetor)
1. Escolha o método e clique em **Simular**. Pode simular vários e comparar até 4 lado a lado
   (tabela, gráfico e indicadores):
   - **Constante:** mesmo valor todo mês.
   - **Progressiva:** cada mês rende uma porcentagem a mais que o anterior (crescimento composto).
   - **Implantação gradual:** começa em uma porcentagem de um mês normal e sobe em linha reta até
     100% no mês escolhido (empresa em implantação).
   - **Sazonal:** usa um perfil de sazonalidade aprovado do CNAE (com fonte registrada).
   - **Personalizada:** você informa a participação de cada mês (% do ano). Se não somar 100, os
     números valem como pesos relativos (ex.: 1; 1; 2 ... = o mês 3 vale o dobro do mês 1).
2. Clique em **Aplicar** no método escolhido. O total anual parte do total dos produtos; o mês 12
   absorve o arredondamento para a soma fechar ao centavo.
3. Com a projeção gravada aparecem o **gráfico mensal**, o **gráfico do acumulado** e os
   **indicadores**: receita anual, média mensal, maior e menor mês, amplitude, 1º e 2º semestre,
   mês em que se atinge metade da receita, variação do mês 1 ao 12, desvio padrão e coeficiente
   de variação. Passe o mouse nas barras ou pontos para ver o valor exato.
4. A **memória de cálculo** de cada mês e de cada indicador fica gravada e pode ser consultada.
5. Se ajustar um mês à mão, salve; a memória passa a registrar os valores como informados.
   Se a soma dos meses ficar diferente do total dos produtos, informe o motivo.

**Cenários (conservador, realista e otimista).** Logo abaixo do projetor:
1. Para cada cenário, informe a **variação de quantidade** e a **variação de preço** em % sobre os
   produtos cadastrados, o **método de distribuição** (ou "mesmo da projeção") e uma
   **justificativa**. Clique em **Gravar premissas** (fica no histórico). Os valores iniciais
   (−15%, 0% e +10% na quantidade) são só ponto de partida e aparecem marcados como "(padrão)".
2. O sistema calcula, para cada cenário: total do ano, receita de cada mês e acumulada, gráficos
   comparativos, indicadores e uso da capacidade.
3. **Usar no demonstrativo** só fica disponível para o cenário cujo total fecha com os produtos
   (normalmente o realista). Para usar outro, ajuste as quantidades/preços dos produtos.

**Validações da projeção.** O sistema confere e mostra como pendência:
- soma dos 12 meses diferente do faturamento dos produtos (erro, salvo motivo registrado);
- produto que passa da capacidade mensal em algum mês (erro: impede a aprovação). A quantidade
  do mês é estimada como quantidade anual × receita do mês ÷ receita do ano;
- meses sem receita ou mês acima de 3 vezes a média (aviso: explique no comentário).

### 3.4 Textos
São 5 quadros: comentários sobre a receita, canais de venda, clientes, experiência e origem dos
recursos. Em cada um:

1. **Dados reais desta seção:** preencha o questionário do campo (canais usados e participação de
   cada um; tipo e perfil dos clientes, área de atuação, contratos já firmados; anos de experiência,
   formação, experiência anterior, equipe; valor, origem, disponibilidade e comprovação dos recursos
   próprios) e clique em **Salvar dados desta seção**. Informe só o que é real: esses dados são a
   única fonte de fatos do cliente para a IA e para os modelos.
2. **Nível do texto:** escolha **Sintético** (1 a 2 frases), **Técnico** (linguagem de análise de
   crédito, com os números informados) ou **Completo** (todos os fatos informados, até o limite da caixa).
3. Escreva o texto de uma destas formas:
   - **Digitar** o texto;
   - **Modelos da biblioteca:** modelos aprovados do nível escolhido, do mais específico para o CNAE
     ao mais geral, já preenchidos com o cadastro e com os dados informados;
   - **Gerar rascunho com IA** no nível escolhido (se a chave da API estiver configurada).
4. Leia a **conferência**: se a IA citar um número que não está nos dados informados (um valor, um
   percentual, um ano), o sistema avisa em vermelho antes da aprovação. Pode ser uma conta feita a
   partir dos dados (ex.: 40% de R$ 104.400,00) ou algo inventado: confira e corrija.

Modelos e IA deixam lacunas como **[preencher: origem dos clientes]** onde falta um fato do cliente.
Troque cada lacuna por informação real, clique em **Salvar textos** e depois em **Aprovar texto**.
Texto com lacuna não pode ser aprovado. A IA nunca recebe razão social, CNPJ, CPF ou representantes;
o que foi enviado fica no **Registro de uso da IA**.

O contador de caracteres avisa quando o texto passa do que cabe na caixa do modelo do banco.

### 3.5 Revisão e emissão
1. Veja as pendências. Erros impedem a aprovação; avisos não.
2. **Composição do documento** mostra de onde vem cada parte do documento do BNB: tipo (Original na
   célula F7 ou Retificadora na H7), cadastro da empresa e do profissional, CNAE, representantes,
   produtos, receitas (método do projetor e cenário aplicado, com as premissas) e cada justificativa
   (origem, nível sintético/técnico/completo e quem aprovou). Essa composição fica gravada em cada
   emissão e também nas propriedades do .xlsx e do PDF (título, assunto e palavras-chave), sem
   alterar a página.
3. **Gerar prévia** monta o Excel e o PDF do jeito que vão sair, reabre os dois e confere tudo
   (ver abaixo). Aparecem a imagem da página, o botão **Abrir PDF da prévia**, o botão **Baixar
   Excel da prévia** e o resultado da conferência. A prévia pode ser gerada mesmo com pendências e
   não conta como emissão (os arquivos saem com o nome PREVIA_...).
4. **Aprovar demonstrativo** trava o conteúdo (para alterar, use **Reabrir** com o motivo).
5. **Emitir documentos** gera o .xlsx e o PDF (e o .xls, se marcado), cada um com código SHA-256.
   Antes de entregar, o sistema reabre cada arquivo e confere: fórmulas do modelo, cada campo e
   valor, formatação, bordas, mesclagens, área de impressão (A4, 1 página), proteção com só os
   campos de preenchimento editáveis, recálculo dos totais ao centavo e, no PDF, página A4, fontes
   incorporadas e o texto de cada campo e valor. Se alguma verificação falhar, o arquivo não é
   entregue. Em **Documentos emitidos** ficam os arquivos de todas as versões (original e
   retificadoras), com tamanho, resultado da conferência e **Baixar**; **Baixar pacote (.zip)** traz
   os arquivos da versão, a composição, a conferência e um LEIA-ME com os códigos SHA-256.
6. **Histórico de alterações** mostra quem mudou o quê, quando, valores antes e depois e o motivo.

### 3.6 O Excel exportado
O .xlsx é o próprio modelo do BNB preenchido: fórmulas vivas (total dos meses, valor total de cada
item, local e data, rodapés de assinatura), formatação, bordas, células mescladas e área de
impressão do original. Como no arquivo do banco, a planilha é protegida: os campos de
preenchimento podem ser editados direto no Excel e os totais recalculam; títulos, fórmulas e
declaração ficam travados. Para mudar dados de forma registrada, prefira editar no sistema e emitir
uma retificadora.

## 4. Retificadora
Depois de emitido, o demonstrativo não muda. Para corrigir, informe o motivo e clique em
**Criar retificadora**: nasce a versão seguinte, marcada como Retificadora, com o quadro de
comentários renomeado para "Justificativa para o Ajuste das Receitas" (obrigatório). A versão
original e seus arquivos continuam guardados.

### 4.1 Conteúdo institucional (menu Modelo BNB)
Títulos, declaração, observações, rótulos, fórmulas, campos de local/data e de assinatura são do
modelo do BNB e o sistema não os altera: ele só escreve nas células de preenchimento e confere, em
cada documento, célula a célula, se o resto continua igual ao modelo. O menu **Modelo BNB** mostra
esses textos, as 3 correções aprovadas no diagnóstico (coluna B, fora da área impressa), o formato
de data autorizado (K11 em dia/mês/ano, autorizado em 08/12/2026) e a situação do modelo. Se o arquivo do modelo for trocado ou editado (por exemplo, uma nova versão do banco),
nenhum documento é gerado até um **administrador** conferir as diferenças listadas e clicar em
**Autorizar conteúdo atual**, com o motivo. A autorização fica registrada com nome e data.

## 5. Biblioteca de justificativas
Em **Biblioteca**, crie modelos para uma seção e para todas as atividades, uma divisão, uma classe
ou uma subclasse CNAE, no nível sintético, técnico ou completo. Use os botões para inserir campos do
cadastro ({{municipio_uf}}, {{atividade}}...), campos dos dados informados no demonstrativo
({{canais}}, {{publico}}, {{anos_atividade}}, {{valor_recursos_proprios}}...) e lacunas
[preencher: ]. Campo sem dado no demonstrativo vira lacuna automaticamente. Todo modelo nasce em rascunho; alterar gera nova versão, que precisa de
nova aprovação. Modelos fora de uso podem ser arquivados.

## 6. Cópias de segurança (menu Cópias de segurança, só administrador)

- **Fazer cópia agora:** guarda o banco inteiro e os arquivos emitidos num `.zip` conferido por SHA-256.
  Informe um motivo, se quiser (ex.: "antes de atualizar").
- O sistema também faz **cópias automáticas** (padrão: uma por dia, mantendo as 14 mais recentes).
- **Baixar:** guarde cópias fora do computador do sistema. **Conferir:** verifica se a cópia está íntegra.
  **Enviar cópia (.zip):** traz uma cópia de outro computador.
- **Restaurar:** volta o sistema inteiro ao estado da cópia. Informe o motivo e digite `RESTAURAR`.
  Antes, o sistema guarda sozinho o estado atual numa cópia "Antes de restaurar" (restaure-a para
  desfazer). Depois, entre de novo. A restauração fica no histórico e na atividade recente do Painel.

O administrador do servidor tem também os scripts `scripts/backup.sh` e `scripts/restaurar.sh`
(veja o Manual de manutenção).

## 7. Dúvidas frequentes
- **O botão de IA não aparece:** falta `ANTHROPIC_API_KEY` no arquivo `.env` do servidor.
- **"CNAE não existe na tabela oficial":** escolha o código na lista da busca (formato 0000-0/00).
- **Não consigo aprovar o demonstrativo:** veja as pendências na Revisão; normalmente é texto não
  aprovado, lacuna, ou diferença entre meses e produtos sem motivo.
- **A fonte do PDF está diferente:** copie os arquivos da fonte Trebuchet MS para a pasta `fontes`
  antes de montar a imagem (veja `fontes/LEIA-ME.md`).

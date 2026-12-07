# Manual de uso

Sistema Inteligente de Demonstrativo de Receitas Projetadas, versão 1.0.0. Gera o Demonstrativo
de Receitas Projetadas no modelo do Banco do Nordeste (versão 02/08/2021), em Excel e PDF.

## 1. Primeiro acesso

1. Abra o endereço do sistema (na instalação local: http://127.0.0.1:8000) e entre com o e-mail e
   a senha do administrador definidos na instalação.
2. Em **Usuários**, troque a senha do administrador e crie os usuários da equipe:
   - **Contador:** preenche, aplica projeções, gera textos e emite.
   - **Revisor:** aprova textos, modelos da biblioteca e perfis de sazonalidade; não edita.
   - **Administrador:** tudo, inclusive usuários.
3. Em **Biblioteca**, revise e aprove os modelos de texto iniciais que forem úteis (eles vêm como
   rascunho e só aparecem nos demonstrativos depois de aprovados).

Cinco senhas erradas seguidas bloqueiam o login por 15 minutos.

## 2. Cadastros (Empresas e profissionais)

- **Empresa:** razão social, CNPJ ou CPF (validados), município e UF, CNAE principal e até 5
  representantes com CPF. O CNAE é buscado na tabela oficial CNAE 2.3: digite o código (4781) ou
  palavras ("loja de roupas") e escolha na lista.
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

### 3.3 Receitas dos 12 meses (projetor)
1. Escolha o método e clique em **Simular**. Pode simular vários e comparar até 4 lado a lado:
   - **Uniforme:** mesmo valor todo mês.
   - **Rampa:** começa em uma porcentagem de um mês normal e sobe até 100% no mês escolhido (empresa em implantação).
   - **Crescimento mensal:** cada mês rende uma porcentagem a mais que o anterior.
   - **Sazonal:** usa um perfil de sazonalidade aprovado do CNAE.
2. Clique em **Aplicar** no método escolhido. O total anual parte do total dos produtos; o mês 12
   absorve o arredondamento para a soma fechar ao centavo.
3. A **memória de cálculo** de cada mês fica gravada e pode ser consultada.
4. Se ajustar um mês à mão, salve; a memória passa a registrar os valores como informados.
   Se a soma dos meses ficar diferente do total dos produtos, informe o motivo.

### 3.4 Textos
São 5 quadros: comentários sobre a receita, canais de venda, clientes, experiência e origem dos
recursos. Para cada um você pode:
- **Digitar** o texto.
- **Modelos da biblioteca:** escolher um modelo aprovado (do mais específico para o CNAE ao mais geral).
- **Gerar rascunho com IA:** a IA escreve a partir dos dados do demonstrativo (se a chave da API estiver configurada).

Modelos e IA deixam lacunas como **[preencher: origem dos clientes]** onde falta um fato do cliente.
Troque cada lacuna por informação real, clique em **Salvar textos** e depois em **Aprovar texto**.
Texto com lacuna não pode ser aprovado. A IA nunca recebe razão social, CNPJ, CPF ou representantes;
o que foi enviado fica no **Registro de uso da IA**.

O contador de caracteres avisa quando o texto passa do que cabe na caixa do modelo do banco.

### 3.5 Revisão e emissão
1. Veja as pendências. Erros impedem a aprovação; avisos não.
2. **Ver prévia do PDF** mostra o documento como sairá.
3. **Aprovar demonstrativo** trava o conteúdo (para alterar, use **Reabrir** com o motivo).
4. **Emitir documentos** gera o .xlsx e o PDF (e o .xls, se marcado), cada um com código SHA-256
   para conferência. Baixe os arquivos na mesma tela.
5. **Histórico de alterações** mostra quem mudou o quê, quando, valores antes e depois e o motivo.

## 4. Retificadora
Depois de emitido, o demonstrativo não muda. Para corrigir, informe o motivo e clique em
**Criar retificadora**: nasce a versão seguinte, marcada como Retificadora, com o quadro de
comentários renomeado para "Justificativa para o Ajuste das Receitas" (obrigatório). A versão
original e seus arquivos continuam guardados.

## 5. Biblioteca de justificativas
Em **Biblioteca**, crie modelos para uma seção e para todas as atividades, uma divisão, uma classe
ou uma subclasse CNAE. Use os botões para inserir campos do cadastro ({{municipio_uf}}, {{atividade}}...)
e lacunas [preencher: ]. Todo modelo nasce em rascunho; alterar gera nova versão, que precisa de
nova aprovação. Modelos fora de uso podem ser arquivados.

## 6. Cópia de segurança
Na pasta da instalação:
- `./scripts/backup.sh` grava o banco e os documentos emitidos em `./backups`, com SHA-256.
- `./scripts/restaurar.sh <banco.dump> <documentos.tar.gz>` restaura (pede confirmação e substitui os dados atuais).

Recomendação: backup diário guardado fora do servidor.

## 7. Dúvidas frequentes
- **O botão de IA não aparece:** falta `ANTHROPIC_API_KEY` no arquivo `.env` do servidor.
- **"CNAE não existe na tabela oficial":** escolha o código na lista da busca (formato 0000-0/00).
- **Não consigo aprovar o demonstrativo:** veja as pendências na Revisão; normalmente é texto não
  aprovado, lacuna, ou diferença entre meses e produtos sem motivo.
- **A fonte do PDF está diferente:** copie os arquivos da fonte Trebuchet MS para a pasta `fontes`
  antes de montar a imagem (veja `fontes/LEIA-ME.md`).

# Tabela CNAE-Subclasses 2.3 (IBGE/CONCLA)

Arquivo: `cnae_2_3_subclasses.csv` (1.332 subclasses, 21 seções, 87 divisões).
SHA-256: `9bbfa6680351dacd14c5f932be8c60b97771dd0d6b7ae62d7cec450a146714ae` (conferido a cada importação).

## Origem

Os sites do IBGE (cnae.ibge.gov.br, concla.ibge.gov.br e a API servicodados.ibge.gov.br) estavam
inacessíveis no ambiente de desenvolvimento. A tabela foi montada a partir de **duas transcrições
independentes** da CNAE 2.3, aceitas só porque concordam em 100% dos códigos e denominações:

1. `l10n_br_fiscal/data/l10n_br_fiscal.cnae.csv` do projeto OCA/l10n-brazil (hierarquia completa).
2. `databaase_cnae_2_3.csv` do repositório fms-1988/datas (Seção, Divisão, Grupo, Classe, Subclasse).

Conferências feitas por `scripts/montar_cnae.py` (para com erro em qualquer divergência):
- mesmo conjunto de 1.331 códigos nas duas fontes e mesma denominação em todos;
- hierarquia subclasse → classe → grupo → divisão → seção idêntica nas duas fontes.

As duas fontes omitem a subclasse **9900-8/00** (Organismos internacionais e outras instituições
extraterritoriais), que existe na CNAE 2.3. Ela entra por `complemento.csv`, com a denominação
oficial, e a contagem final fecha com o total oficial de 1.332 subclasses. As classes 4790-3 e
7010-7 não têm subclasses na estrutura de subclasses, por isso aparecem 671 classes e 283 grupos.

## Atualizar com o arquivo oficial

Pela tela **Tabela CNAE > Atualização da base** (só administrador), sem mexer no repositório:

1. Baixe o arquivo oficial num computador com internet:
   - JSON da API do IBGE: https://servicodados.ibge.gov.br/api/v2/cnae/subclasses (recomendado:
     traz também a lista de atividades e as notas explicativas, que melhoram a pesquisa); ou
   - planilha "CNAE Subclasses 2.3 - Estrutura Detalhada" (.xlsx) do CONCLA.
   Se o servidor tiver internet, o botão "Baixar do IBGE" faz isso direto.
2. Envie o arquivo e confira a prévia (novas, alteradas, desativadas e empresas afetadas).
3. Confirme com o motivo. A carga fica registrada em `cnae_atualizacao` com o SHA-256 do arquivo.

Regras: subclasse que sai da tabela fica **desativada**, nunca apagada; diferença só de maiúsculas
ou acentos não conta como alteração (a API publica em caixa alta); modo completo exige mais de
1.000 subclasses no arquivo, para um arquivo parcial não desativar a tabela inteira por engano.

Este CSV continua sendo a carga inicial de uma instalação nova.

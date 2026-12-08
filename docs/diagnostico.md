# Diagnóstico técnico e plano

O diagnóstico completo (planilha célula por célula, arquitetura, banco de dados, módulos,
tecnologias, etapas e estratégia de fidelidade) está no documento do projeto:
https://claude.ai/artifact/5DVt4HQ7V6iMhyQRqFLq4c

## Decisões aprovadas em 07/12/2026

1. Corrigir B20, B83 e B85 do modelo (registrado em `mapa_celulas_2021-08-02.json`).
2. Saída .xlsx e PDF por padrão, .xls opcional.
3. Bloquear a emissão quando a soma dos 12 meses diferir do total dos produtos, salvo motivo registrado.
4. Rodar localmente em Docker, pronto para servidor.
5. Sazonalidade só com fatores cadastrados e aprovados, com fonte.
6. K11 mantém o formato do modelo no arquivo; a tela mostra dd/mm/aaaa. Atualização em 08/12/2026: Fernando autorizou imprimir K11 em dia/mês/ano (registro em `formatos_autorizados` do mapa de células).
7. IA pela API do Claude, sem enviar CPF, sempre como rascunho.
8. Código em repositório privado no GitHub.

## Diferenças conhecidas entre o original e o modelo mestre

| Item | Onde | Impacto na impressão |
| --- | --- | --- |
| Correções B20, B83, B85 | Coluna B (indicadores) | Corrige linhas que sumiam indevidamente |
| Macros VBA e 3 botões removidos | Linha 1, fora da área de impressão | Nenhum; o sistema substitui as macros |
| Nome definido CmbAgencia (vínculo externo órfão) removido | Pasta de trabalho | Nenhum; evita aviso de vínculo externo |
| Cinza de A76:A91 e O76:O91 perdido na conversão do LibreOffice | Colunas A e O | Nenhum; fora da área de impressão |

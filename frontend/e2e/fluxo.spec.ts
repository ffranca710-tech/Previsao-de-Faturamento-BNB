import { expect, test } from '@playwright/test'

// Fluxo completo com DADOS FICTÍCIOS: cadastro -> demonstrativo -> aprovação -> emissão.
const capturas = process.env.DRP_CAPTURAS

test('preencher, aprovar e emitir um demonstrativo', async ({ page }) => {
  const foto = async (nome: string) => { if (capturas) await page.screenshot({ path: `${capturas}/${nome}.png`, fullPage: true }) }

  await page.goto('/')
  await page.getByLabel('E-mail').fill('admin@exemplo.com.br')
  await page.getByLabel('Senha').fill('senha-e2e-12345')
  await page.getByRole('button', { name: 'Entrar' }).click()

  // Empresa: CNAE principal e secundário da tabela oficial, validação e edição com histórico
  await page.getByRole('navigation').getByRole('link', { name: 'Empresas' }).click()
  await page.getByRole('button', { name: '+ Nova empresa' }).click()
  await page.getByLabel('Razão social').fill('Empresa Exemplo Ltda')
  await page.getByLabel('CNPJ ou CPF').fill('11.444.777/0001-62')
  await page.getByLabel('Município').fill('Fortaleza')
  await page.getByLabel('CNAE principal', { exact: true }).fill('práticas integrativas')
  await page.getByRole('option').filter({ hasText: '8690-9/01' }).click()
  await expect(page.locator('.cnae-escolhido').first()).toContainText('Atividades de práticas integrativas')
  await page.getByRole('button', { name: '+ CNAE secundário' }).click()
  await page.getByLabel('CNAE secundário 1', { exact: true }).fill('8650004')
  await page.getByRole('option').filter({ hasText: '8650-0/04' }).click()
  await page.getByLabel('Nome do representante 1').fill('Representante de Teste')
  await page.getByLabel('CPF do representante 1').fill('529.982.247-25')
  await page.getByRole('button', { name: 'Cadastrar empresa' }).click()
  await expect(page.locator('.erro')).toContainText('Documento inválido')          // CNPJ errado é recusado
  await page.getByLabel('CNPJ ou CPF').fill('11.444.777/0001-61')
  await page.getByRole('button', { name: 'Cadastrar empresa' }).click()
  await expect(page.locator('.ok')).toHaveText('Empresa cadastrada.')
  await expect(page.locator('tbody tr').first()).toContainText('8690-9/01')
  await page.getByLabel('Nome fantasia').fill('Clínica Exemplo')
  await page.getByRole('button', { name: 'Salvar alterações' }).click()            // sem motivo: o navegador barra
  await page.getByLabel('Motivo da alteração (obrigatório)').fill('Inclusão do nome fantasia')
  await page.getByRole('button', { name: 'Salvar alterações' }).click()
  await expect(page.locator('.ok')).toHaveText('Alterações salvas.')
  await expect(page.locator('table.historico')).toContainText('Inclusão do nome fantasia')
  await expect(page.locator('table.historico')).toContainText('8650-0/04')
  await page.getByLabel('CNAE (código ou início)').fill('8650')
  await page.getByRole('button', { name: 'Pesquisar', exact: true }).click()
  await expect(page.locator('tbody tr').first()).toContainText('Clínica Exemplo')    // achada pelo CNAE secundário
  await foto('0-empresas')

  // Tabela CNAE: categorias oficiais e detalhe da subclasse
  await page.getByRole('navigation').getByRole('link', { name: 'Tabela CNAE' }).click()
  await page.getByRole('button', { name: /^Q .*SAÚDE HUMANA/i }).click()
  await page.getByRole('button', { name: /^86 / }).click()
  await page.getByRole('button', { name: /^86\.9 / }).click()
  await page.getByRole('button', { name: /^8690-9 / }).click()
  await page.getByRole('button', { name: /^8690-9\/01 / }).click()
  await expect(page.locator('.hierarquia')).toContainText('1 cadastrada(s) com este CNAE')
  await page.getByLabel('Pesquisar CNAE').fill('loja de roupas')
  await page.getByRole('button', { name: 'Pesquisar', exact: true }).click()
  await expect(page.locator('.lista-cnae li').first()).toContainText('4781-4/00')
  // Atualização da base: arquivo no formato da API do IBGE, modo parcial, prévia antes de gravar
  const ibge = [{ id: '4781400', descricao: 'COMÉRCIO VAREJISTA DE ARTIGOS DO VESTUÁRIO E ACESSÓRIOS',
    classe: { id: '47814', descricao: 'COMÉRCIO VAREJISTA DE ARTIGOS DO VESTUÁRIO E ACESSÓRIOS', observacoes: [],
      grupo: { id: '478', descricao: 'COMÉRCIO VAREJISTA DE PRODUTOS NOVOS NÃO ESPECIFICADOS ANTERIORMENTE E DE PRODUTOS USADOS',
        divisao: { id: '47', descricao: 'COMÉRCIO VAREJISTA', secao: { id: 'G', descricao: 'COMÉRCIO; REPARAÇÃO DE VEÍCULOS AUTOMOTORES E MOTOCICLETAS' } } } },
    atividades: ['ROUPAS; COMÉRCIO VAREJISTA', 'BOUTIQUE; COMÉRCIO VAREJISTA'], observacoes: [] }]
  await page.getByLabel('Arquivo oficial').setInputFiles({ name: 'subclasses.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(ibge)) })
  await page.getByLabel('Modo').selectOption('parcial')
  await page.getByRole('button', { name: 'Ver prévia do arquivo' }).click()
  await expect(page.getByLabel('Prévia da atualização')).toContainText('Com atividades/notas do IBGE')
  await page.getByLabel('Motivo (obrigatório)').fill('Teste com atividades do IBGE')
  await page.getByRole('button', { name: 'Confirmar atualização' }).click()
  await expect(page.locator('.ok')).toHaveText('Tabela CNAE atualizada e registrada.')
  await page.getByLabel('Pesquisar CNAE').fill('boutique')
  await page.getByRole('button', { name: 'Pesquisar', exact: true }).click()
  await expect(page.locator('.lista-cnae li').first()).toContainText('atividade: boutique; comércio varejista')
  await foto('0-tabela-cnae')

  await page.getByRole('navigation').getByRole('link', { name: 'Profissionais e sazonalidade' }).click()
  await page.getByLabel('Nome', { exact: true }).fill('Profissional de Teste')
  await page.getByLabel('Registro').fill('000000/O-0')
  await page.getByRole('button', { name: 'Cadastrar profissional' }).click()
  await expect(page.locator('.ok')).toHaveText('Profissional cadastrado.')

  // Perfil de sazonalidade fictício: só pode ser usado depois de aprovado
  await page.getByLabel('CNAE do perfil').fill('8690-9/01')
  await page.getByRole('option').filter({ hasText: '8690-9/01' }).click()
  const fatores = ['0,80', '0,80', '0,90', '1,00', '1,00', '1,00', '1,10', '1,10', '1,00', '1,00', '1,10', '1,20']
  for (let i = 0; i < 12; i++) await page.locator('.fatores input').nth(i).fill(fatores[i])
  await page.getByLabel('Fonte dos fatores').fill('Dados fictícios para teste automatizado')
  await page.getByRole('button', { name: 'Cadastrar perfil' }).click()
  await expect(page.locator('form.cartao').last().locator('.ok')).toHaveText('Perfil cadastrado. Ele só pode ser usado depois de aprovado.')
  await page.getByRole('button', { name: 'Aprovar', exact: true }).click()
  await expect(page.locator('form.cartao').last().locator('.ok')).toHaveText('Perfil aprovado.')
  await foto('1-cadastros')

  // Biblioteca: novo modelo específico da subclasse e aprovação dos modelos
  await page.getByRole('navigation').getByRole('link', { name: 'Biblioteca' }).click()
  await page.getByLabel('Vale para').selectOption('subclasse')
  await page.getByLabel('Seção').first().selectOption('clientes')
  await page.getByLabel('CNAE de referência').fill('8690901')
  await page.getByRole('option').filter({ hasText: '8690-9/01' }).click()
  await page.getByLabel('Título').fill('Práticas integrativas: clientes')
  await page.getByLabel('Texto', { exact: true }).fill('Atendimento a pacientes de {{municipio_uf}} e região, encaminhados por [preencher: origem dos pacientes].')
  await page.getByRole('button', { name: 'Salvar modelo' }).click()
  await expect(page.locator('.ok')).toHaveText('Modelo salvo como rascunho. Ele precisa ser aprovado.')
  await page.getByLabel('Situação').selectOption('rascunho')
  await expect(page.locator('.modelo-item')).toHaveCount(16)
  for (let i = 16; i > 0; i--) {
    await page.getByRole('button', { name: 'Aprovar', exact: true }).first().click()
    await expect(page.locator('.modelo-item')).toHaveCount(i - 1)
  }
  await page.getByLabel('Situação').selectOption('aprovado')
  await expect(page.locator('.modelo-item')).toHaveCount(16)
  await foto('1b-biblioteca')

  await page.getByRole('navigation').getByRole('link', { name: 'Demonstrativos', exact: true }).click()
  await expect(page.locator('select').nth(0).locator('option')).toHaveCount(2)
  await expect(page.locator('select').nth(1).locator('option')).toHaveCount(2)
  await page.locator('select').nth(0).selectOption({ index: 1 })
  await page.locator('select').nth(1).selectOption({ index: 1 })
  await page.getByRole('button', { name: 'Novo demonstrativo' }).click()

  await page.getByLabel('Data do demonstrativo').fill('2026-12-07')
  await page.getByLabel('Atividade', { exact: true }).fill('Atividade de teste')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.locator('.ok')).toHaveText('Salvo.')
  await foto('2-identificacao')

  await page.getByRole('button', { name: 'Próxima etapa' }).click()
  const linhas = page.locator('tbody tr')
  await linhas.nth(0).locator('input').nth(0).fill('Serviço A')
  await linhas.nth(0).locator('input').nth(1).fill('30')
  await linhas.nth(0).locator('input').nth(2).fill('7.000,00')
  await linhas.nth(1).locator('input').nth(0).fill('Serviço B')
  await linhas.nth(1).locator('input').nth(1).fill('10')
  await linhas.nth(1).locator('input').nth(2).fill('333,33')
  await page.getByRole('button', { name: 'Salvar e calcular' }).click()
  await expect(page.locator('tfoot')).toContainText('213.333,30')
  await expect(linhas.nth(1).locator('td').last()).toHaveText('3.333,30')
  await foto('3-produtos')

  await page.getByRole('button', { name: 'Próxima etapa' }).click()
  const projetor = page.locator('.projetor')
  await projetor.getByLabel('Método').selectOption('rampa')
  await projetor.getByRole('button', { name: 'Simular' }).click()
  await projetor.getByLabel('Método').selectOption('crescimento')
  await projetor.getByRole('button', { name: 'Simular' }).click()
  await projetor.getByLabel('Método').selectOption('sazonal')
  await expect(projetor.getByText('Dados fictícios para teste')).toBeAttached()
  await projetor.getByRole('button', { name: 'Simular' }).click()
  await expect(projetor.locator('table.comparacao thead th')).toHaveCount(4)       // mês + 3 métodos lado a lado
  await expect(projetor.locator('table.comparacao tbody tr').nth(12)).toContainText('213.333,30')
  await projetor.getByRole('button', { name: 'Aplicar' }).nth(2).click()
  await expect(page.locator('.ok')).toHaveText('Projeção aplicada: Sazonal (perfil aprovado).')
  await expect(projetor.locator('.aplicada')).toContainText('Fonte: Dados fictícios para teste automatizado')
  await expect(page.locator('.conferencia')).toContainText('Diferença0,00')
  await foto('4-receitas')

  await page.getByRole('button', { name: 'Próxima etapa' }).click()
  const areas = page.locator('textarea')
  // modelo da biblioteca: mais específico primeiro, preenchido com dados do cadastro e com lacunas
  const blocoClientes = page.locator('.bloco-texto').nth(2)
  await blocoClientes.getByRole('button', { name: 'Modelos da biblioteca' }).click()
  await expect(blocoClientes.locator('.modelo').first()).toContainText('Subclasse 8690-9/01')
  await expect(blocoClientes.locator('.modelo').first()).toContainText('FORTALEZA - CE e região')
  await blocoClientes.scrollIntoViewIfNeeded()
  await foto('5-modelos-sugeridos')
  await blocoClientes.getByRole('button', { name: 'Usar este modelo' }).first().click()
  await expect(page.locator('.ok')).toHaveText('Modelo aplicado. Complete as lacunas, salve e aprove.')
  await expect(areas.nth(2)).toHaveValue(/FORTALEZA - CE e região, encaminhados por \[preencher: origem dos pacientes\]/)
  await expect(blocoClientes.locator('.lacunas')).toBeVisible()
  await expect(blocoClientes.getByRole('button', { name: 'Aprovar texto' })).toHaveCount(0)
  await foto('5a-textos-biblioteca')

  // IA (simulada no teste: sem chave e sem internet): gera rascunho com lacuna, que bloqueia a aprovação
  const blocoExp = page.locator('.bloco-texto').nth(3)
  await blocoExp.getByRole('button', { name: 'Gerar rascunho com IA' }).click()
  await blocoExp.getByLabel('Orientação opcional').fill('Destacar a experiência no ramo')
  await blocoExp.getByRole('button', { name: 'Gerar rascunho', exact: true }).click()
  await expect(page.locator('.ok')).toHaveText('Rascunho gerado pela IA. Revise, complete as lacunas, salve e aprove.')
  await expect(areas.nth(3)).toHaveValue(/^\(SIMULAÇÃO\) A atividade de Atividade de teste em FORTALEZA - CE/)
  await expect(blocoExp.getByText('Origem: IA')).toBeVisible()
  await expect(blocoExp.getByRole('button', { name: 'Aprovar texto' })).toHaveCount(0)
  await blocoExp.locator('.detalhe-ia summary').click()
  await expect(blocoExp.locator('.detalhe-ia')).toContainText('Lacunas para completar: dado específico da seção')
  await expect(page.getByText('Registro de uso da IA (1)')).toBeVisible()
  await foto('5b-textos-ia')
  for (let i = 0; i < 5; i++) await areas.nth(i).fill(`Texto de teste da seção ${i + 1}.`)
  await page.getByRole('button', { name: 'Salvar textos' }).click()
  for (let i = 0; i < 5; i++) await page.getByRole('button', { name: 'Aprovar texto' }).first().click()
  await expect(page.locator('.selo.aprovado')).toHaveCount(5)
  await foto('5-textos')

  await page.getByRole('button', { name: 'Próxima etapa' }).click()
  await expect(page.getByText('Tudo certo para aprovar.')).toBeVisible()
  await page.getByRole('button', { name: 'Ver prévia do PDF' }).click()
  await expect(page.locator('iframe.previa')).toBeVisible({ timeout: 60_000 })
  await page.getByRole('button', { name: 'Aprovar demonstrativo' }).click()
  await expect(page.locator('.cabecalho-dem .selo')).toHaveText('Aprovado')
  await page.getByRole('button', { name: 'Emitir documentos' }).click()
  await expect(page.locator('.cabecalho-dem .selo')).toHaveText('Emitido', { timeout: 60_000 })
  await expect(page.getByRole('button', { name: 'Baixar' })).toHaveCount(2)
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Baixar' }).nth(1).click()])
  expect(download.suggestedFilename()).toMatch(/\.pdf$/)
  await foto('6-emitido')

  // Depois de emitido, editar exige retificadora
  await page.getByRole('button', { name: '2. Produtos e serviços' }).click()
  await expect(page.getByText('crie uma retificadora')).toBeVisible()

  // Histórico de alterações do demonstrativo, com quem fez e o que mudou
  await page.getByRole('button', { name: '5. Revisão e emissão' }).click()
  await page.locator('.historico summary').click()
  await expect(page.locator('.historico tbody tr').first()).toBeVisible()
  await expect(page.locator('.historico')).toContainText('incluiu Documento emitido')
  await expect(page.locator('.historico')).toContainText('Projeção aplicada: sazonal')
  await foto('7-historico')

  // Usuários: o administrador cria um revisor
  await page.getByRole('navigation').getByRole('link', { name: 'Usuários' }).click()
  await page.getByLabel('Nome').fill('Revisora de Teste')
  await page.getByLabel('E-mail').fill('revisora@exemplo.com.br')
  await page.getByLabel('Senha inicial (mínimo 10)').fill('senha-revisora-123')
  await page.locator('form.cartao').nth(1).locator('select').selectOption('revisor')
  await page.getByRole('button', { name: 'Criar usuário' }).click()
  await expect(page.locator('.ok')).toHaveText('Usuário criado.')
  await expect(page.locator('tbody tr')).toHaveCount(2)
  await foto('8-usuarios')
})

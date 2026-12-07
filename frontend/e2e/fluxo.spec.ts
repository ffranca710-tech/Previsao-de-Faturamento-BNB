import { expect, test } from '@playwright/test'

// Fluxo completo com DADOS FICTÍCIOS: cadastro -> demonstrativo -> aprovação -> emissão.
const capturas = process.env.DRP_CAPTURAS

test('preencher, aprovar e emitir um demonstrativo', async ({ page }) => {
  const foto = async (nome: string) => { if (capturas) await page.screenshot({ path: `${capturas}/${nome}.png`, fullPage: true }) }

  await page.goto('/')
  await page.getByLabel('E-mail').fill('admin@exemplo.com.br')
  await page.getByLabel('Senha').fill('senha-e2e-12345')
  await page.getByRole('button', { name: 'Entrar' }).click()

  await page.getByRole('navigation').getByRole('link', { name: 'Empresas e profissionais' }).click()
  await page.getByLabel('Razão social').fill('Empresa Exemplo Ltda')
  await page.getByLabel('CNPJ ou CPF').fill('11.444.777/0001-62')
  await page.getByLabel('Município').fill('Fortaleza')
  await page.getByPlaceholder('Nome').fill('Representante de Teste')
  await page.getByPlaceholder('CPF').fill('529.982.247-25')
  await page.getByRole('button', { name: 'Cadastrar empresa' }).click()
  await expect(page.locator('.erro')).toContainText('Documento inválido')          // CNPJ errado é recusado
  await page.getByLabel('CNPJ ou CPF').fill('11.444.777/0001-61')
  await page.getByRole('button', { name: 'Cadastrar empresa' }).click()
  await expect(page.locator('.ok')).toHaveText('Empresa cadastrada.')
  await page.getByLabel('Nome', { exact: true }).fill('Profissional de Teste')
  await page.getByLabel('Registro').fill('000000/O-0')
  await page.getByRole('button', { name: 'Cadastrar profissional' }).click()
  await expect(page.locator('.ok')).toHaveText('Profissional cadastrado.')
  await foto('1-cadastros')

  await page.getByRole('navigation').getByRole('link', { name: 'Demonstrativos', exact: true }).click()
  await expect(page.locator('select').nth(0).locator('option')).toHaveCount(2)
  await expect(page.locator('select').nth(1).locator('option')).toHaveCount(2)
  await page.locator('select').nth(0).selectOption({ index: 1 })
  await page.locator('select').nth(1).selectOption({ index: 1 })
  await page.getByRole('button', { name: 'Novo demonstrativo' }).click()

  await page.getByLabel('Data do demonstrativo').fill('2026-12-07')
  await page.getByLabel('Atividade').fill('Atividade de teste')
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
  await page.getByRole('button', { name: /Distribuir 213\.333,30/ }).click()
  await page.getByRole('button', { name: 'Salvar receitas' }).click()
  await expect(page.locator('.conferencia')).toContainText('Diferença0,00')
  await foto('4-receitas')

  await page.getByRole('button', { name: 'Próxima etapa' }).click()
  const areas = page.locator('textarea')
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
})

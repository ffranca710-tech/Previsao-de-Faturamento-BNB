// Conversão de texto digitado em padrão brasileiro. Só formatação: nenhuma conta aqui.
export function paraDecimal(texto: string): string | null {
  const t = texto.trim().replace(/\s/g, '')
  if (!t) return null
  // "1.234,56" -> "1234.56"; "1234.56" e "1234" ficam como estão
  const normal = t.includes(',') ? t.replace(/\./g, '').replace(',', '.') : t
  if (!/^\d+(\.\d{1,2})?$/.test(normal)) throw new Error(`Valor inválido: ${texto}. Use até 2 casas decimais.`)
  return normal
}

export function moeda(valor: string | null | undefined): string {
  if (valor === null || valor === undefined || valor === '') return ''
  const [int, dec = ''] = valor.split('.')
  const neg = int.startsWith('-')
  const digitos = neg ? int.slice(1) : int
  const milhar = digitos.replace(/\B(?=(\d{3})+(?!\d))/g, '.')
  return `${neg ? '-' : ''}${milhar},${(dec + '00').slice(0, 2)}`
}

export const STATUS: Record<string, string> = {
  rascunho: 'Rascunho', aprovado: 'Aprovado', emitido: 'Emitido', editado: 'Aguardando aprovação',
  sugerido: 'Sugerido', arquivado: 'Arquivado', original: 'Original', retificadora: 'Retificadora',
}

export const SECOES: { chave: string; titulo: string; linhas: number }[] = [
  { chave: 'comentario_receita', titulo: 'Comentários sobre a Receita Prevista (Sazonalidade, outros aspectos)', linhas: 8 },
  { chave: 'canais_venda', titulo: 'Canais de venda (Balcão, Internet, Outros)', linhas: 4 },
  { chave: 'clientes', titulo: 'Clientes (Potenciais, Contratos de Fornecimentos, Outros)', linhas: 4 },
  { chave: 'experiencia', titulo: 'Conhecimento e experiências anteriores na atividade', linhas: 4 },
  { chave: 'origem_recursos', titulo: 'Origem e disponibilidade dos recursos próprios a serem aportados no empreendimento', linhas: 4 },
]

export const LACUNA = /\[preencher:[^\]]*\]/gi
export const lacunas = (texto: string) => texto.match(LACUNA) ?? []
export const NIVEL: Record<string, string> = { subclasse: 'Subclasse', classe: 'Classe', divisao: 'Divisão', geral: 'Todas as atividades' }

// Valores numéricos gravados no histórico ("269604.00") aparecem como 269.604,00; o resto fica como está.
export const valorHistorico = (v: string | null | undefined) =>
  v && /^-?\d+\.\d{2}$/.test(v) ? moeda(v) : (v ?? '')

// Cliente da API. Nenhum cálculo financeiro é feito no navegador: totais vêm sempre da API.
export type Pendencia = { nivel: 'erro' | 'aviso'; campo: string; mensagem: string }
export type Representante = { nome: string; cpf: string; ordem: number }
export type EmpresaCnae = { codigo: string; tipo: 'principal' | 'secundario'; ordem: number; descricao: string | null; ativo: boolean }
export type Empresa = {
  id: number; razao_social: string; nome_fantasia: string | null; documento: string; tipo_documento: string
  municipio: string; uf: string; municipio_uf: string; cnae_principal: string | null; cnaes_secundarios: string[]
  cnaes: EmpresaCnae[]; observacoes: string | null; ativa: boolean; criado_em: string | null; atualizado_em: string | null
  representantes: Representante[]
}
export type HistoricoEmpresa = { entidade: string; acao: string; campo: string | null; valor_anterior: string | null
  valor_novo: string | null; usuario: string | null; motivo: string | null; data_hora: string }
export type Profissional = { id: number; nome: string; conselho: string; registro: string; uf: string; texto_modelo: string }
export type Item = { ordem?: number; nome: string; quantidade_ano: string | null; valor_unitario: string | null; valor_total?: string | null; capacidade_mensal?: string | null }
export type Texto = { secao: string; texto: string; origem: string; status: 'sugerido' | 'editado' | 'aprovado'; aprovado_em: string | null; nivel: NivelTexto | null }
export type NivelTexto = 'sintetico' | 'tecnico' | 'completo'
export type CampoQuestionario = { chave: string; rotulo: string; tipo: 'texto' | 'multipla' | 'opcao' | 'moeda' | 'inteiro'; opcoes?: string[]; ajuda?: string }
export type Questionarios = { secoes: Record<string, CampoQuestionario[]>; niveis: Record<NivelTexto, string> }
export type Verificacao = { numeros_sem_fonte: string[]; lacunas: string[]; caracteres: number; limite: number; sem_dados_da_secao: boolean }
export type Documento = { id: number; tipo: 'xlsx' | 'pdf' | 'xls'; sha256: string; versao_modelo_bnb: string; gerado_em: string; conferencia_ok: boolean | null; verificacoes: number | null }
export type DocumentoVersao = Documento & { versao: number; versao_tipo: string; tamanho: number | null }
export type VerificacaoArquivo = { arquivo: string; grupo: string; verificacao: string; ok: boolean; detalhe: string }
export type ConferenciaArquivos = { ok: boolean; total: number; aprovadas: number; por_arquivo?: Record<string, { total: number; ok: number }>; itens: VerificacaoArquivo[] }
export type Previa = { versao: number; tipo: string; gerada_em: string; conferencia: ConferenciaArquivos; pendencias: Pendencia[]; pronta_para_emitir: boolean }
export type JustificativaComp = { nivel: string | null; origem: string; status: string; aprovado_por: string | null; aprovado_em: string | null; caracteres: number } | null
export type Composicao = {
  tipo: { valor: string; versao: number; celula: string }
  identificacao: { cliente: string; documento: string; municipio_uf: string; data: string | null; atividade: string; profissional: string | null; celulas: string }
  cnae: { codigo: string | null; descricao: string | null; secundarios: { codigo: string; descricao: string | null }[] }
  representantes: { quantidade: number; celulas: string }
  produtos: { itens: { nome: string; valor_total: string | null }[]; total: string | null; celulas: string }
  receitas: { total: string | null; diferenca_produtos: string | null; metodo: string | null; nome_metodo: string | null; descricao: string | null
    cenario: string | null; premissas: { variacao_quantidade: string; variacao_preco: string; justificativa: string | null } | null; fonte: string; celulas: string }
  justificativas: Record<string, JustificativaComp>
  institucional: { fonte: string; versao: string; itens: string }
  modelo: { versao: string; impressao_digital: string | null; integro?: boolean; autorizado?: boolean; impressao_atual?: string }
}
export type SituacaoModelo = {
  versao: string; impressao_referencia: string; impressao_atual: string; integro: boolean; autorizado: boolean; diferencas: string[]
  textos: { celula: string; texto: string; formula: boolean }[]
  correcoes: { celula: string; original: string | null; corrigido: string; motivo: string }[]; removidos: string[]
  formatos: { celula: string; original: string; corrigido: string; motivo: string; autorizado_por: string; autorizado_em: string }[]
  autorizacoes: { impressao_digital: string; motivo: string; autorizado_por: string | null; autorizado_em: string; diferencas: string[] }[]
}
export type Versao = {
  numero: number; tipo: 'original' | 'retificadora'; data_demonstrativo: string | null; atividade: string | null
  cnae: string | null; itens: Item[]; receitas_mensais: (string | null)[]; textos: Record<string, Texto>
  informacoes: Record<string, Record<string, unknown>>
  total_produtos: string; total_meses: string; diferenca: string; motivo_diferenca: string | null
  hash_conteudo: string | null; documentos: Documento[]
}
export type Demonstrativo = {
  id: number; status: 'rascunho' | 'aprovado' | 'emitido'; empresa: Empresa; profissional: Profissional | null
  versao_atual: number; versoes: { numero: number; tipo: string; criado_em: string }[]; versao: Versao
  pendencias: Pendencia[]
}
export type Passo = { mes: number; formula: string; resultado: string }
export type Indicadores = {
  acumulado: string[]; participacao: (string | null)[]; total_anual: string; media_mensal: string
  maior_mes: number; maior_valor: string; menor_mes: number; menor_valor: string; amplitude: string
  desvio_padrao: string; coeficiente_variacao: string | null; primeiro_semestre: string; segundo_semestre: string
  pct_primeiro_semestre: string | null; pct_segundo_semestre: string | null; mes_metade: number | null
  variacao_mes1_mes12: string | null; meses_sem_receita: number[]; memoria: string[]
}
export type Projecao = {
  metodo: 'uniforme' | 'rampa' | 'crescimento' | 'sazonal' | 'personalizada' | 'manual'; nome_metodo: string; descricao: string; total_anual: string
  pesos: string[]; receitas_mensais: string[]; memoria: Passo[]; parametros: Record<string, unknown>; mes_inicial: string | null
  cenario: string | null; indicadores: Indicadores | null
}
export type ProjecaoPedido = {
  metodo: string; total_anual?: string | null; percentual_inicial?: string; meses_ate_estabilizar?: number
  taxa_mensal?: string; sazonalidade_id?: number; percentuais?: string[]; mes_inicial?: string | null
}
export type Premissa = {
  variacao_quantidade: string; variacao_preco: string; metodo: string | null; parametros: Record<string, unknown>
  justificativa: string | null; padrao: boolean
}
export type Capacidade = {
  nome: string; capacidade_mensal: string; quantidade_ano: string; quantidades: string[]; utilizacao: string[]
  meses_acima: number[]; maior_utilizacao: string; memoria: string[]
}
export type Cenario = {
  nome: 'conservador' | 'realista' | 'otimista'; rotulo: string; premissas: Premissa; total_anual: string
  itens: { nome: string; quantidade_ano: string; valor_unitario: string; valor_total: string }[]
  memoria_premissas: string[]; projecao: Projecao; capacidade: Capacidade[]
  avisos: { nivel: string; mensagem: string }[]; confere_com_produtos: boolean
}
export type Cenarios = { total_produtos: string; metodo_base: string; nome_metodo_base: string; cenario_aplicado: string | null; cenarios: Cenario[] }
export type PremissaPedido = Omit<ProjecaoPedido, 'metodo' | 'total_anual' | 'mes_inicial'> & {
  metodo: string | null; variacao_quantidade: string; variacao_preco: string; justificativa?: string | null; motivo?: string
}
export type Sazonalidade = { id: number; codigo_cnae: string; fatores: string[]; fonte: string; aprovado: boolean }
export type Cnae = {
  codigo: string; descricao: string; classe: string; classe_descricao: string | null; grupo: string; grupo_descricao: string | null
  divisao: string; divisao_descricao: string | null; secao: string; secao_descricao: string | null
  ativo: boolean; atividade_encontrada?: string | null
}
export type CnaeDetalhe = Cnae & { atividades: string[] | null; observacoes: string[] | null; versao_tabela: string; empresas: number }
export type Categoria = { nivel: 'secao' | 'divisao' | 'grupo' | 'classe'; codigo: string; descricao: string; subclasses: number }
export type AtualizacaoCnae = {
  id: number; data_hora: string; usuario_id: number | null; origem: string; nome_arquivo: string | null; formato: string
  sha256: string; versao_tabela: string; modo: string; total: number; novos: number; alterados: number
  desativados: number; reativados: number; enriquecidos: number; motivo: string | null
}
export type PreviaCnae = {
  sha256: string; nome_arquivo: string; formato: string; origem: string; modo: string; total: number; novos: number
  alterados: number; desativados: number; reativados: number; enriquecidos: number
  impacto: { empresas?: number[]; modelos_texto?: number[]; sazonalidades?: number[] }
  exemplos: { novos: string[]; alterados: { codigo: string; campos: Record<string, [string, string]> }[]; desativados: string[]; reativados: string[] }
}
export type TabelaCnae = { versao: string; subclasses: number; ativas: number; com_atividades: number; ultima_atualizacao: AtualizacaoCnae | null }
export type Modelo = {
  id: number; codigo_cnae: string; nivel: 'subclasse' | 'classe' | 'divisao' | 'geral'; secao: string; titulo: string | null
  texto: string; observacao: string | null; status: 'rascunho' | 'aprovado' | 'arquivado'; versao: number; nivel_texto: NivelTexto
  autor_id: number | null; aprovado_por: number | null; aprovado_em: string | null; lacunas: number
}
export type Sugestao = { modelo: Modelo; texto_preenchido: string; lacunas: string[] }
export type GeracaoIA = { demonstrativo: Demonstrativo; fatos_usados: string[]; lacunas: string[]; modelo: string; nivel: NivelTexto; verificacao: Verificacao }
export type UsoIA = { id: number; secao: string; modelo: string; tokens: number | null; data_hora: string; prompt_resumo: string; resposta: string; nivel: NivelTexto | null; verificacao: Verificacao | null }
export type Historico = { data_hora: string; usuario: string | null; entidade: string; entidade_id: string; acao: string
  campo: string | null; valor_anterior: string | null; valor_novo: string | null; motivo: string | null }
export type Usuario = { id: number; nome: string; email: string; papel: 'admin' | 'contador' | 'revisor'; ativo: boolean }
export type Resumo = { id: number; status: string; empresa: string; documento: string; versao_atual: number; tipo: string; total_meses: string | null }

const CHAVE = 'drp_token'
export type Contagem = { chave: string; nome: string; quantidade: number }
export type Painel = {
  gerado_em: string
  empresas: { total: number; ativas: number; inativas: number; com_demonstrativo: number }
  demonstrativos: { total: number; por_status: Record<string, number>; emitidos: number; retificadoras: number; versoes_emitidas: number
    arquivos: Record<string, number>; conferencia: Record<string, number> }
  receitas: { soma_versoes_atuais: string; soma_emitidos: string; media_por_demonstrativo: string; maior: string
    por_mes_referencia: { mes: string; valor: string }[]; por_mes_do_demonstrativo: string[]; emitidos_sem_mes_de_referencia: number; regra: string }
  emissoes_por_mes: { mes: string; quantidade: number }[]
  indicadores: { metodos: Contagem[]; cenarios: Contagem[]; niveis_texto: Contagem[]; origem_textos: Contagem[]
    cnaes: { codigo: string; descricao: string | null; quantidade: number }[]; ia: { chamadas: number; tokens: number } }
  ultimos_emitidos: { demonstrativo_id: number; empresa: string; versao: number; tipo: string; total_meses: string; emitido_em: string }[]
  atividade_recente: { data_hora: string | null; entidade: string; entidade_id: string; acao: string; campo: string | null
    valor_novo: string | null; usuario: string | null; motivo: string | null }[]
}
export type DocumentoHistorico = { id: number; tipo: 'xlsx' | 'pdf' | 'xls'; sha256: string; gerado_em: string; gerado_por: string | null; versao_modelo_bnb: string; conferencia_ok: boolean | null }
export type VersaoHistorico = { numero: number; tipo: string; atual: boolean; data_demonstrativo: string | null; atividade: string | null; cnae: string | null
  total_produtos: string | null; total_meses: string | null; hash_conteudo: string | null; criado_em: string | null; criado_por: string | null
  alteracoes: number; documentos: DocumentoHistorico[] }
export type HistoricoDemonstrativos = {
  empresa: { id: number; razao_social: string; documento: string; ativa: boolean }
  resumo: { demonstrativos: number; emitidos: number; versoes: number; retificadoras: number; documentos: number; receita_projetada_versoes_atuais: string }
  demonstrativos: { id: number; status: string; versao_atual: number; criado_em: string | null; alteracoes: number; versoes: VersaoHistorico[] }[]
}
export type Copia = { nome: string; bytes: number; criado_em?: string; criado_por?: string; tipo?: string; motivo?: string | null
  sistema_versao?: string; versao_banco?: string | null; tabelas?: Record<string, number>; documentos?: number; erro?: string }
export type Copias = { copias: Copia[]; automatico_horas: number; retencao: number }

export const sessao = {
  token: () => sessionStorage.getItem(CHAVE),
  entrar: (t: string) => sessionStorage.setItem(CHAVE, t),
  sair: () => sessionStorage.removeItem(CHAVE),
}

export class ErroApi extends Error {
  status: number
  constructor(status: number, mensagem: string) { super(mensagem); this.status = status }
}

function mensagemDeErro(corpo: unknown): string {
  const d = (corpo as { detail?: unknown })?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) {
    return d.map((x: { msg?: string; mensagem?: string; loc?: unknown[]; campo?: string }) =>
      x.mensagem ? `${x.campo}: ${x.mensagem}` : `${(x.loc ?? []).slice(1).join('.')}: ${x.msg}`).join('\n')
  }
  return 'Erro inesperado.'
}

async function req(metodo: string, url: string, corpo?: unknown, form = false, multipart = false): Promise<Response> {
  const headers: Record<string, string> = {}
  const t = sessao.token()
  if (t) headers.Authorization = `Bearer ${t}`
  let body: BodyInit | undefined
  if (multipart) { body = corpo as FormData }
  else if (form) { body = new URLSearchParams(corpo as Record<string, string>) }
  else if (corpo !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(corpo) }
  const r = await fetch(url, { method: metodo, headers, body })
  if (r.status === 401 && url !== '/auth/login') { sessao.sair(); location.hash = '' }
  if (!r.ok) throw new ErroApi(r.status, mensagemDeErro(await r.json().catch(() => null)))
  return r
}

const json = async <T,>(m: string, u: string, c?: unknown) => (await req(m, u, c)).json() as Promise<T>

export const api = {
  login: async (email: string, senha: string) =>
    sessao.entrar((await (await req('POST', '/auth/login', { username: email, password: senha }, true)).json()).access_token),
  eu: () => json<Usuario>('GET', '/auth/eu'),
  empresas: (filtro: Record<string, string> = {}) =>
    json<Empresa[]>('GET', `/empresas?${new URLSearchParams(Object.entries(filtro).filter(([, v]) => v))}`),
  criarEmpresa: (e: unknown) => json<Empresa>('POST', '/empresas', e),
  alterarEmpresa: (id: number, e: unknown) => json<Empresa>('PUT', `/empresas/${id}`, e),
  historicoEmpresa: (id: number) => json<HistoricoEmpresa[]>('GET', `/empresas/${id}/historico`),
  profissionais: () => json<Profissional[]>('GET', '/profissionais'),
  criarProfissional: (p: unknown) => json<Profissional>('POST', '/profissionais', p),
  demonstrativos: () => json<Resumo[]>('GET', '/demonstrativos'),
  criar: (empresa_id: number, profissional_id?: number) => json<Demonstrativo>('POST', '/demonstrativos', { empresa_id, profissional_id }),
  obter: (id: number) => json<Demonstrativo>('GET', `/demonstrativos/${id}`),
  salvar: (id: number, conteudo: unknown) => json<Demonstrativo>('PUT', `/demonstrativos/${id}/conteudo`, conteudo),
  definirProfissional: (id: number, pid: number) => json<Demonstrativo>('PUT', `/demonstrativos/${id}/profissional/${pid}`),
  aprovarTexto: (id: number, secao: string) => json<Demonstrativo>('POST', `/demonstrativos/${id}/textos/${secao}/aprovar`),
  aprovar: (id: number) => json<Demonstrativo>('POST', `/demonstrativos/${id}/aprovar`),
  reabrir: (id: number, motivo: string) => json<Demonstrativo>('POST', `/demonstrativos/${id}/reabrir`, { motivo }),
  emitir: (id: number, formatos: string[]) => json<Demonstrativo>('POST', `/demonstrativos/${id}/emitir`, { formatos }),
  retificar: (id: number, motivo: string) => json<Demonstrativo>('POST', `/demonstrativos/${id}/retificar`, { motivo }),
  distribuir: (total_anual: string) => json<{ receitas_mensais: string[]; memoria: { mes: number; formula: string }[] }>(
    'POST', '/calculo/distribuir-uniforme', { total_anual }),
  simular: (p: ProjecaoPedido) => json<Projecao>('POST', '/calculo/projetar', p),
  aplicarProjecao: (id: number, p: ProjecaoPedido) => json<Demonstrativo>('POST', `/demonstrativos/${id}/projecao`, p),
  projecao: (id: number) => json<Projecao | null>('GET', `/demonstrativos/${id}/projecao`),
  cenarios: (id: number) => json<Cenarios>('GET', `/demonstrativos/${id}/cenarios`),
  salvarPremissa: (id: number, nome: string, p: PremissaPedido) => json<Cenarios>('PUT', `/demonstrativos/${id}/cenarios/${nome}`, p),
  aplicarCenario: (id: number, nome: string, mes_inicial: string | null) =>
    json<Demonstrativo>('POST', `/demonstrativos/${id}/cenarios/${nome}/aplicar`, { mes_inicial }),
  sazonalidades: (cnae?: string) => json<Sazonalidade[]>('GET', `/sazonalidades${cnae ? `?cnae=${encodeURIComponent(cnae)}` : ''}`),
  criarSazonalidade: (s: unknown) => json<Sazonalidade>('POST', '/sazonalidades', s),
  aprovarSazonalidade: (sid: number) => json<Sazonalidade>('POST', `/sazonalidades/${sid}/aprovar`),
  buscarCnae: (q: string, filtro: Record<string, string> = {}) =>
    json<Cnae[]>('GET', `/cnae?${new URLSearchParams(Object.entries({ q, ...filtro }).filter(([, v]) => v))}`),
  cnae: (codigo: string) => json<CnaeDetalhe>('GET', `/cnae/${codigo}`),
  tabelaCnae: () => json<TabelaCnae>('GET', '/cnae/tabela'),
  categoriasCnae: (nivel: string, pai = '') =>
    json<Categoria[]>('GET', `/cnae/categorias?${new URLSearchParams(pai ? { nivel, pai } : { nivel })}`),
  atualizacoesCnae: () => json<AtualizacaoCnae[]>('GET', '/cnae/atualizacoes'),
  previaCnae: async (arquivo: File, modo: string) => {
    const f = new FormData(); f.append('arquivo', arquivo); f.append('modo', modo)
    return (await req('POST', '/cnae/atualizacao/previa', f, false, true)).json() as Promise<PreviaCnae>
  },
  previaCnaeIbge: (modo: string) => json<PreviaCnae>('POST', `/cnae/atualizacao/previa-ibge?modo=${modo}`),
  aplicarCnae: (d: { sha256: string; modo: string; versao_tabela: string; motivo: string }) =>
    json<AtualizacaoCnae>('POST', '/cnae/atualizacao', d),
  modelos: (filtro: Record<string, string> = {}) =>
    json<Modelo[]>('GET', `/modelos?${new URLSearchParams(Object.entries(filtro).filter(([, v]) => v))}`),
  criarModelo: (m: unknown) => json<Modelo>('POST', '/modelos', m),
  alterarModelo: (id: number, m: unknown) => json<Modelo>('PUT', `/modelos/${id}`, m),
  aprovarModelo: (id: number) => json<Modelo>('POST', `/modelos/${id}/aprovar`),
  arquivarModelo: (id: number) => json<Modelo>('POST', `/modelos/${id}/arquivar`),
  sugestoes: (id: number, secao: string, nivel = '') =>
    json<Sugestao[]>('GET', `/demonstrativos/${id}/modelos?secao=${secao}${nivel ? `&nivel_texto=${nivel}` : ''}`),
  questionarios: () => json<Questionarios>('GET', '/justificativas/questionarios'),
  salvarInformacoes: (id: number, secao: string, dados: Record<string, unknown>) =>
    json<Demonstrativo>('PUT', `/demonstrativos/${id}/informacoes/${secao}`, dados),
  usarModelo: (id: number, secao: string, mid: number) =>
    json<Demonstrativo>('POST', `/demonstrativos/${id}/textos/${secao}/usar-modelo/${mid}`),
  statusIA: () => json<{ habilitada: boolean; modelo: string }>('GET', '/ia/status'),
  gerarIA: (id: number, secao: string, instrucoes: string, nivel: NivelTexto = 'tecnico') =>
    json<GeracaoIA>('POST', `/demonstrativos/${id}/textos/${secao}/gerar-ia`, { instrucoes: instrucoes || null, nivel }),
  usoIA: (id: number) => json<UsoIA[]>('GET', `/demonstrativos/${id}/uso-ia`),
  historico: (id: number) => json<Historico[]>('GET', `/demonstrativos/${id}/historico`),
  usuarios: () => json<Usuario[]>('GET', '/usuarios'),
  criarUsuario: (u: unknown) => json<Usuario>('POST', '/usuarios', u),
  alterarUsuario: (id: number, u: unknown) => json<Usuario>('PUT', `/usuarios/${id}`, u),
  trocarSenha: async (senha_atual: string, senha_nova: string) => { await req('POST', '/auth/senha', { senha_atual, senha_nova }) },
  gerarPrevia: (id: number) => json<Previa>('POST', `/demonstrativos/${id}/previa`),
  documentos: (id: number) => json<DocumentoVersao[]>('GET', `/demonstrativos/${id}/documentos`),
  conferencia: (docId: number) => json<ConferenciaArquivos>('GET', `/documentos/${docId}/conferencia`),
  composicao: (id: number) => json<Composicao>('GET', `/demonstrativos/${id}/composicao`),
  modeloBnb: () => json<SituacaoModelo>('GET', '/modelo-bnb'),
  autorizarModelo: (motivo: string) => json<SituacaoModelo>('POST', '/modelo-bnb/autorizar', { motivo }),
  painel: () => json<Painel>('GET', '/painel'),
  demonstrativosEmpresa: (id: number) => json<HistoricoDemonstrativos>('GET', `/empresas/${id}/demonstrativos`),
  copias: () => json<Copias>('GET', '/backups'),
  criarCopia: (motivo: string) => json<{ nome: string }>('POST', '/backups', { motivo: motivo || null }),
  conferirCopia: (nome: string) => json<{ ok: boolean; erro?: string; arquivos_conferidos?: number }>('GET', `/backups/${nome}/conferir`),
  enviarCopia: async (arquivo: File) => {
    const f = new FormData(); f.append('arquivo', arquivo)
    return (await req('POST', '/backups/enviar', f, false, true)).json() as Promise<{ nome: string }>
  },
  restaurarCopia: (nome: string, confirmacao: string, motivo: string) =>
    json<{ restaurado: string; copia_anterior: string }>('POST', `/backups/${nome}/restaurar`, { confirmacao, motivo }),
  arquivo: async (url: string) => URL.createObjectURL(await (await req('GET', url)).blob()),
  baixar: async (url: string, nome: string) => {
    const u = URL.createObjectURL(await (await req('GET', url)).blob())
    const a = document.createElement('a'); a.href = u; a.download = nome; a.click()
    setTimeout(() => URL.revokeObjectURL(u), 10000)
  },
}

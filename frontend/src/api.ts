// Cliente da API. Nenhum cálculo financeiro é feito no navegador: totais vêm sempre da API.
export type Pendencia = { nivel: 'erro' | 'aviso'; campo: string; mensagem: string }
export type Representante = { nome: string; cpf: string; ordem: number }
export type Empresa = {
  id: number; razao_social: string; documento: string; tipo_documento: string; municipio: string; uf: string
  municipio_uf: string; cnae_principal: string | null; representantes: Representante[]
}
export type Profissional = { id: number; nome: string; conselho: string; registro: string; uf: string; texto_modelo: string }
export type Item = { ordem?: number; nome: string; quantidade_ano: string | null; valor_unitario: string | null; valor_total?: string | null }
export type Texto = { secao: string; texto: string; origem: string; status: 'sugerido' | 'editado' | 'aprovado'; aprovado_em: string | null }
export type Documento = { id: number; tipo: 'xlsx' | 'pdf' | 'xls'; sha256: string; versao_modelo_bnb: string; gerado_em: string }
export type Versao = {
  numero: number; tipo: 'original' | 'retificadora'; data_demonstrativo: string | null; atividade: string | null
  cnae: string | null; itens: Item[]; receitas_mensais: (string | null)[]; textos: Record<string, Texto>
  total_produtos: string; total_meses: string; diferenca: string; motivo_diferenca: string | null
  hash_conteudo: string | null; documentos: Documento[]
}
export type Demonstrativo = {
  id: number; status: 'rascunho' | 'aprovado' | 'emitido'; empresa: Empresa; profissional: Profissional | null
  versao_atual: number; versoes: { numero: number; tipo: string; criado_em: string }[]; versao: Versao
  pendencias: Pendencia[]
}
export type Passo = { mes: number; formula: string; resultado: string }
export type Projecao = {
  metodo: 'uniforme' | 'rampa' | 'crescimento' | 'sazonal' | 'manual'; descricao: string; total_anual: string
  pesos: string[]; receitas_mensais: string[]; memoria: Passo[]; parametros: Record<string, unknown>; mes_inicial: string | null
}
export type ProjecaoPedido = {
  metodo: string; total_anual?: string | null; percentual_inicial?: string; meses_ate_estabilizar?: number
  taxa_mensal?: string; sazonalidade_id?: number; mes_inicial?: string | null
}
export type Sazonalidade = { id: number; codigo_cnae: string; fatores: string[]; fonte: string; aprovado: boolean }
export type Cnae = {
  codigo: string; descricao: string; classe: string; classe_descricao: string | null; grupo: string; grupo_descricao: string | null
  divisao: string; divisao_descricao: string | null; secao: string; secao_descricao: string | null
}
export type Modelo = {
  id: number; codigo_cnae: string; nivel: 'subclasse' | 'classe' | 'divisao' | 'geral'; secao: string; titulo: string | null
  texto: string; observacao: string | null; status: 'rascunho' | 'aprovado' | 'arquivado'; versao: number
  autor_id: number | null; aprovado_por: number | null; aprovado_em: string | null; lacunas: number
}
export type Sugestao = { modelo: Modelo; texto_preenchido: string; lacunas: string[] }
export type GeracaoIA = { demonstrativo: Demonstrativo; fatos_usados: string[]; lacunas: string[]; modelo: string }
export type UsoIA = { id: number; secao: string; modelo: string; tokens: number | null; data_hora: string; prompt_resumo: string; resposta: string }
export type Historico = { data_hora: string; usuario: string | null; entidade: string; entidade_id: string; acao: string
  campo: string | null; valor_anterior: string | null; valor_novo: string | null; motivo: string | null }
export type Usuario = { id: number; nome: string; email: string; papel: 'admin' | 'contador' | 'revisor'; ativo: boolean }
export type Resumo = { id: number; status: string; empresa: string; documento: string; versao_atual: number; tipo: string; total_meses: string | null }

const CHAVE = 'drp_token'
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

async function req(metodo: string, url: string, corpo?: unknown, form = false): Promise<Response> {
  const headers: Record<string, string> = {}
  const t = sessao.token()
  if (t) headers.Authorization = `Bearer ${t}`
  let body: BodyInit | undefined
  if (form) { body = new URLSearchParams(corpo as Record<string, string>) }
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
  empresas: () => json<Empresa[]>('GET', '/empresas'),
  criarEmpresa: (e: unknown) => json<Empresa>('POST', '/empresas', e),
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
  sazonalidades: (cnae?: string) => json<Sazonalidade[]>('GET', `/sazonalidades${cnae ? `?cnae=${encodeURIComponent(cnae)}` : ''}`),
  criarSazonalidade: (s: unknown) => json<Sazonalidade>('POST', '/sazonalidades', s),
  aprovarSazonalidade: (sid: number) => json<Sazonalidade>('POST', `/sazonalidades/${sid}/aprovar`),
  buscarCnae: (q: string) => json<Cnae[]>('GET', `/cnae?q=${encodeURIComponent(q)}`),
  cnae: (codigo: string) => json<Cnae>('GET', `/cnae/${codigo}`),
  modelos: (filtro: Record<string, string> = {}) =>
    json<Modelo[]>('GET', `/modelos?${new URLSearchParams(Object.entries(filtro).filter(([, v]) => v))}`),
  criarModelo: (m: unknown) => json<Modelo>('POST', '/modelos', m),
  alterarModelo: (id: number, m: unknown) => json<Modelo>('PUT', `/modelos/${id}`, m),
  aprovarModelo: (id: number) => json<Modelo>('POST', `/modelos/${id}/aprovar`),
  arquivarModelo: (id: number) => json<Modelo>('POST', `/modelos/${id}/arquivar`),
  sugestoes: (id: number, secao: string) => json<Sugestao[]>('GET', `/demonstrativos/${id}/modelos?secao=${secao}`),
  usarModelo: (id: number, secao: string, mid: number) =>
    json<Demonstrativo>('POST', `/demonstrativos/${id}/textos/${secao}/usar-modelo/${mid}`),
  statusIA: () => json<{ habilitada: boolean; modelo: string }>('GET', '/ia/status'),
  gerarIA: (id: number, secao: string, instrucoes: string) =>
    json<GeracaoIA>('POST', `/demonstrativos/${id}/textos/${secao}/gerar-ia`, { instrucoes: instrucoes || null }),
  usoIA: (id: number) => json<UsoIA[]>('GET', `/demonstrativos/${id}/uso-ia`),
  historico: (id: number) => json<Historico[]>('GET', `/demonstrativos/${id}/historico`),
  usuarios: () => json<Usuario[]>('GET', '/usuarios'),
  criarUsuario: (u: unknown) => json<Usuario>('POST', '/usuarios', u),
  alterarUsuario: (id: number, u: unknown) => json<Usuario>('PUT', `/usuarios/${id}`, u),
  trocarSenha: async (senha_atual: string, senha_nova: string) => { await req('POST', '/auth/senha', { senha_atual, senha_nova }) },
  arquivo: async (url: string) => URL.createObjectURL(await (await req('GET', url)).blob()),
}

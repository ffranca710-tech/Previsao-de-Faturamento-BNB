// Tabela CNAE oficial: pesquisa (código, descrição, atividade), navegação pelas categorias
// (seção > divisão > grupo > classe), detalhe da subclasse e atualização da base (só administrador).
import { useEffect, useState } from 'react'
import { api, type AtualizacaoCnae, type Categoria, type Cnae, type CnaeDetalhe, type PreviaCnae, type TabelaCnae as Tabela,
  type Usuario } from '../api'

const NIVEIS = ['secao', 'divisao', 'grupo', 'classe'] as const
const NOME_NIVEL: Record<string, string> = { secao: 'Seção', divisao: 'Divisão', grupo: 'Grupo', classe: 'Classe' }
const ORIGEM: Record<string, string> = { tabela_inicial: 'Tabela inicial do sistema', arquivo: 'Arquivo enviado', ibge_api: 'API do IBGE' }

export default function TabelaCnae({ eu }: { eu: Usuario | null }) {
  const [info, setInfo] = useState<Tabela | null>(null)
  const [q, setQ] = useState('')
  const [secao, setSecao] = useState('')
  const [secoes, setSecoes] = useState<Categoria[]>([])
  const [resultado, setResultado] = useState<Cnae[] | null>(null)
  const [caminho, setCaminho] = useState<Categoria[]>([])
  const [filhos, setFilhos] = useState<Categoria[]>([])
  const [detalhe, setDetalhe] = useState<CnaeDetalhe | null>(null)
  const [erro, setErro] = useState('')

  const carregarInfo = () => api.tabelaCnae().then(setInfo).catch((x) => setErro(x.message))
  useEffect(() => {
    carregarInfo()
    api.categoriasCnae('secao').then((s) => { setSecoes(s); setFilhos(s) }).catch((x) => setErro(x.message))
  }, [])

  async function pesquisar(ev?: React.FormEvent) {
    ev?.preventDefault(); setErro(''); setCaminho([])
    try { setResultado(await api.buscarCnae(q, { secao, limite: '50' })) } catch (x) { setErro((x as Error).message) }
  }
  async function abrir(cat: Categoria | null, nivel: number) {
    const novo = cat ? [...caminho.slice(0, nivel), cat] : []
    setCaminho(novo); setResultado(null)
    if (!cat) { setFilhos(secoes); return }
    if (cat.nivel === 'classe') {
      const lista = await api.buscarCnae('', { divisao: cat.codigo.slice(0, 2), limite: '100' })
      setFilhos([]); setResultado(lista.filter((s) => s.classe === cat.codigo)); return
    }
    setFilhos(await api.categoriasCnae(NIVEIS[NIVEIS.indexOf(cat.nivel) + 1], cat.codigo))
  }

  return (
    <section>
      <h2>Tabela CNAE</h2>
      {info && <p className="suave">CNAE {info.versao} · {info.ativas.toLocaleString('pt-BR')} subclasses ativas
        {info.subclasses !== info.ativas && ` (${info.subclasses - info.ativas} desativadas)`}
        {' · '}{info.com_atividades ? `${info.com_atividades.toLocaleString('pt-BR')} com lista de atividades do IBGE` : 'sem lista de atividades do IBGE (importe o arquivo oficial para pesquisar por atividade)'}
        {info.ultima_atualizacao && ` · última carga: ${new Date(info.ultima_atualizacao.data_hora).toLocaleDateString('pt-BR')}`}</p>}
      {erro && <p className="erro">{erro}</p>}

      <form className="cartao linha filtro" onSubmit={pesquisar}>
        <label className="cresce">Pesquisar CNAE<input value={q} onChange={(x) => setQ(x.target.value)} placeholder="Código (4781-4/00, 4781), descrição ou atividade (salão de beleza)" /></label>
        <label>Seção<select value={secao} onChange={(x) => setSecao(x.target.value)}>
          <option value="">Todas</option>{secoes.map((s) => <option key={s.codigo} value={s.codigo}>{s.codigo} · {s.descricao.slice(0, 40)}</option>)}</select></label>
        <button type="submit">Pesquisar</button>
      </form>

      <div className="duas">
        <div className="cartao">
          <nav className="trilha" aria-label="Categorias">
            <button className="link" onClick={() => abrir(null, 0)}>Seções</button>
            {caminho.map((c, i) => <span key={c.codigo}> › <button className="link" onClick={() => abrir(c, i)}>{NOME_NIVEL[c.nivel]} {c.codigo}</button></span>)}
          </nav>
          {resultado ? <>
            <h3>{resultado.length} subclasse(s)</h3>
            <ul className="lista-cnae">{resultado.map((s) => (
              <li key={s.codigo}><button className="link" onClick={() => api.cnae(s.codigo).then(setDetalhe)}>
                <strong>{s.codigo}</strong> {s.descricao}</button>
                {s.atividade_encontrada && <span className="suave"> · atividade: {s.atividade_encontrada.toLowerCase()}</span>}
                {!s.ativo && <span className="aviso"> · desativada</span>}</li>))}
            </ul></> :
            <ul className="lista-cnae">{filhos.map((c) => (
              <li key={c.codigo}><button className="link" onClick={() => abrir(c, caminho.length)}>
                <strong>{c.codigo}</strong> {c.descricao}</button> <span className="suave">({c.subclasses})</span></li>))}
            </ul>}
        </div>
        <div className="cartao">
          {!detalhe ? <p className="suave">Escolha uma subclasse para ver o detalhe.</p> : <>
            <h3>{detalhe.codigo} · {detalhe.descricao}</h3>
            {!detalhe.ativo && <p className="aviso">Desativada na tabela oficial atual: empresas antigas mantêm o código, mas ele não pode ser incluído em cadastro novo.</p>}
            <dl className="hierarquia">
              <dt>Seção</dt><dd>{detalhe.secao} · {detalhe.secao_descricao}</dd>
              <dt>Divisão</dt><dd>{detalhe.divisao} · {detalhe.divisao_descricao}</dd>
              <dt>Grupo</dt><dd>{detalhe.grupo} · {detalhe.grupo_descricao}</dd>
              <dt>Classe</dt><dd>{detalhe.classe} · {detalhe.classe_descricao}</dd>
              <dt>Empresas</dt><dd>{detalhe.empresas} cadastrada(s) com este CNAE</dd>
            </dl>
            {detalhe.atividades?.length ? <><h4>Atividades (IBGE)</h4><ul>{detalhe.atividades.map((a) => <li key={a}>{a.toLowerCase()}</li>)}</ul></> : null}
            {detalhe.observacoes?.length ? <><h4>Notas explicativas</h4>{detalhe.observacoes.map((o, i) => <p key={i} className="nota">{o}</p>)}</> : null}
          </>}
        </div>
      </div>

      <Atualizacoes admin={eu?.papel === 'admin'} aoAplicar={carregarInfo} />
    </section>
  )
}

function Atualizacoes({ admin, aoAplicar }: { admin: boolean; aoAplicar: () => void }) {
  const [lista, setLista] = useState<AtualizacaoCnae[]>([])
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [modo, setModo] = useState('completa')
  const [previa, setPrevia] = useState<PreviaCnae | null>(null)
  const [versao, setVersao] = useState('2.3')
  const [motivo, setMotivo] = useState('')
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const recarregar = () => api.atualizacoesCnae().then(setLista).catch(() => setLista([]))
  useEffect(() => { recarregar() }, [])

  async function verPrevia(doIbge: boolean) {
    setErro(''); setMsg(''); setPrevia(null); setOcupado(true)
    try { setPrevia(doIbge ? await api.previaCnaeIbge(modo) : await api.previaCnae(arquivo as File, modo)) }
    catch (x) { setErro((x as Error).message) } finally { setOcupado(false) }
  }
  async function aplicar() {
    if (!previa) return
    setErro(''); setOcupado(true)
    try {
      await api.aplicarCnae({ sha256: previa.sha256, modo: previa.modo, versao_tabela: versao, motivo })
      setMsg('Tabela CNAE atualizada e registrada.'); setPrevia(null); setMotivo(''); recarregar(); aoAplicar()
    } catch (x) { setErro((x as Error).message) } finally { setOcupado(false) }
  }

  return (
    <div className="cartao">
      <h3>Atualização da base CNAE</h3>
      {admin ? <>
        <p className="suave">Use o arquivo oficial do IBGE: o JSON da API (servicodados.ibge.gov.br/api/v2/cnae/subclasses, traz a lista de
          atividades) ou a planilha "Estrutura Detalhada" de subclasses do CONCLA (.xlsx). Primeiro o sistema mostra a prévia; nada muda
          antes de você confirmar. Subclasses que saem da tabela ficam desativadas, nunca apagadas.</p>
        {msg && <p className="ok">{msg}</p>}
        {erro && <p className="erro">{erro}</p>}
        <div className="linha">
          <label className="cresce">Arquivo oficial<input type="file" accept=".json,.xlsx,.csv" onChange={(x) => setArquivo(x.target.files?.[0] ?? null)} /></label>
          <label>Modo<select value={modo} onChange={(x) => setModo(x.target.value)}>
            <option value="completa">Tabela completa (desativa o que não vier)</option>
            <option value="parcial">Parcial (só inclui e corrige)</option></select></label>
        </div>
        <div className="linha">
          <button type="button" disabled={!arquivo || ocupado} onClick={() => verPrevia(false)}>Ver prévia do arquivo</button>
          <button type="button" className="secundario" disabled={ocupado} onClick={() => verPrevia(true)}>Baixar do IBGE e ver prévia</button>
        </div>
        {previa && <div className="previa" aria-label="Prévia da atualização">
          <h4>Prévia: {previa.nome_arquivo} ({previa.formato})</h4>
          <table><tbody>
            <tr><td>Subclasses no arquivo</td><td className="num">{previa.total}</td></tr>
            <tr><td>Novas</td><td className="num">{previa.novos}</td></tr>
            <tr><td>Com descrição ou hierarquia alterada</td><td className="num">{previa.alterados}</td></tr>
            <tr><td>Desativadas (saíram da tabela)</td><td className="num">{previa.desativados}</td></tr>
            <tr><td>Reativadas</td><td className="num">{previa.reativados}</td></tr>
            <tr><td>Com atividades/notas do IBGE</td><td className="num">{previa.enriquecidos}</td></tr>
          </tbody></table>
          {previa.exemplos.alterados.length > 0 && <><h4>Alterações (até 20)</h4><ul>{previa.exemplos.alterados.map((a) => (
            <li key={a.codigo}><strong>{a.codigo}</strong>: {Object.entries(a.campos).map(([k, [antes, depois]]) => `${k}: "${antes}" → "${depois}"`).join('; ')}</li>))}</ul></>}
          {previa.desativados > 0 && <p className="aviso">Desativadas: {previa.exemplos.desativados.join(', ')}
            {previa.impacto.empresas?.length ? ` · usadas por ${previa.impacto.empresas.length} empresa(s), que mantêm o código` : ''}
            {previa.impacto.modelos_texto?.length ? ` · ${previa.impacto.modelos_texto.length} modelo(s) de texto` : ''}
            {previa.impacto.sazonalidades?.length ? ` · ${previa.impacto.sazonalidades.length} perfil(is) de sazonalidade` : ''}</p>}
          <div className="linha">
            <label>Versão da tabela<input value={versao} onChange={(x) => setVersao(x.target.value)} /></label>
            <label className="cresce">Motivo (obrigatório)<input value={motivo} onChange={(x) => setMotivo(x.target.value)} placeholder="Ex.: publicação oficial IBGE de 2027" /></label>
          </div>
          <button type="button" disabled={motivo.trim().length < 5 || ocupado} onClick={aplicar}>Confirmar atualização</button>
        </div>}
      </> : <p className="suave">Só o administrador atualiza a base.</p>}
      <h4>Registro das cargas</h4>
      <table><thead><tr><th>Data</th><th>Origem</th><th>Arquivo</th><th>Modo</th><th>Total</th><th>Novas</th><th>Alteradas</th><th>Desativadas</th><th>Motivo</th></tr></thead>
        <tbody>{lista.map((a) => (
          <tr key={a.id}><td>{new Date(a.data_hora).toLocaleString('pt-BR')}</td><td>{ORIGEM[a.origem] ?? a.origem}</td>
            <td title={`SHA-256 ${a.sha256}`}>{a.nome_arquivo}</td><td>{a.modo}</td><td className="num">{a.total}</td>
            <td className="num">{a.novos}</td><td className="num">{a.alterados}</td><td className="num">{a.desativados}</td><td>{a.motivo ?? ''}</td></tr>))}
        </tbody></table>
    </div>
  )
}

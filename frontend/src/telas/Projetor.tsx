// Projetor de 12 meses: simula métodos lado a lado e aplica o escolhido. Toda conta é feita na API.
import { useEffect, useState } from 'react'
import { api, type Demonstrativo, type Projecao, type ProjecaoPedido, type Sazonalidade } from '../api'
import { moeda, paraDecimal } from '../formato'
import Cenarios, { lerPercentual, NOMES_METODO as NOMES, TabelaIndicadores } from './Cenarios'
import { BarrasMensais, Linhas } from './Graficos'

type Simulacao = { pedido: ProjecaoPedido; resultado: Projecao }
type Props = { d: Demonstrativo; editavel: boolean; executar: (fn: () => Promise<Demonstrativo>, aviso?: string) => Promise<void> }

export default function Projetor({ d, editavel, executar }: Props) {
  const cnae = d.versao.cnae ?? d.empresa.cnae_principal ?? ''
  const [metodo, setMetodo] = useState('rampa')
  const [total, setTotal] = useState(moeda(d.versao.total_produtos))
  const [p0, setP0] = useState('50')
  const [n, setN] = useState(6)
  const [taxa, setTaxa] = useState('2')
  const [pcts, setPcts] = useState<string[]>(Array(12).fill(''))
  const [perfis, setPerfis] = useState<Sazonalidade[]>([])
  const [perfil, setPerfil] = useState<number>(0)
  const [inicio, setInicio] = useState('')
  const [sims, setSims] = useState<Simulacao[]>([])
  const [aplicada, setAplicada] = useState<Projecao | null>(null)
  const [erro, setErro] = useState('')

  useEffect(() => {
    api.sazonalidades(cnae || undefined).then((l) => { const ok = l.filter((x) => x.aprovado); setPerfis(ok); setPerfil(ok[0]?.id ?? 0) })
      .catch(() => setPerfis([]))
  }, [cnae])
  useEffect(() => { api.projecao(d.id).then(setAplicada).catch(() => setAplicada(null)) }, [d])
  useEffect(() => { setTotal(moeda(d.versao.total_produtos)) }, [d.versao.total_produtos])

  function pedido(): ProjecaoPedido {
    const base = { metodo, total_anual: paraDecimal(total), mes_inicial: inicio ? `${inicio}-01` : null }
    if (metodo === 'rampa') return { ...base, percentual_inicial: paraDecimal(p0) ?? '', meses_ate_estabilizar: n }
    if (metodo === 'crescimento') return { ...base, taxa_mensal: taxa.trim().replace(',', '.') }
    if (metodo === 'sazonal') return { ...base, sazonalidade_id: perfil }
    if (metodo === 'personalizada') return { ...base, percentuais: pcts.map((x, i) => lerPercentual(x || '0', `Mês ${i + 1}`)) }
    return base
  }
  async function simular() {
    setErro('')
    try {
      const p = pedido()
      const r = await api.simular(p)
      setSims([...sims.filter((s) => s.resultado.descricao !== r.descricao), { pedido: p, resultado: r }].slice(-4))
    } catch (x) { setErro((x as Error).message) }
  }
  const maior = Math.max(1, ...sims.flatMap((s) => s.resultado.receitas_mensais.map(Number)))

  return (<>
    <div className="cartao projetor">
      <h3>Projetor de 12 meses</h3>
      <p className="suave">Métodos: constante, progressiva, implantação gradual, sazonal e personalizada. Simule, compare lado a lado e aplique o escolhido. O total anual parte do total dos produtos; o mês 12 absorve o arredondamento para fechar ao centavo.</p>
      {editavel && <>
        <div className="linha">
          <label>Método<select value={metodo} onChange={(e) => setMetodo(e.target.value)}>
            {['uniforme', 'crescimento', 'rampa', 'sazonal', 'personalizada'].map((m) => <option key={m} value={m}>{NOMES[m]}</option>)}</select></label>
          <label>Total anual R$<input className="num" value={total} onChange={(e) => setTotal(e.target.value)} /></label>
          <label>1º mês (opcional)<input type="month" value={inicio} onChange={(e) => setInicio(e.target.value)} /></label>
        </div>
        <div className="linha">
          {metodo === 'rampa' && <>
            <label>% de um mês normal no mês 1<input className="num" value={p0} onChange={(e) => setP0(e.target.value)} /></label>
            <label>Estabiliza no mês<select value={n} onChange={(e) => setN(Number(e.target.value))}>
              {Array.from({ length: 12 }, (_, i) => <option key={i + 1} value={i + 1}>{i + 1}</option>)}</select></label>
          </>}
          {metodo === 'personalizada' && <div className="pcts">
            <span className="suave">Participação de cada mês (% do ano; se não somar 100, vale como peso relativo). Soma: {
              pcts.reduce((a, x) => a + (Number(x.replace(',', '.')) || 0), 0).toLocaleString('pt-BR', { maximumFractionDigits: 4 })}</span>
            {pcts.map((x, i) => <label key={i}>Mês {i + 1}<input className="num" aria-label={`Participação mês ${i + 1}`} value={x}
              onChange={(e) => setPcts(pcts.map((y, j) => j === i ? e.target.value : y))} /></label>)}</div>}
          {metodo === 'crescimento' && <label>Crescimento ao mês (%)<input className="num" value={taxa} onChange={(e) => setTaxa(e.target.value)} /></label>}
          {metodo === 'sazonal' && (perfis.length
            ? <label className="cresce">Perfil aprovado (CNAE {cnae || 'qualquer'})<select value={perfil} onChange={(e) => setPerfil(Number(e.target.value))}>
              {perfis.map((s) => <option key={s.id} value={s.id}>#{s.id} {s.codigo_cnae} · {s.fonte.slice(0, 70)}</option>)}</select></label>
            : <p className="aviso">Nenhum perfil de sazonalidade aprovado para o CNAE {cnae || 'informado'}. Cadastre e aprove um em Cadastros; sem fonte registrada a sazonalidade não é usada.</p>)}
          <button className="secundario" onClick={simular} disabled={metodo === 'sazonal' && !perfil}>Simular</button>
        </div>
      </>}
      {erro && <p className="erro">{erro}</p>}
      {sims.length > 0 && <>
        <table className="comparacao">
          <thead><tr><th>Mês</th>{sims.map((s, i) => <th key={i} className="num" title={s.resultado.descricao}>{NOMES[s.resultado.metodo]}</th>)}</tr></thead>
          <tbody>
            {Array.from({ length: 12 }, (_, m) => (
              <tr key={m}><td>{m + 1}</td>{sims.map((s, i) => {
                const v = s.resultado.receitas_mensais[m]
                return <td key={i} className="num"><span className="barra" style={{ width: `${(Number(v) / maior) * 100}%` }} />{moeda(v)}</td>
              })}</tr>))}
            <tr><td><strong>Total</strong></td>{sims.map((s, i) => <td key={i} className="num"><strong>{moeda(s.resultado.total_anual)}</strong></td>)}</tr>
            <tr><td></td>{sims.map((s, i) => <td key={i} className="num">
              <button onClick={() => executar(() => api.aplicarProjecao(d.id, s.pedido), `Projeção aplicada: ${NOMES[s.resultado.metodo]}.`)}>Aplicar</button>{' '}
              <button className="secundario" onClick={() => setSims(sims.filter((_, j) => j !== i))}>×</button></td>)}</tr>
          </tbody>
        </table>
        {sims.map((s, i) => <details key={i}><summary>Memória de cálculo · {NOMES[s.resultado.metodo]}: {s.resultado.descricao}</summary>
          <ul>{s.resultado.memoria.map((m) => <li key={m.mes}>Mês {m.mes}: {m.formula}</li>)}</ul></details>)}
      </>}
      {sims.length > 0 && sims[0].resultado.indicadores && <>
        <Linhas titulo="Simulações: receita mensal (R$)" series={sims.map((s, i) => ({ nome: NOMES[s.resultado.metodo], cor: ['#257de0', '#f47230', '#00b894', '#f2a600'][i], valores: s.resultado.receitas_mensais }))} />
        <TabelaIndicadores colunas={sims.map((s) => ({ nome: NOMES[s.resultado.metodo], ind: s.resultado.indicadores! }))} />
      </>}
      {aplicada && <div className="info aplicada">
        <strong>Projeção gravada neste demonstrativo: {NOMES[aplicada.metodo]}{aplicada.cenario ? ` (cenário ${aplicada.cenario})` : ''}</strong> · {aplicada.descricao}
        {aplicada.indicadores && <div className="graficos">
          <BarrasMensais titulo="Receita prevista por mês (R$)" valores={aplicada.receitas_mensais} />
          <Linhas titulo="Receita acumulada (R$)" series={[{ nome: 'Acumulado', cor: '#257de0', valores: aplicada.indicadores.acumulado }]} />
        </div>}
        {aplicada.indicadores && <TabelaIndicadores colunas={[{ nome: 'Projeção gravada', ind: aplicada.indicadores }]} />}
        <details><summary>Memória de cálculo gravada</summary><ul>{aplicada.memoria.map((m) => <li key={m.mes}>Mês {m.mes}: {m.formula}</li>)}
          {aplicada.indicadores?.memoria.map((m, i) => <li key={'i' + i}>{m}</li>)}</ul></details>
      </div>}
    </div>
    <Cenarios d={d} editavel={editavel} perfis={perfis} executar={executar} />
    </>
  )
}

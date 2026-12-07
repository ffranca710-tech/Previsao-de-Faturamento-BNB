// Cenários conservador, realista e otimista: premissas configuráveis, comparação, indicadores e capacidade.
// Toda conta é feita na API; a tela só mostra e envia as premissas.
import { useEffect, useState } from 'react'
import { api, type Cenario, type Cenarios as Dados, type Demonstrativo, type Indicadores, type PremissaPedido, type Sazonalidade } from '../api'
import { moeda } from '../formato'
import { CORES_CENARIO, Linhas } from './Graficos'

export const NOMES_METODO: Record<string, string> = {
  uniforme: 'Constante', crescimento: 'Progressiva', rampa: 'Implantação gradual', sazonal: 'Sazonal (perfil aprovado)',
  personalizada: 'Personalizada', manual: 'Valores informados',
}
const OPCOES = ['uniforme', 'crescimento', 'rampa', 'sazonal', 'personalizada']
const pct = (v: string | null | undefined) => v == null ? '—' : `${moeda(v)}%`
export function lerPercentual(t: string, campo: string): string {
  const n = t.trim().replace(',', '.')
  if (!/^-?\d+(\.\d{1,4})?$/.test(n)) throw new Error(`${campo}: informe um número (ex.: -15 ou 7,5).`)
  return n
}

type Form = { vq: string; vp: string; metodo: string; p0: string; n: number; taxa: string; perfil: number; pcts: string; just: string }
function paraForm(c: Cenario): Form {
  const p = c.premissas, prm = p.parametros as Record<string, unknown>
  return {
    vq: moeda(String(p.variacao_quantidade)).replace(/,00$/, ''), vp: moeda(String(p.variacao_preco)).replace(/,00$/, ''),
    metodo: p.metodo ?? '', p0: String(prm.percentual_inicial ?? '50').replace('.', ','), n: Number(prm.meses_ate_estabilizar ?? 6),
    taxa: String(prm.taxa_mensal ?? '2').replace('.', ','), perfil: Number(prm.sazonalidade_id ?? 0),
    pcts: ((prm.percentuais as string[] | undefined) ?? []).map((x) => x.replace('.', ',')).join('; '), just: p.justificativa ?? '',
  }
}

export function TabelaIndicadores({ colunas }: { colunas: { nome: string; ind: Indicadores }[] }) {
  const linha = (rotulo: string, f: (i: Indicadores) => string, dica?: string) =>
    <tr><td title={dica}>{rotulo}</td>{colunas.map((c) => <td key={c.nome} className="num">{f(c.ind)}</td>)}</tr>
  return <table className="indicadores">
    <thead><tr><th>Indicador</th>{colunas.map((c) => <th key={c.nome} className="num">{c.nome}</th>)}</tr></thead>
    <tbody>
      {linha('Receita anual (R$)', (i) => moeda(i.total_anual), 'Soma dos 12 meses')}
      {linha('Média mensal (R$)', (i) => moeda(i.media_mensal), 'Receita anual / 12')}
      {linha('Maior mês', (i) => `mês ${i.maior_mes}: ${moeda(i.maior_valor)}`)}
      {linha('Menor mês', (i) => `mês ${i.menor_mes}: ${moeda(i.menor_valor)}`)}
      {linha('Amplitude (R$)', (i) => moeda(i.amplitude), 'Maior mês − menor mês')}
      {linha('1º semestre', (i) => `${moeda(i.primeiro_semestre)} (${pct(i.pct_primeiro_semestre)})`)}
      {linha('2º semestre', (i) => `${moeda(i.segundo_semestre)} (${pct(i.pct_segundo_semestre)})`)}
      {linha('Metade da receita atingida', (i) => i.mes_metade ? `mês ${i.mes_metade}` : '—', 'Primeiro mês em que o acumulado chega a 50% do ano')}
      {linha('Variação mês 1 → mês 12', (i) => pct(i.variacao_mes1_mes12))}
      {linha('Desvio padrão mensal (R$)', (i) => moeda(i.desvio_padrao))}
      {linha('Coeficiente de variação', (i) => pct(i.coeficiente_variacao), 'Desvio padrão / média × 100: quanto a receita oscila entre os meses')}
      {linha('Meses sem receita', (i) => i.meses_sem_receita.length ? i.meses_sem_receita.join(', ') : 'nenhum')}
    </tbody>
  </table>
}

type Props = { d: Demonstrativo; editavel: boolean; perfis: Sazonalidade[]; executar: (fn: () => Promise<Demonstrativo>, aviso?: string) => Promise<void> }

export default function Cenarios({ d, editavel, perfis, executar }: Props) {
  const [dados, setDados] = useState<Dados | null>(null)
  const [forms, setForms] = useState<Record<string, Form>>({})
  const [erro, setErro] = useState('')
  const [msg, setMsg] = useState('')
  const carregar = (x: Dados) => { setDados(x); setForms(Object.fromEntries(x.cenarios.map((c) => [c.nome, paraForm(c)]))) }
  useEffect(() => { setMsg(''); api.cenarios(d.id).then(carregar).catch((e) => setErro((e as Error).message)) }, [d])
  if (!dados) return erro ? <p className="erro">{erro}</p> : null
  if (!d.versao.itens.length) return <div className="cartao"><h3>Cenários</h3><p className="suave">Cadastre os produtos para comparar cenários.</p></div>

  const muda = (nome: string, campo: keyof Form, v: string | number) => setForms({ ...forms, [nome]: { ...forms[nome], [campo]: v } })
  async function salvar(nome: string) {
    setErro(''); setMsg('')
    try {
      const f = forms[nome]
      const p: PremissaPedido = { variacao_quantidade: lerPercentual(f.vq || '0', 'Variação de quantidade'),
        variacao_preco: lerPercentual(f.vp || '0', 'Variação de preço'), metodo: f.metodo || null, justificativa: f.just || null }
      if (f.metodo === 'rampa') Object.assign(p, { percentual_inicial: lerPercentual(f.p0, '% no mês 1'), meses_ate_estabilizar: f.n })
      if (f.metodo === 'crescimento') p.taxa_mensal = lerPercentual(f.taxa, 'Crescimento ao mês')
      if (f.metodo === 'sazonal') p.sazonalidade_id = f.perfil || perfis[0]?.id
      if (f.metodo === 'personalizada') {
        const l = f.pcts.split(';').map((x) => x.trim()).filter(Boolean)
        if (l.length !== 12) throw new Error('Personalizada: informe 12 participações separadas por ponto e vírgula.')
        p.percentuais = l.map((x, i) => lerPercentual(x, `Mês ${i + 1}`))
      }
      carregar(await api.salvarPremissa(d.id, nome, p))
      setMsg(`Premissas do cenário ${nome} gravadas no histórico.`)
    } catch (x) { setErro((x as Error).message) }
  }
  const cs = dados.cenarios
  const celula = (fn: (c: Cenario) => React.ReactNode) => cs.map((c) => <td key={c.nome}>{fn(c)}</td>)

  return (
    <div className="cartao cenarios">
      <h3>Cenários: conservador, realista e otimista</h3>
      <p className="suave">As premissas variam quantidade e preço dos produtos cadastrados (total dos produtos: R$ {moeda(dados.total_produtos)}).
        Sem método próprio, o cenário usa o da projeção atual ({dados.nome_metodo_base}). Os valores iniciais são só ponto de partida: grave as premissas do cliente.
        Só o cenário que fecha com os produtos pode ir para o documento.</p>
      <table className="premissas">
        <thead><tr><th>Premissa</th>{cs.map((c) => <th key={c.nome}><i className="cor" style={{ background: CORES_CENARIO[c.nome] }} />{c.rotulo}{c.premissas.padrao && <small className="suave"> (padrão)</small>}</th>)}</tr></thead>
        <tbody>
          <tr><td>Variação da quantidade (%)</td>{celula((c) => <input className="num" aria-label={`Variação de quantidade ${c.nome}`} disabled={!editavel} value={forms[c.nome].vq} onChange={(e) => muda(c.nome, 'vq', e.target.value)} />)}</tr>
          <tr><td>Variação do preço (%)</td>{celula((c) => <input className="num" aria-label={`Variação de preço ${c.nome}`} disabled={!editavel} value={forms[c.nome].vp} onChange={(e) => muda(c.nome, 'vp', e.target.value)} />)}</tr>
          <tr><td>Método de distribuição</td>{celula((c) => <select aria-label={`Método ${c.nome}`} disabled={!editavel} value={forms[c.nome].metodo} onChange={(e) => muda(c.nome, 'metodo', e.target.value)}>
            <option value="">Mesmo da projeção ({dados.nome_metodo_base})</option>
            {OPCOES.map((m) => <option key={m} value={m} disabled={m === 'sazonal' && !perfis.length}>{NOMES_METODO[m]}</option>)}</select>)}</tr>
          <tr><td>Parâmetros do método</td>{celula((c) => {
            const f = forms[c.nome]
            if (f.metodo === 'rampa') return <span className="parametros"><label>% no mês 1<input className="num" disabled={!editavel} value={f.p0} onChange={(e) => muda(c.nome, 'p0', e.target.value)} /></label>
              <label>estável no mês<select disabled={!editavel} value={f.n} onChange={(e) => muda(c.nome, 'n', Number(e.target.value))}>{Array.from({ length: 12 }, (_, i) => <option key={i}>{i + 1}</option>)}</select></label></span>
            if (f.metodo === 'crescimento') return <label>% ao mês<input className="num" disabled={!editavel} value={f.taxa} onChange={(e) => muda(c.nome, 'taxa', e.target.value)} /></label>
            if (f.metodo === 'sazonal') return <select disabled={!editavel} value={f.perfil} onChange={(e) => muda(c.nome, 'perfil', Number(e.target.value))}>{perfis.map((s) => <option key={s.id} value={s.id}>#{s.id} {s.codigo_cnae}</option>)}</select>
            if (f.metodo === 'personalizada') return <input placeholder="12 valores: 5; 5; 8; ..." disabled={!editavel} value={f.pcts} onChange={(e) => muda(c.nome, 'pcts', e.target.value)} />
            return <span className="suave">—</span>
          })}</tr>
          <tr><td>Justificativa da premissa</td>{celula((c) => <textarea rows={2} disabled={!editavel} value={forms[c.nome].just} maxLength={2000} onChange={(e) => muda(c.nome, 'just', e.target.value)} />)}</tr>
          {editavel && <tr><td></td>{celula((c) => <button className="secundario" onClick={() => salvar(c.nome)}>Gravar premissas</button>)}</tr>}
        </tbody>
      </table>
      {erro && <p className="erro">{erro}</p>}
      {msg && <p className="ok">{msg}</p>}

      <Linhas titulo="Receita mensal por cenário (R$)" series={cs.map((c) => ({ nome: c.rotulo, cor: CORES_CENARIO[c.nome], valores: c.projecao.receitas_mensais }))} />
      <Linhas titulo="Receita acumulada por cenário (R$)" series={cs.map((c) => ({ nome: c.rotulo, cor: CORES_CENARIO[c.nome], valores: c.projecao.indicadores!.acumulado }))} />

      <table className="comparacao">
        <thead><tr><th>Mês</th>{cs.map((c) => <th key={c.nome} className="num" colSpan={2}>{c.rotulo}</th>)}</tr>
          <tr><th></th>{cs.map((c) => [<th key={c.nome + 'm'} className="num">no mês</th>, <th key={c.nome + 'a'} className="num">acumulado</th>])}</tr></thead>
        <tbody>
          {Array.from({ length: 12 }, (_, m) => <tr key={m}><td>{m + 1}</td>{cs.map((c) => [
            <td key={c.nome + 'm'} className="num">{moeda(c.projecao.receitas_mensais[m])}</td>,
            <td key={c.nome + 'a'} className="num suave">{moeda(c.projecao.indicadores!.acumulado[m])}</td>])}</tr>)}
          <tr><td><strong>Ano</strong></td>{cs.map((c) => <td key={c.nome} colSpan={2} className="num"><strong>{moeda(c.total_anual)}</strong>
            {c.confere_com_produtos ? <span className="selo confere"> confere com os produtos</span> : <span className="selo"> difere dos produtos</span>}</td>)}</tr>
          {editavel && <tr><td></td>{cs.map((c) => <td key={c.nome} colSpan={2} className="num">
            <button disabled={!c.confere_com_produtos} title={c.confere_com_produtos ? '' : 'Este cenário muda quantidade ou preço: ajuste os produtos para usá-lo no documento.'}
              onClick={() => executar(() => api.aplicarCenario(d.id, c.nome, null), `Cenário ${c.rotulo} aplicado aos 12 meses.`)}>Usar no demonstrativo</button></td>)}</tr>}
        </tbody>
      </table>
      {dados.cenario_aplicado && <p className="info">Meses do demonstrativo vêm do cenário <strong>{dados.cenario_aplicado}</strong>.</p>}

      <h4>Indicadores</h4>
      <TabelaIndicadores colunas={cs.map((c) => ({ nome: c.rotulo, ind: c.projecao.indicadores! }))} />

      <h4>Capacidade operacional e coerência</h4>
      {cs.every((c) => !c.capacidade.length) && <p className="suave">Informe a capacidade por mês dos produtos (etapa Produtos) para validar se a empresa consegue atender cada mês.</p>}
      {cs.some((c) => c.capacidade.length > 0) && <table className="capacidade">
        <thead><tr><th>Produto</th><th className="num">Capacidade/mês</th>{cs.map((c) => <th key={c.nome} className="num">{c.rotulo}: pico de uso</th>)}</tr></thead>
        <tbody>{cs[0].capacidade.map((k, j) => <tr key={k.nome}><td>{k.nome}</td><td className="num">{moeda(k.capacidade_mensal)}</td>
          {cs.map((c) => { const x = c.capacidade[j]; return <td key={c.nome} className={`num ${x.meses_acima.length ? 'erro' : ''}`}
            title={x.memoria.join('\n')}>{moeda(x.maior_utilizacao)}%{x.meses_acima.length ? ` (acima nos meses ${x.meses_acima.join(', ')})` : ''}</td> })}</tr>)}</tbody>
      </table>}
      {cs.map((c) => c.avisos.length > 0 && <ul key={c.nome} className="avisos"><li><strong>{c.rotulo}</strong></li>
        {c.avisos.map((a, i) => <li key={i} className={a.nivel}>{a.nivel === 'erro' ? '✖ ' : '⚠ '}{a.mensagem}</li>)}</ul>)}

      <details><summary>Memória de cálculo dos cenários</summary>
        {cs.map((c) => <div key={c.nome}><strong>{c.rotulo}</strong><ul>
          {c.memoria_premissas.map((m, i) => <li key={i}>{m}</li>)}
          <li>Distribuição: {c.projecao.nome_metodo} · {c.projecao.descricao}</li>
          {c.projecao.memoria.map((m) => <li key={'m' + m.mes}>Mês {m.mes}: {m.formula}</li>)}
          {c.projecao.indicadores!.memoria.map((m, i) => <li key={'i' + i}>{m}</li>)}
          {c.capacidade.flatMap((k) => k.memoria.map((m, i) => <li key={k.nome + i}>{k.nome}: {m}</li>))}
        </ul></div>)}
      </details>
    </div>
  )
}

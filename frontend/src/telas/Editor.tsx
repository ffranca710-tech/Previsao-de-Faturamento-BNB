import { useEffect, useRef, useState } from 'react'
import { api, type Composicao, type ConferenciaArquivos, type DocumentoVersao, type Previa, type CampoQuestionario, type Demonstrativo, type GeracaoIA, type Historico, type NivelTexto, type Profissional,
  type Questionarios, type Sugestao, type UsoIA } from '../api'
import { lacunas, moeda, NIVEL, paraDecimal, SECOES, STATUS, valorHistorico } from '../formato'
import CampoCnae from './CampoCnae'
import Projetor from './Projetor'

const ETAPAS = ['Identificação', 'Produtos e serviços', 'Receitas 12 meses', 'Textos', 'Revisão e emissão']

export default function Editor({ id }: { id: number }) {
  const [d, setD] = useState<Demonstrativo | null>(null)
  const [etapa, setEtapa] = useState(0)
  const [erro, setErro] = useState('')
  const [salvo, setSalvo] = useState('')

  useEffect(() => { api.obter(id).then(setD).catch((x) => setErro(x.message)) }, [id])

  async function executar(fn: () => Promise<Demonstrativo>, aviso = 'Salvo.') {
    setErro(''); setSalvo('')
    try { setD(await fn()); setSalvo(aviso) } catch (x) { setErro((x as Error).message) }
  }

  if (!d) return <p>{erro || 'Carregando…'}</p>
  const editavel = d.status === 'rascunho'
  const props = { d, editavel, executar }
  const erros = d.pendencias.filter((p) => p.nivel === 'erro').length

  return (
    <section>
      <div className="cabecalho-dem">
        <div>
          <h2>{d.empresa.razao_social}</h2>
          <p className="suave">{d.empresa.documento} · {d.empresa.municipio_uf} · Demonstrativo #{d.id} · versão {d.versao.numero} ({STATUS[d.versao.tipo]})</p>
        </div>
        <span className={`selo ${d.status}`}>{STATUS[d.status]}</span>
      </div>
      <ol className="etapas">
        {ETAPAS.map((nome, i) => (
          <li key={nome} className={i === etapa ? 'atual' : ''}><button className="link" onClick={() => setEtapa(i)}>{i + 1}. {nome}</button></li>
        ))}
      </ol>
      {!editavel && <p className="info">Este demonstrativo está {STATUS[d.status].toLowerCase()} e não pode ser editado. {d.status === 'aprovado' ? 'Reabra-o na Revisão para alterar.' : 'Para alterar, crie uma retificadora na Revisão.'}</p>}
      {erro && <pre className="erro">{erro}</pre>}
      {salvo && <p className="ok">{salvo}</p>}
      {etapa === 0 && <Identificacao {...props} />}
      {etapa === 1 && <Produtos {...props} />}
      {etapa === 2 && <Receitas {...props} />}
      {etapa === 3 && <Textos {...props} />}
      {etapa === 4 && <Revisao {...props} />}
      <div className="navegacao">
        {etapa > 0 && <button className="secundario" onClick={() => setEtapa(etapa - 1)}>Voltar</button>}
        {etapa < 4 && <button onClick={() => setEtapa(etapa + 1)}>Próxima etapa</button>}
        <span className="suave">{erros ? `${erros} pendência(s) para aprovar` : 'Sem pendências'}</span>
      </div>
    </section>
  )
}

type Props = { d: Demonstrativo; editavel: boolean; executar: (fn: () => Promise<Demonstrativo>, aviso?: string) => Promise<void> }

function Identificacao({ d, editavel, executar }: Props) {
  const [profs, setProfs] = useState<Profissional[]>([])
  const [data, setData] = useState(d.versao.data_demonstrativo ?? '')
  const [atividade, setAtividade] = useState(d.versao.atividade ?? '')
  const [cnae, setCnae] = useState(d.versao.cnae ?? d.empresa.cnae_principal ?? '')
  useEffect(() => { api.profissionais().then(setProfs) }, [])
  return (
    <div className="cartao">
      <h3>Informação e cliente</h3>
      <p>Tipo: <strong>{STATUS[d.versao.tipo]}</strong> {d.versao.tipo === 'retificadora' && <span className="suave">(o quadro de comentários vira "Justificativa para o Ajuste das Receitas")</span>}</p>
      <div className="linha">
        <label>Data do demonstrativo<input type="date" value={data} disabled={!editavel} onChange={(e) => setData(e.target.value)} /></label>
        <label className="cresce">Atividade<input value={atividade} disabled={!editavel} maxLength={300} onChange={(e) => setAtividade(e.target.value)} /></label>
      </div>
      <CampoCnae valor={cnae} desabilitado={!editavel} aoMudar={setCnae} rotulo="CNAE da atividade (define os modelos de texto)" />
      <label>Profissional habilitado
        <select value={d.profissional?.id ?? ''} disabled={!editavel} onChange={(e) => executar(() => api.definirProfissional(d.id, Number(e.target.value)))}>
          <option value="">Selecione…</option>
          {profs.map((p) => <option key={p.id} value={p.id}>{p.texto_modelo}</option>)}
        </select>
      </label>
      <h4>Representantes da empresa (do cadastro)</h4>
      <ul>{d.empresa.representantes.map((r) => <li key={r.ordem}>{r.nome} · CPF {r.cpf}</li>)}</ul>
      {editavel && <button onClick={() => executar(() => api.salvar(d.id, { data_demonstrativo: data || null, atividade, cnae: cnae || null }))}>Salvar</button>}
    </div>
  )
}

function Produtos({ d, editavel, executar }: Props) {
  const [linhas, setLinhas] = useState(() => {
    const base = d.versao.itens.map((i) => ({ nome: i.nome, q: moeda(i.quantidade_ano), v: moeda(i.valor_unitario), c: moeda(i.capacidade_mensal) }))
    while (base.length < 6) base.push({ nome: '', q: '', v: '', c: '' })
    return base
  })
  const [erro, setErro] = useState('')
  function salvar() {
    setErro('')
    try {
      const itens = linhas.filter((l) => l.nome.trim() || l.q || l.v)
        .map((l) => ({ nome: l.nome.trim(), quantidade_ano: paraDecimal(l.q), valor_unitario: paraDecimal(l.v), capacidade_mensal: paraDecimal(l.c) }))
      if (itens.some((i) => !i.nome)) throw new Error('Informe o nome de cada produto ou serviço preenchido.')
      return executar(() => api.salvar(d.id, { itens }), 'Produtos salvos. Totais recalculados pelo servidor.')
    } catch (x) { setErro((x as Error).message) }
  }
  return (
    <div className="cartao">
      <h3>Descrição dos principais produtos/serviços/comercialização</h3>
      <p className="suave">Até 6 itens. Se houver mais, agrupe por tipo e eleja os mais relevantes (regra do BNB).</p>
      <table>
        <thead><tr><th>Item</th><th>Nome do produto ou serviço prestado</th><th className="num">Quantidade por ano (A)</th><th className="num">Valor unitário R$ (B)</th><th className="num">Valor total R$ (A×B)</th><th className="num" title="Opcional. Quantidade máxima que a empresa consegue vender ou produzir por mês. Usada para validar a capacidade operacional da projeção; não sai no documento do BNB.">Capacidade por mês (opcional)</th></tr></thead>
        <tbody>
          {linhas.map((l, i) => (
            <tr key={i}>
              <td>{i + 1}</td>
              <td><input value={l.nome} disabled={!editavel} maxLength={200} onChange={(e) => setLinhas(linhas.map((x, j) => j === i ? { ...x, nome: e.target.value } : x))} /></td>
              <td><input className="num" value={l.q} disabled={!editavel} inputMode="decimal" onChange={(e) => setLinhas(linhas.map((x, j) => j === i ? { ...x, q: e.target.value } : x))} /></td>
              <td><input className="num" value={l.v} disabled={!editavel} inputMode="decimal" onChange={(e) => setLinhas(linhas.map((x, j) => j === i ? { ...x, v: e.target.value } : x))} /></td>
              <td className="num calculado">{moeda(d.versao.itens[i]?.valor_total)}</td>
              <td><input className="num" aria-label={`Capacidade mensal do item ${i + 1}`} value={l.c} disabled={!editavel} inputMode="decimal" onChange={(e) => setLinhas(linhas.map((x, j) => j === i ? { ...x, c: e.target.value } : x))} /></td>
            </tr>
          ))}
        </tbody>
        <tfoot><tr><td colSpan={4}>Total dos produtos (calculado pelo servidor)</td><td className="num calculado"><strong>{moeda(d.versao.total_produtos)}</strong></td><td></td></tr></tfoot>
      </table>
      {erro && <p className="erro">{erro}</p>}
      {editavel && <button onClick={salvar}>Salvar e calcular</button>}
    </div>
  )
}

function Receitas({ d, editavel, executar }: Props) {
  const [meses, setMeses] = useState(d.versao.receitas_mensais.map((v) => moeda(v)))
  const [motivo, setMotivo] = useState(d.versao.motivo_diferenca ?? '')
  const [erro, setErro] = useState('')
  useEffect(() => { setMeses(d.versao.receitas_mensais.map((v) => moeda(v))) }, [d.versao.receitas_mensais])
  function salvar() {
    setErro('')
    try {
      const valores = meses.map((m) => paraDecimal(m))
      return executar(() => api.salvar(d.id, { receitas_mensais: valores, motivo_diferenca: motivo || null }), 'Receitas salvas.')
    } catch (x) { setErro((x as Error).message) }
  }
  const dif = d.versao.diferenca !== '0.00'
  const campo = (i: number) => (
    <tr key={i}><td>{i + 1}</td><td><input className="num" value={meses[i]} disabled={!editavel} inputMode="decimal"
      onChange={(e) => setMeses(meses.map((x, j) => j === i ? e.target.value : x))} /></td></tr>)
  return (<>
    <Projetor d={d} editavel={editavel} executar={executar} />
    <div className="cartao">
      <h3>Receitas totais estimadas para os próximos 12 meses</h3>
      <p className="suave">Valores que vão para o demonstrativo. Pode ajustar à mão; nesse caso a memória registra os valores como informados pelo usuário.</p>
      <div className="duas">
        <table><thead><tr><th>Mês</th><th className="num">Receita prevista R$</th></tr></thead><tbody>{[0, 1, 2, 3, 4, 5].map(campo)}</tbody></table>
        <table><thead><tr><th>Mês</th><th className="num">Receita prevista R$</th></tr></thead><tbody>{[6, 7, 8, 9, 10, 11].map(campo)}</tbody></table>
      </div>
      <table className="conferencia"><tbody>
        <tr><td>Total dos 12 meses (servidor)</td><td className="num">{moeda(d.versao.total_meses)}</td></tr>
        <tr><td>Total dos produtos (servidor)</td><td className="num">{moeda(d.versao.total_produtos)}</td></tr>
        <tr className={dif ? 'alerta' : ''}><td>Diferença</td><td className="num">{moeda(d.versao.diferenca)}</td></tr>
      </tbody></table>
      {(dif || motivo) && <label>Motivo da diferença (obrigatório para aprovar se houver diferença)<textarea value={motivo} disabled={!editavel} onChange={(e) => setMotivo(e.target.value)} /></label>}
      {erro && <p className="erro">{erro}</p>}
      {editavel && <button onClick={salvar}>Salvar receitas</button>}
    </div>
  </>)
}

function Textos({ d, editavel, executar }: Props) {
  const doServidor = () => Object.fromEntries(SECOES.map((s) => [s.chave, d.versao.textos[s.chave]?.texto ?? '']))
  const [textos, setTextos] = useState<Record<string, string>>(doServidor)
  const anterior = useRef(doServidor())
  const [aberta, setAberta] = useState('')
  const [ia, setIa] = useState<{ habilitada: boolean; modelo: string } | null>(null)
  const [iaAberta, setIaAberta] = useState('')
  const [instrucoes, setInstrucoes] = useState('')
  const [gerando, setGerando] = useState('')
  const [ultima, setUltima] = useState<Record<string, GeracaoIA>>({})
  const [usos, setUsos] = useState<UsoIA[]>([])
  const [quest, setQuest] = useState<Questionarios | null>(null)
  const [niveis, setNiveis] = useState<Record<string, NivelTexto>>(() =>
    Object.fromEntries(SECOES.map((s) => [s.chave, d.versao.textos[s.chave]?.nivel ?? 'tecnico'])))
  useEffect(() => { api.questionarios().then(setQuest).catch(() => setQuest(null)) }, [])
  useEffect(() => { api.statusIA().then(setIa).catch(() => setIa(null)) }, [])
  useEffect(() => { api.usoIA(d.id).then(setUsos).catch(() => setUsos([])) }, [d])
  async function gerar(secao: string) {
    setGerando(secao)
    const caixa: { r?: GeracaoIA } = {}
    await executar(async () => { caixa.r = await api.gerarIA(d.id, secao, instrucoes, niveis[secao]); return caixa.r.demonstrativo },
      'Rascunho gerado pela IA. Revise, complete as lacunas, salve e aprove.')
    if (caixa.r) { setUltima({ ...ultima, [secao]: caixa.r }); setIaAberta(''); setInstrucoes('') }
    setGerando('')
  }
  useEffect(() => {
    // Atualiza só as seções que mudaram no servidor (ex.: modelo usado), sem perder o que está sendo digitado nas outras.
    const novo = doServidor()
    const antes = anterior.current
    setTextos((t) => Object.fromEntries(SECOES.map((s) => [s.chave, novo[s.chave] !== antes[s.chave] ? novo[s.chave] : t[s.chave]])))
    anterior.current = novo
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [d.versao.textos])
  const titulo = (chave: string, padrao: string) =>
    chave === 'comentario_receita' && d.versao.tipo === 'retificadora' ? 'Justificativa para o Ajuste das Receitas' : padrao
  return (
    <div className="cartao">
      <h3>Estratégias e comentários</h3>
      <p className="suave">Todo texto precisa ser aprovado antes do demonstrativo. Alterar um texto aprovado exige nova aprovação.</p>
      {SECOES.map((s) => {
        const t = d.versao.textos[s.chave]
        const pend = d.pendencias.find((p) => p.campo === s.chave && p.nivel === 'aviso')
        return (
          <div key={s.chave} className="bloco-texto">
            <div className="linha entre">
              <strong>{titulo(s.chave, s.titulo)}</strong>
              {t && <span className={`selo ${t.status}`}>{STATUS[t.status]}</span>}
            </div>
            {t && <span className="suave">Origem: {t.origem === 'biblioteca' ? 'biblioteca de modelos' : t.origem === 'ia' ? 'IA' : 'digitado'}
              {t.nivel && ` · nível ${quest?.niveis[t.nivel] ?? t.nivel}`}</span>}
            {quest?.secoes[s.chave] && <DadosSecao d={d} secao={s.chave} campos={quest.secoes[s.chave]} editavel={editavel} executar={executar} />}
            {editavel && quest && <div className="linha niveis" role="radiogroup" aria-label={`Nível do texto: ${s.titulo}`}>
              <span className="suave">Nível do texto:</span>
              {(Object.entries(quest.niveis) as [NivelTexto, string][]).map(([k, v]) => (
                <label key={k} className="marcar"><input type="radio" name={`nivel-${s.chave}`} checked={niveis[s.chave] === k}
                  onChange={() => setNiveis({ ...niveis, [s.chave]: k })} />{v}</label>))}
            </div>}
            <textarea rows={s.linhas} value={textos[s.chave]} disabled={!editavel} aria-label={s.titulo}
              onChange={(e) => setTextos({ ...textos, [s.chave]: e.target.value })} />
            {lacunas(textos[s.chave]).length > 0 && <p className="aviso lacunas">Complete com dados reais do cliente antes de aprovar: {lacunas(textos[s.chave]).join(' · ')}</p>}
            {editavel && <button type="button" className="link biblioteca" onClick={() => setAberta(aberta === s.chave ? '' : s.chave)}>
              {aberta === s.chave ? 'Fechar modelos' : 'Modelos da biblioteca'}</button>}
            {editavel && ia?.habilitada && <button type="button" className="link biblioteca" onClick={() => setIaAberta(iaAberta === s.chave ? '' : s.chave)}>
              {iaAberta === s.chave ? 'Fechar IA' : 'Gerar rascunho com IA'}</button>}
            {iaAberta === s.chave && <div className="painel-ia">
              <p className="suave">A IA recebe só dados do negócio: atividade e CNAEs do cadastro, município, produtos, receitas, projeção,
                os <strong>dados informados nesta seção</strong>, o texto atual e modelos aprovados. Nome da empresa, CNPJ/CPF e representantes
                não são enviados. Clientes, contratos, experiência e recursos só entram se estiverem nos dados informados; o resto volta como lacuna.</p>
              <label>Orientação opcional<input value={instrucoes} maxLength={1000} onChange={(e) => setInstrucoes(e.target.value)}
                placeholder="Ex.: destacar que o movimento cresce no fim do ano" /></label>
              <button type="button" disabled={!!gerando} onClick={() => gerar(s.chave)}>{gerando === s.chave ? 'Gerando…' : `Gerar rascunho (${quest?.niveis[niveis[s.chave]] ?? ''})`}</button>
            </div>}
            {ultima[s.chave] && t?.origem === 'ia' && ultima[s.chave].verificacao?.numeros_sem_fonte.length > 0 &&
              <p className="erro conferencia">Confira antes de aprovar: o texto cita {ultima[s.chave].verificacao.numeros_sem_fonte.join(', ')}, que não
                aparece(m) nos dados informados. Corrija ou apague se não for um dado real.</p>}
            {ultima[s.chave] && t?.origem === 'ia' && ultima[s.chave].verificacao?.sem_dados_da_secao &&
              <p className="aviso">Nenhum dado foi informado nesta seção: preencha "Dados reais desta seção" para a IA ter fatos do cliente.</p>}
            {ultima[s.chave] && t?.origem === 'ia' && <details className="detalhe-ia"><summary>O que a IA usou ({ultima[s.chave].modelo})</summary>
              <p><strong>Fatos do demonstrativo usados:</strong> {ultima[s.chave].fatos_usados.join('; ') || 'nenhum'}</p>
              <p><strong>Lacunas para completar:</strong> {ultima[s.chave].lacunas.join('; ') || 'nenhuma'}</p></details>}
            {aberta === s.chave && <Modelos d={d} secao={s.chave} nivel={niveis[s.chave]} usar={(mid) =>
              executar(() => api.usarModelo(d.id, s.chave, mid), 'Modelo aplicado. Complete as lacunas, salve e aprove.').then(() => setAberta(''))} />}
            <div className="linha entre">
              <span className="suave">{textos[s.chave].length} caracteres{pend ? ` · ${pend.mensagem}` : ''}</span>
              {editavel && t && t.status !== 'aprovado' && t.texto === textos[s.chave] && !lacunas(t.texto).length &&
                <button className="secundario" onClick={() => executar(() => api.aprovarTexto(d.id, s.chave), 'Texto aprovado.')}>Aprovar texto</button>}
            </div>
          </div>
        )
      })}
      {editavel && <button onClick={() => executar(() => api.salvar(d.id, { textos }), 'Textos salvos. Aprove cada um.')}>Salvar textos</button>}
      {ia && !ia.habilitada && <p className="suave">Geração por IA desligada neste servidor (defina ANTHROPIC_API_KEY para ligar).</p>}
      {usos.length > 0 && <details className="detalhe-ia"><summary>Registro de uso da IA ({usos.length})</summary>
        <table><thead><tr><th>Quando</th><th>Seção</th><th>Nível</th><th>Modelo</th><th className="num">Tokens</th><th>Conferência</th><th>Enviado</th></tr></thead>
          <tbody>{usos.map((u) => <tr key={u.id}><td>{new Date(u.data_hora).toLocaleString('pt-BR')}</td><td>{u.secao}</td>
            <td>{u.nivel ? quest?.niveis[u.nivel] ?? u.nivel : ''}</td><td>{u.modelo}</td>
            <td className="num">{u.tokens ?? ''}</td>
            <td>{u.verificacao ? (u.verificacao.numeros_sem_fonte.length ? `números sem fonte: ${u.verificacao.numeros_sem_fonte.join(', ')}` : 'ok') : ''}</td><td><details><summary>ver dados</summary><pre className="pacote">{u.prompt_resumo}</pre></details></td></tr>)}</tbody></table>
      </details>}
    </div>
  )
}

const NIVEIS_TEXTO: Record<string, string> = { sintetico: 'Sintético', tecnico: 'Técnico', completo: 'Completo' }
const ORIGEM: Record<string, string> = { ia: 'IA (revisado)', biblioteca: 'Biblioteca', manual: 'Digitado' }

/** De onde vem cada parte do documento do BNB. É o que fica gravado em cada emissão. */
function ComposicaoDocumento({ d }: { d: Demonstrativo }) {
  const [c, setC] = useState<Composicao | null>(null)
  useEffect(() => { api.composicao(d.id).then(setC).catch(() => setC(null)) }, [d])
  if (!c) return null
  const r = c.receitas
  return (
    <details className="composicao" open>
      <summary>Composição do documento ({c.tipo.valor === 'original' ? 'Original' : 'Retificadora'}, versão {c.tipo.versao})</summary>
      <table>
        <thead><tr><th>Parte do documento BNB</th><th>Células</th><th>Origem no sistema</th></tr></thead>
        <tbody>
          <tr><td>Tipo: {c.tipo.valor === 'original' ? 'Original' : 'Retificadora'}</td><td>{c.tipo.celula}</td><td>Versão {c.tipo.versao} do demonstrativo</td></tr>
          <tr><td>Cliente, CNPJ/CPF, município, data, atividade e profissional</td><td>{c.identificacao.celulas}</td>
            <td>Cadastro da empresa e do profissional · CNAE {c.cnae.codigo ?? 'não informado'}{c.cnae.descricao ? ` – ${c.cnae.descricao}` : ''}{c.cnae.secundarios.length ? ` (+${c.cnae.secundarios.length} secundário(s))` : ''}</td></tr>
          <tr><td>Representantes da empresa</td><td>{c.representantes.celulas}</td><td>Cadastro da empresa ({c.representantes.quantidade})</td></tr>
          <tr><td>Produtos e serviços</td><td>{c.produtos.celulas}</td><td>{c.produtos.itens.length} item(ns), total R$ {moeda(c.produtos.total)}</td></tr>
          <tr><td>Receitas dos 12 meses</td><td>{r.celulas}</td><td>{r.metodo ? `Projetor: ${r.nome_metodo}` : 'Digitadas'}{r.cenario ? ` · cenário ${r.cenario}` : ''}
            {r.premissas ? ` (quantidade ${moeda(r.premissas.variacao_quantidade)}%, preço ${moeda(r.premissas.variacao_preco)}%)` : ''} · total R$ {moeda(r.total)} · diferença {moeda(r.diferenca_produtos)}</td></tr>
          {SECOES.map((s) => { const j = c.justificativas[s.chave]; return <tr key={s.chave}><td>{s.titulo}</td><td></td>
            <td>{j ? `${ORIGEM[j.origem] ?? j.origem} · nível ${j.nivel ? NIVEIS_TEXTO[j.nivel] : 'não definido'} · ${STATUS[j.status] ?? j.status}${j.aprovado_por ? ` por ${j.aprovado_por}` : ''} · ${j.caracteres} caracteres` : 'Sem texto'}</td></tr> })}
          <tr><td>Títulos, declaração, observações, local/data e assinaturas</td><td>C2:N91 (fixo)</td>
            <td>{c.institucional.fonte} (versão {c.institucional.versao}) · {c.modelo.integro ? 'íntegro' : c.modelo.autorizado ? 'alteração autorizada' : 'ALTERADO SEM AUTORIZAÇÃO'}</td></tr>
        </tbody>
      </table>
    </details>
  )
}

const ARQ: Record<string, string> = { xlsx: 'Excel (.xlsx)', pdf: 'PDF', xls: 'Excel 97-2003 (.xls)' }

/** Resultado da conferência feita reabrindo os arquivos exportados. */
function Conferencia({ c, titulo }: { c: ConferenciaArquivos; titulo: string }) {
  const grupos = new Map<string, typeof c.itens>()
  c.itens.forEach((v) => { const k = `${ARQ[v.arquivo] ?? v.arquivo} · ${v.grupo}`; grupos.set(k, [...(grupos.get(k) ?? []), v]) })
  return (
    <details className={`conferencia-arquivos ${c.ok ? 'ok' : 'erro'}`}>
      <summary>{titulo}: {c.ok ? '✓' : '✖'} {c.aprovadas} de {c.total} verificações aprovadas</summary>
      <table><thead><tr><th>Arquivo e grupo</th><th>Verificação</th><th></th></tr></thead>
        <tbody>{[...grupos].flatMap(([g, itens]) => itens.map((v, i) => (
          <tr key={g + i} className={v.ok ? '' : 'falha'}><td>{i === 0 ? g : ''}</td><td>{v.verificacao}{v.detalhe && !v.ok ? ` — ${v.detalhe}` : ''}</td><td>{v.ok ? '✓' : '✖'}</td></tr>)))}</tbody></table>
    </details>
  )
}

function Revisao({ d, executar }: Props) {
  const [previa, setPrevia] = useState<Previa | null>(null)
  const [imagem, setImagem] = useState('')
  const [carregando, setCarregando] = useState(false)
  const [formatos, setFormatos] = useState(['xlsx', 'pdf'])
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  const [docs, setDocs] = useState<DocumentoVersao[]>([])
  const [conf, setConf] = useState<Record<number, ConferenciaArquivos>>({})
  useEffect(() => { api.documentos(d.id).then(setDocs).catch(() => setDocs([])) }, [d])
  async function gerarPrevia() {
    setCarregando(true); setErro('')
    try {
      const p = await api.gerarPrevia(d.id)
      setPrevia(p); setImagem(await api.arquivo(`/demonstrativos/${d.id}/previa/png`))
    } catch (x) { setErro((x as Error).message) }
    setCarregando(false)
  }
  async function baixar(url: string, nome: string) {
    const u = await api.arquivo(url)
    const a = document.createElement('a'); a.href = u; a.download = nome; a.click()
  }
  async function abrir(url: string) { window.open(await api.arquivo(url), '_blank') }
  async function verConferencia(id: number) { if (!conf[id]) setConf({ ...conf, [id]: await api.conferencia(id) }) }
  const erros = d.pendencias.filter((p) => p.nivel === 'erro')
  const avisos = d.pendencias.filter((p) => p.nivel === 'aviso')
  const versoes = [...new Set(docs.map((x) => x.versao))]
  const nomeArq = (x: DocumentoVersao) => `demonstrativo_${d.id}_v${x.versao}_${x.versao_tipo}.${x.tipo}`
  return (
    <div className="cartao">
      <h3>Revisão</h3>
      {erros.length > 0 && <><h4>Pendências que impedem a aprovação</h4><ul className="erro">{erros.map((p, i) => <li key={i}><strong>{p.campo}</strong>: {p.mensagem}</li>)}</ul></>}
      {avisos.length > 0 && <><h4>Avisos</h4><ul className="aviso">{avisos.map((p, i) => <li key={i}><strong>{p.campo}</strong>: {p.mensagem}</li>)}</ul></>}
      {!erros.length && d.status === 'rascunho' && <p className="ok">Tudo certo para aprovar.</p>}
      <ComposicaoDocumento d={d} />
      <div className="linha">
        <button className="secundario" onClick={gerarPrevia} disabled={carregando}>{carregando ? 'Gerando e conferindo a prévia…' : 'Gerar prévia'}</button>
        {d.status === 'rascunho' && <button disabled={erros.length > 0} onClick={() => executar(() => api.aprovar(d.id), 'Demonstrativo aprovado.')}>Aprovar demonstrativo</button>}
        {d.status === 'aprovado' && <>
          {(['xlsx', 'pdf', 'xls'] as const).map((f) => (
            <label key={f} className="check"><input type="checkbox" checked={formatos.includes(f)}
              onChange={(e) => setFormatos(e.target.checked ? [...formatos, f] : formatos.filter((x) => x !== f))} />.{f}</label>))}
          <button onClick={() => executar(() => api.emitir(d.id, formatos), 'Documentos emitidos e conferidos.')} disabled={!formatos.length}>Emitir documentos</button>
        </>}
      </div>
      {(d.status === 'aprovado' || d.status === 'emitido') && (
        <div className="linha">
          <input className="cresce" placeholder={d.status === 'aprovado' ? 'Motivo para reabrir' : 'Motivo da retificação'} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          {d.status === 'aprovado' && <button className="secundario" disabled={motivo.length < 3} onClick={() => executar(() => api.reabrir(d.id, motivo), 'Reaberto para edição.')}>Reabrir</button>}
          {d.status === 'emitido' && <button className="secundario" disabled={motivo.length < 3} onClick={() => executar(() => api.retificar(d.id, motivo), 'Retificadora criada.')}>Criar retificadora</button>}
        </div>
      )}
      {erro && <p className="erro">{erro}</p>}
      {previa && <div className="previa-bloco">
        <h4>Prévia · versão {previa.versao} ({previa.tipo}) · não é emissão</h4>
        <p className={previa.pronta_para_emitir ? 'ok' : 'aviso'}>{previa.pronta_para_emitir
          ? 'Arquivos da prévia conferidos: o documento está pronto para aprovar e emitir.'
          : `A prévia mostra como o documento está agora. ${previa.pendencias.length} pendência(s) ainda impedem a emissão.`}</p>
        <div className="linha">
          <button className="secundario" onClick={() => abrir(`/demonstrativos/${d.id}/previa/pdf`)}>Abrir PDF da prévia</button>
          <button className="secundario" onClick={() => baixar(`/demonstrativos/${d.id}/previa/xlsx`, `PREVIA_demonstrativo_${d.id}.xlsx`)}>Baixar Excel da prévia</button>
        </div>
        <Conferencia c={previa.conferencia} titulo="Conferência dos arquivos da prévia" />
        {imagem && <img className="previa-imagem" src={imagem} alt="Prévia da página do demonstrativo" />}
      </div>}
      {docs.length > 0 && <>
        <h4>Documentos emitidos</h4>
        {versoes.map((n) => { const lista = docs.filter((x) => x.versao === n); return (
          <div key={n} className="versao-docs">
            <div className="linha entre"><strong>Versão {n} · {lista[0].versao_tipo === 'original' ? 'Original' : 'Retificadora'} · {new Date(lista[0].gerado_em).toLocaleString('pt-BR')}</strong>
              <button className="secundario" onClick={() => baixar(`/demonstrativos/${d.id}/versoes/${n}/pacote.zip`, `demonstrativo_${d.id}_v${n}_${lista[0].versao_tipo}.zip`)}>Baixar pacote (.zip)</button></div>
            <table><thead><tr><th>Arquivo</th><th>Tamanho</th><th>Conferência</th><th>SHA-256</th><th></th></tr></thead>
              <tbody>{lista.map((x) => (
                <tr key={x.id}><td>{ARQ[x.tipo]}</td><td>{x.tamanho ? `${Math.ceil(x.tamanho / 1024)} KB` : '—'}</td>
                  <td>{x.conferencia_ok == null ? '—' : <button className="link" onClick={() => verConferencia(x.id)}>{x.conferencia_ok ? '✓' : '✖'} {x.verificacoes} verificações</button>}</td>
                  <td><code>{x.sha256.slice(0, 16)}…</code></td>
                  <td><button className="secundario" onClick={() => baixar(`/documentos/${x.id}`, nomeArq(x))}>Baixar</button></td></tr>))}
              </tbody></table>
            {lista.filter((x) => conf[x.id]).map((x) => <Conferencia key={x.id} c={conf[x.id]} titulo={`Conferência do ${ARQ[x.tipo]} emitido`} />)}
          </div>) })}
      </>}
      <HistoricoDemonstrativo id={d.id} key={`${d.id}-${d.versao_atual}-${d.status}`} />
    </div>
  )
}

function Modelos({ d, secao, nivel, usar }: { d: Demonstrativo; secao: string; nivel: NivelTexto; usar: (mid: number) => void }) {
  const [lista, setLista] = useState<Sugestao[] | null>(null)
  useEffect(() => { api.sugestoes(d.id, secao, nivel).then(setLista).catch(() => setLista([])) }, [d.id, secao, nivel, d.versao.informacoes])
  const cnae = d.versao.cnae ?? d.empresa.cnae_principal
  if (!lista) return <p className="suave">Carregando modelos…</p>
  return (
    <div className="modelos">
      {!cnae && <p className="aviso">Informe o CNAE na Identificação para ver modelos específicos da atividade.</p>}
      {lista.length === 0 && <p className="suave">Nenhum modelo aprovado para esta seção neste nível de texto. Cadastre e aprove em Biblioteca.</p>}
      {lista.map((s) => (
        <div key={s.modelo.id} className="modelo">
          <div className="linha entre"><strong>{s.modelo.titulo}</strong>
            <span className="suave">{NIVEL[s.modelo.nivel]} {s.modelo.codigo_cnae !== '*' && s.modelo.codigo_cnae} · versão {s.modelo.versao}</span></div>
          <p className="previa-texto">{s.texto_preenchido}</p>
          <div className="linha entre"><span className="suave">{s.lacunas.length} lacuna(s) para completar</span>
            <button type="button" className="secundario" onClick={() => usar(s.modelo.id)}>Usar este modelo</button></div>
        </div>))}
    </div>
  )
}

// Dados reais do campo: a única fonte de fatos do cliente para a IA e para os modelos da biblioteca.
function DadosSecao({ d, secao, campos, editavel, executar }: { d: Demonstrativo; secao: string; campos: CampoQuestionario[]
  editavel: boolean; executar: Props['executar'] }) {
  const salvos = d.versao.informacoes?.[secao] ?? {}
  const [valores, setValores] = useState<Record<string, unknown>>(salvos)
  useEffect(() => { setValores(d.versao.informacoes?.[secao] ?? {}) }, [d.versao.informacoes, secao])
  const preenchidos = Object.keys(salvos).length
  const muda = (k: string, v: unknown) => setValores({ ...valores, [k]: v })
  return (
    <details className="dados-secao" open={!preenchidos && editavel}>
      <summary>Dados reais desta seção ({preenchidos ? `${preenchidos} de ${campos.length} informados` : 'nada informado'})</summary>
      <p className="suave">Informe só o que é real e comprovável. A IA e os modelos usam apenas estes dados; o que ficar em branco vira lacuna.</p>
      {campos.map((c) => (
        <div key={c.chave} className="campo-dado">
          {c.tipo === 'multipla' ? <fieldset disabled={!editavel}><legend>{c.rotulo}</legend>
            {c.opcoes!.map((o) => { const marcados = (valores[c.chave] as string[] | undefined) ?? []
              return <label key={o} className="marcar"><input type="checkbox" checked={marcados.includes(o)}
                onChange={(e) => muda(c.chave, e.target.checked ? [...marcados, o] : marcados.filter((x) => x !== o))} />{o}</label> })}
          </fieldset>
          : c.tipo === 'opcao' ? <label>{c.rotulo}<select disabled={!editavel} value={(valores[c.chave] as string) ?? ''}
              onChange={(e) => muda(c.chave, e.target.value)}><option value="">—</option>{c.opcoes!.map((o) => <option key={o}>{o}</option>)}</select></label>
          : <label>{c.rotulo}<input disabled={!editavel} className={c.tipo === 'texto' ? '' : 'num'} placeholder={c.ajuda ?? ''}
              value={c.tipo === 'moeda' && typeof valores[c.chave] === 'string' && /^\d+\.\d{2}$/.test(valores[c.chave] as string)
                ? moeda(valores[c.chave] as string) : String(valores[c.chave] ?? '')}
              onChange={(e) => muda(c.chave, e.target.value)} /></label>}
        </div>))}
      {editavel && <button type="button" className="secundario" onClick={() => executar(() => api.salvarInformacoes(d.id, secao, valores),
        'Dados da seção salvos.')}>Salvar dados desta seção</button>}
    </details>
  )
}

const ENTIDADES: Record<string, string> = {
  demonstrativo: 'Demonstrativo', demonstrativo_versao: 'Versão', item_produto: 'Produto/serviço', receita_mensal: 'Receita do mês',
  texto_secao: 'Texto', cenario_projecao: 'Projeção', documento_gerado: 'Documento emitido', informacao_secao: 'Dados da seção',
}
const ACOES: Record<string, string> = { criar: 'incluiu', alterar: 'alterou', excluir: 'removeu' }

function HistoricoDemonstrativo({ id }: { id: number }) {
  const [linhas, setLinhas] = useState<Historico[] | null>(null)
  return (
    <details className="historico" onToggle={(e) => { if ((e.target as HTMLDetailsElement).open && !linhas) api.historico(id).then(setLinhas).catch(() => setLinhas([])) }}>
      <summary>Histórico de alterações</summary>
      {!linhas ? <p className="suave">Carregando…</p> : (
        <table>
          <thead><tr><th>Quando</th><th>Quem</th><th>O quê</th><th>Antes</th><th>Depois</th><th>Motivo</th></tr></thead>
          <tbody>{linhas.map((h, i) => (
            <tr key={i}><td>{new Date(h.data_hora).toLocaleString('pt-BR')}</td><td>{h.usuario ?? ''}</td>
              <td>{ACOES[h.acao] ?? h.acao} {ENTIDADES[h.entidade] ?? h.entidade} #{h.entidade_id} · {h.campo}</td>
              <td className="valor">{valorHistorico(h.valor_anterior)}</td><td className="valor">{valorHistorico(h.valor_novo)}</td><td>{h.motivo ?? ''}</td></tr>))}</tbody>
        </table>)}
    </details>
  )
}

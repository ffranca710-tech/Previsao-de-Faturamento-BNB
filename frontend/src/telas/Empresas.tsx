// Empresas: pesquisa, cadastro e edição, com CNAE principal e secundários da tabela oficial
// e histórico de alterações (quem, quando, o quê e por quê).
import { useEffect, useState } from 'react'
import { api, type Empresa, type HistoricoDemonstrativos, type HistoricoEmpresa } from '../api'
import { moeda, STATUS } from '../formato'
import CampoCnae from './CampoCnae'

const UFS = 'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split(' ')
type Rep = { nome: string; cpf: string }
const VAZIA = { razao_social: '', nome_fantasia: '', documento: '', municipio: '', uf: 'CE', cnae_principal: '',
  observacoes: '', ativa: true }
const CAMPOS: Record<string, string> = {
  razao_social: 'Razão social', nome_fantasia: 'Nome fantasia', documento: 'CNPJ/CPF', municipio: 'Município', uf: 'UF',
  cnae_principal: 'CNAE principal', observacoes: 'Observações', ativa: 'Ativa', codigo: 'CNAE', tipo: 'Tipo do CNAE',
  ordem: 'Ordem', nome: 'Nome', cpf: 'CPF', tipo_documento: 'Tipo de documento',
}

const sim = (v: string | null) => (v === 'True' ? 'Sim' : v === 'False' ? 'Não' : v ?? '')

export default function Empresas() {
  const [lista, setLista] = useState<Empresa[]>([])
  const [q, setQ] = useState('')
  const [filtroCnae, setFiltroCnae] = useState('')
  const [editando, setEditando] = useState<Empresa | null>(null)
  const [aberto, setAberto] = useState(false)
  const [e, setE] = useState({ ...VAZIA })
  const [sec, setSec] = useState<string[]>([])
  const [reps, setReps] = useState<Rep[]>([{ nome: '', cpf: '' }])
  const [motivo, setMotivo] = useState('')
  const [hist, setHist] = useState<HistoricoEmpresa[] | null>(null)
  const [dems, setDems] = useState<HistoricoDemonstrativos | null>(null)
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')

  const pesquisar = () => api.empresas({ q, cnae: filtroCnae }).then(setLista).catch((x) => setErro(x.message))
  useEffect(() => { pesquisar() }, [])   // eslint-disable-line react-hooks/exhaustive-deps

  function novo() {
    setEditando(null); setAberto(true); setE({ ...VAZIA }); setSec([]); setReps([{ nome: '', cpf: '' }])
    setMotivo(''); setHist(null); setDems(null); setMsg(''); setErro('')
  }
  function editar(x: Empresa) {
    setEditando(x); setAberto(true); setMsg(''); setErro(''); setMotivo('')
    setE({ razao_social: x.razao_social, nome_fantasia: x.nome_fantasia ?? '', documento: x.documento, municipio: x.municipio,
      uf: x.uf, cnae_principal: x.cnae_principal ?? '', observacoes: x.observacoes ?? '', ativa: x.ativa })
    setSec(x.cnaes_secundarios)
    setReps(x.representantes.length ? x.representantes.map((r) => ({ nome: r.nome, cpf: r.cpf })) : [{ nome: '', cpf: '' }])
    api.historicoEmpresa(x.id).then(setHist).catch(() => setHist(null))
    api.demonstrativosEmpresa(x.id).then(setDems).catch(() => setDems(null))
  }

  async function salvar(ev: React.FormEvent) {
    ev.preventDefault(); setErro(''); setMsg('')
    const corpo = { ...e, cnae_principal: e.cnae_principal || null, cnaes_secundarios: sec.filter(Boolean),
      nome_fantasia: e.nome_fantasia || null, observacoes: e.observacoes || null,
      representantes: reps.filter((r) => r.nome || r.cpf), motivo: motivo || null }
    try {
      const salvo = editando ? await api.alterarEmpresa(editando.id, corpo) : await api.criarEmpresa(corpo)
      const texto = editando ? 'Alterações salvas.' : 'Empresa cadastrada.'
      await pesquisar(); editar(salvo); setMsg(texto)
    } catch (x) { setErro((x as Error).message) }
  }

  return (
    <section>
      <h2>Empresas</h2>
      <form className="cartao linha filtro" onSubmit={(ev) => { ev.preventDefault(); pesquisar() }}>
        <label className="cresce">Pesquisar<input value={q} onChange={(x) => setQ(x.target.value)} placeholder="Razão social, nome fantasia ou CNPJ/CPF" /></label>
        <label>CNAE (código ou início)<input value={filtroCnae} onChange={(x) => setFiltroCnae(x.target.value)} placeholder="Ex.: 47 ou 4781-4" /></label>
        <button type="submit">Pesquisar</button>
        <button type="button" className="secundario" onClick={novo}>+ Nova empresa</button>
      </form>
      <table>
        <thead><tr><th>Razão social</th><th>Documento</th><th>Município-UF</th><th>CNAE principal</th><th>Secundários</th><th>Situação</th><th></th></tr></thead>
        <tbody>{lista.map((x) => (
          <tr key={x.id} className={editando?.id === x.id ? 'selecionada' : ''}>
            <td>{x.razao_social}{x.nome_fantasia && <span className="suave"> ({x.nome_fantasia})</span>}</td>
            <td>{x.documento}</td><td>{x.municipio_uf}</td>
            <td>{x.cnae_principal ?? <span className="suave">—</span>}</td>
            <td>{x.cnaes_secundarios.length || ''}</td>
            <td>{x.ativa ? 'Ativa' : 'Inativa'}</td>
            <td><button className="link" onClick={() => editar(x)}>Editar</button></td>
          </tr>))}
          {!lista.length && <tr><td colSpan={7} className="suave">Nenhuma empresa encontrada.</td></tr>}
        </tbody>
      </table>

      {aberto && <div className="duas">
        <form className="cartao" onSubmit={salvar} aria-label="Dados da empresa">
          <h3>{editando ? `Editar: ${editando.razao_social}` : 'Nova empresa'}</h3>
          {msg && <p className="ok">{msg}</p>}
          {erro && <p className="erro">{erro}</p>}
          <label>Razão social<input value={e.razao_social} onChange={(x) => setE({ ...e, razao_social: x.target.value })} required /></label>
          <label>Nome fantasia<input value={e.nome_fantasia} onChange={(x) => setE({ ...e, nome_fantasia: x.target.value })} /></label>
          <label>CNPJ ou CPF<input value={e.documento} onChange={(x) => setE({ ...e, documento: x.target.value })} required /></label>
          <div className="linha">
            <label className="cresce">Município<input value={e.municipio} onChange={(x) => setE({ ...e, municipio: x.target.value })} required /></label>
            <label>UF<select value={e.uf} onChange={(x) => setE({ ...e, uf: x.target.value })}>{UFS.map((u) => <option key={u}>{u}</option>)}</select></label>
          </div>

          <h4>Atividades (CNAE)</h4>
          <CampoCnae valor={e.cnae_principal} aoMudar={(c) => setE({ ...e, cnae_principal: c })} rotulo="CNAE principal" />
          {sec.map((c, i) => (
            <CampoCnae key={i} valor={c} rotulo={`CNAE secundário ${i + 1}`}
              aoMudar={(v) => setSec(v ? sec.map((y, j) => (j === i ? v : y)) : sec.filter((_, j) => j !== i))} />))}
          {sec.length < 99 && <button type="button" className="secundario" disabled={!e.cnae_principal}
            onClick={() => setSec([...sec, ''])}>+ CNAE secundário</button>}

          <h4>Representantes (até 5)</h4>
          {reps.map((r, i) => (
            <div className="linha" key={i}>
              <input className="cresce" placeholder="Nome" aria-label={`Nome do representante ${i + 1}`} value={r.nome}
                onChange={(x) => setReps(reps.map((y, j) => j === i ? { ...y, nome: x.target.value } : y))} />
              <input placeholder="CPF" aria-label={`CPF do representante ${i + 1}`} value={r.cpf}
                onChange={(x) => setReps(reps.map((y, j) => j === i ? { ...y, cpf: x.target.value } : y))} />
            </div>))}
          {reps.length < 5 && <button type="button" className="secundario" onClick={() => setReps([...reps, { nome: '', cpf: '' }])}>+ Representante</button>}

          <label>Observações<textarea rows={2} value={e.observacoes} onChange={(x) => setE({ ...e, observacoes: x.target.value })} /></label>
          <label className="marcar"><input type="checkbox" checked={e.ativa} onChange={(x) => setE({ ...e, ativa: x.target.checked })} /> Empresa ativa</label>
          {editando && <label>Motivo da alteração (obrigatório)<input value={motivo} onChange={(x) => setMotivo(x.target.value)} required minLength={3} /></label>}
          <button type="submit">{editando ? 'Salvar alterações' : 'Cadastrar empresa'}</button>
        </form>

        {editando && dems && <div className="cartao" aria-label="Demonstrativos da empresa">
          <h3>Demonstrativos, versões e documentos</h3>
          <p className="suave">{dems.resumo.demonstrativos} demonstrativos · {dems.resumo.emitidos} emitidos · {dems.resumo.versoes} versões
            ({dems.resumo.retificadoras} retificadoras) · {dems.resumo.documentos} arquivos ·
            receita projetada (versões atuais): R$ {moeda(dems.resumo.receita_projetada_versoes_atuais)}</p>
          {!dems.demonstrativos.length && <p className="suave">Nenhum demonstrativo desta empresa.</p>}
          {dems.demonstrativos.map((d) => (
            <div key={d.id} className="versoes-empresa">
              <div className="linha entre"><strong><a href={`#/d/${d.id}`}>Demonstrativo #{d.id}</a> · <span className={`selo ${d.status}`}>{STATUS[d.status] ?? d.status}</span></strong>
                <span className="suave">{d.alteracoes} alterações registradas · <a href={`#/d/${d.id}`}>abrir</a></span></div>
              <table><thead><tr><th>Versão</th><th>Data</th><th>Atividade</th><th className="num">Receita 12 meses (R$)</th><th>Criada por</th><th>Documentos</th></tr></thead>
                <tbody>{d.versoes.map((v) => (
                  <tr key={v.numero}>
                    <td>{v.numero} · {STATUS[v.tipo]}{v.atual ? ' (atual)' : ''}</td>
                    <td>{v.data_demonstrativo ? v.data_demonstrativo.split('-').reverse().join('/') : ''}</td>
                    <td>{v.atividade ?? ''}</td><td className="num">{moeda(v.total_meses)}</td>
                    <td>{v.criado_por ?? ''}{v.criado_em ? ` em ${new Date(v.criado_em).toLocaleDateString('pt-BR')}` : ''}</td>
                    <td>{!v.documentos.length ? <span className="suave">não emitida</span> : v.documentos.map((doc) => (
                      <button key={doc.id} className="link" title={`SHA-256 ${doc.sha256} · ${new Date(doc.gerado_em).toLocaleString('pt-BR')}${doc.conferencia_ok ? ' · conferido' : ''}`}
                        onClick={() => api.baixar(`/documentos/${doc.id}`, `demonstrativo_${d.id}_v${v.numero}.${doc.tipo}`).catch((x) => setErro(x.message))}>
                        {doc.tipo.toUpperCase()}{doc.conferencia_ok ? ' ✓' : ''}</button>))}</td>
                  </tr>))}</tbody></table>
            </div>))}
        </div>}

        {editando && <div className="cartao">
          <h3>Histórico do cadastro</h3>
          {!hist?.length ? <p className="suave">Sem registros.</p> :
            <table className="historico"><thead><tr><th>Data</th><th>Usuário</th><th>O quê</th><th>Antes</th><th>Depois</th><th>Motivo</th></tr></thead>
              <tbody>{hist.slice().reverse().map((h, i) => (
                <tr key={i}><td>{new Date(h.data_hora).toLocaleString('pt-BR')}</td><td>{h.usuario ?? ''}</td>
                  <td>{h.acao === 'criar' ? 'Inclusão' : h.acao === 'excluir' ? 'Exclusão' : 'Alteração'}
                    {h.entidade === 'representante' ? ' (representante)' : ''}: {CAMPOS[h.campo ?? ''] ?? h.campo}</td>
                  <td>{sim(h.valor_anterior)}</td><td>{sim(h.valor_novo)}</td><td>{h.motivo ?? ''}</td></tr>))}
              </tbody></table>}
        </div>}
      </div>}
    </section>
  )
}

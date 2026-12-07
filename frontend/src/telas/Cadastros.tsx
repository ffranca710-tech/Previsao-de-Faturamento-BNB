import { useEffect, useState } from 'react'
import { api, type Profissional, type Sazonalidade } from '../api'
import { paraDecimal } from '../formato'
import CampoCnae from './CampoCnae'

const UFS = 'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split(' ')

export default function Cadastros() {
  const [profs, setProfs] = useState<Profissional[]>([])
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const recarregar = () => api.profissionais().then(setProfs)
  useEffect(() => { recarregar().catch((x) => setErro(x.message)) }, [])

  const [p, setP] = useState({ nome: '', conselho: 'CRC', registro: '', uf: 'CE' })

  async function salvarProf(ev: React.FormEvent) {
    ev.preventDefault(); setErro(''); setMsg('')
    try { await api.criarProfissional(p); setMsg('Profissional cadastrado.'); setP({ ...p, nome: '', registro: '' }); recarregar() }
    catch (x) { setErro((x as Error).message) }
  }

  return (
    <section>
      <h2>Profissionais e sazonalidade</h2>
      {msg && <p className="ok">{msg}</p>}
      {erro && <p className="erro">{erro}</p>}
      <div className="duas">
        <form className="cartao" onSubmit={salvarProf}>
          <h3>Novo profissional habilitado</h3>
          <p className="suave">Administrador, Contador, Economista ou Engenheiro Agrônomo habilitado no Conselho Regional.</p>
          <label>Nome<input value={p.nome} onChange={(x) => setP({ ...p, nome: x.target.value })} required /></label>
          <div className="linha">
            <label>Conselho<select value={p.conselho} onChange={(x) => setP({ ...p, conselho: x.target.value })}>{['CRC', 'CRA', 'CORECON', 'CREA'].map((c) => <option key={c}>{c}</option>)}</select></label>
            <label className="cresce">Registro<input value={p.registro} onChange={(x) => setP({ ...p, registro: x.target.value })} required /></label>
            <label>UF<select value={p.uf} onChange={(x) => setP({ ...p, uf: x.target.value })}>{UFS.map((u) => <option key={u}>{u}</option>)}</select></label>
          </div>
          <button type="submit">Cadastrar profissional</button>
          <h4>Cadastrados</h4>
          <ul>{profs.map((x) => <li key={x.id}>{x.texto_modelo}</li>)}</ul>
        </form>
      </div>
      <Sazonalidades />
    </section>
  )
}

const MES = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']

// Perfis de sazonalidade por CNAE: só entram na projeção com fonte registrada e aprovação de admin ou revisor.
function Sazonalidades() {
  const [lista, setLista] = useState<Sazonalidade[]>([])
  const [papel, setPapel] = useState('')
  const [cnae, setCnae] = useState('')
  const [fatores, setFatores] = useState<string[]>(Array(12).fill('1,00'))
  const [fonte, setFonte] = useState('')
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const recarregar = () => api.sazonalidades().then(setLista)
  useEffect(() => { recarregar().catch((x) => setErro(x.message)); api.eu().then((u) => setPapel(u.papel)) }, [])
  const podeAprovar = papel === 'admin' || papel === 'revisor'

  async function salvar(ev: React.FormEvent) {
    ev.preventDefault(); setErro(''); setMsg('')
    try {
      await api.criarSazonalidade({ codigo_cnae: cnae, fatores: fatores.map((f) => paraDecimal(f)), fonte })
      setMsg('Perfil cadastrado. Ele só pode ser usado depois de aprovado.'); setFonte(''); recarregar()
    } catch (x) { setErro((x as Error).message) }
  }
  async function aprovar(id: number) {
    setErro(''); setMsg('')
    try { await api.aprovarSazonalidade(id); setMsg('Perfil aprovado.'); recarregar() } catch (x) { setErro((x as Error).message) }
  }

  return (
    <form className="cartao" onSubmit={salvar}>
      <h3>Perfis de sazonalidade por CNAE</h3>
      <p className="suave">Fator 1,00 = mês médio. Ex.: 1,20 em dezembro = 20% acima da média. Informe a origem dos números (histórico de faturamento da empresa, estudo setorial etc.). O sistema não sugere fatores.</p>
      {msg && <p className="ok">{msg}</p>}
      {erro && <p className="erro">{erro}</p>}
      <CampoCnae valor={cnae} aoMudar={setCnae} rotulo="CNAE do perfil" />
      <div className="fatores">{fatores.map((f, i) => (
        <label key={i}>{MES[i]}<input className="num" value={f} onChange={(x) => setFatores(fatores.map((y, j) => j === i ? x.target.value : y))} /></label>))}</div>
      <label>Fonte dos fatores<textarea rows={2} value={fonte} onChange={(x) => setFonte(x.target.value)} required minLength={10} /></label>
      <button type="submit">Cadastrar perfil</button>
      <table>
        <thead><tr><th>#</th><th>CNAE</th><th>Fatores</th><th>Fonte</th><th>Situação</th></tr></thead>
        <tbody>{lista.map((s) => <tr key={s.id}>
          <td>{s.id}</td><td>{s.codigo_cnae}</td><td className="suave">{s.fatores.map((f) => f.replace('.', ',')).join(' · ')}</td><td>{s.fonte}</td>
          <td>{s.aprovado ? <span className="selo aprovado">Aprovado</span>
            : podeAprovar ? <button type="button" className="secundario" onClick={() => aprovar(s.id)}>Aprovar</button>
            : <span className="selo editado">Aguardando aprovação</span>}</td></tr>)}</tbody>
      </table>
    </form>
  )
}

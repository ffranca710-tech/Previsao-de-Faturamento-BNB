import { useEffect, useState } from 'react'
import { api, type Empresa, type Profissional, type Resumo } from '../api'
import { moeda, STATUS } from '../formato'

export default function Lista() {
  const [itens, setItens] = useState<Resumo[]>([])
  const [empresas, setEmpresas] = useState<Empresa[]>([])
  const [profs, setProfs] = useState<Profissional[]>([])
  const [empresa, setEmpresa] = useState('')
  const [prof, setProf] = useState('')
  const [erro, setErro] = useState('')

  useEffect(() => {
    Promise.all([api.demonstrativos(), api.empresas(), api.profissionais()])
      .then(([d, e, p]) => { setItens(d); setEmpresas(e); setProfs(p) })
      .catch((x) => setErro(x.message))
  }, [])

  async function novo() {
    try {
      const d = await api.criar(Number(empresa), prof ? Number(prof) : undefined)
      location.hash = `#/d/${d.id}`
    } catch (x) { setErro((x as Error).message) }
  }

  return (
    <section>
      <h2>Demonstrativos</h2>
      <div className="cartao linha">
        <label>Empresa
          <select value={empresa} onChange={(e) => setEmpresa(e.target.value)}>
            <option value="">Selecione…</option>
            {empresas.map((e) => <option key={e.id} value={e.id}>{e.razao_social} · {e.documento}</option>)}
          </select>
        </label>
        <label>Profissional habilitado
          <select value={prof} onChange={(e) => setProf(e.target.value)}>
            <option value="">Selecione…</option>
            {profs.map((p) => <option key={p.id} value={p.id}>{p.texto_modelo}</option>)}
          </select>
        </label>
        <button disabled={!empresa} onClick={novo}>Novo demonstrativo</button>
        {!empresas.length && <p className="suave">Cadastre a empresa em <a href="#/cadastros">Empresas e profissionais</a>.</p>}
      </div>
      {erro && <p className="erro">{erro}</p>}
      <table>
        <thead><tr><th>#</th><th>Empresa</th><th>Documento</th><th>Versão</th><th>Situação</th><th className="num">Receita 12 meses (R$)</th></tr></thead>
        <tbody>
          {itens.map((d) => (
            <tr key={d.id} onClick={() => (location.hash = `#/d/${d.id}`)} className="clicavel">
              <td>{d.id}</td><td>{d.empresa}</td><td>{d.documento}</td>
              <td>{d.versao_atual} · {STATUS[d.tipo]}</td><td><span className={`selo ${d.status}`}>{STATUS[d.status]}</span></td>
              <td className="num">{moeda(d.total_meses)}</td>
            </tr>
          ))}
          {!itens.length && <tr><td colSpan={6} className="suave">Nenhum demonstrativo ainda.</td></tr>}
        </tbody>
      </table>
    </section>
  )
}

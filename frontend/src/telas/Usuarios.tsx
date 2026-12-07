// Usuários (administrador) e troca da própria senha.
import { useEffect, useState } from 'react'
import { api, type Usuario } from '../api'

const PAPEIS: Record<string, string> = {
  admin: 'Administrador (tudo, inclusive usuários)', contador: 'Contador (preenche e emite)', revisor: 'Revisor (aprova, não edita)',
}

export default function Usuarios({ eu }: { eu: Usuario }) {
  const [lista, setLista] = useState<Usuario[]>([])
  const [novo, setNovo] = useState({ nome: '', email: '', senha: '', papel: 'contador' })
  const [senha, setSenha] = useState({ atual: '', nova: '' })
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const admin = eu.papel === 'admin'
  const recarregar = () => { if (admin) api.usuarios().then(setLista).catch((x) => setErro(x.message)) }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(recarregar, [admin])

  async function acao(fn: () => Promise<unknown>, aviso: string) {
    setErro(''); setMsg('')
    try { await fn(); setMsg(aviso); recarregar() } catch (x) { setErro((x as Error).message) }
  }

  return (
    <section>
      <h2>Usuários e senha</h2>
      {msg && <p className="ok">{msg}</p>}
      {erro && <pre className="erro">{erro}</pre>}
      <form className="cartao" onSubmit={(e) => { e.preventDefault(); acao(async () => { await api.trocarSenha(senha.atual, senha.nova); setSenha({ atual: '', nova: '' }) }, 'Senha alterada.') }}>
        <h3>Minha senha ({eu.email})</h3>
        <div className="linha">
          <label className="cresce">Senha atual<input type="password" value={senha.atual} onChange={(e) => setSenha({ ...senha, atual: e.target.value })} required autoComplete="current-password" /></label>
          <label className="cresce">Nova senha (mínimo 10 caracteres)<input type="password" value={senha.nova} minLength={10} onChange={(e) => setSenha({ ...senha, nova: e.target.value })} required autoComplete="new-password" /></label>
          <button type="submit">Trocar senha</button>
        </div>
      </form>
      {admin && <>
        <form className="cartao" onSubmit={(e) => { e.preventDefault(); acao(async () => { await api.criarUsuario(novo); setNovo({ nome: '', email: '', senha: '', papel: 'contador' }) }, 'Usuário criado.') }}>
          <h3>Novo usuário</h3>
          <div className="linha">
            <label className="cresce">Nome<input value={novo.nome} onChange={(e) => setNovo({ ...novo, nome: e.target.value })} required /></label>
            <label className="cresce">E-mail<input type="email" value={novo.email} onChange={(e) => setNovo({ ...novo, email: e.target.value })} required /></label>
          </div>
          <div className="linha">
            <label className="cresce">Senha inicial (mínimo 10)<input type="password" value={novo.senha} minLength={10} onChange={(e) => setNovo({ ...novo, senha: e.target.value })} required autoComplete="new-password" /></label>
            <label>Perfil<select value={novo.papel} onChange={(e) => setNovo({ ...novo, papel: e.target.value })}>
              {Object.entries(PAPEIS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <button type="submit">Criar usuário</button>
          </div>
        </form>
        <table>
          <thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Situação</th><th></th></tr></thead>
          <tbody>{lista.map((u) => (
            <tr key={u.id}><td>{u.nome}</td><td>{u.email}</td>
              <td><select value={u.papel} disabled={u.id === eu.id} aria-label={`Perfil de ${u.nome}`}
                onChange={(e) => acao(() => api.alterarUsuario(u.id, { papel: e.target.value }), 'Perfil alterado.')}>
                {Object.keys(PAPEIS).map((k) => <option key={k} value={k}>{k}</option>)}</select></td>
              <td>{u.ativo ? <span className="selo aprovado">Ativo</span> : <span className="selo">Desativado</span>}</td>
              <td>{u.id !== eu.id && <button className="secundario" onClick={() => acao(() => api.alterarUsuario(u.id, { ativo: !u.ativo }), u.ativo ? 'Usuário desativado.' : 'Usuário reativado.')}>
                {u.ativo ? 'Desativar' : 'Reativar'}</button>}</td></tr>))}</tbody>
        </table>
      </>}
    </section>
  )
}

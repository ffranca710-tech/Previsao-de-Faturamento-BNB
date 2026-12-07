import { useState } from 'react'
import { api } from '../api'

export default function Login({ aoEntrar }: { aoEntrar: () => void }) {
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [erro, setErro] = useState('')
  async function entrar(e: React.FormEvent) {
    e.preventDefault()
    setErro('')
    try { await api.login(email, senha); aoEntrar() } catch (x) { setErro((x as Error).message) }
  }
  return (
    <form className="login cartao" onSubmit={entrar}>
      <h1>Demonstrativo de Receitas Projetadas</h1>
      <p className="suave">Modelo Banco do Nordeste · versão 02/08/2021</p>
      <label>E-mail<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus /></label>
      <label>Senha<input type="password" value={senha} onChange={(e) => setSenha(e.target.value)} required /></label>
      {erro && <p className="erro">{erro}</p>}
      <button type="submit">Entrar</button>
    </form>
  )
}

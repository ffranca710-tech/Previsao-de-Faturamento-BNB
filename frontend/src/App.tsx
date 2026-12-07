import { useEffect, useState } from 'react'
import { sessao } from './api'
import Login from './telas/Login'
import Lista from './telas/Lista'
import Cadastros from './telas/Cadastros'
import Editor from './telas/Editor'
import Biblioteca from './telas/Biblioteca'

function rotaAtual() { return location.hash.replace(/^#\/?/, '') }

export default function App() {
  const [rota, setRota] = useState(rotaAtual())
  const [logado, setLogado] = useState(!!sessao.token())
  useEffect(() => {
    const f = () => { setRota(rotaAtual()); setLogado(!!sessao.token()) }
    addEventListener('hashchange', f)
    return () => removeEventListener('hashchange', f)
  }, [])

  if (!logado) return <Login aoEntrar={() => setLogado(true)} />
  const m = rota.match(/^d\/(\d+)/)
  return (
    <div className="app">
      <header className="topo">
        <a href="#/" className="marca">Demonstrativo de Receitas Projetadas</a>
        <nav>
          <a href="#/">Demonstrativos</a>
          <a href="#/biblioteca">Biblioteca</a>
          <a href="#/cadastros">Empresas e profissionais</a>
          <button className="link" onClick={() => { sessao.sair(); setLogado(false) }}>Sair</button>
        </nav>
      </header>
      <main>
        {m ? <Editor id={Number(m[1])} key={m[1]} /> : rota === 'cadastros' ? <Cadastros /> : rota === 'biblioteca' ? <Biblioteca /> : <Lista />}
      </main>
    </div>
  )
}

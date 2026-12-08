import { useEffect, useState } from 'react'
import { api, sessao, type Usuario } from './api'
import Login from './telas/Login'
import Lista from './telas/Lista'
import Cadastros from './telas/Cadastros'
import Editor from './telas/Editor'
import Biblioteca from './telas/Biblioteca'
import Usuarios from './telas/Usuarios'
import Empresas from './telas/Empresas'
import TabelaCnae from './telas/TabelaCnae'
import ModeloBNB from './telas/ModeloBNB'
import Painel from './telas/Painel'
import Copias from './telas/Copias'

function rotaAtual() { return location.hash.replace(/^#\/?/, '') }

export default function App() {
  const [rota, setRota] = useState(rotaAtual())
  const [logado, setLogado] = useState(!!sessao.token())
  const [eu, setEu] = useState<Usuario | null>(null)
  useEffect(() => { if (logado) api.eu().then(setEu).catch(() => setEu(null)) }, [logado])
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
          <a href="#/">Painel</a>
          <a href="#/demonstrativos">Demonstrativos</a>
          <a href="#/biblioteca">Biblioteca</a>
          <a href="#/empresas">Empresas</a>
          <a href="#/cnae">Tabela CNAE</a>
          <a href="#/cadastros">Profissionais e sazonalidade</a>
          <a href="#/modelo">Modelo BNB</a>
          {eu?.papel === 'admin' && <a href="#/copias">Cópias de segurança</a>}
          <a href="#/usuarios">{eu?.papel === 'admin' ? 'Usuários' : 'Minha senha'}</a>
          <button className="link" onClick={() => { sessao.sair(); setLogado(false) }}>Sair</button>
        </nav>
      </header>
      <main>
        {m ? <Editor id={Number(m[1])} key={m[1]} /> : rota === 'cadastros' ? <Cadastros /> : rota === 'empresas' ? <Empresas /> : rota === 'cnae' ? <TabelaCnae eu={eu} /> : rota === 'biblioteca' ? <Biblioteca /> : rota === 'modelo' ? <ModeloBNB eu={eu} /> : rota === 'usuarios' && eu ? <Usuarios eu={eu} /> : rota === 'copias' ? <Copias eu={eu} /> : rota === 'demonstrativos' ? <Lista /> : <Painel />}
      </main>
    </div>
  )
}

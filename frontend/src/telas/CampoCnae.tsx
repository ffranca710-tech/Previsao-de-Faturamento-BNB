// Campo de CNAE com busca na tabela oficial CNAE 2.3 (por código ou por palavras).
import { useEffect, useRef, useState } from 'react'
import { api, type Cnae } from '../api'

type Props = { valor: string; aoMudar: (codigo: string) => void; desabilitado?: boolean; rotulo?: string }

export default function CampoCnae({ valor, aoMudar, desabilitado, rotulo = 'CNAE (subclasse oficial)' }: Props) {
  const [texto, setTexto] = useState('')
  const [opcoes, setOpcoes] = useState<Cnae[]>([])
  const [atual, setAtual] = useState<Cnae | null>(null)
  const espera = useRef<number>(0)

  useEffect(() => {
    if (!valor) { setAtual(null); return }
    if (atual?.codigo === valor) return
    api.cnae(valor).then(setAtual).catch(() => setAtual(null))
  }, [valor, atual?.codigo])

  function digitar(t: string) {
    setTexto(t)
    clearTimeout(espera.current)
    if (t.trim().length < 2) { setOpcoes([]); return }
    espera.current = window.setTimeout(() => api.buscarCnae(t).then(setOpcoes).catch(() => setOpcoes([])), 250)
  }
  function escolher(c: Cnae) { setAtual(c); setTexto(''); setOpcoes([]); aoMudar(c.codigo) }

  return (
    <div className="campo-cnae">
      <label>{rotulo}
        <input value={texto} disabled={desabilitado} placeholder={atual ? 'Buscar outro: código ou palavras' : 'Ex.: 4781, salão de beleza, loja de roupas'}
          onChange={(e) => digitar(e.target.value)} aria-label={rotulo} />
      </label>
      {opcoes.length > 0 && <ul className="opcoes-cnae" role="listbox">
        {opcoes.map((c) => <li key={c.codigo} role="option" aria-selected={false} onClick={() => escolher(c)}>
          <strong>{c.codigo}</strong> {c.descricao}<br /><span className="suave">{c.atividade_encontrada
            ? `Atividade: ${c.atividade_encontrada.toLowerCase()}` : c.divisao_descricao}</span></li>)}
      </ul>}
      {atual
        ? <p className="cnae-escolhido"><strong>{atual.codigo}</strong> · {atual.descricao}
          <span className="suave"> · Seção {atual.secao}: {atual.secao_descricao?.toLowerCase()}</span>
          {atual.ativo === false && <span className="aviso"> · desativada na tabela oficial atual</span>}
          {!desabilitado && <button type="button" className="link remover" onClick={() => { setAtual(null); aoMudar('') }}>remover</button>}</p>
        : valor ? <p className="aviso">{valor} não encontrado na tabela CNAE.</p> : null}
    </div>
  )
}

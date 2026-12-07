// Biblioteca de justificativas por CNAE: cadastro, versões e aprovação dos modelos de texto.
import { useEffect, useState } from 'react'
import { api, type Modelo, type Questionarios } from '../api'
import { NIVEL, SECOES, STATUS } from '../formato'
import CampoCnae from './CampoCnae'

const CAMPOS = ['empresa', 'municipio_uf', 'atividade', 'cnae', 'cnae_descricao']
const VAZIO = { abrangencia: 'divisao', subclasse: '', secao: SECOES[0].chave, titulo: '', texto: '', observacao: '', nivel_texto: 'tecnico' }
const NIVEIS_TEXTO: Record<string, string> = { sintetico: 'Sintético', tecnico: 'Técnico', completo: 'Completo' }

function codigoDe(abrangencia: string, subclasse: string) {
  if (abrangencia === 'geral') return '*'
  if (abrangencia === 'divisao') return subclasse.slice(0, 2)
  if (abrangencia === 'classe') return subclasse.slice(0, 6)
  return subclasse
}

export default function Biblioteca() {
  const [lista, setLista] = useState<Modelo[]>([])
  const [filtro, setFiltro] = useState({ secao: '', status: '', nivel_texto: '' })
  const [quest, setQuest] = useState<Questionarios | null>(null)
  useEffect(() => { api.questionarios().then(setQuest).catch(() => setQuest(null)) }, [])
  const [papel, setPapel] = useState('')
  const [f, setF] = useState(VAZIO)
  const [editando, setEditando] = useState<Modelo | null>(null)
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const recarregar = () => api.modelos(filtro).then(setLista).catch((x) => setErro(x.message))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { recarregar() }, [filtro])
  useEffect(() => { api.eu().then((u) => setPapel(u.papel)) }, [])
  const podeAprovar = papel === 'admin' || papel === 'revisor'
  const titulo = (secao: string) => SECOES.find((s) => s.chave === secao)?.titulo ?? secao

  async function acao(fn: () => Promise<unknown>, aviso: string) {
    setErro(''); setMsg('')
    try { await fn(); setMsg(aviso); recarregar() } catch (x) { setErro((x as Error).message) }
  }
  function salvar(ev: React.FormEvent) {
    ev.preventDefault()
    const codigo = codigoDe(f.abrangencia, f.subclasse)
    if (!codigo) { setErro('Escolha um CNAE de referência para a abrangência.'); return }
    const corpo = { codigo_cnae: codigo, secao: f.secao, titulo: f.titulo, texto: f.texto, observacao: f.observacao || null, nivel_texto: f.nivel_texto }
    acao(async () => {
      await (editando ? api.alterarModelo(editando.id, corpo) : api.criarModelo(corpo))
      setF(VAZIO); setEditando(null)
    }, editando ? 'Nova versão salva. Ela precisa ser aprovada de novo.' : 'Modelo salvo como rascunho. Ele precisa ser aprovado.')
  }
  function editar(m: Modelo) {
    setEditando(m)
    setF({ abrangencia: m.nivel, subclasse: m.nivel === 'subclasse' ? m.codigo_cnae : '', secao: m.secao,
      titulo: m.titulo ?? '', texto: m.texto, observacao: m.observacao ?? '', nivel_texto: m.nivel_texto })
    scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <section>
      <h2>Biblioteca de justificativas por CNAE</h2>
      <p className="suave">Modelos de texto para as seções do demonstrativo. Só modelos aprovados aparecem no demonstrativo, do mais específico (subclasse) ao mais geral.
        Os modelos não trazem fatos do cliente: usam campos do cadastro, os dados reais informados no demonstrativo e lacunas <code>[preencher: ...]</code>, que precisam ser completadas antes de aprovar o texto. Cada modelo tem um nível: sintético, técnico ou completo.</p>
      {msg && <p className="ok">{msg}</p>}
      {erro && <pre className="erro">{erro}</pre>}
      <form className="cartao" onSubmit={salvar}>
        <h3>{editando ? `Editar modelo #${editando.id} (versão ${editando.versao})` : 'Novo modelo'}</h3>
        <div className="linha">
          <label>Vale para<select value={f.abrangencia} onChange={(e) => setF({ ...f, abrangencia: e.target.value })}>
            {Object.entries(NIVEL).map(([k, v]) => <option key={k} value={k}>{k === 'geral' ? v : `${v} do CNAE escolhido`}</option>)}</select></label>
          <label className="cresce">Seção<select value={f.secao} onChange={(e) => setF({ ...f, secao: e.target.value })}>
            {SECOES.map((s) => <option key={s.chave} value={s.chave}>{s.titulo}</option>)}</select></label>
          <label>Nível do texto<select value={f.nivel_texto} onChange={(e) => setF({ ...f, nivel_texto: e.target.value })}>
            {Object.entries(NIVEIS_TEXTO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        </div>
        {f.abrangencia !== 'geral' && <>
          <CampoCnae valor={f.subclasse} aoMudar={(c) => setF({ ...f, subclasse: c })} rotulo="CNAE de referência" />
          {editando && f.abrangencia !== 'subclasse' && !f.subclasse && <p className="suave">Código atual: {editando.codigo_cnae}. Escolha um CNAE para confirmar ou mudar.</p>}
          {f.subclasse && <p className="suave">Código do modelo: <strong>{codigoDe(f.abrangencia, f.subclasse)}</strong></p>}
        </>}
        <label>Título<input value={f.titulo} onChange={(e) => setF({ ...f, titulo: e.target.value })} required minLength={3} maxLength={120} /></label>
        <label>Texto<textarea rows={5} value={f.texto} onChange={(e) => setF({ ...f, texto: e.target.value })} required /></label>
        <div className="linha">
          <span className="suave">Inserir:</span>
          {CAMPOS.map((c) => <button type="button" key={c} className="secundario mini" onClick={() => setF({ ...f, texto: `${f.texto}{{${c}}}` })}>{`{{${c}}}`}</button>)}
          <button type="button" className="secundario mini" onClick={() => setF({ ...f, texto: `${f.texto}[preencher: ]` })}>[preencher: ]</button>
        </div>
        {quest?.secoes[f.secao] && <div className="linha">
          <span className="suave">Dados informados no demonstrativo:</span>
          {quest.secoes[f.secao].map((c) => <button type="button" key={c.chave} className="secundario mini" title={c.rotulo}
            onClick={() => setF({ ...f, texto: `${f.texto}{{${c.chave}}}` })}>{`{{${c.chave}}}`}</button>)}
        </div>}
        <label>Observação interna (opcional)<input value={f.observacao} onChange={(e) => setF({ ...f, observacao: e.target.value })} /></label>
        <div className="linha">
          <button type="submit">{editando ? 'Salvar nova versão' : 'Salvar modelo'}</button>
          {editando && <button type="button" className="secundario" onClick={() => { setEditando(null); setF(VAZIO) }}>Cancelar</button>}
        </div>
      </form>

      <div className="linha">
        <label>Seção<select value={filtro.secao} onChange={(e) => setFiltro({ ...filtro, secao: e.target.value })}>
          <option value="">Todas</option>{SECOES.map((s) => <option key={s.chave} value={s.chave}>{s.titulo}</option>)}</select></label>
        <label>Situação<select value={filtro.status} onChange={(e) => setFiltro({ ...filtro, status: e.target.value })}>
          <option value="">Todas</option>{['rascunho', 'aprovado', 'arquivado'].map((s) => <option key={s} value={s}>{s === 'rascunho' ? 'Aguardando aprovação' : STATUS[s]}</option>)}</select></label>
        <label>Nível do texto<select value={filtro.nivel_texto} onChange={(e) => setFiltro({ ...filtro, nivel_texto: e.target.value })}>
          <option value="">Todos</option>{Object.entries(NIVEIS_TEXTO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <span className="suave">{lista.length} modelo(s)</span>
      </div>
      {lista.map((m) => (
        <div key={m.id} className="cartao modelo-item">
          <div className="linha entre">
            <div><strong>{m.titulo}</strong> <span className="suave">#{m.id} · versão {m.versao} · {NIVEL[m.nivel]}{m.codigo_cnae !== '*' && ` ${m.codigo_cnae}`} · {titulo(m.secao)} · nível {NIVEIS_TEXTO[m.nivel_texto]}</span></div>
            <span className={`selo ${m.status === 'rascunho' ? 'editado' : m.status}`}>{m.status === 'rascunho' ? 'Aguardando aprovação' : STATUS[m.status]}</span>
          </div>
          <p className="previa-texto">{m.texto}</p>
          {m.observacao && <p className="suave">{m.observacao}</p>}
          <div className="linha">
            {m.status !== 'arquivado' && <button className="secundario" onClick={() => editar(m)}>Editar</button>}
            {podeAprovar && m.status === 'rascunho' && <button onClick={() => acao(() => api.aprovarModelo(m.id), `Modelo #${m.id} aprovado.`)}>Aprovar</button>}
            {podeAprovar && m.status !== 'arquivado' && <button className="secundario" onClick={() => acao(() => api.arquivarModelo(m.id), `Modelo #${m.id} arquivado.`)}>Arquivar</button>}
          </div>
        </div>))}
    </section>
  )
}

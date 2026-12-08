// Cópias de segurança e recuperação (somente administrador).
import { useEffect, useState } from 'react'
import { api, sessao, type Copias as DadosCopias, type Usuario } from '../api'

const TIPOS: Record<string, string> = { manual: 'Manual', automatico: 'Automática', 'antes-da-restauracao': 'Antes de restaurar', enviado: 'Enviada' }
const tamanho = (b: number) => b > 1e6 ? `${(b / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB` : `${Math.ceil(b / 1e3).toLocaleString('pt-BR')} KB`

export default function Copias({ eu }: { eu: Usuario | null }) {
  const [dados, setDados] = useState<DadosCopias | null>(null)
  const [motivo, setMotivo] = useState('')
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [restaurar, setRestaurar] = useState<string | null>(null)
  const [confirmacao, setConfirmacao] = useState('')
  const [motivoRest, setMotivoRest] = useState('')

  const carregar = () => api.copias().then(setDados).catch((x) => setErro(x.message))
  useEffect(() => { if (eu?.papel === 'admin') carregar() }, [eu])
  if (eu && eu.papel !== 'admin') return <p className="aviso">Somente o administrador faz e restaura cópias de segurança.</p>

  async function fazer(f: () => Promise<string>) {
    setOcupado(true); setErro(''); setMsg('')
    try { setMsg(await f()); await carregar() } catch (x) { setErro((x as Error).message) } finally { setOcupado(false) }
  }

  return (
    <section>
      <h2>Cópias de segurança</h2>
      <div className="cartao">
        <p>Cada cópia guarda o banco inteiro (empresas, demonstrativos, versões, justificativas, histórico, usuários, tabela CNAE)
          e todos os arquivos emitidos, com SHA-256 de cada parte. Guarde também uma cópia fora deste computador.</p>
        <p className="suave">{dados?.automatico_horas ? `Cópia automática a cada ${dados.automatico_horas} h; ficam as ${dados.retencao} mais recentes.`
          : 'Cópia automática desligada (DRP_BACKUP_AUTOMATICO_HORAS no .env).'}</p>
        <div className="linha">
          <input className="cresce" placeholder="Motivo (opcional), ex.: antes de atualizar o sistema" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          <button disabled={ocupado} onClick={() => fazer(async () => { const r = await api.criarCopia(motivo); setMotivo(''); return `Cópia criada: ${r.nome}` })}>
            {ocupado ? 'Aguarde…' : 'Fazer cópia agora'}</button>
          <label className="botao secundario">Enviar cópia (.zip)
            <input type="file" accept=".zip" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''
              if (f) fazer(async () => `Cópia recebida e conferida: ${(await api.enviarCopia(f)).nome}`) }} /></label>
        </div>
        {msg && <p className="ok-texto">{msg}</p>}
        {erro && <p className="erro">{erro}</p>}
      </div>

      <table>
        <thead><tr><th>Data</th><th>Tipo</th><th>Feita por</th><th>Conteúdo</th><th>Tamanho</th><th>Motivo</th><th /></tr></thead>
        <tbody>
          {dados?.copias.map((c) => (
            <tr key={c.nome}>
              <td>{c.criado_em ? new Date(c.criado_em).toLocaleString('pt-BR') : '—'}</td>
              <td>{TIPOS[c.tipo ?? ''] ?? c.tipo ?? ''}</td><td>{c.criado_por ?? ''}</td>
              <td>{c.erro ? <span className="erro">{c.erro}</span> :
                `${c.tabelas?.empresa ?? 0} empresas · ${c.tabelas?.demonstrativo ?? 0} demonstrativos · ${c.documentos ?? 0} arquivos`}</td>
              <td className="num">{tamanho(c.bytes)}</td><td>{c.motivo ?? ''}</td>
              <td className="acoes">
                <button className="secundario" onClick={() => api.baixar(`/backups/${c.nome}`, c.nome).catch((x) => setErro(x.message))}>Baixar</button>
                <button className="secundario" onClick={() => fazer(async () => { const r = await api.conferirCopia(c.nome)
                  return r.ok ? `${c.nome}: íntegra (${r.arquivos_conferidos} arquivos conferidos).` : `${c.nome}: ${r.erro}` })}>Conferir</button>
                <button className="perigo" onClick={() => { setRestaurar(c.nome); setConfirmacao(''); setMotivoRest('') }}>Restaurar</button>
              </td>
            </tr>))}
          {dados && !dados.copias.length && <tr><td colSpan={7} className="suave">Nenhuma cópia ainda.</td></tr>}
        </tbody>
      </table>

      {restaurar && <div className="cartao alerta" role="dialog" aria-label="Restaurar cópia">
        <h3>Restaurar {restaurar}</h3>
        <p>O sistema inteiro volta ao estado desta cópia: tudo o que foi feito depois dela some das telas.
          Antes de restaurar, o sistema faz sozinho uma cópia do estado atual (tipo “Antes de restaurar”), que permite desfazer.
          Depois, entre de novo com seu usuário.</p>
        <label>Motivo (fica no histórico)<input value={motivoRest} onChange={(e) => setMotivoRest(e.target.value)} minLength={10} /></label>
        <label>Digite RESTAURAR para confirmar<input value={confirmacao} onChange={(e) => setConfirmacao(e.target.value)} /></label>
        <div className="linha">
          <button className="perigo" disabled={ocupado || confirmacao !== 'RESTAURAR' || motivoRest.trim().length < 10}
            onClick={() => fazer(async () => {
              const r = await api.restaurarCopia(restaurar, confirmacao, motivoRest)
              setRestaurar(null)
              setTimeout(() => { sessao.sair(); location.hash = ''; location.reload() }, 4000)
              return `Restaurado de ${r.restaurado}. Estado anterior guardado em ${r.copia_anterior}. Entre de novo em instantes.`
            })}>Restaurar agora</button>
          <button className="secundario" onClick={() => setRestaurar(null)}>Cancelar</button>
        </div>
      </div>}
    </section>
  )
}

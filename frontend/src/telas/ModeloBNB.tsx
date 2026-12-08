// Conteúdo institucional do modelo BNB: textos fixos, correções aprovadas e autorizações.
// O sistema nunca altera esse conteúdo; se o arquivo do modelo mudar, nada é gerado até um administrador autorizar.
import { useEffect, useState } from 'react'
import { api, type SituacaoModelo, type Usuario } from '../api'

export default function ModeloBNB({ eu }: { eu: Usuario | null }) {
  const [s, setS] = useState<SituacaoModelo | null>(null)
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  useEffect(() => { api.modeloBnb().then(setS).catch((e) => setErro((e as Error).message)) }, [])
  if (!s) return erro ? <p className="erro">{erro}</p> : <p className="suave">Carregando…</p>
  async function autorizar() {
    setErro('')
    try { setS(await api.autorizarModelo(motivo)); setMotivo('') } catch (e) { setErro((e as Error).message) }
  }
  return (
    <div className="cartao modelo-bnb">
      <h2>Modelo BNB · versão {s.versao}</h2>
      {s.integro ? <p className="ok">Conteúdo institucional íntegro: idêntico à referência do modelo do BNB.</p>
        : s.autorizado ? <p className="aviso">Conteúdo institucional diferente da referência, autorizado por administrador (ver abaixo).</p>
        : <p className="erro">O conteúdo institucional do modelo foi alterado e não está autorizado. Nenhum documento é gerado até a autorização.</p>}
      <p className="suave">Impressão digital (SHA-256) da referência: <code>{s.impressao_referencia.slice(0, 16)}…</code> · atual: <code>{s.impressao_atual.slice(0, 16)}…</code></p>
      {s.diferencas.length > 0 && <><h4>Diferenças em relação à referência</h4><ul>{s.diferencas.map((x) => <li key={x}><code>{x}</code></li>)}</ul></>}
      {!s.autorizado && eu?.papel === 'admin' && <div className="linha">
        <input className="cresce" aria-label="Motivo da autorização" placeholder="Motivo (ex.: nova versão do modelo publicada pelo BNB)" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        <button disabled={motivo.trim().length < 10} onClick={autorizar}>Autorizar conteúdo atual</button></div>}
      {erro && <p className="erro">{erro}</p>}
      <h4>Textos e fórmulas institucionais ({s.textos.length})</h4>
      <p className="suave">Impressos como estão no modelo. O sistema só escreve nas células de preenchimento.</p>
      <table><thead><tr><th>Célula</th><th>Conteúdo</th></tr></thead>
        <tbody>{s.textos.map((t) => <tr key={t.celula}><td>{t.celula}</td><td>{t.formula ? <code>{t.texto}</code> : t.texto}</td></tr>)}</tbody></table>
      <h4>Correções aprovadas no diagnóstico</h4>
      <ul>{s.correcoes.map((c) => <li key={c.celula}><strong>{c.celula}</strong>: {c.original ?? '(vazia)'} → <code>{c.corrigido}</code>. {c.motivo}</li>)}</ul>
      {s.formatos.length > 0 && <><h4>Formatos autorizados pelo responsável</h4>
        <ul>{s.formatos.map((f) => <li key={f.celula}><strong>{f.celula}</strong>: <code>{f.original}</code> → <code>{f.corrigido}</code>. {f.motivo} Autorizado por {f.autorizado_por} em {f.autorizado_em.split('-').reverse().join('/')}.</li>)}</ul></>}
      <h4>Removido na conversão (fora da área impressa)</h4>
      <ul>{s.removidos.map((r) => <li key={r}>{r}</li>)}</ul>
      {s.autorizacoes.length > 0 && <><h4>Autorizações</h4>
        <table><thead><tr><th>Quando</th><th>Quem</th><th>Motivo</th><th>Diferenças</th></tr></thead>
          <tbody>{s.autorizacoes.map((a) => <tr key={a.impressao_digital + a.autorizado_em}><td>{new Date(a.autorizado_em).toLocaleString('pt-BR')}</td><td>{a.autorizado_por}</td><td>{a.motivo}</td><td>{a.diferencas.join('; ')}</td></tr>)}</tbody></table></>}
    </div>
  )
}

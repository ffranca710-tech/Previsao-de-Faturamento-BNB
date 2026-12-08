// Painel: números do sistema inteiro, vindos da API (/painel). Nenhuma conta financeira aqui.
import { useEffect, useState } from 'react'
import { api, type Painel as DadosPainel } from '../api'
import { moeda, STATUS } from '../formato'
import { Barras, Distribuicao } from './Graficos'

const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
const rotuloMes = (m: string) => { const [a, n] = m.split('-'); return `${MESES[Number(n) - 1]}/${a.slice(2)}` }
const NIVEIS: Record<string, string> = { sintetico: 'Sintético', tecnico: 'Técnico', completo: 'Completo' }
const CENARIOS: Record<string, string> = { conservador: 'Conservador', realista: 'Realista', otimista: 'Otimista' }
const ACOES: Record<string, string> = { criar: 'Inclusão', alterar: 'Alteração', excluir: 'Exclusão', backup: 'Cópia de segurança',
  restaurar: 'Restauração', enviar: 'Cópia recebida' }

function Numero({ titulo, valor, detalhe }: { titulo: string; valor: string; detalhe?: string }) {
  return <div className="numero"><span className="rotulo">{titulo}</span><strong>{valor}</strong>{detalhe && <span className="suave">{detalhe}</span>}</div>
}

export default function Painel() {
  const [p, setP] = useState<DadosPainel | null>(null)
  const [erro, setErro] = useState('')
  useEffect(() => { api.painel().then(setP).catch((x) => setErro(x.message)) }, [])
  if (erro) return <p className="erro">{erro}</p>
  if (!p) return <p className="suave">Carregando o painel…</p>
  const d = p.demonstrativos, ind = p.indicadores
  const arquivos = Object.values(d.arquivos).reduce((a, b) => a + b, 0)
  return (
    <section className="painel">
      <div className="linha entre"><h2>Painel</h2>
        <span className="suave">Atualizado em {new Date(p.gerado_em).toLocaleString('pt-BR')}</span></div>

      <div className="numeros">
        <Numero titulo="Empresas cadastradas" valor={String(p.empresas.total)}
          detalhe={`${p.empresas.ativas} ativas · ${p.empresas.inativas} inativas · ${p.empresas.com_demonstrativo} com demonstrativo`} />
        <Numero titulo="Demonstrativos" valor={String(d.total)}
          detalhe={`${d.emitidos} emitidos · ${d.retificadoras} retificadoras`} />
        <Numero titulo="Documentos emitidos" valor={String(arquivos)}
          detalhe={`${d.versoes_emitidas} versões · ${d.conferencia.aprovados ?? 0} arquivos conferidos${d.conferencia.reprovados ? ` · ${d.conferencia.reprovados} reprovados` : ''}`} />
        <Numero titulo="Receita projetada (emitidos)" valor={`R$ ${moeda(p.receitas.soma_emitidos)}`}
          detalhe={`Todos os demonstrativos: R$ ${moeda(p.receitas.soma_versoes_atuais)}`} />
        <Numero titulo="Média por demonstrativo" valor={`R$ ${moeda(p.receitas.media_por_demonstrativo)}`}
          detalhe={`Maior: R$ ${moeda(p.receitas.maior)}`} />
      </div>
      <p className="suave">{p.receitas.regra}</p>

      <div className="duas">
        <div className="cartao">
          {!d.emitidos ? <p className="suave">Nenhum demonstrativo emitido ainda.</p>
            : p.receitas.por_mes_referencia.length && !p.receitas.emitidos_sem_mes_de_referencia
              ? <Barras titulo="Receita projetada por mês (demonstrativos emitidos)" rotulos={p.receitas.por_mes_referencia.map((x) => rotuloMes(x.mes))}
                  valores={p.receitas.por_mes_referencia.map((x) => x.valor)} />
              : <>
                <Barras titulo="Receita projetada por mês do demonstrativo (emitidos)" rotulos={p.receitas.por_mes_do_demonstrativo.map((_, i) => `${i + 1}`)}
                  valores={p.receitas.por_mes_do_demonstrativo} />
                <p className="suave">Mês 1 a 12 de cada demonstrativo. {p.receitas.emitidos_sem_mes_de_referencia} emitido(s) sem mês de início informado na projeção,
                  por isso a soma não é mostrada por mês do calendário.</p></>}
        </div>
        <div className="cartao">
          <Barras titulo="Emissões por mês (últimos 12 meses)" unidade="quantidade" rotulos={p.emissoes_por_mes.map((x) => rotuloMes(x.mes))}
            valores={p.emissoes_por_mes.map((x) => x.quantidade)} />
        </div>
      </div>

      <div className="tres">
        <div className="cartao"><Distribuicao titulo="Situação dos demonstrativos"
          itens={Object.entries(d.por_status).map(([k, n]) => ({ nome: STATUS[k] ?? (k === 'em_revisao' ? 'Em revisão' : k), quantidade: n }))} /></div>
        <div className="cartao"><Distribuicao titulo="Método de projeção" itens={ind.metodos} /></div>
        <div className="cartao"><Distribuicao titulo="Cenário aplicado" itens={ind.cenarios.map((x) => ({ ...x, nome: CENARIOS[x.chave] ?? x.nome }))} /></div>
        <div className="cartao"><Distribuicao titulo="Origem das justificativas" itens={ind.origem_textos} /></div>
        <div className="cartao"><Distribuicao titulo="Nível das justificativas" itens={ind.niveis_texto.map((x) => ({ ...x, nome: NIVEIS[x.chave] ?? x.nome }))} /></div>
        <div className="cartao"><Distribuicao titulo="Arquivos por formato" itens={Object.entries(d.arquivos).map(([k, n]) => ({ nome: k.toUpperCase(), quantidade: n }))} />
          <p className="suave">IA: {ind.ia.chamadas.toLocaleString('pt-BR')} rascunhos gerados · {ind.ia.tokens.toLocaleString('pt-BR')} tokens</p></div>
      </div>

      <div className="duas">
        <div className="cartao">
          <h3>Atividades (CNAE) mais frequentes</h3>
          {!ind.cnaes.length ? <p className="suave">Sem dados ainda.</p> :
            <table><thead><tr><th>CNAE</th><th>Descrição</th><th className="num">Demonstrativos</th></tr></thead>
              <tbody>{ind.cnaes.map((c) => <tr key={c.codigo}><td>{c.codigo}</td><td>{c.descricao}</td><td className="num">{c.quantidade}</td></tr>)}</tbody></table>}
        </div>
        <div className="cartao">
          <h3>Últimas emissões</h3>
          {!p.ultimos_emitidos.length ? <p className="suave">Nenhuma emissão ainda.</p> :
            <table><thead><tr><th>Data</th><th>Empresa</th><th>Versão</th><th className="num">Receita 12 meses (R$)</th></tr></thead>
              <tbody>{p.ultimos_emitidos.map((x) => <tr key={`${x.demonstrativo_id}-${x.versao}`} className="clicavel" onClick={() => (location.hash = `#/d/${x.demonstrativo_id}`)}>
                <td>{new Date(x.emitido_em).toLocaleDateString('pt-BR')}</td><td>{x.empresa}</td>
                <td>{x.versao} · {STATUS[x.tipo]}</td><td className="num">{moeda(x.total_meses)}</td></tr>)}</tbody></table>}
        </div>
      </div>

      <div className="cartao">
        <h3>Atividade recente</h3>
        {!p.atividade_recente.length ? <p className="suave">Sem registros.</p> :
          <table className="historico"><thead><tr><th>Data</th><th>Usuário</th><th>O quê</th><th>Detalhe</th></tr></thead>
            <tbody>{p.atividade_recente.map((h, i) => <tr key={i}>
              <td>{h.data_hora ? new Date(h.data_hora).toLocaleString('pt-BR') : ''}</td><td>{h.usuario ?? 'Sistema'}</td>
              <td>{ACOES[h.acao] ?? h.acao}: {h.entidade} {h.entidade_id !== 'backup' ? `#${h.entidade_id}` : ''}</td>
              <td>{h.campo === 'status' ? `Situação: ${STATUS[h.valor_novo ?? ''] ?? h.valor_novo}` : h.valor_novo ?? ''}{h.motivo ? ` · ${h.motivo}` : ''}</td></tr>)}</tbody></table>}
      </div>
    </section>
  )
}

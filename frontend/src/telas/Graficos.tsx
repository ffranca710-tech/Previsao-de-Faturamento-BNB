// Gráficos do projetor em SVG puro (sem biblioteca). Só desenham números que vieram da API:
// nenhuma conta financeira é feita aqui, apenas a escala do desenho.
import { moeda } from '../formato'

export const CORES_CENARIO: Record<string, string> = { realista: '#257de0', conservador: '#f47230', otimista: '#00b894' }
const L = 680, A = 230, ESQ = 64, DIR = 150, TOPO = 14, BASE = 30

function escala(maximo: number, inteiro = false) {
  if (maximo <= 0) return { topo: 1, passos: [0, 1] }
  const bruto = inteiro ? Math.max(1, maximo / 4) : maximo / 4
  const p10 = 10 ** Math.floor(Math.log10(bruto))
  const passo = (inteiro ? [1, 2, 5, 10] : [1, 2, 2.5, 5, 10]).map((m) => m * p10).find((x) => x >= bruto) ?? bruto
  const topo = Math.ceil(maximo / passo) * passo
  return { topo, passos: Array.from({ length: Math.round(topo / passo) + 1 }, (_, i) => i * passo) }
}
const curto = (v: number) => v >= 1e6 ? `${(v / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mi`
  : v >= 1e3 ? `${(v / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mil` : v.toLocaleString('pt-BR')

function Eixos({ passos, y }: { passos: number[]; y: (v: number) => number }) {
  return <g className="eixos">
    {passos.map((p) => <g key={p}>
      <line x1={ESQ} x2={L - DIR} y1={y(p)} y2={y(p)} stroke={p === 0 ? '#999' : '#e4e4e4'} strokeWidth={1} />
      <text x={ESQ - 6} y={y(p) + 4} textAnchor="end">{curto(p)}</text></g>)}
    {Array.from({ length: 12 }, (_, m) => <text key={m} x={ESQ + (m + 0.5) * ((L - ESQ - DIR) / 12)} y={A - BASE + 16} textAnchor="middle">{m + 1}</text>)}
    <text x={L - DIR + 4} y={A - BASE + 16} className="suave">mês</text>
  </g>
}

/** Barras: receita de cada mês. Passe o mouse para ver o valor exato. */
export function BarrasMensais({ valores, titulo, destaque }: { valores: string[]; titulo: string; destaque?: number[] }) {
  const n = valores.map(Number)
  const { topo, passos } = escala(Math.max(...n, 0))
  const y = (v: number) => TOPO + (A - TOPO - BASE) * (1 - v / topo)
  const largura = (L - ESQ - DIR) / 12
  return <figure className="grafico">
    <figcaption>{titulo}</figcaption>
    <svg viewBox={`0 0 ${L} ${A}`} role="img" aria-label={titulo}>
      <Eixos passos={passos} y={y} />
      {n.map((v, m) => {
        const x = ESQ + m * largura + 3, w = largura - 6, y0 = y(0), y1 = y(v), r = Math.min(4, (y0 - y1) / 2, w / 2)
        const caminho = v <= 0 ? '' : `M${x},${y0} V${y1 + r} Q${x},${y1} ${x + r},${y1} H${x + w - r} Q${x + w},${y1} ${x + w},${y1 + r} V${y0} Z`
        const alerta = destaque?.includes(m + 1)
        return <g key={m} className="marca">
          <rect x={ESQ + m * largura} y={TOPO} width={largura} height={A - TOPO - BASE} fill="transparent">
            <title>{`Mês ${m + 1}: R$ ${moeda(valores[m])}`}</title></rect>
          {caminho && <path d={caminho} fill={alerta ? '#dc3c3d' : '#257de0'} pointerEvents="none" />}
        </g>
      })}
    </svg>
  </figure>
}

type Serie = { nome: string; cor: string; valores: string[] }

/** Linhas: uma série por cenário (ou o acumulado). Rótulo direto no fim de cada linha + legenda. */
export function Linhas({ series, titulo }: { series: Serie[]; titulo: string }) {
  const { topo, passos } = escala(Math.max(0, ...series.flatMap((s) => s.valores.map(Number))))
  const y = (v: number) => TOPO + (A - TOPO - BASE) * (1 - v / topo)
  const largura = (L - ESQ - DIR) / 12
  const x = (m: number) => ESQ + (m + 0.5) * largura
  // Rótulos no fim das linhas, afastados para não se sobreporem.
  const fins = series.map((s, i) => ({ i, y: y(Number(s.valores[11])) })).sort((a, b) => a.y - b.y)
  for (let k = 1; k < fins.length; k++) fins[k].y = Math.max(fins[k].y, fins[k - 1].y + 14)
  return <figure className="grafico">
    <figcaption>{titulo}</figcaption>
    {series.length > 1 && <div className="legenda">{series.map((s) => <span key={s.nome}><i style={{ background: s.cor }} />{s.nome}</span>)}</div>}
    <svg viewBox={`0 0 ${L} ${A}`} role="img" aria-label={titulo}>
      <Eixos passos={passos} y={y} />
      {series.map((s) => <g key={s.nome}>
        <polyline fill="none" stroke={s.cor} strokeWidth={2} strokeLinejoin="round"
          points={s.valores.map((v, m) => `${x(m)},${y(Number(v))}`).join(' ')} />
        {s.valores.map((v, m) => <circle key={m} cx={x(m)} cy={y(Number(v))} r={4} fill={s.cor} stroke="#fff" strokeWidth={2}>
          <title>{`${s.nome} · mês ${m + 1}: R$ ${moeda(v)}`}</title></circle>)}
      </g>)}
      {fins.map(({ i, y: yy }) => <text key={i} x={L - DIR + 8} y={yy + 4} className="rotulo-fim">{series[i].nome.replace(" (perfil aprovado)", "")}</text>)}
    </svg>
  </figure>
}

/** Barras com rótulos livres (ex.: meses do calendário no Painel). Valores em R$ ou em quantidade. */
export function Barras({ rotulos, valores, titulo, unidade = 'moeda', cor = '#257de0' }:
  { rotulos: string[]; valores: (string | number)[]; titulo: string; unidade?: 'moeda' | 'quantidade'; cor?: string }) {
  const n = valores.map(Number)
  const { topo, passos } = escala(Math.max(...n, 0), unidade === 'quantidade')
  const dir = 16
  const y = (v: number) => TOPO + (A - TOPO - BASE) * (1 - v / topo)
  const largura = (L - ESQ - dir) / Math.max(n.length, 1)
  const texto = (i: number) => unidade === 'moeda' ? `R$ ${moeda(String(valores[i]))}` : `${n[i]}`
  return <figure className="grafico">
    <figcaption>{titulo}</figcaption>
    <svg viewBox={`0 0 ${L} ${A}`} role="img" aria-label={titulo}>
      <g className="eixos">
        {passos.map((p) => <g key={p}>
          <line x1={ESQ} x2={L - dir} y1={y(p)} y2={y(p)} stroke={p === 0 ? '#999' : '#e4e4e4'} strokeWidth={1} />
          <text x={ESQ - 6} y={y(p) + 4} textAnchor="end">{unidade === 'moeda' ? curto(p) : p.toLocaleString('pt-BR')}</text></g>)}
        {rotulos.map((r, i) => <text key={i} x={ESQ + (i + 0.5) * largura} y={A - BASE + 16} textAnchor="middle">{r}</text>)}
      </g>
      {n.map((v, i) => {
        const w = Math.min(largura - 6, 48), x = ESQ + i * largura + (largura - w) / 2, y0 = y(0), y1 = y(v), r = Math.min(4, (y0 - y1) / 2, w / 2)
        const caminho = v <= 0 ? '' : `M${x},${y0} V${y1 + r} Q${x},${y1} ${x + r},${y1} H${x + w - r} Q${x + w},${y1} ${x + w},${y1 + r} V${y0} Z`
        return <g key={i} className="marca">
          <rect x={ESQ + i * largura} y={TOPO} width={largura} height={A - TOPO - BASE} fill="transparent">
            <title>{`${rotulos[i]}: ${texto(i)}`}</title></rect>
          {caminho && <path d={caminho} fill={cor} pointerEvents="none" />}
        </g>
      })}
    </svg>
  </figure>
}

/** Barras horizontais de contagem (distribuições do Painel), com o número escrito ao lado. */
export function Distribuicao({ itens, titulo }: { itens: { nome: string; quantidade: number }[]; titulo: string }) {
  const max = Math.max(1, ...itens.map((x) => x.quantidade))
  return <figure className="distribuicao">
    <figcaption>{titulo}</figcaption>
    {!itens.length ? <p className="suave">Sem dados ainda.</p> :
      <table><tbody>{itens.map((x) => <tr key={x.nome}>
        <th scope="row">{x.nome}</th>
        <td className="trilho">{x.quantidade > 0 && <span style={{ width: `${(100 * x.quantidade) / max}%` }} />}</td>
        <td className="num">{x.quantidade.toLocaleString('pt-BR')}</td></tr>)}</tbody></table>}
  </figure>
}

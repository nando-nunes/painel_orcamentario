import { cn } from '../lib/ui'

/* Vertical bar chart (Visão Executiva) ----------------------------------- */
export function VBarChart({
  data,
  className,
}: {
  data: { label: string; a: number; b: number }[]
  className?: string
}) {
  const max = Math.max(...data.flatMap((d) => [d.a, d.b]))
  return (
    <div className={cn('flex h-full items-end gap-2 px-2', className)}>
      {data.map((d) => (
        <div key={d.label} className="flex flex-1 flex-col items-center gap-1">
          <div className="flex h-full w-full items-end justify-center gap-0.5">
            <div className="w-1/2 rounded-t bg-blue-800" style={{ height: `${(d.a / max) * 100}%` }} />
            <div className="w-1/2 rounded-t bg-blue-300" style={{ height: `${(d.b / max) * 100}%` }} />
          </div>
          <span className="text-[8px] text-slate-400">{d.label}</span>
        </div>
      ))}
    </div>
  )
}

/* Horizontal bars (fornecedor por órgão) --------------------------------- */
export function HBarChart({
  data,
}: {
  data: { label: string; value: number; display: string }[]
}) {
  const max = Math.max(...data.map((d) => d.value))
  return (
    <div className="flex flex-col gap-3">
      {data.map((d) => (
        <div key={d.label} className="flex flex-col gap-1">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-ink">{d.label}</span>
            <span className="font-semibold text-brand tabular-nums">{d.display}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full rounded-full bg-blue-700" style={{ width: `${(d.value / max) * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  )
}

/** Comprimento e deslocamento de cada arco, na ordem dos dados. Cada arco começa onde termina o anterior. */
function arcosDoDonut<T extends { value: number }>(dados: T[], total: number, circunferencia: number) {
  const comprimentos = dados.map((dado) => (dado.value / total) * circunferencia)
  return dados.map((dado, i) => ({
    dado,
    len: comprimentos[i],
    offset: comprimentos.slice(0, i).reduce((soma, len) => soma + len, 0),
  }))
}

/* Donut chart (modalidade de licitação) ---------------------------------- */
export function Donut({
  data,
  centerTop,
  centerBottom,
  centerTopClassName = 'text-2xl',
}: {
  data: { label: string; value: number; color: string }[]
  centerTop: string
  centerBottom: string
  /** Classes de tamanho e quebra do valor central. O padrão cabe valores curtos; valores longos (R$ completo) pedem menos. */
  centerTopClassName?: string
}) {
  const total = data.reduce((s, d) => s + d.value, 0)
  const r = 60
  const c = 2 * Math.PI * r
  return (
    <div className="relative h-[150px] w-[150px] shrink-0">
      <svg viewBox="0 0 150 150" className="-rotate-90">
        {arcosDoDonut(data, total, c).map(({ dado, len, offset }) => (
          <circle
            key={dado.label}
            cx="75"
            cy="75"
            r={r}
            fill="none"
            stroke={dado.color}
            strokeWidth="20"
            strokeDasharray={`${len} ${c - len}`}
            strokeDashoffset={-offset}
          />
        ))}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className={cn('font-bold text-ink tabular-nums', centerTopClassName)}>{centerTop}</span>
        <span className="text-[10px] text-slate-400">{centerBottom}</span>
      </div>
    </div>
  )
}

/* Sankey-ish budget flow (Visão Executiva) ------------------------------- */
export function FlowDiagram({ className }: { className?: string }) {
  const bands = ['#1e3a8a', '#2563eb', '#3b82f6', '#60a5fa', '#93c5fd']
  const rights = ['#16a34a', '#f59e0b', '#dc2626', '#8b5cf6', '#0891b2', '#e11d48']
  return (
    <svg viewBox="0 0 760 180" className={cn('h-full w-full', className)} preserveAspectRatio="none" aria-hidden="true">
      {/* flows */}
      {rights.map((col, i) => (
        <path
          key={i}
          d={`M 300 ${20 + i * 26} C 430 ${20 + i * 26}, 430 ${18 + i * 27}, 560 ${18 + i * 27}`}
          stroke={col}
          strokeWidth="14"
          fill="none"
          opacity="0.35"
        />
      ))}
      {/* left source nodes */}
      {bands.map((col, i) => (
        <rect key={i} x="290" y={12 + i * 33} width="14" height="28" rx="2" fill={col} />
      ))}
      {/* right target nodes */}
      {rights.map((col, i) => (
        <rect key={i} x="556" y={10 + i * 27} width="14" height="22" rx="2" fill={col} />
      ))}
    </svg>
  )
}

/* Segmented consolidated bar (emendas) ----------------------------------- */
export function SegmentedBar({
  segments,
}: {
  segments: { pct: number; color: string }[]
}) {
  return (
    <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-200">
      {segments.map((s, i) => (
        <div key={i} style={{ width: `${s.pct}%`, background: s.color }} className="h-full" />
      ))}
    </div>
  )
}

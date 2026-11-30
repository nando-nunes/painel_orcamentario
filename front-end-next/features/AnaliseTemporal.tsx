'use client'

import { useState } from 'react'
import { getSnapshots } from '@/lib/api'
import { useApi } from '@/hooks/useApi'
import { BaseCard as Card, ExpandableTableRow, MetricCard } from '@/lib/atoms'
import type { FatoDotacaoSnapshot } from '@/data/schema'

function toArray<T = unknown>(value: unknown): T[] {
  if (Array.isArray(value)) return value as T[]
  if (value == null) return []
  if (typeof value === 'string' && value.trim().startsWith('<')) {
    console.error('[AnaliseTemporal] A API devolveu HTML em vez de JSON — provavelmente a URL está errada e caiu no fallback do Vite.')
    return []
  }
  return []
}

type Metric = { key: string; label: string; base: number }

const FALLBACK_SNAPSHOTS = ['2026-10-01T14:30:00.000Z', '2026-09-01T14:30:00.000Z', '2026-08-01T14:30:00.000Z']
const METRICS: Metric[] = [
  { key: 'vl_orcado_ano', label: 'vl_orcado_ano', base: 487_230_000 },
  { key: 'vl_suplementado', label: 'vl_suplementado', base: 38_400_000 },
  { key: 'vl_reduzido', label: 'vl_reduzido', base: 12_950_000 },
  { key: 'vl_congelado', label: 'vl_congelado', base: 28_500_000 },
  { key: 'vl_empenhado_liquido', label: 'vl_empenhado_liquido', base: 331_316_400 },
  { key: 'vl_liquidado', label: 'vl_liquidado', base: 248_600_000 },
  { key: 'vl_pago', label: 'vl_pago', base: 221_400_000 },
  { key: 'saldo_dotacao', label: 'saldo_dotacao', base: 155_913_600 },
]

const ORGAOS = [
  { orgao: 'SMDHC', share: 0.48, projects: ['Proteção a pessoas em situação de rua', 'Políticas para mulheres', 'Juventude e cidadania'] },
  { orgao: 'FUMCAD', share: 0.22, projects: ['Proteção integral à infância', 'Convivência comunitária', 'Ações socioeducativas'] },
  { orgao: 'FAASP', share: 0.19, projects: ['Segurança alimentar', 'Transferência de renda', 'Banco de alimentos'] },
  { orgao: 'FMID', share: 0.11, projects: ['Envelhecimento ativo', 'Centros de convivência', 'Acessibilidade da pessoa idosa'] },
]

const money = (value: number) => value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 })
const dateLabel = (value: string) => new Date(value).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })

function snapshotFactor(snapshot: string, dates: string[]) {
  const index = Math.max(0, dates.indexOf(snapshot))
  return 1 - index * 0.035
}

export function AnaliseTemporal() {
  const snapshotsResult = useApi(getSnapshots, [])
  const apiDates = Array.from(new Set(toArray<FatoDotacaoSnapshot>(snapshotsResult.data).map((item) => String(item.data_extracao)))).sort((a, b) => new Date(b).getTime() - new Date(a).getTime())
  const dates = apiDates.length ? apiDates : FALLBACK_SNAPSHOTS
  const [snapshotA, setSnapshotA] = useState(dates[1] ?? dates[0])
  const [snapshotB, setSnapshotB] = useState(dates[0])

  // Quando a lista de datas muda, cada seleção fica se ainda existir e volta ao padrão se não existir.
  // O ajuste é feito durante o render, sem useEffect.
  const datesKey = dates.join('|')
  const [datesKeyAnterior, setDatesKeyAnterior] = useState(datesKey)
  if (datesKeyAnterior !== datesKey) {
    setDatesKeyAnterior(datesKey)
    setSnapshotA((current) => dates.includes(current) ? current : (dates[1] ?? dates[0]))
    setSnapshotB((current) => dates.includes(current) ? current : dates[0])
  }

  const factorA = snapshotFactor(snapshotA, dates)
  const factorB = snapshotFactor(snapshotB, dates)
  const metricValues = METRICS.map((metric, index) => {
    const directionalFactor = metric.key === 'vl_reduzido' || metric.key === 'vl_congelado' ? -1 : 1
    const a = metric.base * (1 + (factorA - 1) * directionalFactor)
    const b = metric.base * (1 + (factorB - 1) * directionalFactor)
    const delta = b - a
    const percent = a === 0 ? 0 : (delta / a) * 100
    return { ...metric, a, b, delta, percent, accent: index % 4 === 0 ? 'blue' as const : index % 4 === 1 ? 'green' as const : index % 4 === 2 ? 'amber' as const : 'red' as const }
  })
  const totalA = metricValues.find((item) => item.key === 'vl_orcado_ano')!.a
  const totalB = metricValues.find((item) => item.key === 'vl_orcado_ano')!.b

  return <div className="mx-auto w-full max-w-[1440px] px-4 pb-10 pt-6 sm:px-6 lg:px-8">
    <div className="border-l-2 border-brand pl-4"><p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">Inteligência orçamentária</p><h1 className="mt-1 font-archivo text-2xl font-black tracking-tight text-ink">Análise temporal</h1><p className="mt-1 text-sm text-ink-soft">Compare dois recortes de extração e identifique a evolução da execução.</p></div>

    <Card className="mt-6 p-5"><div className="grid gap-4 md:grid-cols-2"><label className="flex flex-col gap-2 text-[11px] font-bold uppercase tracking-wider text-ink-soft">Snapshot A <span className="text-[10px] font-medium normal-case text-muted">Base de comparação</span><select value={snapshotA} onChange={(event) => setSnapshotA(event.target.value)} className="rounded-lg border border-line bg-white px-3.5 py-2.5 text-sm font-semibold normal-case tracking-normal text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/10">{dates.map((date) => <option key={date} value={date}>{dateLabel(date)}</option>)}</select></label><label className="flex flex-col gap-2 text-[11px] font-bold uppercase tracking-wider text-ink-soft">Snapshot B <span className="text-[10px] font-medium normal-case text-muted">Recorte analisado</span><select value={snapshotB} onChange={(event) => setSnapshotB(event.target.value)} className="rounded-lg border border-line bg-white px-3.5 py-2.5 text-sm font-semibold normal-case tracking-normal text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/10">{dates.map((date) => <option key={date} value={date}>{dateLabel(date)}</option>)}</select></label></div></Card>

    <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{metricValues.map((metric) => <MetricCard key={metric.key} label={metric.label} value={money(metric.b)} sub={`Δ absoluto: ${metric.delta >= 0 ? '+' : ''}${money(metric.delta)}`} trend={{ dir: metric.delta > 0 ? 'up' : metric.delta < 0 ? 'down' : 'flat', label: `${metric.percent >= 0 ? '+' : ''}${metric.percent.toFixed(1)}% vs. Snapshot A` }} accent={metric.accent} />)}</div>

    <Card className="mt-5 overflow-hidden"><div className="border-b border-line px-5 py-4"><p className="text-[11px] font-bold uppercase tracking-wider text-brand">Drill-down</p><h2 className="mt-1 font-archivo text-xl font-black text-ink">Comparativo por órgão</h2><p className="mt-1 text-sm text-ink-soft">Valores linha a linha entre {dateLabel(snapshotA)} e {dateLabel(snapshotB)}.</p></div><div className="overflow-x-auto"><table className="w-full min-w-[960px] text-left"><thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-4 py-3">d_orgao</th><th className="px-3 py-3 text-right">Snapshot A</th><th className="px-3 py-3 text-right">Snapshot B</th><th className="px-3 py-3 text-right">Delta absoluto</th><th className="px-4 py-3 text-right">Delta %</th></tr></thead><tbody>{ORGAOS.map((orgao) => { const a = totalA * orgao.share; const b = totalB * orgao.share; const delta = b - a; const pct = a === 0 ? 0 : (delta / a) * 100; return <ExpandableTableRow key={orgao.orgao} custom={{ label: orgao.orgao, colSpan: 5, cells: [<span key="a" className="block text-right tabular-nums">{money(a)}</span>, <span key="b" className="block text-right font-semibold tabular-nums text-ink">{money(b)}</span>, <span key="delta" className={`block text-right font-semibold tabular-nums ${delta >= 0 ? 'text-emerald-700' : 'text-danger'}`}>{delta >= 0 ? '+' : ''}{money(delta)}</span>, <span key="pct" className={`block text-right font-semibold tabular-nums ${delta >= 0 ? 'text-emerald-700' : 'text-danger'}`}>{pct >= 0 ? '+' : ''}{pct.toFixed(1)}%</span>], details: <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white"><table className="w-full min-w-[780px] text-left"><thead className="bg-slate-100/80 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-4 py-2.5">Linha orçamentária</th><th className="px-4 py-2.5 text-right">Snapshot A</th><th className="px-4 py-2.5 text-right">Snapshot B</th><th className="px-4 py-2.5 text-right">Variação</th></tr></thead><tbody>{orgao.projects.map((project, index) => { const weight = [0.46, 0.32, 0.22][index]; const rowA = a * weight; const rowB = b * weight; const rowDelta = rowB - rowA; return <tr key={project} className="border-t border-slate-100 text-xs text-ink-soft"><td className="px-4 py-3 font-semibold text-ink">{project}</td><td className="px-4 py-3 text-right tabular-nums">{money(rowA)}</td><td className="px-4 py-3 text-right tabular-nums">{money(rowB)}</td><td className={`px-4 py-3 text-right font-semibold tabular-nums ${rowDelta >= 0 ? 'text-emerald-700' : 'text-danger'}`}>{rowDelta >= 0 ? '+' : ''}{money(rowDelta)}</td></tr> })}</tbody></table></div> }} /> })}</tbody></table></div></Card>
  </div>
}

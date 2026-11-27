'use client'

import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { getSnapshots } from '@/lib/api'
import { useApi } from '@/hooks/useApi'
import { BaseCard as Card } from '@/lib/atoms'
import { cn } from '@/lib/ui'

type Point = { data_extracao: string; vl_orcado_atualizado: number; vl_empenhado_liquido: number; vl_pago: number }

const fallback: Point[] = [
  { data_extracao: '2026-06-01T12:00:00Z', vl_orcado_atualizado: 78_200_000, vl_empenhado_liquido: 43_680_000, vl_pago: 27_420_000 },
  { data_extracao: '2026-07-01T12:00:00Z', vl_orcado_atualizado: 81_500_000, vl_empenhado_liquido: 52_960_000, vl_pago: 35_280_000 },
  { data_extracao: '2026-08-01T12:00:00Z', vl_orcado_atualizado: 84_500_000, vl_empenhado_liquido: 63_420_000, vl_pago: 44_690_000 },
  { data_extracao: '2026-09-01T12:00:00Z', vl_orcado_atualizado: 84_500_000, vl_empenhado_liquido: 74_180_000, vl_pago: 53_760_000 },
  { data_extracao: '2026-10-01T12:00:00Z', vl_orcado_atualizado: 84_500_000, vl_empenhado_liquido: 82_200_000, vl_pago: 58_100_000 },
]

const valueOf = (record: object, field: string, fallbackField?: string) => {
  const value = (record as Record<string, unknown>)[field] ?? (fallbackField ? (record as Record<string, unknown>)[fallbackField] : 0)
  return typeof value === 'number' ? value : 0
}
const money = (value: number) => value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 })
const dateLabel = (date: string) => new Date(date).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' })

export function DotacaoDetalhe() {
  const snapshots = useApi(getSnapshots, [])
  const grouped = new Map<string, Point>()
  for (const row of snapshots.data ?? []) {
    const data = String(row.data_extracao)
    const current = grouped.get(data) ?? { data_extracao: data, vl_orcado_atualizado: 0, vl_empenhado_liquido: 0, vl_pago: 0 }
    current.vl_orcado_atualizado += valueOf(row, 'vl_orcado_atualizado', 'val_dotacao_atualizada')
    current.vl_empenhado_liquido += valueOf(row, 'vl_empenhado_liquido') || valueOf(row, 'val_total_empenhado') - valueOf(row, 'val_anulado_empenho')
    current.vl_pago += valueOf(row, 'vl_pago', 'val_pago')
    grouped.set(data, current)
  }
  const chartData = (grouped.size ? [...grouped.values()].sort((a, b) => new Date(a.data_extracao).getTime() - new Date(b.data_extracao).getTime()) : fallback).map((point) => ({ ...point, label: dateLabel(point.data_extracao) }))

  return <div className="mx-auto w-full max-w-[1440px] px-4 pb-10 pt-6 sm:px-6 lg:px-8">
    <div className="border-l-2 border-brand pl-4"><p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">Detalhe da dotação</p><h1 className="mt-1 font-archivo text-2xl font-black tracking-tight text-ink">Construção de Unidades Básicas de Saúde</h1><p className="mt-1 font-mono text-xs text-ink-soft">12.301.3003.4318 · SMDHC · Obras e Instalações</p></div>
    <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,1.65fr)_minmax(320px,0.7fr)]"><Card className="p-5"><div className="flex flex-col gap-2 border-b border-line pb-4 sm:flex-row sm:items-end sm:justify-between"><div><p className="text-[11px] font-bold uppercase tracking-wider text-brand">Evolução temporal</p><h2 className="mt-1 font-archivo text-xl font-black text-ink">Execução nos snapshots</h2><p className="mt-1 text-sm text-ink-soft">Orçado atualizado, empenhado líquido e pago ao longo das extrações.</p></div><div className="flex flex-wrap gap-3 text-[11px] font-semibold"><span className="flex items-center gap-1.5 text-brand"><i className="size-2 rounded-full bg-brand" />Orçado</span><span className="flex items-center gap-1.5 text-emerald-700"><i className="size-2 rounded-full bg-emerald-600" />Empenhado</span><span className="flex items-center gap-1.5 text-amber-700"><i className="size-2 rounded-full bg-amber-500" />Pago</span></div></div><div className="mt-5 h-[350px]" aria-label="Gráfico de linha da execução por snapshot"><ResponsiveContainer width="100%" height="100%"><LineChart data={chartData} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}><CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} /><XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} /><YAxis tickFormatter={(value) => `${Math.round(value / 1_000_000)}M`} tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} width={42} /><Tooltip formatter={(value) => money(Number(value ?? 0))} labelFormatter={(_, data) => `Snapshot: ${data[0]?.payload?.data_extracao ? new Date(String(data[0].payload.data_extracao)).toLocaleString('pt-BR') : ''}`} contentStyle={{ borderRadius: 10, borderColor: '#e2e8f0', fontSize: 12 }} /><Legend wrapperStyle={{ fontSize: 12, paddingTop: 12 }} /><Line type="monotone" dataKey="vl_orcado_atualizado" name="Orçado atualizado" stroke="#1e3a8a" strokeWidth={2.5} dot={{ r: 3, fill: '#1e3a8a' }} activeDot={{ r: 5 }} /><Line type="monotone" dataKey="vl_empenhado_liquido" name="Empenhado líquido" stroke="#059669" strokeWidth={2.5} dot={{ r: 3, fill: '#059669' }} activeDot={{ r: 5 }} /><Line type="monotone" dataKey="vl_pago" name="Pago" stroke="#f59e0b" strokeWidth={2.5} dot={{ r: 3, fill: '#f59e0b' }} activeDot={{ r: 5 }} /></LineChart></ResponsiveContainer></div></Card>
      <Card className="p-5"><p className="text-[11px] font-bold uppercase tracking-wider text-brand">Linha do tempo</p><h2 className="mt-1 font-archivo text-xl font-black text-ink">Snapshots da dotação</h2><p className="mt-1 text-sm text-ink-soft">Valores principais em cada extração.</p><ol className="mt-5 space-y-4">{chartData.map((point, index) => { const isLast = index === chartData.length - 1; const paidPct = point.vl_orcado_atualizado ? (point.vl_pago / point.vl_orcado_atualizado) * 100 : 0; return <li key={point.data_extracao} className="relative flex gap-3">{!isLast && <span className="absolute left-[7px] top-4 h-[calc(100%+0.5rem)] w-0.5 bg-emerald-300" aria-hidden="true" />}<span className={cn('relative z-10 mt-0.5 size-4 shrink-0 rounded-full border-2', isLast ? 'border-amber-500 bg-white' : 'border-emerald-500 bg-emerald-500')} /><div className="min-w-0"><p className="text-sm font-semibold text-ink">{new Date(point.data_extracao).toLocaleString('pt-BR', { dateStyle: 'medium', timeStyle: 'short' })}</p><div className="mt-1.5 grid gap-1 text-xs tabular-nums text-ink-soft"><p>Orçado <span className="float-right ml-5 font-semibold text-ink">{money(point.vl_orcado_atualizado)}</span></p><p>Empenhado <span className="float-right ml-5 font-semibold text-emerald-700">{money(point.vl_empenhado_liquido)}</span></p><p>Pago <span className="float-right ml-5 font-semibold text-amber-700">{money(point.vl_pago)} · {paidPct.toFixed(1)}%</span></p></div></div></li> })}</ol></Card></div>
  </div>
}

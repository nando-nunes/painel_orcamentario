'use client'

import { useState } from 'react'
import { Button, Card, ChevronDown, Handshake, ProgressBar, Search, StatusPill, Tag, brl, cn } from '../lib/ui'
import { SegmentedBar } from '../components/charts'
import { getEmendas } from '../lib/api'
import { useApi } from '../hooks/useApi'
import type { EmendaComDimensoes } from '../data/schema'

type View = 'consolidado' | 'detalhe' | 'recebidas'

function SubNav({ view, onView }: { view: View; onView: (v: View) => void }) {
  const items: { key: View; label: string }[] = [
    { key: 'consolidado', label: 'Ao Orçamento' },
    { key: 'recebidas', label: 'Emendas Recebidas' },
  ]
  return (
    <div className="flex gap-1 rounded-lg border border-line bg-white p-1">
      {items.map((it) => (
        <button
          key={it.key}
          onClick={() => onView(it.key)}
          className={cn(
            'rounded-md px-3 py-1.5 text-sm font-semibold transition-colors',
            (view === it.key || (view === 'detalhe' && it.key === 'consolidado'))
              ? 'bg-brand text-white'
              : 'text-ink-soft hover:bg-slate-50',
          )}
        >
          {it.label}
        </button>
      ))}
    </div>
  )
}

function SearchBox({ accent }: { accent?: boolean }) {
  return (
    <Card className="p-5">
      <h2 className="font-archivo text-lg font-bold text-ink">
        {accent ? 'Consultar Emenda por Parlamentar/Código PA' : 'Consultar Emenda por Código PA'}
      </h2>
      <p className="mt-1 text-sm text-ink-soft">
        Pesquise emendas parlamentares vinculadas a projetos e atividades orçamentárias pelo código PA.
      </p>
      <div className="mt-4 flex flex-col gap-3">
        <div className="flex gap-3">
          <label className="relative min-w-0 flex-1">
            <span className="sr-only">Código PA</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" />
            <input
              placeholder={accent ? 'Ex: Ana Oliveira, 9234...' : 'Ex: 9027, 9234...'}
              className="w-full rounded-md border border-line bg-slate-50 py-3 pl-10 pr-3 text-base text-ink outline-none placeholder:text-slate-500 focus:border-brand focus:bg-white sm:text-sm"
            />
          </label>
          <Button variant={accent ? 'primary' : 'accent'}>Pesquisar</Button>
        </div>
        <div className="flex flex-wrap items-start gap-3">
          <ExposedFilter label="Ano" allLabel="Todos os anos" options={['2026', '2025', '2024', '2023', '2022']} initialValue="2024" />
          <ExposedFilter label="Mês" allLabel="Todos os meses" options={['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']} initialValue="Set" />
        </div>
      </div>
    </Card>
  )
}

function ExposedFilter({ label, allLabel, options, initialValue }: { label: string; allLabel: string; options: string[]; initialValue: string }) {
  const [selected, setSelected] = useState<string[]>([initialValue])
  const filterOptions = [allLabel, ...options]

  const toggleOption = (option: string) => {
    if (option === allLabel) {
      setSelected([allLabel])
      return
    }

    const currentSelections = selected.includes(allLabel) ? options : selected
    const next = currentSelections.includes(option)
      ? currentSelections.filter((item) => item !== option)
      : [...currentSelections, option]

    setSelected(next.length === 0 || next.length === options.length ? [allLabel] : next)
  }

  return (
    <div className="flex min-w-[224px] flex-col gap-2 rounded-md border border-line bg-white px-4 py-3">
      <span className="text-[10px] font-medium uppercase text-ink-soft">{label}</span>
      <div className="flex flex-wrap gap-2" role="group" aria-label={label}>
        {filterOptions.map((option) => (
          <button
            key={option}
            type="button"
            onClick={() => toggleOption(option)}
            aria-pressed={selected.includes(option)}
            className={cn(
              'min-h-9 rounded-full border px-3 py-1.5 text-[12px] font-semibold transition-colors',
              selected.includes(option)
                ? 'border-brand bg-brand text-white'
                : 'border-line bg-white text-ink-soft hover:border-brand hover:text-brand',
            )}
          >
            {option}
          </button>
        ))}
      </div>
    </div>
  )
}

/* ---- Consolidated list -------------------------------------------------- */
function Consolidado({ emendas, onOpen }: { emendas: EmendaComDimensoes[]; onOpen: (emenda: EmendaComDimensoes) => void }) {
  const temaPorCodigo: Record<string, string> = {
    '4318': 'Saúde',
    '2105': 'Saúde Mental',
    '3742': 'Educação',
    '1587': 'Infraestrutura',
    '5031': 'Saneamento',
    '0894': 'Segurança Alimentar',
    '6210': 'Saúde',
    '7463': 'Habitação',
    '2890': 'Agricultura',
    '4056': 'Assistência Social',
    '1123': 'Educação',
    '8501': 'Segurança Hídrica',
  }
  return (
    <>
      <SearchBox />
      <Card className="p-5">
        <h3 className="font-archivo text-base font-bold text-ink">Consolidado de Emendas ao Orçamento</h3>
        <p className="text-sm text-ink-soft">Visão consolidada de todas as emendas parlamentares vinculadas a projetos e atividades orçamentárias</p>
        <div className="mt-5 grid grid-cols-1 gap-x-6 gap-y-5 pb-5 sm:grid-cols-2 lg:grid-cols-4 min-[2080px]:grid-cols-8">
          <Metric top={String(emendas.length)} main="emendas vinculadas" label="Total de Emendas" accent />
          <Metric top={brl(emendas.reduce((total, item) => total + item.vl_autorizado, 0))} main="valor autorizado" label="Orçamento Atualizado" />
          <Metric top={brl(emendas.reduce((total, item) => total + item.vl_empenhado, 0))} main="execução acumulada" label="Valor Empenhado" />
          <Metric top={brl(emendas.reduce((total, item) => total + item.vl_pago, 0))} main="execução financeira" label="Valor Pago" />
          <Metric top={brl(emendas.reduce((total, item) => total + item.vl_autorizado - item.vl_empenhado, 0))} main="a empenhar" label="Saldo Disponível" />
        </div>
        <p className="mt-4 text-sm font-semibold text-ink"> </p>
      </Card>

      <Card className="overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4">
          <h3 className="font-archivo text-base font-bold text-ink">Listagem de Emendas</h3>
          <span className="rounded-full bg-brand px-3 py-1 text-xs font-semibold text-white">{emendas.length} registros</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-t border-line">
            <thead>
              <tr className="text-left text-[11px] font-semibold uppercase text-ink-soft">
                <th className="py-2.5 pl-5 pr-3">Código PA</th>
                <th className="px-3 py-2.5">Temática</th>
                <th className="px-3 py-2.5 text-right">Valor Atualizado</th>
                <th className="px-3 py-2.5 text-right">Valor Empenhado</th>
                <th className="px-3 py-2.5 text-right">Pago</th>
                <th className="px-3 py-2.5 text-right">% Execução</th>
              </tr>
            </thead>
            <tbody>
              {emendas.map((e) => {
                const pct = e.vl_autorizado ? Math.round((e.vl_empenhado / e.vl_autorizado) * 100) : 0
                return (
                <tr key={e.sk_emenda} className="border-t border-line text-sm hover:bg-slate-50">
                  <td className="py-3.5 pl-5 pr-3">
                    <button onClick={() => onOpen(e)} className="font-semibold text-brand hover:underline tabular-nums">{e.cod_emenda}</button>
                    <p className="mt-1 max-w-80 text-xs leading-snug text-ink-soft">{e.desc_dotacao}</p>
                  </td>
                  <td className="px-3 py-3.5">
                    <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-ink-soft">
                      {temaPorCodigo[e.cod_emenda] ?? e.sigla_partido ?? 'Sem classificação'}
                    </span>
                  </td>
                  <td className="px-3 py-3.5 text-right text-ink tabular-nums">{brl(e.vl_autorizado)}</td>
                  <td className="px-3 py-3.5 text-right text-ink-soft tabular-nums">{brl(e.vl_empenhado)}</td>
                  <td className="px-3 py-3.5 text-right text-ink-soft tabular-nums">{brl(e.vl_pago)}</td>
                  <td className={cn('px-3 py-3.5 text-right font-semibold tabular-nums', pct >= 80 ? 'text-emerald-600' : pct >= 60 ? 'text-amber-600' : 'text-red-500')}>{pct}%</td>
                </tr>
              )})}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  )
}

function Metric({ top, main, label, accent }: { top: string; main: string; label: string; accent?: boolean }) {
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase text-ink-soft">{label}</p>
      <p className={cn('mt-1 font-bold tabular-nums', accent ? 'text-2xl text-brand' : 'text-lg text-ink')}>{top}</p>
      <p className="text-xs text-slate-500">{main}</p>
    </div>
  )
}

function Legend({ color, text }: { color: string; text: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="size-2.5 rounded-full" style={{ background: color }} />
      {text}
    </span>
  )
}

/* ---- PA detail with timeline ------------------------------------------- */
function Detalhe({ emenda, onBack }: { emenda: EmendaComDimensoes; onBack: () => void }) {
  const execucao = emenda.vl_autorizado ? Math.round((emenda.vl_empenhado / emenda.vl_autorizado) * 100) : 0
  const saldo = emenda.vl_autorizado - emenda.vl_empenhado
  const emendaTimeline = [
    { titulo: 'Dotação autorizada', data: 'Valor registrado', valor: brl(emenda.vl_autorizado), state: 'done' as const },
    { titulo: 'Empenho realizado', data: 'Execução acumulada', valor: brl(emenda.vl_empenhado), state: 'done' as const },
    { titulo: 'Pagamento', data: 'Execução financeira', valor: brl(emenda.vl_pago), state: emenda.vl_pago > 0 ? 'active' as const : 'todo' as const },
    { titulo: 'Saldo disponível', data: 'A empenhar', valor: brl(saldo), state: 'todo' as const },
  ]
  return (
    <>
      <button onClick={onBack} className="self-start text-sm font-semibold text-brand hover:underline">
        ‹ Voltar à listagem
      </button>
      <SearchBox />
      <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
        <div className="flex flex-col gap-4">
          <Card className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
              <div className="flex items-center gap-3">
                <span className="font-archivo text-lg font-bold text-brand">PA: {emenda.cod_emenda}</span>
                <StatusPill tone="amber">Emenda Identificada</StatusPill>
              </div>
              <span className="text-xs text-slate-500">Atualizado há 30 minutos</span>
            </div>
            <div className="grid gap-6 pt-4 sm:grid-cols-2">
              <div className="space-y-1.5 text-sm">
                <p className="mb-1 text-[11px] font-semibold uppercase text-ink-soft">Dados da Emenda</p>
                <Field k="Projeto/Atividade:" v={emenda.desc_dotacao} />
                <Field k="Dotação:" v={emenda.cod_dotacao} />
                <Field k="Parlamentar:" v={emenda.nom_parlamentar} />
                <Field k="Partido:" v={emenda.sigla_partido ?? 'Não informado'} />
                <Field k="Coordenação:" v={emenda.coordenacao ?? 'Não informada'} />
                <Field k="Órgão Executor:" v={emenda.sigla_orgao ?? 'Não informado'} />
              </div>
              <div className="space-y-1.5 text-sm">
                <p className="mb-1 text-[11px] font-semibold uppercase text-ink-soft">Resumo Financeiro</p>
                <Field k="Valor Autorizado:" v={brl(emenda.vl_autorizado)} />
                <Field k="Valor Empenhado:" v={brl(emenda.vl_empenhado)} />
                <Field k="Valor Pago:" v={brl(emenda.vl_pago)} />
                <Field k="Saldo Disponível:" v={brl(saldo)} strong />
              </div>
            </div>
            <div className="mt-4"><ProgressBar pct={execucao} /></div>
          </Card>

          <Card className="overflow-hidden">
            <div className="bg-blue-50/50 px-5 py-3">
              <h3 className="font-archivo text-base font-bold text-brand">Notas de Empenho Vinculadas</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px]">
                <thead>
                  <tr className="text-left text-[11px] font-semibold uppercase text-ink-soft">
                    <th className="py-2.5 pl-5 pr-3">Cód. Empenho</th>
                    <th className="px-3 py-2.5">Data</th>
                    <th className="px-3 py-2.5 text-right">Empenhado</th>
                    <th className="px-3 py-2.5 text-right">Liquidado</th>
                    <th className="px-3 py-2.5 text-right">Pago</th>
                    <th className="px-3 py-2.5 text-center">Situação</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="border-t border-line text-sm">
                    <td className="py-3.5 pl-5 pr-3 font-bold text-ink tabular-nums">{emenda.cod_emenda}</td>
                    <td className="px-3 py-3.5 text-ink-soft">—</td>
                    <td className="px-3 py-3.5 text-right font-semibold text-ink tabular-nums">{brl(emenda.vl_empenhado)}</td>
                    <td className="px-3 py-3.5 text-right text-ink-soft">—</td>
                    <td className="px-3 py-3.5 text-right text-ink-soft tabular-nums">{brl(emenda.vl_pago)}</td>
                    <td className="px-3 py-3.5 text-center"><StatusPill tone={emenda.vl_pago > 0 ? 'green' : 'amber'}>{emenda.vl_pago > 0 ? 'Pago parcial' : 'Pendente'}</StatusPill></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </Card>
        </div>

        {/* Timeline */}
        <div className="flex flex-col gap-4">
          <Card className="p-5">
            <h3 className="font-archivo text-base font-bold text-ink">Linha do Tempo da Execução</h3>
            <p className="text-sm text-ink-soft">Caminho e datas estimadas da emenda por PA</p>
            <ol className="mt-4 space-y-4">
              {emendaTimeline.map((t, i) => {
                const isLast = i === emendaTimeline.length - 1
                return (
                  <li key={i} className="relative flex gap-3">
                    {!isLast && (
                      <span
                        className={cn('absolute left-[7px] top-4 h-full w-0.5', t.state === 'todo' ? 'bg-slate-200' : 'bg-emerald-400')}
                        aria-hidden="true"
                      />
                    )}
                    <span
                      className={cn(
                        'relative z-10 mt-0.5 size-4 shrink-0 rounded-full border-2',
                        t.state === 'done' && 'border-emerald-500 bg-emerald-500',
                        t.state === 'active' && 'border-amber-500 bg-white',
                        t.state === 'todo' && 'border-slate-300 bg-white',
                      )}
                    />
                    <div className={cn(t.state === 'todo' && 'opacity-60')}>
                      <p className="text-sm font-semibold text-ink">{t.titulo}</p>
                      <p className="text-xs text-slate-500">{t.data}</p>
                      {t.valor && <p className="text-sm font-semibold text-brand tabular-nums">{t.valor}</p>}
                    </div>
                  </li>
                )
              })}
            </ol>
          </Card>
          <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-4">
            <p className="text-[11px] font-semibold uppercase text-amber-700">⚠ Auditoria Compass</p>
            <p className="mt-1 text-xs text-ink-soft">
              A execução desta emenda está dentro dos parâmetros esperados. Taxa de pagamento de 69% em relação ao valor
              autorizado. Prazo estimado para conclusão: Dez/2024.
            </p>
          </div>
        </div>
      </div>
    </>
  )
}

function Field({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <p className="text-sm">
      <span className="text-ink-soft">{k} </span>
      <span className={cn('font-semibold', strong ? 'text-orange-500' : 'text-ink')}>{v}</span>
    </p>
  )
}

/* ---- Emendas recebidas -------------------------------------------------- */
const parseBRL = (s: string) => Number(s.replace(/[^\d,]/g, '').replace(',', '.'))

/* Multisseleção com opção "Todos" alinhada à paleta institucional -------- */
function MultiSelect({
  label,
  allLabel,
  options,
  selected,
  onChange,
}: {
  label: string
  allLabel: string
  options: string[]
  selected: string[]
  onChange: (v: string[]) => void
}) {
  const isAll = selected.includes(allLabel)
  const toggle = (opt: string) => {
    if (opt === allLabel) {
      onChange([allLabel])
      return
    }
    const base = isAll ? [] : selected
    const next = base.includes(opt) ? base.filter((o) => o !== opt) : [...base, opt]
    onChange(next.length === 0 || next.length === options.length ? [allLabel] : next)
  }
  return (
    <div className="flex flex-col gap-2">
      <span className="text-xs font-semibold uppercase text-ink-soft">{label}</span>
      <div className="flex flex-wrap gap-2" role="group" aria-label={label}>
        {[allLabel, ...options].map((opt) => {
          const active = opt === allLabel ? isAll : selected.includes(opt)
          return (
            <button
              key={opt}
              type="button"
              onClick={() => toggle(opt)}
              aria-pressed={active}
              className={cn(
                'rounded-md border px-3 py-1 text-sm font-semibold transition-colors',
                active ? 'border-brand bg-brand text-white' : 'border-line bg-white text-ink-soft hover:border-blue-400 hover:text-brand',
              )}
            >
              {opt}
            </button>
          )
        })}
      </div>
    </div>
  )
}

const ANO_OPTIONS = ['2026', '2025', '2024', '2023', '2022']
const MES_OPTIONS = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']

function Recebidas({ emendas }: { emendas: EmendaComDimensoes[] }) {
  const mosaicTones = ['bg-emerald-100', 'bg-emerald-200', 'bg-emerald-300', 'bg-emerald-400 text-white', 'bg-emerald-500 text-white', 'bg-emerald-50', 'bg-emerald-700 text-white']
  const [partyQuery, setPartyQuery] = useState('')
  const [anos, setAnos] = useState<string[]>(['2024'])
  const [meses, setMeses] = useState<string[]>(['Todos os meses'])

  const fmtM = (n: number) => `R$ ${(n / 1_000_000).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}M`
  const fmtBRL = (n: number) => n.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: 2 })
  const totalAutorizado = emendas.reduce((total, item) => total + item.vl_autorizado, 0)
  const totalEmpenhado = emendas.reduce((total, item) => total + item.vl_empenhado, 0)
  const totalPago = emendas.reduce((total, item) => total + item.vl_pago, 0)
  const percentual = (value: number) => totalAutorizado ? (value / totalAutorizado) * 100 : 0
  const recebidasKpis = [
    { label: 'Total Recebido', value: fmtBRL(totalAutorizado), sub: '100%', subLabel: 'valor consolidado' },
    { label: 'Empenhado', value: fmtBRL(totalEmpenhado), sub: `${percentual(totalEmpenhado).toFixed(1)}%`, subLabel: 'do total recebido' },
    { label: 'Pago', value: fmtBRL(totalPago), sub: `${percentual(totalPago).toFixed(1)}%`, subLabel: 'do total recebido' },
    { label: 'Saldo a Executar', value: fmtBRL(totalAutorizado - totalEmpenhado), sub: `${percentual(totalAutorizado - totalEmpenhado).toFixed(1)}%`, subLabel: 'saldo restante' },
  ]
  const mosaico = Object.values(emendas.reduce<Record<string, { label: string; value: string; tone: number }>>((groups, item, index) => {
    const label = item.coordenacao ?? item.sigla_orgao ?? 'Sem coordenação'
    const current = groups[label] ?? { label, value: '0', tone: index % mosaicTones.length }
    current.value = String(Number(current.value) + item.vl_autorizado)
    groups[label] = current
    return groups
  }, {})).map((item) => ({ ...item, value: brl(Number(item.value)) }))
  const parlamentares = Object.values(emendas.reduce<Record<string, {
    nome: string; partido: string; temas: string[]; execucao: number; linhas: Array<{ orgao: string; coord: string; proj: string; cod: string; orcado: string; emp: string; pago: string; pct: number; saldo: string }>
  }>>((groups, item) => {
    const key = `${item.nom_parlamentar}-${item.sigla_partido ?? 'Sem partido'}`
    const current = groups[key] ?? { nome: item.nom_parlamentar, partido: item.sigla_partido ?? 'Sem partido', temas: [], execucao: 0, linhas: [] }
    current.linhas.push({
      orgao: item.sigla_orgao ?? '—', coord: item.coordenacao ?? '—', proj: item.desc_dotacao, cod: item.cod_emenda,
      orcado: brl(item.vl_autorizado), emp: brl(item.vl_empenhado), pago: brl(item.vl_pago),
      pct: item.vl_autorizado ? Math.round((item.vl_empenhado / item.vl_autorizado) * 100) : 0,
      saldo: brl(item.vl_autorizado - item.vl_empenhado),
    })
    groups[key] = current
    return groups
  }, {})).map((parlamentar) => ({
    ...parlamentar,
    execucao: parlamentar.linhas.length ? Math.round(parlamentar.linhas.reduce((sum, row) => sum + row.pct, 0) / parlamentar.linhas.length) : 0,
  }))
  const totalMosaico = mosaico.reduce((total, item) => total + parseBRL(item.value), 0)
  const rankedMosaic = mosaico
    .map((item) => ({ ...item, amount: parseBRL(item.value) }))
    .sort((a, b) => b.amount - a.amount)
  const mosaicBands = [rankedMosaic.slice(0, 1), rankedMosaic.slice(1, 3), rankedMosaic.slice(3, 5), rankedMosaic.slice(5)]
  const bandTotals = mosaicBands.map((band) => band.reduce((total, item) => total + item.amount, 0))
  const extraRows = 6
  const rawRows = bandTotals.map((total) => (total / totalMosaico) * extraRows)
  const rowExtras = rawRows.map(Math.floor)
  rawRows
    .map((value, index) => ({ index, remainder: value - Math.floor(value) }))
    .sort((a, b) => b.remainder - a.remainder)
    .slice(0, extraRows - rowExtras.reduce((total, rows) => total + rows, 0))
    .forEach(({ index }) => { rowExtras[index] += 1 })
  let rowStart = 1
  const treemap = mosaicBands.flatMap((band, bandIndex) => {
    const rows = 1 + rowExtras[bandIndex]
    const firstColumns = band.length === 1
      ? 12
      : 3 + Math.round((band[0].amount / bandTotals[bandIndex]) * 6)
    let columnStart = 1
    const positioned = band.map((item, itemIndex) => {
      const columns = itemIndex === band.length - 1 ? 13 - columnStart : firstColumns
      const result = {
        ...item,
        share: item.amount / totalMosaico,
        columnStart,
        columns,
        rowStart,
        rows,
      }
      columnStart += columns
      return result
    })
    rowStart += rows
    return positioned
  })

  // Agrupamento das emendas recebidas por partido
  const totalParlamentar = (p: (typeof parlamentares)[number]) =>
    p.linhas.reduce((sum, l) => sum + parseBRL(l.orcado), 0)

  const partidos = Array.from(new Set(parlamentares.map((p) => p.partido)))
    .map((sigla) => {
      const membros = parlamentares.filter((p) => p.partido === sigla)
      const total = membros.reduce((sum, p) => sum + totalParlamentar(p), 0)
      const execucao = Math.round(membros.reduce((sum, p) => sum + p.execucao, 0) / membros.length)
      return { sigla, membros, total, execucao }
    })
    .sort((a, b) => b.total - a.total)

  const totalGeral = partidos.reduce((sum, pt) => sum + pt.total, 0)
  const maxPartido = Math.max(...partidos.map((pt) => pt.total), 1)
  const maxTotal = Math.max(...parlamentares.map(totalParlamentar), 1)

  // Pesquisa por partido (sigla) ou por nome de parlamentar do partido
  const normalized = partyQuery.trim().toLocaleLowerCase('pt-BR')
  const containsQuery = (value: string) => value.toLocaleLowerCase('pt-BR').includes(normalized)
  const matchLabel = (value: string) => {
    if (!normalized || !containsQuery(value)) return value
    const start = value.toLocaleLowerCase('pt-BR').indexOf(normalized)
    const end = start + partyQuery.trim().length
    return (
      <>
        {value.slice(0, start)}
        <mark className="rounded bg-amber-200 px-0.5 font-inherit text-inherit">{value.slice(start, end)}</mark>
        {value.slice(end)}
      </>
    )
  }
  const partidosFiltrados = normalized
    ? partidos.filter((pt) =>
        containsQuery(pt.sigla) ||
        pt.membros.some((m) => containsQuery(m.nome) || m.linhas.some((l) => containsQuery(l.proj) || containsQuery(l.cod))),
      )
    : partidos
  const resultados = partidosFiltrados.reduce(
    (total, pt) => total + pt.membros.filter((m) => containsQuery(pt.sigla) || containsQuery(m.nome) || m.linhas.some((l) => containsQuery(l.proj) || containsQuery(l.cod))).length,
    0,
  )
  return (
    <>
      {/* Busca única: partido, parlamentar ou projeto/atividade */}
      <Card className="border-l-4 border-l-brand p-5">
        <h2 className="font-archivo text-lg font-bold text-ink">Consultar Emendas Recebidas</h2>
        <p className="mt-1 text-sm text-ink-soft">
          Pesquise por sigla de partido (ex: PT, PSB), parlamentar, projeto/atividade ou código PA.
        </p>
        <label className="relative mt-4 block">
          <span className="sr-only">Pesquisar emendas recebidas</span>
          <Search className="pointer-events-none absolute left-3.5 top-1/2 size-5 -translate-y-1/2 text-brand" />
          <input
            value={partyQuery}
            onChange={(e) => setPartyQuery(e.target.value)}
            placeholder="Pesquisar por partido, parlamentar ou projeto/atividade..."
            className="w-full rounded-lg border border-blue-200 bg-blue-50/50 py-3 pl-11 pr-10 text-base text-ink outline-none placeholder:text-slate-500 focus:border-brand focus:bg-white focus:ring-2 focus:ring-blue-100"
          />
          {partyQuery && (
            <button
              type="button"
              onClick={() => setPartyQuery('')}
              className="absolute right-3 top-1/2 -translate-y-1/2 rounded p-1 text-slate-500 hover:text-ink"
              title="Limpar"
            >
              ✕
            </button>
          )}
        </label>
      </Card>

      <Card className="flex flex-col gap-4 p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-ink">Filtros do Exercício</h3>
          <button
            onClick={() => {
              setAnos(['Todos os anos'])
              setMeses(['Todos os meses'])
            }}
            className="text-sm text-slate-500 hover:text-ink"
          >
            Limpar
          </button>
        </div>
        <MultiSelect label="Ano do exercício" allLabel="Todos os anos" options={ANO_OPTIONS} selected={anos} onChange={setAnos} />
        <MultiSelect label="Mês da execução" allLabel="Todos os meses" options={MES_OPTIONS} selected={meses} onChange={setMeses} />
      </Card>

      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {recebidasKpis.map((k, i) => (
          <Card key={i} className="p-4">
            <p className="text-[11px] font-semibold uppercase text-ink-soft">{k.label}</p>
            <p className="mt-1 text-lg font-bold text-ink tabular-nums">{k.value}</p>
            <p className="text-xs"><span className="font-semibold text-brand">{k.sub}</span> <span className="text-slate-500">{k.subLabel}</span></p>
          </Card>
        ))}
      </div>

      <Card className="p-5">
        <h3 className="font-archivo text-base font-bold text-ink">Execução Consolidada das Emendas Recebidas</h3>
        <p className="mb-4 text-sm text-ink-soft">Progresso acumulado de empenho, liquidação e pagamento do orçamento total recebido</p>
        <SegmentedBar segments={[{ pct: 52.5, color: '#1e3a8a' }, { pct: 12.7, color: '#2563eb' }, { pct: 20.6, color: '#93c5fd' }, { pct: 14.2, color: '#cbd5e1' }]} />
        <div className="mt-3 flex flex-wrap gap-4 text-xs text-ink-soft">
          <Legend color="#1e3a8a" text="Pago (52,5% · R$ 17.22M)" />
          <Legend color="#2563eb" text="Liquidado (12,7% · R$ 4.18M)" />
          <Legend color="#93c5fd" text="Empenhado (20,6% · R$ 6.75M)" />
          <Legend color="#cbd5e1" text="Saldo Disponível (14,2% · R$ 4.65M)" />
        </div>
      </Card>

      {/* Valor geral recebido de todos os partidos */}
      <Card className="flex flex-col gap-3 border-l-4 border-l-brand p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-brand">Total geral · todos os partidos</p>
          <p className="mt-1 font-archivo text-2xl font-black text-ink tabular-nums sm:text-3xl">{fmtBRL(totalGeral)}</p>
          <p className="text-sm text-ink-soft">
            {partidos.length} partidos · {parlamentares.length} parlamentares
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {partidos.map((pt) => (
            <span key={pt.sigla} className="rounded-lg bg-blue-50 px-3 py-2 text-center">
              <span className="block text-[10px] font-bold uppercase tracking-wide text-brand">{pt.sigla}</span>
              <span className="block text-sm font-bold text-ink tabular-nums">{fmtM(pt.total)}</span>
            </span>
          ))}
        </div>
      </Card>

      <div>
        <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h3 className="font-archivo text-base font-bold text-ink">Detalhamento por Partido</h3>
            <p className="text-sm text-ink-soft">Valor geral de emendas de cada partido e distribuição por parlamentar</p>
          </div>
          {normalized && (
            <p className="rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-800">
              {resultados} parlamentar{resultados === 1 ? '' : 'es'} em {partidosFiltrados.length} partido{partidosFiltrados.length === 1 ? '' : 's'}
            </p>
          )}
        </div>
        <div className="flex flex-col gap-3">
          {partidosFiltrados.length === 0 && (
            <div className="rounded-xl border border-dashed border-line py-10 text-center text-sm text-ink-soft">
              Nenhum partido encontrado para <span className="font-semibold text-ink">"{partyQuery}"</span>.
            </div>
          )}
          {partidosFiltrados.map((pt) => {
            const ptIndex = partidos.indexOf(pt)
            const partidoCorresponde = containsQuery(pt.sigla)
            const membrosVisiveis = partidoCorresponde
              ? pt.membros
              : pt.membros.filter((m) => containsQuery(m.nome) || m.linhas.some((l) => containsQuery(l.proj) || containsQuery(l.cod)))
            return (
            <Card key={pt.sigla} className={cn('overflow-hidden', normalized && 'ring-1 ring-blue-200')}>
              {/* Cabeçalho do partido: valor geral e ranking */}
              <div className="flex flex-wrap items-center justify-between gap-3 bg-blue-50/70 px-5 py-3">
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      'flex size-6 items-center justify-center rounded-full text-xs font-bold',
                      ptIndex === 0 ? 'bg-brand text-white' : 'bg-blue-100 text-blue-800',
                    )}
                    title={`#${ptIndex + 1} em volume de emendas`}
                  >
                    {ptIndex + 1}º
                  </span>
                  <span className="font-archivo text-base font-bold text-ink">{matchLabel(pt.sigla)}</span>
                  <span className="rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-blue-800">
                    {pt.membros.length} parlamentar{pt.membros.length > 1 ? 'es' : ''}
                  </span>
                  {ptIndex === 0 && (
                    <span className="rounded-full bg-brand px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">Maior volume</span>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-4">
                  <span className="flex items-center gap-2 text-xs font-semibold text-ink-soft" title="Volume total do partido">
                    <span className="tabular-nums text-ink">{fmtM(pt.total)}</span>
                    <span className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-200">
                      <span className="block h-full rounded-full bg-blue-500" style={{ width: `${(pt.total / maxPartido) * 100}%` }} />
                    </span>
                  </span>
                  <span className="flex items-center gap-2 text-xs font-semibold text-ink-soft">
                    Execução média: {pt.execucao}%
                    <span className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-200">
                      <span className="block h-full rounded-full bg-blue-500" style={{ width: `${pt.execucao}%` }} />
                    </span>
                  </span>
                </div>
              </div>

              {/* Parlamentares do partido */}
              {membrosVisiveis.map((p) => {
                const total = totalParlamentar(p)
                const parlamentarCorresponde = partidoCorresponde || containsQuery(p.nome)
                const linhasVisiveis = parlamentarCorresponde
                  ? p.linhas
                  : p.linhas.filter((l) => containsQuery(l.proj) || containsQuery(l.cod))
                return (
                  <div key={p.nome} className={cn('border-t border-line', normalized && 'bg-blue-50/30')}>
                    <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                      <div className="flex items-center gap-2">
                        <span className="flex size-6 items-center justify-center rounded-full bg-blue-100 text-brand text-xs">✓</span>
                        <span className="font-semibold text-ink">{matchLabel(p.nome)}</span>
                        {p.temas.map((t) => (
                          <Tag key={t} tone={t === 'Saúde' ? 'saude' : t === 'Cultura' ? 'educacao' : 'neutral'}>{t}</Tag>
                        ))}
                      </div>
                      <div className="flex flex-wrap items-center gap-4">
                        <span className="flex items-center gap-2 text-xs font-semibold text-ink-soft" title="Volume do parlamentar">
                          <span className="tabular-nums text-ink">{fmtM(total)}</span>
                          <span className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-200">
                            <span className="block h-full rounded-full bg-blue-400" style={{ width: `${(total / maxTotal) * 100}%` }} />
                          </span>
                        </span>
                        <span className="flex items-center gap-2 text-xs font-semibold text-ink-soft">
                          Execução: {p.execucao}%
                          <span className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-200">
                            <span className="block h-full rounded-full bg-blue-500" style={{ width: `${p.execucao}%` }} />
                          </span>
                        </span>
                      </div>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full min-w-[1080px] table-fixed">
                        <colgroup>
                          <col className="w-[8%]" />
                          <col className="w-[28%]" />
                          <col className="w-[18%]" />
                          <col className="w-[13%]" />
                          <col className="w-[12%]" />
                          <col className="w-[11%]" />
                          <col className="w-[10%]" />
                        </colgroup>
                        <thead>
                          <tr className="text-left text-[10px] font-semibold uppercase text-ink-soft">
                            <th className="py-2 pl-5 pr-3">Órgão</th>
                            <th className="px-3 py-2">Emenda</th>
                            <th className="px-3 py-2">Coordenação</th>
                            <th className="px-3 py-2 text-right">Orçado Atualizado</th>
                            <th className="px-3 py-2 text-right">Empenhado</th>
                            <th className="px-3 py-2 text-right">Pago</th>
                            <th className="px-3 py-2 text-right">Saldo Restante</th>
                          </tr>
                        </thead>
                        <tbody>
                          {linhasVisiveis.map((l, i) => (
                            <tr key={i} className={cn('border-t border-line text-sm', normalized && (containsQuery(l.proj) || containsQuery(l.cod)) && 'bg-amber-50/70')}>
                              <td className="py-3 pl-5 pr-3 font-semibold text-ink">{l.orgao}</td>
                              <td className="px-3 py-3">
                                <span className="block text-base font-bold text-brand tabular-nums">{matchLabel(l.cod)}</span>
                                <span className="mt-0.5 block text-xs leading-snug text-ink-soft">{matchLabel(l.proj)}</span>
                              </td>
                              <td className="px-3 py-3">
                                <span className="inline-flex rounded-full bg-blue-50 px-2.5 py-1 text-xs font-semibold leading-tight text-blue-800">{l.coord}</span>
                              </td>
                              <td className="px-3 py-3 whitespace-nowrap text-right font-semibold text-ink tabular-nums">{l.orcado}</td>
                              <td className="px-3 py-3 whitespace-nowrap text-right text-ink-soft tabular-nums">{l.emp}</td>
                              <td className="px-3 py-3 whitespace-nowrap text-right font-semibold text-brand tabular-nums">{l.pago}</td>
                              <td className="px-3 py-3 whitespace-nowrap text-right font-semibold text-ink tabular-nums">{l.saldo}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )
              })}
            </Card>
            )
          })}
        </div>
      </div>

      <div>
        <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h3 className="font-archivo text-base font-bold text-ink">Mosaico de Recebimentos por Coordenação</h3>
            <p className="text-sm text-ink-soft">Treemap proporcional ao valor recebido por cada coordenação</p>
          </div>
          <span className="text-xs font-semibold uppercase tracking-wide text-emerald-700">Área = valor recebido</span>
        </div>
        <div className="grid w-full grid-cols-12 auto-rows-[32px] gap-1.5 overflow-hidden rounded-xl sm:auto-rows-[42px] lg:auto-rows-[48px]">
          {treemap.map((m) => (
            <div
              key={m.label}
              style={{
                gridColumn: `${m.columnStart} / span ${m.columns}`,
                gridRow: `${m.rowStart} / span ${m.rows}`,
              }}
              className={cn(
                'flex min-w-0 flex-col justify-between rounded-lg p-2.5 shadow-sm transition-transform duration-200 hover:z-10 hover:-translate-y-0.5 hover:shadow-md sm:p-3',
                mosaicTones[m.tone],
              )}
            >
              <span className="text-xs font-semibold leading-tight sm:text-sm">{m.label}</span>
              <span className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-1 text-[11px] opacity-90 tabular-nums">
                <span>{m.value}</span>
                <span className="font-semibold">{(m.share * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%</span>
              </span>
            </div>
          ))}
        </div>
      </div>
    </>
  )
}

export function Emendas() {
  const [view, setView] = useState<View>('consolidado')
  const [selectedEmenda, setSelectedEmenda] = useState<EmendaComDimensoes | null>(null)
  const { data, loading, error } = useApi(getEmendas, [])
  const emendas = data ?? []
  return (
    <div className="flex w-full flex-col gap-4 px-4 py-6 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Programas <span className="text-slate-300">›</span>{' '}
          <span className="text-brand">{view === 'recebidas' ? 'Emendas Recebidas' : 'Consolidado de Emendas'}</span>
        </p>
        <SubNav view={view} onView={setView} />
      </div>
      {loading && <Card className="p-8 text-center text-sm text-ink-soft">Carregando emendas…</Card>}
      {error && <Card className="border-red-200 p-8 text-center text-sm text-red-600">Não foi possível carregar as emendas.</Card>}
      {!loading && !error && view === 'consolidado' && (
        <Consolidado emendas={emendas} onOpen={(emenda) => { setSelectedEmenda(emenda); setView('detalhe') }} />
      )}
      {!loading && !error && view === 'detalhe' && selectedEmenda && <Detalhe emenda={selectedEmenda} onBack={() => setView('consolidado')} />}
      {!loading && !error && view === 'detalhe' && !selectedEmenda && <Consolidado emendas={emendas} onOpen={(emenda) => { setSelectedEmenda(emenda); setView('detalhe') }} />}
      {!loading && !error && view === 'recebidas' && <Recebidas emendas={emendas} />}
    </div>
  )
}

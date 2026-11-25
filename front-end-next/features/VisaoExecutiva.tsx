'use client'

import { Fragment, useState } from 'react'
import { AlertTriangle, Button, Card, CheckCircle, ChevronDown, ChevronRight, ProgressBar, StatusPill, Tag, Calendar, cn } from '../lib/ui'
import type { Dotacao } from '../data/mock'
import { getDotacoesAtuais, getSnapshots, getVwExecucaoOrgao, getDotacoesTree } from '@/lib/api'
import { useApi } from '@/hooks/useApi'
import type { FatoDotacaoSnapshot } from '@/data/schema'

function toArray<T = unknown>(value: unknown): T[] {
  if (Array.isArray(value)) return value as T[]
  if (value == null) return []
  if (typeof value === 'string' && value.trim().startsWith('<')) {
    console.error('[VisaoExecutiva] A API devolveu HTML em vez de JSON — provavelmente a URL está errada e caiu no fallback do Vite.')
    return []
  }
  return []
}

/* ---- Multi-select pill groups ------------------------------------------- */
function MultiPillGroup({
  options,
  selected,
  onChange,
  allLabel = 'Todos',
}: {
  options: string[]
  selected: string[]
  onChange: (v: string[]) => void
  allLabel?: string
}) {
  const isAllSelected = selected.length === 0 || selected.includes(allLabel)

  const toggleOption = (opt: string) => {
    if (opt === allLabel) {
      onChange([allLabel])
      return
    }

    let next: string[]
    if (selected.includes(opt)) {
      next = selected.filter((s) => s !== opt && s !== allLabel)
    } else {
      next = [...selected.filter((s) => s !== allLabel), opt]
    }

    if (next.length === 0 || next.length === options.length - 1) {
      onChange([allLabel])
    } else {
      onChange(next)
    }
  }

  return (
    <div className="flex flex-wrap gap-3">
      {options.map((opt) => {
        const active = opt === allLabel ? isAllSelected : selected.includes(opt)
        return (
          <button
            key={opt}
            onClick={(e) => {
              e.stopPropagation()
              toggleOption(opt)
            }}
            aria-pressed={active}
            className={cn(
              'rounded-full border px-4 py-2 text-[13px] font-medium transition-colors',
              active
                ? 'border-[#002d62] bg-[#002d62] text-white'
                : 'border-line bg-white text-ink-soft hover:bg-slate-50',
            )}
          >
            {opt}
          </button>
        )
      })}
    </div>
  )
}

function FilterPanel({ snapshot, snapshots, onSnapshotChange }: { snapshot: string; snapshots: string[]; onSnapshotChange: (snapshot: string) => void }) {
  const [orgaos, setOrgaos] = useState<string[]>(['Todos'])
  const [anos, setAnos] = useState<string[]>(['2024'])
  const [meses, setMeses] = useState<string[]>(['Out'])
  const [expanded, setExpanded] = useState(false)

  if (!expanded) {
    return (
      <Card className="cursor-pointer p-4 transition-all hover:bg-slate-50" onClick={() => setExpanded(true)}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex size-8 items-center justify-center rounded-lg bg-brand/10 text-brand">
              <ChevronDown className="size-5 -rotate-90" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-ink">Filtros de Pesquisa</h3>
              <p className="text-xs text-ink-soft">
                Órgão: <span className="font-semibold text-ink">{orgaos.join(', ')}</span> · Exercício:{' '}
                <span className="font-semibold text-ink">{anos.join(', ')}</span> · Mês:{' '}
                <span className="font-semibold text-ink">{meses.join(', ')}</span> · Snapshot:{' '}
                <span className="font-semibold text-ink">{snapshot === 'latest' ? 'Mais recente' : new Date(snapshot).toLocaleDateString('pt-BR')}</span>
              </p>
            </div>
          </div>
          <span className="text-xs font-semibold text-brand hover:underline">Clique para expandir</span>
        </div>
      </Card>
    )
  }

  return (
    <Card className="p-5">
      <div className="mb-4 flex items-center justify-between border-b border-line pb-3">
        <h3 className="text-sm font-bold text-ink">Filtros de Pesquisa</h3>
        <button
          onClick={(e) => {
            e.stopPropagation()
            setExpanded(false)
          }}
          className="flex items-center gap-1.5 text-xs font-semibold text-ink-soft hover:text-ink"
        >
          <span>Recolher filtros</span>
          <ChevronDown className="size-4 rotate-180" />
        </button>
      </div>

      <div className="flex flex-col gap-6 lg:flex-row">
        <div className="flex-1">
          <p className="mb-3 text-xs font-bold uppercase text-ink-soft">Órgãos (Combine livremente)</p>
          <MultiPillGroup
            options={['Todos', 'FAASP', 'FMID', 'FUMCAD', 'FUMCAF', 'SMDHC']}
            selected={orgaos}
            onChange={setOrgaos}
            allLabel="Todos"
          />
        </div>
        <div className="flex-1">
          <p className="mb-3 text-xs font-bold uppercase text-ink-soft">Ano exercício (Execução anual · 2026 a 2020)</p>
          <MultiPillGroup
            options={['Todos', '2026', '2025', '2024', '2023', '2022']}
            selected={anos}
            onChange={setAnos}
            allLabel="Todos"
          />
        </div>
        <div className="lg:w-60">
          <label className="flex flex-col gap-2 text-xs font-bold uppercase text-ink-soft">
            Snapshot
            <select value={snapshot} onChange={(event) => onSnapshotChange(event.target.value)} className="rounded-lg border border-line bg-white px-3 py-2.5 text-sm font-medium normal-case text-ink outline-none transition-colors hover:border-slate-300 focus:border-brand focus:ring-2 focus:ring-brand/10">
              <option value="latest">Mais recente</option>
              {snapshots.map((date) => <option key={date} value={date}>{new Date(date).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}</option>)}
            </select>
          </label>
        </div>
      </div>

      <div className="mt-4 rounded-[10px] bg-canvas p-4">
        <div className="mb-3 flex items-center gap-2">
          <Calendar className="size-5 text-slate-500" />
          <p className="text-[13px] font-bold text-ink-soft">Mês da execução do exercício</p>
        </div>
        <MultiPillGroup
          options={['Todos os meses', 'Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']}
          selected={meses}
          onChange={setMeses}
          allLabel="Todos os meses"
        />
      </div>
    </Card>
  )
}

interface KpiData {
  title: string
  total: string
  atividade: string
  folha: string
  emenda: string
  extraLabel: string
  extraValue: string
  extraLabel2?: string
  extraValue2?: string
  highlight?: boolean
}

const KPI_CARDS: KpiData[] = [
  {
    title: 'Orçamento Inicial',
    total: 'R$ 467.340.000,00',
    atividade: 'R$ 312.450.000,00',
    folha: 'R$ 98.120.000,00',
    emenda: 'R$ 56.770.000,00',
    extraLabel: 'Proporção Base',
    extraValue: '100%',
    highlight: true,
  },
  {
    title: 'Congelado',
    total: 'R$ 28.500.000,00',
    atividade: 'R$ 20.100.000,00',
    folha: 'R$ 3.400.000,00',
    emenda: 'R$ 5.000.000,00',
    extraLabel: 'Valor Descongelado',
    extraValue: 'R$ 12.300.000,00',
  },
  {
    title: 'Orçamento Disponível',
    total: 'R$ 438.840.000,00',
    atividade: 'R$ 292.350.000,00',
    folha: 'R$ 94.720.000,00',
    emenda: 'R$ 51.770.000,00',
    extraLabel: 'Proporção em relação ao Inicial',
    extraValue: '93,9%',
  },
  {
    title: 'Orçamento Atualizado',
    total: 'R$ 482.100.000,00',
    atividade: 'R$ 321.800.000,00',
    folha: 'R$ 99.500.000,00',
    emenda: 'R$ 60.800.000,00',
    extraLabel: 'Proporção em relação ao Inicial',
    extraValue: '103,2%',
  },
  {
    title: 'Empenhado',
    total: 'R$ 335.800.000,00',
    atividade: 'R$ 225.400.000,00',
    folha: 'R$ 72.300.000,00',
    emenda: 'R$ 38.100.000,00',
    extraLabel: 'Executado vs Atualizado',
    extraValue: '69,7%',
  },
  {
    title: 'Liquidado',
    total: 'R$ 248.600.000,00',
    atividade: 'R$ 168.200.000,00',
    folha: 'R$ 52.100.000,00',
    emenda: 'R$ 28.300.000,00',
    extraLabel: 'Proporção vs Empenhado',
    extraValue: '74,0%',
  },
  {
    title: 'Pago',
    total: 'R$ 221.400.000,00',
    atividade: 'R$ 149.800.000,00',
    folha: 'R$ 46.500.000,00',
    emenda: 'R$ 25.100.000,00',
    extraLabel: 'Proporção vs Atualizado',
    extraValue: '45,9%',
  },
  {
    title: 'Saldo de Dotação',
    total: 'R$ 146.300.000,00',
    atividade: 'R$ 96.400.000,00',
    folha: 'R$ 27.200.000,00',
    emenda: 'R$ 22.700.000,00',
    extraLabel: 'vs Inicial',
    extraValue: '31,3%',
    extraLabel2: 'vs Atualizado',
    extraValue2: '30,3%',
  },
]

function KpiCard({ data }: { data: KpiData }) {
  return (
    <div
      className={cn(
        'flex min-w-[220px] flex-col rounded-2xl border border-[#e0e5ed] bg-white p-3.5 shadow-[0px_2px_6px_0px_rgba(0,0,0,0.04)]',
        data.highlight && 'border-[#e0e5ed] bg-blue-50/20',
      )}
    >
      <p className="flex min-h-[36px] items-center text-sm font-bold text-ink-soft">{data.title}</p>
      <p className="mt-1 font-archivo text-base font-bold text-[#111b2d] tabular-nums sm:text-lg" style={{ fontVariationSettings: '"wdth" 100' }}>
        {data.total}
      </p>
      <div className="my-2 h-px bg-[#e0e3e8]" />
      <div className="flex flex-col gap-1.5 text-xs">
        <div className="flex items-center justify-between">
          <span className="text-amber-700">Atividades</span>
          <span className="font-inter font-semibold text-amber-700 tabular-nums">{data.atividade}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-blue-700">Folha</span>
          <span className="font-inter font-semibold text-[#1e3a8a] tabular-nums">{data.folha}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-emerald-700">Emendas</span>
          <span className="font-inter font-semibold text-[#065f46] tabular-nums">{data.emenda}</span>
        </div>
        <div className="my-1 h-px w-full bg-[#e0e3e8]" />
        {data.extraLabel2 ? (
          <div className="flex flex-wrap items-center justify-between pt-0.5 gap-x-2 gap-y-0.5">
            <div className="flex items-center gap-1">
              <span className="font-inter font-medium text-[#667085]">{data.extraLabel}:</span>
              <span className="font-inter font-semibold text-[#2159ed]">{data.extraValue}</span>
            </div>
            <div className="flex items-center gap-1">
              <span className="font-inter font-medium text-[#667085]">{data.extraLabel2}:</span>
              <span className="font-inter font-semibold text-[#2159ed]">{data.extraValue2}</span>
            </div>
          </div>
        ) : (
          <div className="flex items-center justify-between pt-0.5">
            <span className="font-inter font-medium text-[#667085]">{data.extraLabel}</span>
            <span className="font-inter font-semibold text-[#2159ed]">{data.extraValue}</span>
          </div>
        )}
      </div>
    </div>
  )
}

function KpiPanel() {
  const [showByOrgao, setShowByOrgao] = useState(false)
  const orgaos = useApi(getVwExecucaoOrgao, [])
  const money = (value: number) => value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })

  return (
    <Card className="p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
        <h3 className="text-sm font-bold text-ink">Valores Gerais de Execução Orçamentária</h3>
        <Button variant="ghost" onClick={() => setShowByOrgao((current) => !current)}>{showByOrgao ? 'Ocultar por órgão' : 'Ver por órgão'}</Button>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 min-[2160px]:grid-cols-8">
        {KPI_CARDS.map((card, i) => (
          <KpiCard key={i} data={card} />
        ))}
      </div>
      {showByOrgao && <div className="mt-5 overflow-x-auto rounded-lg border border-line"><table className="w-full min-w-[940px] text-left"><thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-4 py-3">Ano</th><th className="px-3 py-3">Sigla</th><th className="px-3 py-3">Órgão</th><th className="px-3 py-3 text-right">Orçado atualizado</th><th className="px-3 py-3 text-right">Empenhado</th><th className="px-3 py-3 text-right">Liquidado</th><th className="px-4 py-3 text-right">Pago</th></tr></thead><tbody>{orgaos.loading && <tr><td colSpan={7} className="p-8 text-center text-sm text-muted">Carregando execução por órgão…</td></tr>}{orgaos.error && <tr><td colSpan={7} className="p-8 text-center text-sm text-danger">{orgaos.error.message}</td></tr>}{orgaos.data?.map((orgao) => <tr key={`${orgao.ano_exercicio}-${orgao.sigla_orgao}`} className="border-t border-line text-sm hover:bg-slate-50"><td className="px-4 py-3 tabular-nums text-ink-soft">{orgao.ano_exercicio}</td><td className="px-3 py-3 font-mono font-bold text-brand">{orgao.sigla_orgao}</td><td className="px-3 py-3 text-ink">{orgao.desc_orgao}</td><td className="px-3 py-3 text-right tabular-nums text-ink">{money(orgao.vl_orcado_atualizado)}</td><td className="px-3 py-3 text-right tabular-nums text-ink-soft">{money(orgao.vl_empenhado)}</td><td className="px-3 py-3 text-right tabular-nums text-ink-soft">{money(orgao.vl_liquidado)}</td><td className="px-4 py-3 text-right font-semibold tabular-nums text-emerald-700">{money(orgao.vl_pago)}</td></tr>)}{!orgaos.loading && orgaos.data?.length === 0 && <tr><td colSpan={7} className="p-8 text-center text-sm text-muted">A view não retornou órgãos.</td></tr>}</tbody></table></div>}
    </Card>
  )
}

function ThematicFilterPanel() {
  const [expanded, setExpanded] = useState(true)
  const [seg, setSeg] = useState<'tematicas' | 'projetos'>('tematicas')
  const [selectedTemas, setSelectedTemas] = useState<string[]>(['Todas as temáticas'])
  const [selectedProjetos, setSelectedProjetos] = useState<string[]>(['Todos (SMDHC, FUMCAF)'])

  const toggleTema = (label: string) => {
    const allLabel = 'Todas as temáticas'
    if (label === allLabel) { setSelectedTemas([allLabel]); return }
    let next = selectedTemas.includes(label)
      ? selectedTemas.filter((s) => s !== label && s !== allLabel)
      : [...selectedTemas.filter((s) => s !== allLabel), label]
    setSelectedTemas(next.length === 0 || next.length === tematicas.length - 1 ? [allLabel] : next)
  }

  const toggleProjeto = (label: string) => {
    const allLabel = 'Todos (SMDHC, FUMCAF)'
    if (label === allLabel) { setSelectedProjetos([allLabel]); return }
    let next = selectedProjetos.includes(label)
      ? selectedProjetos.filter((s) => s !== label && s !== allLabel)
      : [...selectedProjetos.filter((s) => s !== allLabel), label]
    setSelectedProjetos(next.length === 0 || next.length === projetosAtividades.length - 1 ? [allLabel] : next)
  }

  if (!expanded) {
    return (
      <Card className="cursor-pointer p-4 transition-all hover:bg-slate-50" onClick={() => setExpanded(true)}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex size-8 items-center justify-center rounded-lg bg-brand/10 text-brand">
              <ChevronDown className="size-5 -rotate-90" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-ink">Temáticas e Projetos / Atividades</h3>
              <p className="text-xs text-ink-soft">
                Temática: <span className="font-semibold text-ink">{selectedTemas.join(', ')}</span>
              </p>
            </div>
          </div>
          <span className="text-xs font-semibold text-brand hover:underline">Clique para expandir</span>
        </div>
      </Card>
    )
  }

  return (
    <Card className="p-5">
      <div className="mb-4 flex items-center justify-between border-b border-line pb-3">
        <h3 className="text-sm font-bold text-ink">Temáticas e Projetos / Atividades</h3>
        <button
          onClick={() => setExpanded(false)}
          className="flex items-center gap-1.5 text-xs font-semibold text-ink-soft hover:text-ink"
        >
          <span>Recolher</span>
          <ChevronDown className="size-4 rotate-180" />
        </button>
      </div>

      <div className="flex flex-col gap-4 md:flex-row md:items-center">
        <div className="inline-flex shrink-0 gap-1 rounded-[10px] border border-[#e8ecf1] bg-white p-1">
          {(['tematicas', 'projetos'] as const).map((s) => (
            <button
              key={s}
              onClick={() => setSeg(s)}
              className={cn(
                'rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                seg === s ? 'bg-[#142b4a] text-white' : 'text-ink-soft hover:bg-slate-50',
              )}
            >
              {s === 'tematicas' ? 'Temáticas' : 'Projetos / Atividades'}
            </button>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          {seg === 'tematicas' ? (
            <>
              <p className="text-xs font-bold uppercase tracking-wide text-[#253247]">
                TEMÁTICAS (POLÍTICAS PÚBLICAS) · AGRUPAMENTO COM 1 CLIQUE
              </p>
              <p className="text-[12px] leading-snug text-[#667085]">
                Clique na temática para aglomerar e consolidar instantaneamente os projetos/atividades correlacionados.
              </p>
            </>
          ) : (
            <>
              <p className="text-xs font-bold uppercase tracking-wide text-[#253247]">
                PROJETOS E ATIVIDADES (PAS) · RECORTE INDIVIDUAL
              </p>
              <p className="text-[12px] leading-snug text-[#667085]">
                Clique para isolar individualmente cada projeto ou atividade.
              </p>
            </>
          )}
        </div>
      </div>

      {seg === 'tematicas' ? (
        <div className="mt-4 flex flex-wrap gap-2">
          {tematicas.map((t) => {
            const isAll = selectedTemas.includes('Todas as temáticas')
            const active = t.label === 'Todas as temáticas' ? isAll : selectedTemas.includes(t.label)
            return (
              <button
                key={t.label}
                onClick={() => toggleTema(t.label)}
                aria-pressed={active}
                className={cn(
                  'rounded-full border px-3 py-1.5 text-[13px] transition-colors',
                  active
                    ? 'border-[#002d62] bg-[#002d62] text-white'
                    : 'border-line bg-white text-ink-soft hover:bg-slate-50',
                )}
              >
                {t.label}
              </button>
            )
          })}
        </div>
      ) : (
        <div className="mt-4 flex flex-wrap gap-2">
          {projetosAtividades.map((p) => {
            const isAll = selectedProjetos.includes('Todos (SMDHC, FUMCAF)')
            const active = p === 'Todos (SMDHC, FUMCAF)' ? isAll : selectedProjetos.includes(p)
            return (
              <button
                key={p}
                onClick={() => toggleProjeto(p)}
                aria-pressed={active}
                className={cn(
                  'rounded-full border px-3 py-1.5 text-[13px] transition-colors',
                  active
                    ? 'border-[#002d62] bg-[#002d62] text-white'
                    : 'border-line bg-white text-ink-soft hover:bg-slate-50',
                )}
              >
                {p}
              </button>
            )
          })}
        </div>
      )}
    </Card>
  )
}



/* ---- Thematic grouping panel ------------------------------------------- */
type TagStyle = 'sel' | 'roxo' | 'azul' | 'ciano' | 'pessego' | 'menta' | 'rosa' | 'amarelo' | 'verde' | 'neutro'

const tagStyles: Record<Exclude<TagStyle, 'sel'>, string> = {
  roxo: 'bg-[#f3eeff] border-[#d8c9f4]',
  azul: 'bg-[#eaf4ff] border-[#c8dff5]',
  ciano: 'bg-[#e7f8f7] border-[#bce4e0]',
  pessego: 'bg-[#fff0e7] border-[#f1cfb9]',
  menta: 'bg-[#eaf8ef] border-[#c4e7d0]',
  rosa: 'bg-[#fdedf4] border-[#f1c9da]',
  amarelo: 'bg-[#fff8da] border-[#ecdd9b]',
  verde: 'bg-[#eaf8ef] border-[#c4e7d0]',
  neutro: 'bg-white border-[#d7dee7]',
}

const projetosAtividades = [
  'Todos (SMDHC, FUMCAF)',
  '2033 · Formação Conselheiros',
  '2051 · Imigrantes',
  '2053 · CMB (Casa da Mulher)',
  '2100 · Administração',
  '2106 · CIEE (Estágios)',
  '2142 · Educação em DH',
  '2157 · Adm. Conselhos Tutelares',
  '2171 · Tecnologia (DTIC)',
  '2180 · Capacitação Servidores',
  '2431 · Equipamentos Pop Rua',
  '2818 · Equipamentos TI',
  '3002 · Reforma Predial',
  '3406 · Cidadania',
  '3660 · Acordo Cooperação Técnica',
  '4314 · Pessoas Desaparecidas',
  '4317 · Memória e Verdade',
  '4318 · Políticas Juventude',
  '4319 · Ações Inclusivas (LGBTI)',
  '4320 · Políticas Idoso (CPPI)',
  '4321 · Políticas Pop Rua',
  '4322 · COPIND (Povos Indígenas)',
  '4324 · Trabalho Decente',
  '4325 · Álcool e Drogas',
  '4326 · Centros Cidadania LGBTI',
  '4327 · Ações em DH',
  '4328 · CPCA (Criança e Adolescente)',
  '4329 · Políticas para Mulheres',
  '4330 · Equipamentos Idoso',
  '4332 · Ouvidoria / Observatório',
  '4333 · Centro Público Economia Solidária',
  '4334 · Igualdade Racial',
  '4335 · Egressos Prisionais',
  '4426 · Segurança Alimentar',
  '4470 · CRESAN',
  '6178 · Equipamentos Mulheres',
  '7001 · Requalificação Abastecimento',
  'Emendas Parlamentares (Consolidado · 18)',
]
const tematicas: { label: string; estilo: TagStyle }[] = [
  { label: 'Todas as temáticas', estilo: 'sel' },
  { label: 'Conselhos Tutelares', estilo: 'roxo' },
  { label: 'Criança e Adolescente', estilo: 'azul' },
  { label: 'Direitos Humanos e Cidadania', estilo: 'ciano' },
  { label: 'Educação em Direitos Humanos', estilo: 'azul' },
  { label: 'Garantia dos direitos da população idosa', estilo: 'neutro' },
  { label: 'Gestão e Suporte Administrativo', estilo: 'neutro' },
  { label: 'Igualdade Racial', estilo: 'pessego' },
  { label: 'Juventude', estilo: 'menta' },
  { label: 'LGBTI', estilo: 'roxo' },
  { label: 'Mulheres', estilo: 'rosa' },
  { label: 'Nutrição e Promoção da Segurança Alimentar', estilo: 'neutro' },
  { label: 'Ouvidoria e Observatório', estilo: 'neutro' },
  { label: 'Pessoa Idosa', estilo: 'amarelo' },
  { label: 'População em Situação de Rua', estilo: 'roxo' },
  { label: 'Povos Indígenas', estilo: 'verde' },
  { label: 'Prevenção e Proteção às Vítimas da Violência', estilo: 'neutro' },
  { label: 'Promoção da Cidadania, Inclusão Digital e Valorização da Diversidade', estilo: 'neutro' },
  { label: 'Promoção da cidadania, voluntariado e valorização da diversidade', estilo: 'neutro' },
  { label: 'Promoção da Segurança Urbana, Prevenção e Proteção às Vítimas de Violência', estilo: 'neutro' },
  { label: 'Promoção dos Direitos da População Idosa', estilo: 'neutro' },
  { label: 'Proteção à população em situação de vulnerabilidade', estilo: 'neutro' },
  { label: 'Proteção à População em Situação de Vulnerabilidade Social', estilo: 'neutro' },
  { label: 'Segurança Alimentar e Nutricional', estilo: 'amarelo' },
  { label: 'Suporte Administrativo', estilo: 'neutro' },
]

function ThematicPanel() {
  const [seg, setSeg] = useState<'tematicas' | 'projetos'>('tematicas')
  const [selected, setSelected] = useState('Todas as temáticas')
  return (
    <Card className="p-4 shadow-[0px_8px_24px_0px_rgba(20,43,74,0.04)]">
      <div className="flex flex-col gap-4 md:flex-row md:items-center">
        <div className="inline-flex shrink-0 gap-1 rounded-[10px] border border-[#e8ecf1] p-1">
          {(['tematicas', 'projetos'] as const).map((s) => (
            <button
              key={s}
              onClick={() => setSeg(s)}
              className={cn(
                'rounded-lg px-3 py-2.5 text-sm font-medium transition-colors',
                seg === s ? 'bg-[#142b4a] text-white' : 'text-ink-soft hover:bg-slate-50',
              )}
            >
              {s === 'tematicas' ? 'Temáticas' : 'Projetos / Atividades'}
            </button>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-sm tracking-wide text-[#253247]">TEMÁTICAS (POLÍTICAS PÚBLICAS) · AGRUPAMENTO COM 1 CLIQUE</p>
          <p className="text-[13px] leading-snug text-[#667085]">
            Clique na temática para aglomerar e consolidar instantaneamente os projetos/atividades correlacionados.
          </p>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        {tematicas.map((t) => {
          const active = selected === t.label
          return (
            <button
              key={t.label}
              onClick={() => setSelected(t.label)}
              aria-pressed={active}
              className={cn(
                'rounded-full border px-3 py-1.5 text-[13px] transition-colors',
                active
                  ? 'border-[#142b4a] bg-[#142b4a] text-white'
                  : cn(tagStyles[t.estilo === 'sel' ? 'neutro' : t.estilo], 'text-[#253247] hover:brightness-95'),
              )}
            >
              {t.label}
            </button>
          )
        })}
      </div>
    </Card>
  )
}

/* ---- Dotações table (unchanged behaviour) ------------------------------ */
function StatusIcon({ status }: { status: 'danger' | 'ok' | 'warn' }) {
  if (status === 'danger') return <AlertTriangle className="size-4 text-red-500" />
  if (status === 'warn') return <span className="inline-block size-2 rounded-full bg-amber-500" />
  return <CheckCircle className="size-4 text-emerald-500" />
}

function Row({ d }: { d: Dotacao }) {
  const [open, setOpen] = useState(d.status === 'danger')
  const hasChildren = !!d.children?.length
  const highlight = d.status === 'danger'
  return (
    <>
      <tr
        onClick={() => hasChildren && setOpen((o) => !o)}
        className={cn(
          'border-b border-line align-top',
          hasChildren && 'cursor-pointer',
          highlight ? 'bg-red-50/40 hover:bg-red-100/50' : d.status === 'warn' ? 'bg-amber-50/30 hover:bg-amber-100/40' : 'hover:bg-slate-50',
        )}
      >
        <td className="py-4 pl-4 pr-3">
          <div className="flex items-start gap-2">
            <button
              onClick={(e) => {
                e.stopPropagation()
                if (hasChildren) setOpen((o) => !o)
              }}
              aria-label={open ? 'Recolher' : 'Expandir'}
              aria-expanded={hasChildren ? open : undefined}
              className={cn('mt-0.5 text-slate-500', !hasChildren && 'invisible')}
            >
              {open ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
            </button>
            <div className="flex flex-col gap-1">
              <span className={cn('text-sm font-semibold', highlight ? 'text-red-700' : 'text-ink')}>{d.descricao}</span>
              <span><Tag tone={d.tema}>{d.temaLabel}</Tag></span>
            </div>
          </div>
        </td>
        <td className="px-3 py-4 text-sm text-ink-soft tabular-nums">{d.codigo}</td>
        <td className="px-3 py-4 text-right text-sm font-semibold text-ink tabular-nums">{d.orcado}</td>
        <td className="px-3 py-4 text-right text-sm text-ink-soft tabular-nums">{d.empenhado}</td>
        <td className="px-3 py-4"><ProgressBar pct={d.pct} className="w-40" /></td>
        <td className="px-3 py-4 text-right text-sm font-semibold text-ink tabular-nums">{d.saldo}</td>
        <td className="px-3 py-4 text-center"><div className="flex justify-center"><StatusIcon status={d.status} /></div></td>
      </tr>
      {open &&
        d.children?.map((c) => (
          <tr key={c.codigo} className="border-b border-line bg-slate-50/40 text-sm">
            <td className="py-3 pl-12 pr-3 text-ink-soft">
              <span className="flex items-center gap-2"><span className="size-1.5 rounded-full bg-slate-400" />{c.descricao}</span>
            </td>
            <td className="px-3 py-3 text-slate-500 tabular-nums">{c.codigo}</td>
            <td className="px-3 py-3 text-right text-ink tabular-nums">{c.orcado}</td>
            <td className="px-3 py-3 text-right text-ink-soft tabular-nums">{c.empenhado}</td>
            <td className="px-3 py-3"><ProgressBar pct={c.pct} className="w-40" /></td>
            <td className="px-3 py-3 text-right text-ink tabular-nums">{c.saldo}</td>
            <td className="px-3 py-3 text-center">
              <span className={cn('mx-auto block size-2 rounded-full', c.status === 'ok' ? 'bg-emerald-500' : 'bg-amber-500')} />
            </td>
          </tr>
        ))}
    </>
  )
}

export function VisaoExecutiva() {
  const dotacoesReq = useApi(getDotacoesTree, [])
  const dotacoes = dotacoesReq.data || []

  const [snapshot, setSnapshot] = useState('latest')
  const snapshotsResult = useApi(getSnapshots, [])
  const selectedData = useApi(
    () => getDotacoesAtuais(snapshot === 'latest' ? {} : { data_extracao: snapshot }),
    [snapshot],
  )
  console.log('DEBUG 1 — snapshotsResult inteiro:', JSON.stringify(snapshotsResult, null, 2))
  console.log('DEBUG 2 — chaves de snapshotsResult:', snapshotsResult ? Object.keys(snapshotsResult) : 'null/undefined')
  console.log('DEBUG 3 — valor de snapshotsResult.data:', JSON.stringify(snapshotsResult?.data, null, 2))
  const snapshots = Array.from(new Set(toArray<FatoDotacaoSnapshot>(snapshotsResult.data).map((item) => String(item.data_extracao)))).sort((a, b) => new Date(b).getTime() - new Date(a).getTime())
  const historical = snapshot !== 'latest'

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:px-8" aria-busy={selectedData.loading}>
      <div className="flex items-center gap-3 border-l-2 border-brand pl-4">
        <h1 className="font-archivo text-2xl font-black tracking-tight text-ink">Visão Executiva</h1>
        {historical && <StatusPill tone="amber">Visão histórica</StatusPill>}
      </div>
      <div key={snapshot} className="flex flex-col gap-6">
      <FilterPanel snapshot={snapshot} snapshots={snapshots} onSnapshotChange={setSnapshot} />
      <KpiPanel />
      <ThematicFilterPanel />

      {/* Dotações table */}
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 p-5">
          <div>
            <h2 className="font-archivo text-lg font-bold text-brand">Dotações Orçamentárias</h2>
            <p className="text-sm text-ink-soft">Detalhamento dos principais projetos e ações governamentais vigentes</p>
          </div>
          <Button variant="ghost">Exportar Dados</Button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] border-t border-line">
            <thead>
              <tr className="bg-slate-50 text-left text-[11px] font-semibold uppercase text-ink-soft">
                <th className="py-2.5 pl-4 pr-3">Descrição</th>
                <th className="px-3 py-2.5">Código</th>
                <th className="px-3 py-2.5 text-right">Orçado Atualizado</th>
                <th className="px-3 py-2.5 text-right">Empenhado</th>
                <th className="px-3 py-2.5">% Execução</th>
                <th className="px-3 py-2.5 text-right">Saldo Restante</th>
                <th className="px-3 py-2.5 text-center">Status</th>
              </tr>
            </thead>
            <tbody>
              {dotacoes.map((d, i) => (
                <Fragment key={i}><Row d={d} /></Fragment>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      </div>
    </div>
  )
}

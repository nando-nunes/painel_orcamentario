'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { Card, Search, cn } from '../lib/ui'
import { getProcessos } from '../lib/api'
import { useApi } from '../hooks/useApi'
import type { ProcessoSei as Processo } from '../data/mock'
import { resolveEmpenhoPartition } from '../lib/partitions'

/* Máscara do padrão SEI: NNNN.NNNN/NNNNNNN-N ------------------------------ */
function formatSei(raw: string) {
  const d = raw.replace(/\D/g, '').slice(0, 16)
  let out = d.slice(0, 4)
  if (d.length > 4) out += '.' + d.slice(4, 8)
  if (d.length > 8) out += '/' + d.slice(8, 15)
  if (d.length > 15) out += '-' + d.slice(15, 16)
  return out
}

const onlyDigits = (s: string) => s.replace(/\D/g, '')

const NOTAS_EMPENHO = [
  { ano: 2026, num: '99714', data: '18/09/2026', projeto: 'CPM - Políticas', elemento: '33503900', num_reserva: 'RES-2026-001847', val_total_empenhado: 'R$ 180.000,00', val_anulado_empenho: 'R$ 0,00', liquidado: 'R$ 115.000,00', pago: 'R$ 95.000,00', val_liquidado_restos: 'R$ 0,00', val_pago_restos: 'R$ 0,00', situacao: 'Empenho Normal' },
  { ano: 2026, num: '99820', data: '02/10/2026', projeto: 'CPM - Políticas', elemento: '33503900', num_reserva: 'RES-2026-002036', val_total_empenhado: 'R$ 100.000,00', val_anulado_empenho: 'R$ 10.000,00', liquidado: 'R$ 60.000,00', pago: 'R$ 50.000,00', val_liquidado_restos: 'R$ 5.000,00', val_pago_restos: 'R$ 5.000,00', situacao: 'Empenho Normal' },
  { ano: 2025, num: '88102', data: '20/11/2025', projeto: 'CPM - Políticas', elemento: '33503900', num_reserva: 'RES-2025-008134', val_total_empenhado: 'R$ 75.000,00', val_anulado_empenho: 'R$ 0,00', liquidado: 'R$ 75.000,00', pago: 'R$ 75.000,00', val_liquidado_restos: 'R$ 12.000,00', val_pago_restos: 'R$ 12.000,00', situacao: 'Empenho Normal' },
]

/* Icons for process view */
function FileTextIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="16" y1="13" x2="8" y2="13" />
      <line x1="16" y1="17" x2="8" y2="17" />
      <line x1="10" y1="9" x2="8" y2="9" />
    </svg>
  )
}

function BuildingIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect width="16" height="20" x="4" y="2" rx="2" ry="2" />
      <path d="M9 22v-4h6v4" />
      <path d="M8 6h.01" />
      <path d="M16 6h.01" />
      <path d="M12 6h.01" />
      <path d="M12 10h.01" />
      <path d="M12 14h.01" />
      <path d="M16 10h.01" />
      <path d="M16 14h.01" />
      <path d="M8 10h.01" />
      <path d="M8 14h.01" />
    </svg>
  )
}

function CalendarIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="4" width="18" height="18" rx="2" />
      <path d="M16 2v4M8 2v4M3 10h18" />
    </svg>
  )
}

function CopyIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
      <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
    </svg>
  )
}

function LayersIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polygon points="12 2 2 7 12 12 22 7 12 2" />
      <polyline points="2 17 12 22 22 17" />
      <polyline points="2 12 12 17 22 12" />
    </svg>
  )
}

function ChevronUpIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="m18 15-6-6-6 6" />
    </svg>
  )
}

function ChevronDownIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="m6 9 6 6 6-6" />
    </svg>
  )
}

function XIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 6 6 18" />
      <path d="m6 6 12 12" />
    </svg>
  )
}

export function ProcessoSei() {
  const processosReq = useApi(getProcessos, [])
  const processosSei = processosReq.data || []
  
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<Processo | null>(null)
  const [searched, setSearched] = useState(false)
  const [copied, setCopied] = useState(false)
  const [listOpen, setListOpen] = useState(true)
  const [anoEmpenho, setAnoEmpenho] = useState(2026)

  // Busca preditiva com debounce (300ms) sobre o campo de pesquisa
  const [debounced, setDebounced] = useState('')
  const [showSuggestions, setShowSuggestions] = useState(false)
  const boxRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const id = setTimeout(() => setDebounced(query), 300)
    return () => clearTimeout(id)
  }, [query])

  const suggestions = useMemo(() => {
    const digits = onlyDigits(debounced)
    const text = debounced.trim().toLocaleLowerCase('pt-BR')
    if (!digits && !text) return []
    return processosSei
      .filter((p) => {
        const byNumber = digits.length > 0 && onlyDigits(p.numero).includes(digits)
        const byText =
          text.length > 2 &&
          [p.fornecedor, p.objeto, p.orgao, p.unidade, p.politica]
            .join(' ')
            .toLocaleLowerCase('pt-BR')
            .includes(text)
        return byNumber || byText
      })
      .slice(0, 6)
  }, [debounced])
  const notasEmpenho = NOTAS_EMPENHO.filter((nota) => nota.ano === anoEmpenho)

  // Fecha o dropdown ao clicar fora
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setShowSuggestions(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const runSearch = (value: string) => {
    const digits = onlyDigits(value)
    const match =
      processosSei.find((p) => onlyDigits(p.numero) === digits) ??
      (suggestions.length > 0 ? suggestions[0] : null)
    setSelected(match)
    setSearched(true)
    setShowSuggestions(false)
    if (match) setQuery(match.numero)
  }

  const pickSuggestion = (p: Processo) => {
    setQuery(p.numero)
    setSelected(p)
    setSearched(true)
    setShowSuggestions(false)
  }

  const handleCopy = () => {
    navigator.clipboard.writeText(selected?.numero ?? query)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const handleClear = () => {
    setQuery('')
    setSelected(null)
    setSearched(false)
    setShowSuggestions(false)
  }

  return (
    <div className="flex w-full flex-col gap-5 px-4 py-6 sm:px-6 lg:px-8">
      {/* Search Bar / Header Card */}
      <Card className="p-4 sm:p-5">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="font-bold text-slate-800 text-sm sm:text-base tracking-wide uppercase whitespace-nowrap">
              CONSULTA DE PROCESSOS SEI
            </h2>
            <span className="rounded-full bg-purple-100 text-purple-700 text-xs px-3 py-1 font-medium whitespace-nowrap">
              896 processos catalogados
            </span>
          </div>

          <form
            className="flex items-center w-full md:w-auto"
            onSubmit={(e) => {
              e.preventDefault()
              if (query.trim()) runSearch(query)
            }}
          >
            <div ref={boxRef} className="relative w-full md:w-[380px]">
              <div className="relative flex items-center w-full rounded-full border border-slate-200 bg-slate-50/80 p-1 pl-3.5 focus-within:border-purple-500 focus-within:bg-white focus-within:ring-2 focus-within:ring-purple-100 transition shadow-2xs">
                <Search className="pointer-events-none size-4 text-slate-500 shrink-0 mr-2" />
                <input
                  value={query}
                  onChange={(e) => {
                    setQuery(formatSei(e.target.value))
                    setShowSuggestions(true)
                  }}
                  onFocus={() => setShowSuggestions(true)}
                  inputMode="numeric"
                  aria-label="Número do processo SEI"
                  aria-autocomplete="list"
                  aria-expanded={showSuggestions && suggestions.length > 0}
                  placeholder="Ex: 6074.2026/0004731-7"
                  className="w-full bg-transparent font-mono text-sm text-slate-800 outline-none placeholder:font-sans placeholder:text-slate-500"
                />
                {query && (
                  <button
                    type="button"
                    onClick={handleClear}
                    className="flex items-center text-xs text-slate-500 hover:text-slate-700 p-1 mr-1 cursor-pointer transition shrink-0"
                    title="Limpar"
                  >
                    <XIcon className="size-3.5" />
                  </button>
                )}
                <button
                  type="submit"
                  className="rounded-full bg-purple-600 hover:bg-purple-700 text-white text-xs font-semibold px-4 py-1.5 transition cursor-pointer shrink-0"
                >
                  Buscar
                </button>
              </div>

              {showSuggestions && suggestions.length > 0 && (
                <ul
                  role="listbox"
                  className="absolute left-0 right-0 top-full z-50 mt-2 max-h-80 overflow-auto rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xl"
                >
                  <li className="px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                    Correspondências ({suggestions.length})
                  </li>
                  {suggestions.map((p) => (
                    <li key={p.numero} role="option" aria-selected={selected?.numero === p.numero}>
                      <button
                        type="button"
                        onClick={() => pickSuggestion(p)}
                        className="flex w-full flex-col gap-0.5 rounded-xl px-3 py-2 text-left transition hover:bg-purple-50"
                      >
                        <span className="flex items-center justify-between gap-2">
                          <span className="font-mono text-sm font-bold text-slate-900">{p.numero}</span>
                          <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-600">
                            {p.orgao}
                          </span>
                        </span>
                        <span className="truncate text-xs text-slate-500">{p.objeto}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </form>
        </div>
      </Card>

      {!selected && !searched && (
        <Card className="p-10 text-center flex flex-col items-center justify-center gap-3 text-slate-500">
          <div className="flex size-14 items-center justify-center rounded-2xl bg-purple-50 text-purple-500">
            <Search className="size-6" />
          </div>
          <p className="text-sm font-semibold text-slate-700">Nenhum processo selecionado.</p>
          <p className="max-w-md text-xs text-slate-500">
            Digite o número do processo SEI no campo acima (ex:{' '}
            <button type="button" onClick={() => pickSuggestion(processosSei[0])} className="font-mono text-purple-600 underline cursor-pointer hover:text-purple-800">6074.2026/0004731-7</button>
            ) — sugestões aparecem enquanto você digita.
          </p>
        </Card>
      )}

      {!selected && searched && (
        <Card className="p-10 text-center flex flex-col items-center justify-center gap-3 text-slate-500">
          <div className="flex size-14 items-center justify-center rounded-2xl bg-amber-50 text-amber-500">
            <FileTextIcon className="size-6" />
          </div>
          <p className="text-sm font-semibold text-slate-700">
            Nenhum processo encontrado para <span className="font-mono text-slate-900">{query}</span>.
          </p>
          <p className="max-w-md text-xs text-slate-500">
            Verifique o número digitado ou tente outro termo. Você pode buscar por número, fornecedor, órgão ou objeto.
          </p>
          <button
            type="button"
            onClick={handleClear}
            className="mt-1 rounded-full border border-slate-200 px-4 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50"
          >
            Limpar busca
          </button>
        </Card>
      )}

      {selected && (
        <Card className="p-5 sm:p-7 flex flex-col gap-6">
          {/* Header Process Info */}
          <div className="flex flex-col gap-3 pb-2 border-b border-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 sm:gap-3">
                <span className="text-xs font-bold uppercase tracking-wider text-indigo-900">
                  PROCESSO SEI
                </span>
                <span className="font-mono text-lg sm:text-xl font-bold text-slate-900">
                  {selected.numero}
                </span>
                <button
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-xs font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition cursor-pointer"
                >
                  <CopyIcon className="size-3.5 text-slate-500" />
                  {copied ? 'Copiado!' : 'Copiar'}
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-purple-100/80 text-purple-700 text-xs font-semibold px-3 py-1">
                  1 nota(s) de empenho
                </span>
                <span className="rounded-full bg-slate-100 text-slate-600 text-xs font-medium px-3 py-1">
                  Sem contrato formal cadastrado
                </span>
              </div>
            </div>

            <p className="text-xs text-slate-500 font-medium">
              <span className="font-bold text-slate-800">{selected.orgao}</span>
              <span className="mx-2 text-slate-300">•</span>
              Unidade / Coordenadoria: <span className="font-bold text-slate-800">{selected.unidade}</span>
            </p>
          </div>

          {/* Cards Grid: Fornecedor, Vigência, Objeto */}
          <div className="grid gap-4 md:grid-cols-2">
            {/* Card 1: Fornecedor / Credor */}
            <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-indigo-900/80">
                <span>FORNECEDOR / CREDOR</span>
              </div>
              <p className="mt-2 text-sm sm:text-base font-bold text-slate-900">
                {selected.fornecedor}
              </p>
            </div>

            {/* Card 2: Vigência & Gestão do Contrato */}
            <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-indigo-900/80">
                <span>VIGÊNCIA & GESTÃO DO CONTRATO</span>
              </div>
              <p className="mt-2 text-xs sm:text-sm text-slate-600 leading-relaxed">
                Despesa executada diretamente por nota de empenho sem termo contratual formal cadastrado no sistema.
              </p>
            </div>

            {/* Card 3: Objeto do Processo */}
            <div className="md:col-span-2 rounded-xl border border-amber-200/80 bg-amber-50/10 p-4">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-indigo-900/80">
                <span>OBJETO DO PROCESSO</span>
              </div>
              <p className="mt-2 text-sm sm:text-base font-bold text-slate-900">
                {selected.objeto}
              </p>
            </div>
          </div>

          {/* Tags / Metadata Row */}
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-slate-600">
            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-500">Projetos / Atividades:</span>
              <span className="rounded-full bg-slate-100 border border-slate-200/80 px-2.5 py-0.5 font-semibold text-slate-700">
                CPM - Políticas
              </span>
            </div>

            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-500">Elementos de Despesa:</span>
              <span className="rounded-full bg-slate-100 border border-slate-200/80 px-2.5 py-0.5 font-semibold text-slate-700">
                <span className="font-mono font-bold">33503900</span> Contratação PJ sem Fins Lucrativos
              </span>
            </div>

            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-500">Políticas Públicas:</span>
              <span className="rounded-full bg-slate-100 border border-slate-200/80 px-2.5 py-0.5 font-semibold text-slate-700">
                {selected.politica}
              </span>
            </div>
          </div>

          {/* Execução Financeira Consolidada do Processo */}
          <div className="rounded-xl border border-slate-200/80 bg-slate-50/30 p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                EXECUÇÃO FINANCEIRA CONSOLIDADA DO PROCESSO
              </h3>
              <span className="text-xs sm:text-sm font-bold text-slate-900">
                51,8% pago
              </span>
            </div>

            {/* 7 KPI Tiles */}
            <div className="mt-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 sm:gap-3">
                {/* Tile 1: Valor do Contrato */}
                <div className="rounded-xl border border-slate-200/80 bg-white p-2.5 sm:p-3 shadow-2xs">
                  <p className="text-[11px] sm:text-xs font-medium text-slate-500 truncate">Valor do Contrato</p>
                  <p className="mt-1 font-mono text-sm sm:text-base font-bold text-slate-900 truncate tabular-nums">
                    R$ 350.000,00
                  </p>
                  <p className="mt-1 text-[10px] sm:text-[11px] text-slate-500 truncate">Valor global</p>
                </div>

                {/* Tile 2: Total Empenhado */}
                <div className="rounded-xl border border-slate-200/80 bg-white p-2.5 sm:p-3 shadow-2xs">
                  <p className="text-[11px] sm:text-xs font-medium text-slate-500 truncate">Total Empenhado</p>
                  <p className="mt-1 font-mono text-sm sm:text-base font-bold text-slate-900 truncate tabular-nums">
                    R$ 280.000,00
                  </p>
                  <p className="mt-1 text-[10px] sm:text-[11px] text-slate-500 truncate">80,0% do contrato</p>
                </div>

                {/* Tile 3: Total Liquidado */}
                <div className="rounded-xl border border-slate-200/80 bg-white p-2.5 sm:p-3 shadow-2xs">
                  <p className="text-[11px] sm:text-xs font-medium text-slate-500 truncate">Total Liquidado</p>
                  <p className="mt-1 font-mono text-sm sm:text-base font-bold text-slate-900 truncate tabular-nums">
                    R$ 175.000,00
                  </p>
                  <p className="mt-1 text-[10px] sm:text-[11px] text-slate-500 truncate">62,5% empenhado</p>
                </div>

                {/* Tile 4: Parcialmente Anulado */}
                <div className="rounded-xl border border-amber-300 bg-amber-50/20 p-2.5 sm:p-3 shadow-2xs">
                  <p className="text-[11px] sm:text-xs font-semibold text-amber-600 truncate">Parcial. Anulado</p>
                  <p className="mt-1 font-mono text-sm sm:text-base font-bold text-amber-600 truncate tabular-nums">
                    R$ 10.000,00
                  </p>
                  <p className="mt-1 text-[10px] sm:text-[11px] text-slate-500 truncate">3,5% anulado</p>
                </div>

                {/* Tile 5: Total Pago */}
                <div className="rounded-xl border border-slate-200/80 bg-white p-2.5 sm:p-3 shadow-2xs">
                  <p className="text-[11px] sm:text-xs font-medium text-rose-600 truncate">Total Pago</p>
                  <p className="mt-1 font-mono text-sm sm:text-base font-bold text-rose-600 truncate tabular-nums">
                    R$ 145.000,00
                  </p>
                  <p className="mt-1 text-[10px] sm:text-[11px] text-slate-500 truncate">51,8% empenhado</p>
                </div>

                {/* Tile 6: Pressão */}
                <div className="rounded-xl border border-slate-200/80 bg-white p-2.5 sm:p-3 shadow-2xs">
                  <p className="text-[11px] sm:text-xs font-medium text-slate-600 truncate">Pressão</p>
                  <p className="mt-1 font-mono text-sm sm:text-base font-bold text-slate-900 truncate tabular-nums">
                    R$ 70.000,00
                  </p>
                  <p className="mt-1 text-[10px] sm:text-[11px] text-slate-500 truncate">Contrato - Emp.</p>
                </div>

                {/* Tile 7: Saldo a Pagar */}
                <div className="col-span-2 sm:col-span-1 rounded-xl border border-slate-200/80 bg-white p-2.5 sm:p-3 shadow-2xs">
                  <p className="text-[11px] sm:text-xs font-medium text-slate-600 truncate">Saldo a Pagar</p>
                  <p className="mt-1 font-mono text-sm sm:text-base font-bold text-slate-900 truncate tabular-nums">
                    R$ 135.000,00
                  </p>
                  <p className="mt-1 text-[10px] sm:text-[11px] text-slate-500 truncate">Restante a pagar</p>
                </div>
              </div>
            </div>

            {/* Progress Bar */}
            <div className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-slate-200/80">
              <div className="h-full bg-emerald-500 rounded-full transition-all duration-500" style={{ width: '51.8%' }} />
            </div>
          </div>

          {/* Notas de Empenho Vinculadas a este Processo Table */}
          <div className="pt-2">
            <div className="flex flex-col gap-3 border-b border-slate-100 pb-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-2 text-sm font-bold text-slate-800">
                <span>Notas de Empenho Vinculadas a este Processo ({notasEmpenho.length})</span>
                <span className="rounded-full border border-purple-200 bg-purple-50 px-2.5 py-1 font-mono text-[10px] font-bold text-purple-700">{resolveEmpenhoPartition(anoEmpenho)}</span>
              </div>
              <div className="flex items-center gap-3"><label className="flex items-center gap-2 text-xs font-semibold text-slate-600">Ano do empenho<select value={anoEmpenho} onChange={(event) => setAnoEmpenho(Number(event.target.value))} className="rounded-md border border-slate-200 bg-white px-2 py-1.5 font-mono text-xs text-slate-800 outline-none focus:border-purple-500 focus:ring-2 focus:ring-purple-100"><option value={2026}>2026</option><option value={2025}>2025</option><option value={2024}>2024</option><option value={2023}>2023</option><option value={2022}>2022</option><option value={2021}>2021</option></select></label><button
                  onClick={() => setListOpen(!listOpen)}
                  className="flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800 cursor-pointer transition"
                >
                  {listOpen ? 'Recolher lista' : 'Expandir lista'}
                  {listOpen ? <ChevronUpIcon className="size-3.5" /> : <ChevronDownIcon className="size-3.5" />}
                </button></div>
            </div>

            {listOpen && (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[1480px] text-left text-xs sm:text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-slate-500 font-medium">
                      <th className="py-2.5 px-3">Empenho</th>
                      <th className="py-2.5 px-3">Data</th>
                      <th className="py-2.5 px-3">Projeto/Atividade</th>
                      <th className="py-2.5 px-3">Elemento</th>
                      <th className="py-2.5 px-3">Nº reserva</th>
                      <th className="py-2.5 px-3 text-right">Total empenhado</th>
                      <th className="py-2.5 px-3 text-right">Anulado empenho</th>
                      <th className="py-2.5 px-3 text-right">Liquidado</th>
                      <th className="py-2.5 px-3 text-right">Pago</th>
                      <th className="py-2.5 px-3 text-right">Liquidado restos</th>
                      <th className="py-2.5 px-3 text-right">Pago restos</th>
                      <th className="py-2.5 px-3 text-center">Situação</th>
                    </tr>
                  </thead>
                  <tbody>
                    {notasEmpenho.map((nota) => <tr key={nota.num} className="border-b border-slate-100/70 hover:bg-slate-50/50"><td className="py-3 px-3 font-bold text-slate-900 font-mono">{nota.num}</td><td className="py-3 px-3 text-slate-600 tabular-nums">{nota.data}</td><td className="py-3 px-3 text-slate-700">{nota.projeto}</td><td className="py-3 px-3 font-mono text-slate-600">{nota.elemento}</td><td className="py-3 px-3 font-mono text-[11px] text-slate-600">{nota.num_reserva}</td><td className="py-3 px-3 text-right font-mono font-bold text-slate-900 tabular-nums">{nota.val_total_empenhado}</td><td className="py-3 px-3 text-right font-mono text-amber-700 tabular-nums">{nota.val_anulado_empenho}</td><td className="py-3 px-3 text-right font-mono text-slate-600 tabular-nums">{nota.liquidado}</td><td className="py-3 px-3 text-right font-mono font-bold text-emerald-600 tabular-nums">{nota.pago}</td><td className="py-3 px-3 text-right font-mono text-slate-600 tabular-nums">{nota.val_liquidado_restos}</td><td className="py-3 px-3 text-right font-mono text-slate-600 tabular-nums">{nota.val_pago_restos}</td><td className="py-3 px-3 text-center text-slate-600">{nota.situacao}</td></tr>)}
                    {notasEmpenho.length === 0 && <tr><td colSpan={12} className="py-8 text-center text-sm text-slate-500">Não há empenhos na partição {resolveEmpenhoPartition(anoEmpenho)}.</td></tr>}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </Card>
      )}
    </div>
  )
}

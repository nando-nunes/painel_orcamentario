'use client'

import { useState } from 'react'
import { Card, ChevronDown, Search, StatusPill, cn } from '../lib/ui'
import { Donut, HBarChart } from '../components/charts'
import { getFornecedoresDashboard } from '../lib/api'
import { useApi } from '../hooks/useApi'
import { ProcessSlideOver } from '../lib/atoms'

/* Converte "R$ 1.234.567,89" em número para ordenação / proporções */
const parseBRL = (s: string) => Number(s.replace(/[^\d,]/g, '').replace(',', '.'))

/* Micro-visualização inline: proporção Empenhado vs Liquidado vs Pago ----- */
function ProportionBar({ empenhado, liquidado, pago }: { empenhado: string; liquidado: string; pago: string }) {
  const emp = parseBRL(empenhado)
  const liq = parseBRL(liquidado)
  const pag = parseBRL(pago)
  const base = emp || 1
  const pagoPct = Math.min(100, (pag / base) * 100)
  const liqPct = Math.max(0, Math.min(100, (liq / base) * 100) - pagoPct)
  const empPct = Math.max(0, 100 - pagoPct - liqPct)
  return (
    <div className="mt-3">
      <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-slate-100" title={`Pago ${pagoPct.toFixed(0)}% · Liquidado ${(pagoPct + liqPct).toFixed(0)}% do empenhado`}>
        <span className="h-full bg-emerald-500" style={{ width: `${pagoPct}%` }} />
        <span className="h-full bg-blue-400" style={{ width: `${liqPct}%` }} />
        <span className="h-full bg-slate-300" style={{ width: `${empPct}%` }} />
      </div>
      <div className="mt-1.5 flex items-center gap-3 text-[9px] font-semibold uppercase tracking-wide text-slate-500">
        <span className="flex items-center gap-1"><span className="size-2 rounded-full bg-emerald-500" />Pago {pagoPct.toFixed(0)}%</span>
        <span className="flex items-center gap-1"><span className="size-2 rounded-full bg-blue-400" />Liq {(pagoPct + liqPct).toFixed(0)}%</span>
      </div>
    </div>
  )
}

type ExpenseTag = {
  codigo: string
  label: string
  count: number
}

const EXPENSE_TAGS: ExpenseTag[] = [
  { codigo: '33503900', label: 'MROSC / Termos Colaboração', count: 191 },
  { codigo: '33903900', label: 'PJ • Serv. Terceiros', count: 286 },
  { codigo: '33903200', label: 'Cestas Básicas', count: 2 },
  { codigo: '31901100', label: 'Vencimentos e Vantagens...', count: 2 },
  { codigo: '33904800', label: 'Outros Auxílios Finance...', count: 3 },
  { codigo: '33904600', label: 'Auxílio-Alimentação', count: 2 },
  { codigo: '33903700', label: 'Locação Mão de Obra', count: 3 },
  { codigo: '33904000', label: 'Serviços de Tecnologia ...', count: 6 },
  { codigo: '33904700', label: 'Obrigações Tributárias', count: 13 },
  { codigo: '33903600', label: 'PF • Serv. Pessoa Física', count: 66 },
  { codigo: '33909300', label: 'Indenizações e Restituições', count: 2 },
  { codigo: '33913900', label: 'Transferência entre Órg...', count: 1 },
  { codigo: '33903000', label: 'Material de Consumo', count: 26 },
  { codigo: '33904900', label: 'Auxílio-Transporte', count: 1 },
  { codigo: '33903300', label: 'Passagens e despesas co...', count: 4 },
  { codigo: '33901400', label: 'Diárias Civil', count: 16 },
  { codigo: '33903100', label: 'Premiações Culturais, A...', count: 14 },
  { codigo: '44905200', label: 'Equipamentos / Permanente', count: 3 },
  { codigo: '33909200', label: 'Despesas de Exercícios ...', count: 2 },
  { codigo: '33804100', label: 'Taxa Rainbow', count: 1 },
  { codigo: '31909400', label: 'Indenizações e Restitui...', count: 1 },
]

const ORGAOS_DONUT = [
  { label: 'FAASP (Fundo de Assistência)', value: 46.52, display: 'R$ 46,52M', pct: '66%', color: '#1e3a8a' },
  { label: 'SMDHC (Direitos Humanos)', value: 19.14, display: 'R$ 19,14M', pct: '27%', color: '#3b82f6' },
  { label: 'FUMCAD (Criança e Adol.)', value: 2.43, display: 'R$ 2,43M', pct: '4%', color: '#059669' },
  { label: 'FMID (Idoso)', value: 1.80, display: 'R$ 1,80M', pct: '3%', color: '#f59e0b' },
]

const ORGAOS_BAR = [
  { label: 'FAASP', value: 46.52, display: 'R$ 46,52M' },
  { label: 'SMDHC', value: 19.14, display: 'R$ 19,14M' },
  { label: 'FUMCAD', value: 2.43, display: 'R$ 2,43M' },
  { label: 'FMID', value: 1.80, display: 'R$ 1,80M' },
]

const CONTRATOS_DATA = [
  {
    n: 'TCL/073/2023/SMDHC/SESANA',
    sei: '6074.2023/0011657-7',
    orgao: 'FAASP / SMDHC',
    objeto: 'Termo de Colaboração - Programa de Segurança Alimentar e Nutricional',
    valor: 'R$ 46.522.205,12',
    vig: '31/12/2026',
    dias: 99,
    status: 'Vigente',
    tone: 'green' as const,
  },
  {
    n: 'TCL/019/2024/SMDHC/CPM',
    sei: '6074.2024/0008553-3',
    orgao: 'SMDHC / CPM',
    objeto: 'Termo de Colaboração - Gestão de Serviços da Casa da Mulher Brasileira',
    valor: 'R$ 7.443.715,32',
    vig: '15/11/2026',
    dias: 53,
    status: 'Vigente',
    tone: 'amber' as const,
  },
  {
    n: 'TCL/012/2024/SMDHC/CPPSR',
    sei: '6074.2024/0008352-0',
    orgao: 'SMDHC / CPJ',
    objeto: 'Termo de Colaboração - Projeto Especial "Meu Trampo é Empreender"',
    valor: 'R$ 5.584.580,51',
    vig: '18/10/2026',
    dias: 25,
    status: 'Vigente',
    tone: 'amber' as const,
  },
  {
    n: 'TCL/013/2023/SMDHC/CPPSR',
    sei: '6074.2022/0000988-4',
    orgao: 'FUMCAD',
    objeto: 'Projeto Assistência e Acolhimento Pediatrico Especializado',
    valor: 'R$ 2.430.000,00',
    vig: '10/09/2026',
    dias: -13,
    status: 'Em Andamento',
    tone: 'amber' as const,
  },
  {
    n: 'TCL/008/2022/SMDHC/FMID',
    sei: '6074.2022/0000412-1',
    orgao: 'FMID',
    objeto: 'Ações de Apoio e Convivência para a Pessoa Idosa',
    valor: 'R$ 1.800.000,00',
    vig: '31/12/2024',
    dias: 0,
    status: 'Concluído',
    tone: 'blue' as const,
  },
]

function getUrgencyBadge(dias: number, status?: string) {
  if (status === 'Concluído' || status === 'Finalizado' || status === 'Encerrado') {
    return {
      label: 'Finalizado',
      className: 'bg-slate-100 text-slate-600 border border-slate-300 font-bold',
    }
  }
  if (dias <= 0) {
    return {
      label: dias === 0 ? 'Vence hoje (0d)' : `Vencido há ${Math.abs(dias)}d`,
      className: 'bg-black text-white font-bold',
    }
  }
  if (dias <= 30) {
    return {
      label: `Faltam ${dias} dias`,
      className: 'bg-red-100 text-red-800 border border-red-300 font-bold',
    }
  }
  if (dias <= 60) {
    return {
      label: `Faltam ${dias} dias`,
      className: 'bg-amber-100 text-amber-900 border border-amber-300 font-bold',
    }
  }
  return {
    label: `Faltam ${dias} dias`,
    className: 'bg-emerald-100 text-emerald-800 border border-emerald-300 font-bold',
  }
}

type CredorVersion = {
  versao: number
  num_cpf_cnpj: string
  valido_de: string
  valido_ate: string | null
  versao_ativa: boolean
  hash_atributos: string
  razao_social: string
  nome_fantasia: string
  tipo: string
}

function versionsForSupplier(supplier: (typeof fornecedoresDashboard)[number]): CredorVersion[] {
  const base = supplier.nome
  return [
    { versao: 1, num_cpf_cnpj: supplier.cnpj, valido_de: '01/01/2023', valido_ate: '31/12/2024', versao_ativa: false, hash_atributos: 'a31d9f2', razao_social: base.replace(' E SAUDE', ''), nome_fantasia: 'Instituto Nacional de Tecnologia', tipo: 'Pessoa Jurídica' },
    { versao: 2, num_cpf_cnpj: supplier.cnpj, valido_de: '01/01/2025', valido_ate: '30/06/2026', versao_ativa: false, hash_atributos: 'b84e6c1', razao_social: base, nome_fantasia: 'Instituto Nacional de Tecnologia', tipo: 'Pessoa Jurídica' },
    { versao: 3, num_cpf_cnpj: supplier.cnpj, valido_de: '01/07/2026', valido_ate: null, versao_ativa: true, hash_atributos: 'b84e6c1', razao_social: base, nome_fantasia: 'Instituto Nacional de Tecnologia', tipo: 'Pessoa Jurídica' },
  ]
}

export function Fornecedores() {
  const fornecedoresReq = useApi(getFornecedoresDashboard, [])
  const fornecedoresDashboard = fornecedoresReq.data || []
  
  const [selectedSupplierIds, setSelectedSupplierIds] = useState<number[]>([])
  const [activeTags, setActiveTags] = useState<string[]>([])
  const [onlyPaid, setOnlyPaid] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [showSupplierDropdown, setShowSupplierDropdown] = useState(false)
  const [sort, setSort] = useState<{ key: 'valor' | 'dias'; dir: 'asc' | 'desc' } | null>(null)
  const [diffVersion, setDiffVersion] = useState<{ previous: CredorVersion; current: CredorVersion } | null>(null)

  const sortedContratos = [...CONTRATOS_DATA].sort((a, b) => {
    if (!sort) return 0
    const va = sort.key === 'valor' ? parseBRL(a.valor) : a.dias
    const vb = sort.key === 'valor' ? parseBRL(b.valor) : b.dias
    return sort.dir === 'asc' ? va - vb : vb - va
  })

  const toggleSort = (key: 'valor' | 'dias') =>
    setSort((prev) =>
      prev?.key === key ? { key, dir: prev.dir === 'asc' ? 'desc' : 'asc' } : { key, dir: 'desc' },
    )

  const sortArrow = (key: 'valor' | 'dias') => (sort?.key === key ? (sort.dir === 'asc' ? ' ↑' : ' ↓') : ' ↕')

  const activeSupplier = fornecedoresDashboard[selectedSupplierIds[0]]
  const supplierVersions = activeSupplier ? versionsForSupplier(activeSupplier) : []
  const selectedSuppliers = selectedSupplierIds.map((id) => fornecedoresDashboard[id]).filter(Boolean)
  const hasFilter = activeTags.length > 0 || onlyPaid || searchQuery.trim().length > 0
  const normalizedSearch = searchQuery.trim().toLocaleLowerCase('pt-BR')
  const filteredSuppliers = fornecedoresDashboard.filter((supplier) =>
    !normalizedSearch ||
    [supplier.nome, supplier.cnpj, supplier.orgao, supplier.tematica, supplier.objeto]
      .join(' ')
      .toLocaleLowerCase('pt-BR')
      .includes(normalizedSearch),
  )

  const toggleTag = (codigo: string) => {
    setSelectedSupplierIds([])
    if (activeTags.includes(codigo)) {
      setActiveTags(activeTags.filter((c) => c !== codigo))
    } else {
      const nextTags = [...activeTags, codigo]
      // Se selecionou todos os tipos disponíveis, volta para "Todos os tipos" (lista vazia)
      if (nextTags.length >= EXPENSE_TAGS.length) {
        setActiveTags([])
      } else {
        setActiveTags(nextTags)
      }
    }
  }

  const clearAllTags = () => {
    setActiveTags([])
    setSelectedSupplierIds([])
  }

  const chooseSupplier = (index: number, mode: 'select' | 'isolate') => {
    setSelectedSupplierIds((current) => {
      if (mode === 'isolate') return [index]
      return current.includes(index) ? current.filter((id) => id !== index) : [...current, index]
    })
  }

  return (
    <div className="flex w-full flex-col gap-5 pb-10">
      {/* Main Container */}
      <div className="flex w-full max-w-none flex-col gap-5 px-[clamp(1rem,3vw,4rem)]">
        {/* Breadcrumb */}
        <p className="pt-2.5 pr-0 pb-0 pl-0 text-[11px] font-bold uppercase tracking-wider text-slate-500">
          Auditoria <span className="text-slate-300">›</span>{' '}
          <span className="text-blue-600 font-extrabold">Fornecedores &amp; Credores da União</span>
        </p>

        {/* 2. CONSOLIDADO */}
        {selectedSuppliers.length === 0 && <Card className="p-6 border-l-4 border-l-blue-600 shadow-xs">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Panorama consolidado</p>
              <h1 className="mt-1 font-archivo text-xl sm:text-2xl font-black text-slate-900 leading-snug">
                Execução dos fornecedores
              </h1>
              <p className="mt-1 text-xs sm:text-sm font-medium text-slate-500">
                Valores globais de todos os fornecedores, sem recorte aplicado.
              </p>
            </div>
          </div>

          <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs hover:border-blue-300 transition-colors">
              <div className="flex items-center justify-between text-slate-500 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Empenhado</span>
              </div>
              <p className="text-lg sm:text-xl font-black text-slate-900 tabular-nums">
                R$ 109.565.500,95
              </p>
              <p className="text-[11px] font-medium text-slate-500 mt-1">Total alocado em empenhos</p>
            </div>

            <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs hover:border-blue-300 transition-colors">
              <div className="flex items-center justify-between text-slate-500 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Liquidado</span>
              </div>
              <p className="text-lg sm:text-xl font-black text-slate-900 tabular-nums">
                R$ 81.139.333,70
              </p>
              <p className="text-[11px] font-medium text-emerald-600 mt-1 font-semibold">74,5% do total empenhado</p>
            </div>

            <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs hover:border-blue-300 transition-colors">
              <div className="flex items-center justify-between text-slate-500 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Pago</span>
              </div>
              <p className="text-lg sm:text-xl font-black text-green-700 tabular-nums">
                R$ 74.624.133,70
              </p>
              <p className="text-[11px] font-medium text-slate-500 mt-1">100% da liquidação efetuada</p>
            </div>

            <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs hover:border-blue-300 transition-colors">
              <div className="flex items-center justify-between text-slate-500 mb-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Contratos / Empenhos</span>
              </div>
              <p className="text-lg sm:text-xl font-black text-slate-900 tabular-nums">
                46 Empenhos
              </p>
              <p className="text-[11px] font-medium text-slate-500 mt-1">18 contratos ativos · 9 históricos</p>
            </div>
          </div>
        </Card>}

        {/* 4. SEÇÃO DE FILTROS AVANÇADOS (Estilo Imagem 2) */}
        <Card className="p-5 shadow-2xs border border-slate-200/90">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-3 border-b border-slate-200/80">
            <div>
              <h3 className="text-xs sm:text-sm font-extrabold uppercase tracking-wide text-slate-800">
                FILTROS AVANÇADOS: TIPO DE DESPESA (ELEMENTO)
              </h3>
              <div className="flex items-center gap-1.5 flex-wrap mt-1">
                <span className="text-[11px] font-semibold text-slate-500">Status:</span>
                {activeTags.length === 0 ? (
                  <span className="font-mono text-xs font-bold text-blue-700 bg-blue-50 px-2 py-0.5 rounded border border-blue-200">
                    Todos os tipos (964)
                  </span>
                ) : (
                  <div className="flex items-center gap-1 flex-wrap">
                    <span className="text-[11px] font-bold text-blue-600 bg-blue-50 px-1.5 py-0.5 rounded border border-blue-200">
                      {activeTags.length} selecionado{activeTags.length > 1 ? 's' : ''}
                    </span>
                    {activeTags.map((code) => (
                      <span
                        key={code}
                        className="font-mono text-[10px] font-bold text-blue-900 bg-blue-100 px-1.5 py-0.5 rounded flex items-center gap-1"
                      >
                        {code}
                        <button
                          onClick={() => toggleTag(code)}
                          className="hover:text-red-600 text-[10px] font-bold"
                          title="Remover"
                        >
                          ×
                        </button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs">
              <label className="flex items-center gap-2 text-slate-700 font-medium cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={onlyPaid}
                  onChange={(e) => setOnlyPaid(e.target.checked)}
                  className="rounded text-blue-600 focus:ring-blue-500 size-4 border-slate-300"
                />
                <span>Apenas empresas pagas nesta classificação (pago &gt; 0)</span>
              </label>

              {activeTags.length > 0 && (
                <button
                  onClick={clearAllTags}
                  className="text-slate-500 hover:text-red-600 font-semibold flex items-center gap-1 transition-colors"
                >
                  ✕ Limpar filtro de despesa
                </button>
              )}
            </div>
          </div>

          <div className="relative mt-4 max-w-3xl">
            <label htmlFor="supplier-search" className="mb-1.5 block text-[10px] font-bold uppercase tracking-[0.14em] text-slate-500">Pesquisa de fornecedor</label>
            <div className="relative flex items-center">
              <Search className="pointer-events-none absolute left-3.5 size-4 text-slate-500" />
              <input
                id="supplier-search"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Buscar por fornecedor, CNPJ, órgão ou temática..."
                className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2.5 pl-10 pr-10 text-sm text-slate-800 placeholder:text-slate-500 transition-colors hover:border-blue-200 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
              <button onClick={() => setShowSupplierDropdown((prev) => !prev)} className="absolute right-2 rounded p-1 text-slate-500 transition-colors hover:bg-blue-50 hover:text-blue-700" title="Selecionar fornecedor">
                <ChevronDown className={cn('size-4 transition-transform', showSupplierDropdown && 'rotate-180')} />
              </button>
            </div>
            {showSupplierDropdown && (
              <div className="absolute left-0 right-0 top-full z-50 mt-1.5 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-xl">
                <div className="border-b border-slate-100 bg-slate-50 p-2 text-[11px] font-semibold uppercase text-slate-500">Selecionar fornecedor da lista</div>
                <ul>
                  {fornecedoresDashboard.map((supplier, index) => (
                    <li key={supplier.nome}>
                      <button onClick={() => { setSelectedSupplierIds([index]); setShowSupplierDropdown(false) }} className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left text-xs transition-colors hover:bg-blue-50">
                        <span className="font-medium text-slate-700">{supplier.nome}</span><span className="shrink-0 font-mono text-slate-500">{supplier.cnpj}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Tags Grid */}
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              onClick={clearAllTags}
              className={cn(
                'px-3 py-1.5 rounded-full text-xs font-semibold transition-all select-none',
                activeTags.length === 0
                  ? 'bg-blue-600 text-white shadow-xs'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200',
              )}
            >
              Todos os tipos <span className="ml-1 opacity-70">(964)</span>
            </button>

            {EXPENSE_TAGS.map((tag) => {
              const isSelected = activeTags.includes(tag.codigo)
              return (
                <button
                  key={tag.codigo}
                  onClick={() => toggleTag(tag.codigo)}
                  className={cn(
                    'px-3 py-1.5 rounded-full text-xs font-medium transition-all select-none border flex items-center gap-1.5 cursor-pointer',
                    isSelected
                      ? 'bg-blue-600 text-white border-blue-600 font-bold shadow-xs'
                      : 'bg-slate-50/90 text-slate-700 border-slate-200/80 hover:bg-blue-50 hover:border-blue-300 hover:text-blue-900',
                  )}
                >
                  <span className="font-mono font-bold text-[11px]">{tag.codigo}</span>
                  <span>•</span>
                  <span>{tag.label}</span>
                  <span
                    className={cn(
                      'ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] font-mono font-bold',
                      isSelected ? 'bg-blue-800 text-white' : 'bg-slate-200/80 text-slate-600',
                    )}
                  >
                    {tag.count}
                  </span>
                </button>
              )
            })}
          </div>
        </Card>

        {hasFilter && (
          <section aria-label="Fornecedores encontrados" className="space-y-3">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Resultado do recorte</p>
                <h2 className="font-archivo text-lg font-bold text-slate-900">Fornecedores encontrados <span className="font-mono text-sm text-slate-500">{filteredSuppliers.length}</span></h2>
              </div>
              <p className="max-w-xs text-right text-xs text-slate-500">Use as ações em cada card para acumular fornecedores ou analisar apenas um.</p>
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              {filteredSuppliers.map((supplier) => {
                const index = fornecedoresDashboard.indexOf(supplier)
                const selected = selectedSupplierIds.includes(index)
                return (
                  <article key={supplier.cnpj + supplier.nome} className={cn('group min-h-52 rounded-xl bg-white p-5 transition-all hover:-translate-y-0.5 hover:shadow-md', selected ? 'ring-2 ring-blue-600 shadow-sm' : 'shadow-[0_1px_2px_rgba(15,23,42,0.06)]')}>
                    <div className="flex items-start justify-between gap-4">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-slate-600">{supplier.orgao}</span>
                      <span className={cn('size-5 rounded-full border-2 grid place-items-center text-[10px]', selected ? 'border-blue-600 bg-blue-600 text-white' : 'border-slate-300 text-transparent')}>{selected ? '✓' : '•'}</span>
                    </div>
                    <h3 className="mt-4 font-archivo text-base font-bold leading-snug text-slate-900">{supplier.nome}</h3>
                    <p className="mt-1 font-mono text-[11px] text-slate-500">{supplier.cnpj} · {supplier.empenhos} empenhos</p>
                    <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-slate-600">{supplier.objeto}</p>
                    <div className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-100 pt-3 font-mono text-[11px] tabular-nums">
                      <span><b className="block text-slate-500">EMP.</b><strong className="text-slate-800">{supplier.empenhado}</strong></span>
                      <span><b className="block text-slate-500">LIQ.</b><strong className="text-slate-800">{supplier.liquidado}</strong></span>
                      <span><b className="block text-slate-500">PAGO</b><strong className="text-emerald-700">{supplier.pago}</strong></span>
                    </div>
                    <ProportionBar empenhado={supplier.empenhado} liquidado={supplier.liquidado} pago={supplier.pago} />
                    <p className="mt-3 text-[10px] font-bold uppercase tracking-wide text-blue-700">{supplier.tematica} · PA {supplier.pa}</p>
                    <div className="mt-4 grid grid-cols-2 gap-2">
                      <button onClick={() => chooseSupplier(index, 'select')} className={cn('rounded-md px-3 py-2 text-xs font-bold transition-colors', selected ? 'bg-blue-700 text-white hover:bg-blue-800' : 'bg-blue-50 text-blue-700 hover:bg-blue-100')}>Selecionar</button>
                      <button onClick={() => chooseSupplier(index, 'isolate')} className="rounded-md border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 transition-colors hover:border-slate-400 hover:bg-slate-50">Isolar</button>
                    </div>
                  </article>
                )
              })}
            </div>
            {filteredSuppliers.length === 0 && <div className="py-10 text-center text-sm text-slate-500">Nenhum fornecedor encontrado para esta pesquisa.</div>}

            {selectedSuppliers.length > 0 && (
              <div className="mt-6 space-y-3 border-t border-slate-200 pt-6">
                <div className="flex items-center justify-between">
                  <div><p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Fornecedores em análise</p><h2 className="font-archivo text-lg font-bold text-slate-900">Detalhes selecionados</h2></div>
                  <span className="font-mono text-xs font-bold text-slate-500">{selectedSuppliers.length} registro{selectedSuppliers.length > 1 ? 's' : ''}</span>
                </div>
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {selectedSuppliers.map((supplier) => (
                    <Card key={supplier.nome} className="p-4 border-l-4 border-l-blue-600 shadow-xs">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <h3 className="font-archivo text-sm font-black leading-snug text-slate-900">{supplier.nome}</h3>
                          <p className="mt-2 text-xs font-semibold text-slate-600">{supplier.orgao}</p>
                        </div>
                        <span className="rounded-full bg-blue-50 px-2 py-1 text-[10px] font-bold text-blue-700">{supplier.pa}</span>
                      </div>
                      <p className="mt-3 border-t border-slate-100 pt-3 text-[10px] font-bold uppercase tracking-wide text-blue-700">Temática · {supplier.tematica}</p>
                    </Card>
                  ))}
                </div>
              </div>
            )}
          </section>
        )}

        {activeSupplier && <Card className="overflow-hidden border border-slate-200/90 shadow-2xs">
          <div className="flex flex-col gap-3 border-b border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-blue-700">Cadastro do credor</p>
              <h3 className="mt-1 font-archivo text-base font-bold text-slate-900">Histórico de versões</h3>
              <p className="mt-1 text-xs text-slate-500">{activeSupplier.cnpj} · versões vinculadas ao mesmo CPF/CNPJ</p>
            </div>
            <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-800">Versão ativa</span>
          </div>
          <ol className="px-5 py-5">
            {supplierVersions.map((version, index) => {
              const previous = supplierVersions[index - 1]
              const changed = Boolean(previous && previous.hash_atributos !== version.hash_atributos)
              const isLast = index === supplierVersions.length - 1
              return <li key={version.versao} className="relative flex gap-3 pb-5 last:pb-0">
                {!isLast && <span className="absolute left-[7px] top-4 h-full w-0.5 bg-slate-200" aria-hidden="true" />}
                <span className={cn('relative z-10 mt-0.5 size-4 shrink-0 rounded-full border-2', version.versao_ativa ? 'border-emerald-500 bg-emerald-500' : 'border-slate-300 bg-white')} />
                <div className="flex min-w-0 flex-1 flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                  <div><div className="flex flex-wrap items-center gap-2"><p className="text-sm font-semibold text-slate-900">Versão {version.versao}</p><span className={cn('rounded-full px-2 py-0.5 text-[10px] font-bold', version.versao_ativa ? 'bg-emerald-50 text-emerald-800' : 'bg-slate-100 text-slate-600')}>{version.versao_ativa ? 'Versão ativa' : 'Histórica'}</span></div><p className="mt-1 text-xs tabular-nums text-slate-500">{version.valido_de} → {version.valido_ate ?? 'vigente'}</p><p className="mt-1 text-xs text-slate-600">{version.razao_social}</p></div>
                  {changed && previous && <button type="button" onClick={() => setDiffVersion({ previous, current: version })} className="shrink-0 rounded-md border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-bold text-blue-700 transition-colors hover:border-blue-300 hover:bg-blue-100">Ver diferenças</button>}
                </div>
              </li>
            })}
          </ol>
        </Card>}

        {/* 5. GRÁFICOS (Estilo Imagem 2) */}
        {activeSupplier && <div className="grid gap-5 lg:grid-cols-2">
          {/* Coluna 1: Distribuição por Órgão Executante */}
          <Card className="p-5 shadow-2xs border border-slate-200/80">
            <div className="flex items-center justify-between mb-2">
              <div>
                <h3 className="font-archivo text-base font-bold text-slate-900">
                  Distribuição por Órgão Executante
                </h3>
                <p className="text-xs text-slate-500">
                  Divisão proporcional dos recursos repassados por secretaria / fundo
                </p>
              </div>
              <span className="text-[11px] font-semibold bg-slate-100 text-slate-600 px-2.5 py-1 rounded-md">
                2023 - 2026
              </span>
            </div>

            <div className="mt-4 flex flex-col sm:flex-row items-center gap-6">
              <Donut
                data={ORGAOS_DONUT.map((m) => ({ label: m.label, value: m.value, color: m.color }))}
                centerTop="R$ 69,8M"
                centerBottom="Total Alocado"
              />
              <ul className="flex-1 space-y-2.5 w-full">
                {ORGAOS_DONUT.map((m) => (
                  <li key={m.label} className="flex items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="size-3 rounded-xs shrink-0" style={{ background: m.color }} />
                      <span className="text-slate-800 font-medium truncate">{m.label}</span>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-slate-500 font-mono">{m.display}</span>
                      <span className="w-9 text-right font-bold text-slate-900 font-mono bg-slate-100 px-1.5 py-0.5 rounded text-[11px]">
                        {m.pct}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </Card>

          {/* Coluna 2: Empenhos por Órgão Executante (Valores R$) */}
          <Card className="p-5 shadow-2xs border border-slate-200/80">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="font-archivo text-base font-bold text-slate-900">
                  Empenhos por Órgão Executante (Valores R$)
                </h3>
                <p className="text-xs text-slate-500">
                  Valores absolutos empenhados por unidade orçamentária
                </p>
              </div>
              <span className="text-[11px] font-semibold bg-blue-50 text-blue-700 px-2.5 py-1 rounded-md border border-blue-200">
                FAASP Líder
              </span>
            </div>
            <HBarChart data={ORGAOS_BAR} />
          </Card>
        </div>}

        {/* 7. TABELA DE CONTRATOS (Estilo Imagem 2) */}
        {activeSupplier && <Card className="overflow-hidden border border-slate-200/90 shadow-2xs">
          <div className="bg-slate-900 text-white px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h3 className="font-archivo text-base font-bold text-white">
                Contratos Ativos e Históricos
              </h3>
              <p className="text-xs text-slate-300">
                Detalhamento completo de todos os instrumentos vigentes e encerrados com o credor
              </p>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium bg-slate-800 text-slate-300 px-3 py-1 rounded-lg border border-slate-700">
                Total: 5 Registros
              </span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left border-collapse">
              <thead>
                <tr className="bg-slate-100/80 text-[11px] font-bold uppercase tracking-wider text-slate-600 border-b border-slate-200">
                  <th className="py-3 pl-5 pr-3">Nº Contrato / SEI</th>
                  <th className="px-3 py-3">Órgão</th>
                  <th className="px-3 py-3">Objeto do Contrato</th>
                  <th className="px-3 py-3 text-right">
                    <button onClick={() => toggleSort('valor')} className="font-bold uppercase tracking-wider hover:text-blue-700 cursor-pointer">
                      Valor Global<span className="text-slate-500">{sortArrow('valor')}</span>
                    </button>
                  </th>
                  <th className="px-3 py-3">
                    <button onClick={() => toggleSort('dias')} className="font-bold uppercase tracking-wider hover:text-blue-700 cursor-pointer">
                      Vigência &amp; Urgência<span className="text-slate-500">{sortArrow('dias')}</span>
                    </button>
                  </th>
                  <th className="px-3 py-3 text-center">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200/80">
                {sortedContratos.map((c, i) => {
                  const badge = getUrgencyBadge(c.dias, c.status)
                  return (
                    <tr key={i} className="hover:bg-slate-50/80 transition-colors text-xs">
                      <td className="py-3.5 pl-5 pr-3">
                        <p className="font-bold text-slate-900 font-mono">{c.n}</p>
                        <p className="text-[10px] text-slate-500 font-mono">SEI: {c.sei}</p>
                      </td>
                      <td className="px-3 py-3.5 font-semibold text-slate-700">
                        <span className="bg-slate-100 text-slate-800 px-2 py-0.5 rounded text-[11px]">
                          {c.orgao}
                        </span>
                      </td>
                      <td className="px-3 py-3.5 text-slate-600 max-w-xs font-medium">
                        {c.objeto}
                      </td>
                      <td className="px-3 py-3.5 text-right font-bold text-slate-900 font-mono text-sm tabular-nums">
                        {c.valor}
                      </td>
                      <td className="px-3 py-3.5 text-slate-600 font-mono text-[11px]">
                        <p className="font-bold text-slate-900">{c.vig}</p>
                        <span
                          className={cn(
                            'inline-block mt-1 px-2 py-0.5 rounded text-[10px] whitespace-nowrap',
                            badge.className,
                          )}
                        >
                          {badge.label}
                        </span>
                      </td>
                      <td className="px-3 py-3.5 text-center">
                        <StatusPill tone={c.tone}>{c.status}</StatusPill>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>}
        <ProcessSlideOver
          open={Boolean(diffVersion)}
          onClose={() => setDiffVersion(null)}
          processNumber={diffVersion ? `Diferenças · versão ${diffVersion.current.versao}` : ''}
          details={diffVersion ? <div className="space-y-5"><p className="text-sm text-ink-soft">Comparação de atributos entre versões consecutivas do credor.</p><div className="overflow-hidden rounded-lg border border-line"><table className="w-full text-left text-sm"><thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-3 py-2.5">Atributo</th><th className="px-3 py-2.5">Versão {diffVersion.previous.versao}</th><th className="px-3 py-2.5">Versão {diffVersion.current.versao}</th></tr></thead><tbody>{([{ label: 'Razão social', before: diffVersion.previous.razao_social, after: diffVersion.current.razao_social }, { label: 'Nome fantasia', before: diffVersion.previous.nome_fantasia, after: diffVersion.current.nome_fantasia }, { label: 'Tipo', before: diffVersion.previous.tipo, after: diffVersion.current.tipo }]).map((item) => <tr key={item.label} className="border-t border-line"><td className="px-3 py-3 font-semibold text-ink">{item.label}</td><td className="px-3 py-3 text-ink-soft">{item.before}</td><td className={cn('px-3 py-3 font-semibold', item.before === item.after ? 'text-ink-soft' : 'bg-amber-50 text-amber-900')}>{item.after}</td></tr>)}</tbody></table></div></div> : null}
          history={diffVersion ? <div className="space-y-2 text-sm text-ink-soft"><p>Versão anterior válida até {diffVersion.previous.valido_ate ?? 'vigente'}.</p><p>Nova versão válida desde {diffVersion.current.valido_de}.</p></div> : null}
        />
      </div>
    </div>
  )
}

'use client'

import { useState } from 'react'
import type { ControleCarga, ErroRegistroCarga, StgRawJson, VwStgJsonFazenda } from '@/data/schema'
import { getErrosCargaFiltrados, getStagingRawJson, getVwStgJsonFazenda, request } from '@/lib/api'
import { BaseCard as Card, Btn, ExpandableTableRow, ProcessSlideOver } from '@/lib/atoms'
import { JsonViewer } from '@/components/JsonViewer'
import { StatusPill, cn } from '@/lib/ui'
import { useApi } from '@/hooks/useApi'
import { useCargas } from '@/hooks/useCargas'

type EtlView = 'cargas' | 'erros' | 'staging'

const statusTone: Record<ControleCarga['status'], 'blue' | 'green' | 'amber'> = {
  'EM ANDAMENTO': 'blue',
  SUCESSO: 'green',
  ERRO: 'amber',
}

const formatDateTime = (value: Date | string | null) => value ? new Date(value).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'medium' }) : '—'

function SubNav({ view, onView }: { view: EtlView; onView: (view: EtlView) => void }) {
  const items: { key: EtlView; label: string }[] = [{ key: 'cargas', label: 'Cargas' }, { key: 'erros', label: 'Erros' }, { key: 'staging', label: 'Staging' }]
  return <div className="flex gap-1 rounded-lg border border-line bg-white p-1">{items.map((item) => <button key={item.key} type="button" onClick={() => onView(item.key)} className={cn('rounded-md px-3 py-1.5 text-sm font-semibold transition-colors', view === item.key ? 'bg-brand text-white' : 'text-ink-soft hover:bg-slate-50')}>{item.label}</button>)}</div>
}

function LoadCard({ carga, onOpen }: { carga: ControleCarga; onOpen: () => void }) {
  const processed = carga.qtd_linhas_inseridas + carga.qtd_linhas_atualizadas + carga.qtd_linhas_rejeitadas
  const progress = carga.qtd_linhas_lidas > 0 ? Math.min(100, Math.round((processed / carga.qtd_linhas_lidas) * 100)) : 0
  return <Card className="cursor-pointer p-4 transition-all hover:-translate-y-0.5 hover:border-slate-300" onClick={onOpen}>
    <div className="flex items-start justify-between gap-3"><p className="min-w-0 truncate font-semibold text-ink" title={carga.origem}>{carga.origem}</p><StatusPill tone={statusTone[carga.status]}>{carga.status}</StatusPill></div>
    <p className="mt-2 text-xs tabular-nums text-muted">Início: {formatDateTime(carga.data_inicio)}</p>
    <dl className="mt-4 grid grid-cols-2 gap-x-3 gap-y-2 border-y border-line py-3 text-xs"><div><dt className="text-muted">Inseridas</dt><dd className="mt-0.5 font-bold tabular-nums text-ink">{carga.qtd_linhas_inseridas.toLocaleString('pt-BR')}</dd></div><div><dt className="text-muted">Atualizadas</dt><dd className="mt-0.5 font-bold tabular-nums text-ink">{carga.qtd_linhas_atualizadas.toLocaleString('pt-BR')}</dd></div></dl>
    {carga.status === 'EM ANDAMENTO' && <div className="mt-4"><div className="mb-1.5 flex justify-between text-[11px] font-semibold text-ink-soft"><span>Processamento</span><span className="tabular-nums">{progress}%</span></div><div className="h-1.5 overflow-hidden rounded-full bg-blue-100"><span className="block h-full rounded-full bg-brand transition-[width] duration-700 ease-out animate-pulse" style={{ width: `${progress}%` }} /></div></div>}
  </Card>
}

function LoadDetails({ carga }: { carga: ControleCarga }) {
  const fields: [string, string | number][] = [
    ['ID', carga.id], ['Origem', carga.origem], ['Status', carga.status], ['Data de início', formatDateTime(carga.data_inicio)], ['Data de término', formatDateTime(carga.data_fim)], ['Linhas lidas', carga.qtd_linhas_lidas], ['Linhas inseridas', carga.qtd_linhas_inseridas], ['Linhas atualizadas', carga.qtd_linhas_atualizadas], ['Linhas rejeitadas', carga.qtd_linhas_rejeitadas],
  ]
  return <div className="space-y-6"><dl className="divide-y divide-line rounded-lg border border-line">{fields.map(([label, value]) => <div key={label} className="flex items-start justify-between gap-4 px-3.5 py-3 text-sm"><dt className="text-muted">{label}</dt><dd className="max-w-[60%] break-words text-right font-semibold tabular-nums text-ink">{typeof value === 'number' ? value.toLocaleString('pt-BR') : value}</dd></div>)}</dl>{carga.msg_erro && <div><p className="mb-2 text-[10px] font-black uppercase tracking-[0.16em] text-danger">Mensagem de erro</p><pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg border border-red-200 bg-red-50 p-3 text-xs leading-5 text-red-950">{carga.msg_erro}</pre></div>}</div>
}

function CargasView({ loads }: { loads: ReturnType<typeof useCargas> }) {
  const { data, loading, error } = loads
  const [selected, setSelected] = useState<ControleCarga | null>(null)
  const statuses: ControleCarga['status'][] = ['EM ANDAMENTO', 'SUCESSO', 'ERRO']
  return <><div className="grid gap-4 lg:grid-cols-3">{statuses.map((status) => { const cargas = data?.filter((item) => item.status === status) ?? []; return <section key={status} className="rounded-xl border border-line bg-slate-50/70 p-3"><div className="mb-3 flex items-center justify-between border-b border-line px-1 pb-3"><StatusPill tone={statusTone[status]}>{status}</StatusPill><span className="rounded-full bg-white px-2 py-0.5 text-xs font-bold tabular-nums text-muted">{cargas.length}</span></div><div className="space-y-3">{loading && <p className="p-4 text-center text-sm text-muted">Carregando…</p>}{error && <p className="p-4 text-center text-sm text-danger">{error.message}</p>}{cargas.map((carga) => <LoadCard key={carga.id} carga={carga} onOpen={() => setSelected(carga)} />)}{!loading && !error && cargas.length === 0 && <p className="p-4 text-center text-xs text-muted">Nenhuma carga neste estado.</p>}</div></section>})}</div><ProcessSlideOver open={Boolean(selected)} onClose={() => setSelected(null)} processNumber={selected ? `Carga ${selected.id}` : ''} details={selected ? <LoadDetails carga={selected} /> : null} history={selected ? <div className="space-y-3 text-sm text-ink-soft"><p>Iniciada em {formatDateTime(selected.data_inicio)}.</p><p>{selected.data_fim ? `Finalizada em ${formatDateTime(selected.data_fim)}.` : 'Processamento em andamento.'}</p></div> : null} /></>
}

function MultiPillGroup({ options, selected, onChange, allLabel = 'Todos' }: { options: string[]; selected: string[]; onChange: (values: string[]) => void; allLabel?: string }) {
  const isAllSelected = selected.length === 0 || selected.includes(allLabel)
  const toggle = (option: string) => {
    if (option === allLabel) return onChange([allLabel])
    const next = selected.includes(option) ? selected.filter((item) => item !== option && item !== allLabel) : [...selected.filter((item) => item !== allLabel), option]
    onChange(next.length === 0 || next.length === options.length - 1 ? [allLabel] : next)
  }
  return <div className="flex flex-wrap gap-2">{options.map((option) => { const active = option === allLabel ? isAllSelected : selected.includes(option); return <button key={option} type="button" onClick={() => toggle(option)} aria-pressed={active} className={cn('rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors', active ? 'border-brand bg-brand text-white' : 'border-line bg-white text-ink-soft hover:bg-slate-50')}>{option}</button> })}</div>
}

function ErrorsView() {
  const errors = useApi<ErroRegistroCarga[]>(getErrosCargaFiltrados, [])
  const [cargas, setCargas] = useState<string[]>(['Todos'])
  const [tabelas, setTabelas] = useState<string[]>(['Todos'])
  const [statuses, setStatuses] = useState<string[]>(['Todos'])
  const [payload, setPayload] = useState<ErroRegistroCarga | null>(null)
  const [optimisticStatuses, setOptimisticStatuses] = useState<Record<string, ErroRegistroCarga['status_correcao']>>({})
  const allErrors = errors.data ?? []
  const errorData = allErrors.map((error) => ({ ...error, status_correcao: optimisticStatuses[error.id_erro] ?? error.status_correcao }))
  const cargaOptions = ['Todos', ...Array.from(new Set(allErrors.map((error) => error.id_carga)))]
  const tabelaOptions = ['Todos', ...Array.from(new Set(allErrors.map((error) => error.tabela_destino)))]
  const statusOptions = ['Todos', 'PENDENTE', 'IGNORADO', 'CORRIGIDO']
  const filtered = errorData.filter((error) => (cargas.includes('Todos') || cargas.includes(error.id_carga)) && (tabelas.includes('Todos') || tabelas.includes(error.tabela_destino)) && (statuses.includes('Todos') || statuses.includes(error.status_correcao)))
  const grouped = Object.entries(filtered.reduce<Record<string, ErroRegistroCarga[]>>((groups, error) => {
    const group = groups[error.tabela_destino] ?? []
    group.push(error)
    groups[error.tabela_destino] = group
    return groups
  }, {}))

  const updateStatus = async (error: ErroRegistroCarga, status: ErroRegistroCarga['status_correcao']) => {
    const previous = optimisticStatuses[error.id_erro] ?? error.status_correcao
    setOptimisticStatuses((current) => ({ ...current, [error.id_erro]: status }))
    try {
      await request(`/erros-carga/${error.id_erro}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status_correcao: status }) })
      await errors.refetch()
      setOptimisticStatuses((current) => { const next = { ...current }; delete next[error.id_erro]; return next })
    } catch {
      setOptimisticStatuses((current) => ({ ...current, [error.id_erro]: previous }))
    }
  }

  return <><Card className="mb-5 p-5"><div className="mb-4 border-b border-line pb-3"><h2 className="font-archivo font-black text-ink">Filtros de erros</h2><p className="mt-1 text-sm text-ink-soft">Combine filtros para localizar registros rejeitados.</p></div><div className="grid gap-5 lg:grid-cols-3"><div><p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-muted">ID da carga</p><MultiPillGroup options={cargaOptions} selected={cargas} onChange={setCargas} /></div><div><p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-muted">Tabela destino</p><MultiPillGroup options={tabelaOptions} selected={tabelas} onChange={setTabelas} /></div><div><p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-muted">Status de correção</p><MultiPillGroup options={statusOptions} selected={statuses} onChange={setStatuses} /></div></div></Card><Card className="overflow-hidden"><div className="border-b border-line px-5 py-4"><h2 className="font-archivo font-black text-ink">Registros rejeitados</h2><p className="mt-1 text-sm text-ink-soft">{filtered.length} registro(s) agrupados pela tabela de destino.</p></div><div className="overflow-x-auto"><table className="w-full min-w-[980px] text-left"><thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-4 py-3">Tabela destino</th><th className="px-3 py-3">Erros</th><th className="px-3 py-3">Carga(s)</th><th className="px-3 py-3">Pendentes</th></tr></thead><tbody>{errors.loading && <tr><td colSpan={4} className="p-10 text-center text-sm text-muted">Carregando erros…</td></tr>}{errors.error && <tr><td colSpan={4} className="p-10 text-center text-sm text-danger">{errors.error.message}</td></tr>}{grouped.map(([tabela, items]) => <ExpandableTableRow key={tabela} custom={{ label: tabela, colSpan: 4, cells: [<span className="font-semibold tabular-nums text-ink">{items.length}</span>, <span className="font-mono text-xs">{Array.from(new Set(items.map((item) => item.id_carga))).join(', ')}</span>, <span className="font-semibold tabular-nums text-amber-700">{items.filter((item) => item.status_correcao === 'PENDENTE').length}</span>], details: <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white"><table className="w-full min-w-[890px] text-left"><thead className="bg-slate-100/80 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-4 py-2.5">ID erro</th><th className="px-4 py-2.5">Data</th><th className="px-4 py-2.5">Motivo</th><th className="px-4 py-2.5">Payload</th><th className="px-4 py-2.5">Status correção</th></tr></thead><tbody>{items.map((error) => <tr key={error.id_erro} className="border-t border-slate-100 text-xs text-ink-soft"><td className="px-4 py-3 font-mono text-ink">{error.id_erro}</td><td className="px-4 py-3 tabular-nums">{formatDateTime(error.data_erro)}</td><td className="max-w-56 px-4 py-3"><span className="block truncate" title={error.motivo_erro}>{error.motivo_erro}</span></td><td className="px-4 py-3"><Btn size="sm" variant="ghost" onClick={() => setPayload(error)}>Ver payload</Btn></td><td className="px-4 py-3"><div className="flex items-center gap-2"><select value={error.status_correcao} onChange={(event) => void updateStatus(error, event.target.value as ErroRegistroCarga['status_correcao'])} className="rounded-md border border-line bg-white px-2 py-1.5 text-xs font-semibold text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/10"><option value="PENDENTE">PENDENTE</option><option value="IGNORADO">IGNORADO</option><option value="CORRIGIDO">CORRIGIDO</option></select><Btn size="sm" variant="danger-ghost" onClick={() => void updateStatus(error, 'IGNORADO')}>Ignorar</Btn><Btn size="sm" variant="primary" onClick={() => void updateStatus(error, 'CORRIGIDO')}>Corrigir</Btn></div></td></tr>)}</tbody></table></div> }} />)}{!errors.loading && filtered.length === 0 && <tr><td colSpan={4} className="p-10 text-center text-sm text-muted">Não há erros para os filtros informados.</td></tr>}</tbody></table></div></Card>{payload && <div className="fixed inset-0 z-[110] grid place-items-center bg-slate-950/35 p-4" role="dialog" aria-modal="true" aria-labelledby="payload-title"><Card className="w-full max-w-3xl p-5"><div className="flex items-start justify-between gap-4"><div><p className="text-[10px] font-bold uppercase tracking-wider text-brand">Dados rejeitados</p><h2 id="payload-title" className="mt-1 font-archivo text-lg font-black text-ink">Payload · {payload.id_erro}</h2></div><button type="button" onClick={() => setPayload(null)} className="text-xl text-muted hover:text-ink" aria-label="Fechar">×</button></div><div className="mt-5 max-h-[65vh] overflow-auto"><JsonViewer data={payload.dados_rejeitados} /></div></Card></div>}</>
}

function StagingView() {
  const [mode, setMode] = useState<'raw' | 'view'>('raw')
  const [page, setPage] = useState(0)
  const [selected, setSelected] = useState<StgRawJson | null>(null)
  const raw = useApi<StgRawJson[]>(getStagingRawJson, [])
  const view = useApi<VwStgJsonFazenda[]>(getVwStgJsonFazenda, [])
  const pageSize = 10
  const rows = raw.data ?? []
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize))
  const pageRows = rows.slice(page * pageSize, (page + 1) * pageSize)
  const money = (value: number) => value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })

  return <><Card className="overflow-hidden"><div className="flex flex-col gap-4 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between"><div><h2 className="font-archivo font-black text-ink">Staging de dados</h2><p className="mt-1 text-sm text-ink-soft">Payloads brutos e visão normalizada da fazenda.</p></div><Btn size="sm" variant={mode === 'view' ? 'primary' : 'secondary'} onClick={() => setMode((current) => current === 'raw' ? 'view' : 'raw')}>{mode === 'raw' ? 'Ver como tabela (vw_stg_json_fazenda)' : 'Voltar ao JSON bruto'}</Btn></div>{mode === 'raw' ? <><div className="overflow-x-auto"><table className="w-full min-w-[900px] text-left"><thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-5 py-3">SK staging</th><th className="px-3 py-3">ID carga</th><th className="px-3 py-3">Endpoint origem</th><th className="px-3 py-3">Data ingestão</th><th className="px-5 py-3 text-right">Payload</th></tr></thead><tbody>{raw.loading && <tr><td colSpan={5} className="p-10 text-center text-sm text-muted">Carregando staging…</td></tr>}{raw.error && <tr><td colSpan={5} className="p-10 text-center text-sm text-danger">{raw.error.message}</td></tr>}{pageRows.map((row) => <tr key={row.sk_staging} className="border-t border-line text-sm hover:bg-slate-50"><td className="px-5 py-3 font-mono tabular-nums text-ink">{row.sk_staging}</td><td className="px-3 py-3 font-mono text-xs text-ink-soft">{row.id_carga}</td><td className="max-w-64 px-3 py-3"><span className="block truncate" title={row.endpoint_origem}>{row.endpoint_origem}</span></td><td className="px-3 py-3 tabular-nums text-ink-soft">{formatDateTime(row.data_ingestao)}</td><td className="px-5 py-3 text-right"><Btn size="sm" variant="ghost" onClick={() => setSelected(row)}>Expandir JSON</Btn></td></tr>)}{!raw.loading && rows.length === 0 && <tr><td colSpan={5} className="p-10 text-center text-sm text-muted">Nenhum payload disponível.</td></tr>}</tbody></table></div><div className="flex items-center justify-between border-t border-line px-5 py-3"><p className="text-xs text-muted">Página <span className="font-semibold tabular-nums text-ink">{page + 1}</span> de {pageCount}</p><div className="flex gap-2"><Btn size="sm" variant="ghost" disabled={page === 0} onClick={() => setPage((current) => current - 1)}>Anterior</Btn><Btn size="sm" variant="ghost" disabled={page >= pageCount - 1} onClick={() => setPage((current) => current + 1)}>Próxima</Btn></div></div></> : <div className="overflow-x-auto"><table className="w-full min-w-[1220px] text-left"><thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted"><tr><th className="px-4 py-3">cd_dotacao_id</th><th className="px-3 py-3">cd_orgao</th><th className="px-3 py-3 text-right">vl_orcado_ano</th><th className="px-3 py-3 text-right">vl_empenhado_liquido</th><th className="px-3 py-3 text-right">vl_liquidado</th><th className="px-3 py-3 text-right">vl_pago</th><th className="px-4 py-3">data_extracao</th></tr></thead><tbody>{view.loading && <tr><td colSpan={7} className="p-10 text-center text-sm text-muted">Carregando view…</td></tr>}{view.error && <tr><td colSpan={7} className="p-10 text-center text-sm text-danger">{view.error.message}</td></tr>}{view.data?.map((row) => <ExpandableTableRow key={`${row.cd_dotacao_id}-${row.data_extracao}`} custom={{ label: row.cd_dotacao_id, colSpan: 7, cells: [<span className="font-mono text-xs text-ink">{row.cd_orgao}</span>, <span className="block text-right tabular-nums">{money(row.vl_orcado_ano)}</span>, <span className="block text-right tabular-nums">{money(row.vl_empenhado_liquido)}</span>, <span className="block text-right tabular-nums">{money(row.vl_liquidado)}</span>, <span className="block text-right tabular-nums">{money(row.vl_pago)}</span>, <span className="tabular-nums">{formatDateTime(row.data_extracao)}</span>], details: <dl className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 text-sm sm:grid-cols-2"><div><dt className="text-xs text-muted">Dotação</dt><dd className="mt-1 font-mono text-ink">{row.cd_dotacao_id}</dd></div><div><dt className="text-xs text-muted">Órgão</dt><dd className="mt-1 font-mono text-ink">{row.cd_orgao}</dd></div><div><dt className="text-xs text-muted">Extração</dt><dd className="mt-1 tabular-nums text-ink">{formatDateTime(row.data_extracao)}</dd></div><div><dt className="text-xs text-muted">Execução líquida</dt><dd className="mt-1 font-semibold tabular-nums text-ink">{money(row.vl_empenhado_liquido)}</dd></div></dl> }} />)}{!view.loading && view.data?.length === 0 && <tr><td colSpan={7} className="p-10 text-center text-sm text-muted">A view não retornou registros.</td></tr>}</tbody></table></div>}</Card><ProcessSlideOver open={Boolean(selected)} onClose={() => setSelected(null)} processNumber={selected ? `Staging ${selected.sk_staging}` : ''} details={selected ? <div className="space-y-5"><dl className="divide-y divide-line rounded-lg border border-line text-sm"><div className="flex justify-between gap-4 px-3 py-2.5"><dt className="text-muted">Carga</dt><dd className="font-mono text-ink">{selected.id_carga}</dd></div><div className="flex justify-between gap-4 px-3 py-2.5"><dt className="text-muted">Ingestão</dt><dd className="tabular-nums text-ink">{formatDateTime(selected.data_ingestao)}</dd></div></dl><JsonViewer data={selected.payload} /></div> : null} history={selected ? <p className="text-sm text-ink-soft">Recebido de {selected.endpoint_origem}.</p> : null} /></>
}

export function Etl() {
  const [view, setView] = useState<EtlView>('cargas')
  const cargas = useCargas()
  return <div className="mx-auto w-full max-w-[1440px] px-4 pb-10 pt-6 sm:px-6 lg:px-8"><div className="flex flex-col justify-between gap-4 border-l-2 border-brand pl-4 sm:flex-row sm:items-end"><div><p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">Operação de dados</p><h1 className="mt-1 font-archivo text-2xl font-black tracking-tight text-ink">Monitoramento ETL</h1><p className="mt-1 text-sm text-ink-soft">Acompanhe a ingestão, qualidade e preparação dos dados orçamentários.</p></div><SubNav view={view} onView={setView} /></div><div className="mt-6">{view === 'cargas' && <CargasView loads={cargas} />}{view === 'erros' && <ErrorsView />}{view === 'staging' && <StagingView />}</div></div>
}

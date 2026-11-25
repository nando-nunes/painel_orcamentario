'use client'

import { useMemo, useState } from 'react'
import { Card, Search, cn, brl } from '../lib/ui'
import { createContrato, deleteContrato, getContratos, updateContrato } from '../lib/api'
import { useApi } from '../hooks/useApi'
import { Can } from '../components/Can'
import {
  CONTRATO_COORDENACOES,
  type ContratoCadastrado,
  type Aditamento,
} from '../data/mock'

/* ------------------------------------------------------------------ helpers */

const MESES = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']

function parseDate(s: string): { d: number; mon: number; y: number } | null {
  const m = s.match(/(\d{2})\/(\d{2})\/(\d{4})/)
  if (!m) return null
  return { d: Number(m[1]), mon: Number(m[2]), y: Number(m[3]) }
}

/* Dias do aniversário até 31/12, base 360 (30 dias/mês, inclusivo) */
function diasNoAno(c: ContratoCadastrado): number {
  const dt = parseDate(c.dataAssinatura)
  if (!dt) return 360
  return 360 - ((dt.mon - 1) * 30 + dt.d) + 1
}

function anniversaryYear(c: ContratoCadastrado): number {
  const dt = parseDate(c.dataAssinatura)
  return dt?.y ?? new Date().getFullYear()
}

/* Reajuste anual proporcional de um aditamento */
function reajusteNoAno(c: ContratoCadastrado, indice: number) {
  return (c.valorAssinado * indice) / 100 * (diasNoAno(c) / 360)
}
function provisaoAnoSeguinte(c: ContratoCadastrado, indice: number) {
  return (c.valorAssinado * indice) / 100 * ((360 - diasNoAno(c)) / 360)
}

/* Execução mês a mês para o ano N do contrato (0 = 1º ano) */
function execucaoMensal(c: ContratoCadastrado, yearIndex: number) {
  const monthlyPrincipal = c.valorAssinado / 12
  const dt = parseDate(c.dataAssinatura)
  const anniversaryMonth = dt ? dt.mon - 1 : 7 /* 0-based */
  const anniversaryDay = dt ? dt.d : 1

  const consolidatedRate = c.aditamentos
    .slice(0, Math.max(0, yearIndex - 1))
    .reduce((a, x) => a + x.indice, 0)
  const thisYearRate = yearIndex >= 1 ? c.aditamentos[yearIndex - 1]?.indice ?? 0 : 0

  const rows = MESES.map((mes, m) => {
    const daysInMonth = 30
    let diasReaj = 0
    if (m > anniversaryMonth) diasReaj = daysInMonth
    else if (m === anniversaryMonth) diasReaj = Math.max(0, daysInMonth - anniversaryDay)

    const reajusteAcum = (monthlyPrincipal * consolidatedRate) / 100
    const reajusteAno = ((monthlyPrincipal * thisYearRate) / 100) * (diasReaj / daysInMonth)
    const total = monthlyPrincipal + reajusteAcum + reajusteAno
    return { mes, diasReaj, principal: monthlyPrincipal, reajusteAcum, reajusteAno, total }
  })

  const totalAno = rows.reduce((a, r) => a + r.total, 0)
  return { rows, totalAno }
}

const emptyDraft = (): ContratoCadastrado => ({
  id: `ct-${Date.now()}`,
  coordenacao: 'ADM',
  tipo: 'Contrato',
  categoria: 'Contratos vigentes',
  processo: '',
  dotacao: '',
  numeroElemento: '',
  elementoDespesa: '',
  fornecedor: '',
  cnpj: '',
  contrato: '',
  prazoMeses: 12,
  produto: '',
  dataAssinatura: '',
  contratoExiste: 'Existe',
  dataVigencia: '',
  valorAssinado: 0,
  aditamentos: [],
  objeto: '',
  observacao: '',
})

/* ------------------------------------------------------------- subcomponents */

function SectionLabel({ tone, children }: { tone: string; children: React.ReactNode }) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-md px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider text-white shadow-xs',
        tone,
      )}
    >
      {children}
    </span>
  )
}

function Field({
  label,
  value,
  onChange,
  placeholder,
  type = 'text',
  readOnly,
  hint,
}: {
  label: string
  value: string | number
  onChange?: (v: string) => void
  placeholder?: string
  type?: string
  readOnly?: boolean
  hint?: string
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-[11px] font-bold text-ink-soft">{label}</span>
      <input
        type={type}
        value={value}
        readOnly={readOnly}
        onChange={(e) => onChange?.(e.target.value)}
        placeholder={placeholder}
        className={cn(
          'w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-slate-800 tabular-nums placeholder:text-slate-400 transition-colors focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100',
          readOnly && 'cursor-default bg-slate-50 text-slate-500',
        )}
      />
      {hint && <span className="text-[10px] font-medium text-slate-500">{hint}</span>}
    </label>
  )
}

/* --------------------------------------------------------------------- page */

export function Contratos() {
  const contractsResult = useApi(getContratos, [])
  const contracts = contractsResult.data ?? []
  const [query, setQuery] = useState('')
  const [coord, setCoord] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [draft, setDraft] = useState<ContratoCadastrado | null>(null)
  const [yearTab, setYearTab] = useState(0)

  const counts = useMemo(() => {
    const map: Record<string, number> = {}
    for (const c of contracts) map[c.coordenacao] = (map[c.coordenacao] ?? 0) + 1
    return map
  }, [contracts])

  const filtered = useMemo(() => {
    const q = query.trim().toLocaleLowerCase('pt-BR')
    return contracts.filter((c) => {
      if (coord && c.coordenacao !== coord) return false
      if (!q) return true
      return [c.fornecedor, c.processo, c.cnpj, c.objeto, c.contrato]
        .join(' ')
        .toLocaleLowerCase('pt-BR')
        .includes(q)
    })
  }, [contracts, query, coord])

  const startNew = () => {
    setDraft(emptyDraft())
    setEditingId('new')
    setYearTab(0)
  }
  const startEdit = (c: ContratoCadastrado) => {
    setDraft({ ...c, aditamentos: c.aditamentos.map((a) => ({ ...a })) })
    setEditingId(c.id)
    setYearTab(0)
  }
  const cancel = () => {
    setDraft(null)
    setEditingId(null)
  }
  const save = async () => {
    if (!draft) return
    if (editingId === 'new') await createContrato(draft)
    else await updateContrato(draft.id, draft)
    await contractsResult.refetch()
    cancel()
  }
  const remove = async (id: string) => {
    await deleteContrato(id)
    await contractsResult.refetch()
  }

  const patch = (p: Partial<ContratoCadastrado>) => setDraft((d) => (d ? { ...d, ...p } : d))
  const patchAditamento = (i: number, indice: number) =>
    setDraft((d) =>
      d ? { ...d, aditamentos: d.aditamentos.map((a, k) => (k === i ? { indice } : a)) } : d,
    )
  const addAditamento = () =>
    setDraft((d) => (d ? { ...d, aditamentos: [...d.aditamentos, { indice: 0 } as Aditamento] } : d))
  const removeAditamento = (i: number) =>
    setDraft((d) => (d ? { ...d, aditamentos: d.aditamentos.filter((_, k) => k !== i) } : d))

  const printReport = (c: ContratoCadastrado) => {
    const w = window.open('', '_blank', 'width=900,height=700')
    if (!w) return
    const exec = execucaoMensal(c, 0)
    const rows = exec.rows
      .map(
        (r) =>
          `<tr><td>${r.mes}</td><td style="text-align:right">${brl(r.principal)}</td><td style="text-align:right">${brl(r.reajusteAcum)}</td><td style="text-align:right">${brl(r.reajusteAno)}</td><td style="text-align:right;font-weight:700">${brl(r.total)}</td></tr>`,
      )
      .join('')
    const adits = c.aditamentos
      .map(
        (a, i) =>
          `<tr><td>Aditamento ${i + 1}</td><td>${a.indice.toLocaleString('pt-BR')}%</td><td style="text-align:right">${brl(reajusteNoAno(c, a.indice))}</td><td style="text-align:right">${brl(provisaoAnoSeguinte(c, a.indice))}</td></tr>`,
      )
      .join('')
    w.document.write(`<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Relatório — ${c.fornecedor}</title>
<style>
  body{font-family:'IBM Plex Sans',system-ui,sans-serif;color:#0f172a;padding:40px;max-width:820px;margin:0 auto}
  h1{font-size:20px;color:#1e3a8a;margin:0 0 4px} .sub{color:#64748b;font-size:13px;margin-bottom:24px}
  h2{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:#1d4ed8;border-bottom:2px solid #dbeafe;padding-bottom:4px;margin:28px 0 12px}
  table{width:100%;border-collapse:collapse;font-size:12px} th,td{padding:6px 8px;border-bottom:1px solid #e2e8f0;text-align:left}
  th{background:#f1f5f9;font-size:10px;text-transform:uppercase;letter-spacing:.05em;color:#475569}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:8px 24px;font-size:13px} .grid b{color:#64748b;font-weight:600}
</style></head><body>
  <h1>${c.fornecedor}</h1>
  <div class="sub">Contrato ${c.contrato} · Processo ${c.processo} · Coordenação ${c.coordenacao}</div>
  <h2>Dados do contrato</h2>
  <div class="grid">
    <div><b>Objeto:</b> ${c.objeto || '—'}</div><div><b>Produto:</b> ${c.produto || '—'}</div>
    <div><b>CNPJ:</b> ${c.cnpj || '—'}</div><div><b>Data de assinatura:</b> ${c.dataAssinatura || '—'}</div>
    <div><b>Prazo:</b> ${c.prazoMeses} meses</div><div><b>Vigência:</b> ${c.dataVigencia || '—'}</div>
    <div><b>Valor assinado:</b> ${brl(c.valorAssinado)}</div><div><b>Custo total:</b> ${brl(c.valorAssinado + c.aditamentos.reduce((a, x) => a + reajusteNoAno(c, x.indice), 0))}</div>
  </div>
  ${adits ? `<h2>Reajuste e aditamentos</h2><table><thead><tr><th>Aditamento</th><th>Índice</th><th>Reajuste no ano</th><th>Provisão ano seguinte</th></tr></thead><tbody>${adits}</tbody></table>` : ''}
  <h2>Execução mensal — ${anniversaryYear(c)} (1º ano)</h2>
  <table><thead><tr><th>Mês</th><th>Principal</th><th>Reajuste acum.</th><th>Reajuste do ano</th><th>Total</th></tr></thead>
  <tbody>${rows}<tr><td style="font-weight:700">Total do ano</td><td></td><td></td><td></td><td style="text-align:right;font-weight:700">${brl(exec.totalAno)}</td></tr></tbody></table>
  <script>window.onload=()=>window.print()</script>
</body></html>`)
    w.document.close()
  }

  return (
    <div className="flex w-full flex-col gap-5 px-[clamp(1rem,3vw,4rem)] pb-12 pt-4">
      {/* Novo contrato */}
      <div>
        <button
          onClick={startNew}
          className="inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2.5 text-sm font-bold text-white shadow-sm transition-colors hover:bg-blue-900 active:scale-[0.98]"
        >
          <span className="text-base leading-none">+</span> Novo contrato
        </button>
      </div>

      {/* Busca */}
      <div className="relative flex items-center">
        <Search className="pointer-events-none absolute left-4 size-4 text-slate-500" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Buscar por fornecedor, nº do processo, parte do objeto ou CNPJ..."
          className="w-full rounded-xl border border-line bg-white py-3.5 pl-11 pr-4 text-sm text-slate-800 placeholder:text-slate-500 shadow-xs transition-colors focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100"
        />
      </div>

      {/* Coordenação filter chips */}
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-[11px] font-bold uppercase tracking-wider text-ink-soft">
          Coordenação:
        </span>
        <button
          onClick={() => setCoord(null)}
          className={cn(
            'rounded-full border px-2.5 py-1 text-[11px] font-bold transition-colors',
            coord === null
              ? 'border-brand bg-brand text-white'
              : 'border-line bg-white text-ink-soft hover:border-brand hover:text-brand',
          )}
        >
          Todas ({contracts.length})
        </button>
        {CONTRATO_COORDENACOES.filter((k) => counts[k]).map((k) => (
          <button
            key={k}
            onClick={() => setCoord(coord === k ? null : k)}
            className={cn(
              'rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors',
              coord === k
                ? 'border-brand bg-brand text-white'
                : 'border-line bg-white text-ink-soft hover:border-brand hover:text-brand',
            )}
          >
            {k} ({counts[k]})
          </button>
        ))}
      </div>

      {/* Editor */}
      {draft && (
        <Editor
          draft={draft}
          isNew={editingId === 'new'}
          yearTab={yearTab}
          setYearTab={setYearTab}
          patch={patch}
          patchAditamento={patchAditamento}
          addAditamento={addAditamento}
          removeAditamento={removeAditamento}
          onCancel={cancel}
          onSave={save}
          onReport={() => printReport(draft)}
        />
      )}

      {/* Contratos cadastrados */}
      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
          <h2 className="font-archivo text-base font-bold text-ink">Contratos cadastrados</h2>
          <span className="tabular-nums text-[11px] font-semibold text-brand">
            {filtered.length} de {contracts.length}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] border-collapse text-left">
            <thead>
              <tr className="border-b border-line bg-slate-50/80 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                <th className="py-2.5 pl-5 pr-3">Fornecedor</th>
                <th className="px-3 py-2.5">CNPJ</th>
                <th className="px-3 py-2.5">Contrato</th>
                <th className="px-3 py-2.5">Processo</th>
                <th className="px-3 py-2.5">Coordenação</th>
                <th className="px-3 py-2.5">Vigência</th>
                <th className="px-3 py-2.5 text-right">Valor assinado</th>
                <th className="px-3 py-2.5 text-center">Ações</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((c) => (
                <tr key={c.id} className="text-xs transition-colors hover:bg-slate-50">
                  <td className="py-3 pl-5 pr-3">
                    <button
                      onClick={() => startEdit(c)}
                      className="text-left font-semibold text-brand hover:underline"
                    >
                      {c.fornecedor || '—'}
                    </button>
                  </td>
                  <td className="px-3 py-3 tabular-nums text-slate-500">{c.cnpj || '—'}</td>
                  <td className="px-3 py-3 tabular-nums text-slate-700">{c.contrato || 'Sem contrato'}</td>
                  <td className="px-3 py-3 tabular-nums text-slate-500">{c.processo || '—'}</td>
                  <td className="px-3 py-3">
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                      {c.coordenacao}
                    </span>
                  </td>
                  <td className="px-3 py-3 tabular-nums text-slate-500">{c.dataVigencia || '—'}</td>
                  <td className="px-3 py-3 text-right tabular-nums font-bold text-ink">
                    {brl(c.valorAssinado)}
                  </td>
                  <td className="px-3 py-3">
                    <div className="flex items-center justify-center gap-1">
                      <button
                        onClick={() => startEdit(c)}
                        title="Editar"
                        className="rounded p-1.5 text-slate-500 transition-colors hover:bg-blue-50 hover:text-brand"
                      >
                        <PencilIcon />
                      </button>
                      <Can roles={['admin']}><button onClick={() => void remove(c.id)} title="Excluir" className="rounded p-1.5 text-slate-500 transition-colors hover:bg-red-100 hover:text-red-600"><TrashIcon /></button></Can>
                    </div>
                  </td>
                </tr>
              ))}
              {contractsResult.loading && (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-sm text-slate-500">
                    Carregando contratos…
                  </td>
                </tr>
              )}
              {contractsResult.error && (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-sm text-red-600">
                    Não foi possível carregar os contratos.
                  </td>
                </tr>
              )}
              {!contractsResult.loading && !contractsResult.error && filtered.length === 0 && (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-sm text-slate-500">
                    Nenhum contrato encontrado para este recorte.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}

/* --------------------------------------------------------------- the editor */

function Editor({
  draft,
  isNew,
  yearTab,
  setYearTab,
  patch,
  patchAditamento,
  addAditamento,
  removeAditamento,
  onCancel,
  onSave,
  onReport,
}: {
  draft: ContratoCadastrado
  isNew: boolean
  yearTab: number
  setYearTab: (n: number) => void
  patch: (p: Partial<ContratoCadastrado>) => void
  patchAditamento: (i: number, indice: number) => void
  addAditamento: () => void
  removeAditamento: (i: number) => void
  onCancel: () => void
  onSave: () => Promise<void>
  onReport: () => void
}) {
  const dias = diasNoAno(draft)
  const anoBase = anniversaryYear(draft)
  const reajusteNesteAno = draft.aditamentos.reduce((a, x) => a + reajusteNoAno(draft, x.indice), 0)
  const diferencaAcumulada = draft.aditamentos.reduce((a, x) => a + provisaoAnoSeguinte(draft, x.indice), 0)
  const custoTotal = draft.valorAssinado + reajusteNesteAno
  const exec = execucaoMensal(draft, yearTab)

  return (
    <Card className="overflow-hidden">
      {/* Toolbar */}
      <div className="flex flex-col gap-3 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <h2 className="font-archivo text-base font-bold text-ink">
          {isNew ? 'Novo contrato' : `Editando: ${draft.fornecedor || 'Contrato'}`}
        </h2>
        <div className="flex items-center gap-2">
          <button
            onClick={onReport}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-xs font-bold text-ink-soft transition-colors hover:border-brand hover:text-brand"
          >
            <DocIcon /> Relatório PDF
          </button>
          <button
            onClick={onCancel}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold text-slate-500 transition-colors hover:bg-slate-100"
          >
            ✕ Cancelar
          </button>
          <button
            onClick={() => void onSave()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-bold text-ink shadow-xs transition-colors hover:border-brand hover:text-brand"
          >
            <SaveIcon /> Salvar {isNew ? 'contrato' : 'alterações'}
          </button>
        </div>
      </div>

      <div className="space-y-5 p-5">
        {/* Identificação e classificação */}
        <fieldset className="rounded-xl border border-blue-100 bg-blue-50/30 p-4">
          <SectionLabel tone="bg-brand">Identificação e classificação</SectionLabel>
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Coordenação" value={draft.coordenacao} onChange={(v) => patch({ coordenacao: v })} />
            <Field label="Tipo" value={draft.tipo} onChange={(v) => patch({ tipo: v })} />
            <Field label="Categoria" value={draft.categoria} onChange={(v) => patch({ categoria: v })} />
            <Field label="Processo" value={draft.processo} onChange={(v) => patch({ processo: v })} placeholder="6074.2025/0000000-0" />
            <Field label="Dotação" value={draft.dotacao} onChange={(v) => patch({ dotacao: v })} />
            <Field label="Nº do elemento" value={draft.numeroElemento} onChange={(v) => patch({ numeroElemento: v })} />
            <Field label="Elemento da despesa" value={draft.elementoDespesa} onChange={(v) => patch({ elementoDespesa: v })} />
          </div>
        </fieldset>

        {/* Dados do contrato */}
        <fieldset className="rounded-xl border border-blue-100 bg-blue-50/30 p-4">
          <SectionLabel tone="bg-brand">Dados do contrato</SectionLabel>
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Fornecedor" value={draft.fornecedor} onChange={(v) => patch({ fornecedor: v })} />
            <Field label="CNPJ" value={draft.cnpj} onChange={(v) => patch({ cnpj: v })} placeholder="00.000.000/0000-00" />
            <Field label="Contrato" value={draft.contrato} onChange={(v) => patch({ contrato: v })} placeholder="000/SMDHC/2025" />
            <Field label="Prazo (meses)" type="number" value={draft.prazoMeses} onChange={(v) => patch({ prazoMeses: Number(v) || 0 })} />
            <Field label="Produto" value={draft.produto} onChange={(v) => patch({ produto: v })} />
            <Field label="Data de assinatura (dd/mm/aaaa)" value={draft.dataAssinatura} onChange={(v) => patch({ dataAssinatura: v })} placeholder="04/08/2025" />
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-bold text-ink-soft">Contrato existe</span>
              <select
                value={draft.contratoExiste}
                onChange={(e) => patch({ contratoExiste: e.target.value as ContratoCadastrado['contratoExiste'] })}
                className="w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-slate-800 focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100"
              >
                <option>Existe</option>
                <option>Sem contrato</option>
                <option>Em licitação</option>
              </select>
            </label>
            <Field label="Data de vigência (dd/mm/aaaa)" value={draft.dataVigencia} onChange={(v) => patch({ dataVigencia: v })} />
          </div>
        </fieldset>

        {/* Valores */}
        <fieldset className="rounded-xl border border-blue-100 bg-blue-50/30 p-4">
          <SectionLabel tone="bg-brand">Valores</SectionLabel>
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Valor assinado (R$)" type="number" value={draft.valorAssinado} onChange={(v) => patch({ valorAssinado: Number(v) || 0 })} />
            <Field label="Valor anual assinado (R$)" value={brl(draft.valorAssinado)} readOnly hint="Igual ao valor assinado" />
            <Field label="Mensal (valor ÷ 12)" value={brl(draft.valorAssinado / 12)} readOnly />
            <Field label="Último valor anual corrigido" value={brl(custoTotal)} readOnly hint="Assinado + reajustes do ano" />
          </div>
        </fieldset>

        {/* Reajuste e aditamentos */}
        <fieldset className="rounded-xl border border-blue-100 bg-blue-50/30 p-4">
          <SectionLabel tone="bg-brand">Reajuste e aditamentos</SectionLabel>
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Field label="Valor assinado" value={brl(draft.valorAssinado)} readOnly />
            <Field label="Data de assinatura" value={draft.dataAssinatura || '—'} readOnly />
            <Field label="Dias no ano ( → 31/12)" value={`${dias} / 360`} readOnly />
          </div>

          <div className="mt-4 flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-ink-soft">Aditamentos</span>
            <button
              onClick={addAditamento}
              className="inline-flex items-center gap-1 rounded-lg border border-line bg-white px-2.5 py-1 text-[11px] font-bold text-brand transition-colors hover:bg-blue-50"
            >
              + Adicionar aditamento
            </button>
          </div>

          <div className="mt-3 space-y-2.5">
            {draft.aditamentos.map((a, i) => (
              <div
                key={i}
                className="grid grid-cols-2 items-end gap-3 rounded-lg border border-line bg-white p-3 sm:grid-cols-6"
              >
                <Field label={`Aditamento ${i + 1} — data (calc.)`} value={`04/08/${anoBase + i + 1}`} readOnly />
                <label className="flex flex-col gap-1.5">
                  <span className="text-[11px] font-bold text-ink-soft">Índice (%)</span>
                  <input
                    type="number"
                    step="0.01"
                    value={a.indice}
                    onChange={(e) => patchAditamento(i, Number(e.target.value) || 0)}
                    className="w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-slate-800 tabular-nums focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100"
                  />
                </label>
                <Field label="Dias ( → 31/12)" value={dias} readOnly />
                <Field label="Reajuste no ano" value={brl(reajusteNoAno(draft, a.indice))} readOnly />
                <Field label={`Provisão ${anoBase + i + 2}`} value={brl(provisaoAnoSeguinte(draft, a.indice))} readOnly />
                <Can roles={['admin']}><button onClick={() => removeAditamento(i)} title="Remover aditamento" className="mb-1 flex h-9 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-red-50 hover:text-red-600"><TrashIcon /></button></Can>
              </div>
            ))}
            {draft.aditamentos.length === 0 && (
              <p className="rounded-lg border border-dashed border-line bg-white/60 px-3 py-4 text-center text-xs text-slate-500">
                Nenhum aditamento cadastrado.
              </p>
            )}
          </div>

          {/* Resumo */}
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-line bg-white p-3">
              <p className="text-[10px] font-bold uppercase tracking-wide text-brand">Custo total do contrato</p>
              <p className="mt-1 tabular-nums text-lg font-bold text-ink">{brl(custoTotal)}</p>
              <p className="text-[10px] text-slate-500">Valor assinado + reajustes/acréscimos deste ano</p>
            </div>
            <div className="rounded-lg border border-emerald-200 bg-white p-3">
              <p className="text-[10px] font-bold uppercase tracking-wide text-emerald-700">Reajuste neste ano</p>
              <p className="mt-1 tabular-nums text-lg font-bold text-emerald-700">{brl(reajusteNesteAno)}</p>
              <p className="text-[10px] text-slate-500">Soma dos aditamentos (proporcional)</p>
            </div>
            <div className="rounded-lg border border-line bg-white p-3">
              <p className="text-[10px] font-bold uppercase tracking-wide text-brand">Diferença acumulada p/ ano seguinte</p>
              <p className="mt-1 tabular-nums text-lg font-bold text-brand">{brl(diferencaAcumulada)}</p>
              <p className="text-[10px] text-slate-500">Parte do reajuste que recai no ano +1</p>
            </div>
          </div>
        </fieldset>

        {/* Execução mensal */}
        <fieldset className="rounded-xl border border-blue-100 bg-blue-50/30 p-4">
          <SectionLabel tone="bg-brand">Execução mensal (calculada)</SectionLabel>
          <div className="mt-4 flex items-center gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wide text-slate-500">Ano do contrato:</span>
            {[0, 1, 2].map((y) => (
              <button
                key={y}
                onClick={() => setYearTab(y)}
                className={cn(
                  'rounded-full border px-3 py-1 text-[11px] font-bold transition-colors',
                  yearTab === y
                    ? 'border-brand bg-brand text-white'
                    : 'border-line bg-white text-ink-soft hover:border-brand',
                )}
              >
                {y + 1}º ano{y === 0 ? ` (${anoBase})` : ''}
              </button>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-slate-500">
            Principal (valor assinado ÷ 12) + reajustes já consolidados (acumulado) + o reajuste
            deste ano, que entra a partir do dia seguinte ao aniversário.
          </p>

          <div className="mt-3 overflow-x-auto rounded-lg border border-line bg-white">
            <table className="w-full min-w-[560px] border-collapse text-right">
              <thead>
                <tr className="border-b border-line bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  <th className="px-3 py-2 text-left">Mês</th>
                  <th className="px-3 py-2">Dias reaj.</th>
                  <th className="px-3 py-2">Principal</th>
                  <th className="px-3 py-2">Reajuste acum.</th>
                  <th className="px-3 py-2">Reajuste do ano</th>
                  <th className="px-3 py-2">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums text-[11px] text-slate-600">
                {exec.rows.map((r) => (
                  <tr key={r.mes}>
                    <td className="px-3 py-1.5 text-left font-sans font-semibold text-slate-700">{r.mes}</td>
                    <td className="px-3 py-1.5 text-brand">{r.diasReaj}</td>
                    <td className="px-3 py-1.5">{brl(r.principal)}</td>
                    <td className="px-3 py-1.5">{brl(r.reajusteAcum)}</td>
                    <td className="px-3 py-1.5">{brl(r.reajusteAno)}</td>
                    <td className="px-3 py-1.5 font-bold text-ink">{brl(r.total)}</td>
                  </tr>
                ))}
                <tr className="border-t border-line bg-slate-50 font-sans">
                  <td className="px-3 py-2 text-left font-bold text-slate-700">Total do ano</td>
                  <td colSpan={4} />
                  <td className="px-3 py-2 tabular-nums font-bold text-ink">{brl(exec.totalAno)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </fieldset>

        {/* Objeto e observação */}
        <fieldset className="rounded-xl border border-blue-100 bg-blue-50/30 p-4">
          <SectionLabel tone="bg-brand">Objeto e observação</SectionLabel>
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-bold text-ink-soft">Objeto</span>
              <textarea
                value={draft.objeto}
                onChange={(e) => patch({ objeto: e.target.value })}
                rows={3}
                className="w-full resize-y rounded-lg border border-line bg-white px-3 py-2 text-sm text-slate-800 focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[11px] font-bold text-ink-soft">Observação</span>
              <textarea
                value={draft.observacao}
                onChange={(e) => patch({ observacao: e.target.value })}
                rows={3}
                className="w-full resize-y rounded-lg border border-line bg-white px-3 py-2 text-sm text-slate-800 focus:border-brand focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
            </label>
          </div>
        </fieldset>
      </div>
    </Card>
  )
}

/* -------------------------------------------------------------------- icons */

function PencilIcon() {
  return (
    <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </svg>
  )
}
function TrashIcon() {
  return (
    <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m2 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" />
      <path d="M10 11v6M14 11v6" />
    </svg>
  )
}
function DocIcon() {
  return (
    <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" />
      <path d="M14 2v6h6M9 15h6M9 11h2" />
    </svg>
  )
}
function SaveIcon() {
  return (
    <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z" />
      <path d="M17 21v-8H7v8M7 3v5h8" />
    </svg>
  )
}

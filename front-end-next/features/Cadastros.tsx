'use client'

import { useState } from 'react'
import { BaseCard as Card, Btn, IconBtn, ProcessSlideOver, TextInput } from '@/lib/atoms'
import { cn } from '@/lib/ui'

export type DimensionColumn = {
  key: string
  label: string
  kind?: 'text' | 'foreignKey'
  options?: { value: string; label: string }[]
}

type DimensionRow = Record<string, string> & { id: string; ativo: string }

export type DimensionCrudProps = {
  nome: string
  colunas: DimensionColumn[]
  temAnoExercicio: boolean
  initialRows?: DimensionRow[]
  somenteLeitura?: boolean
}

function MultiPillGroup({ options, selected, onChange }: { options: string[]; selected: string[]; onChange: (value: string[]) => void }) {
  const all = selected.length === 0 || selected.includes('Todos')
  const toggle = (option: string) => {
    if (option === 'Todos') return onChange(['Todos'])
    const next = selected.includes(option) ? selected.filter((item) => item !== option && item !== 'Todos') : [...selected.filter((item) => item !== 'Todos'), option]
    onChange(next.length === 0 || next.length === options.length - 1 ? ['Todos'] : next)
  }
  return <div className="flex flex-wrap gap-2">{options.map((option) => { const active = option === 'Todos' ? all : selected.includes(option); return <button key={option} type="button" onClick={() => toggle(option)} aria-pressed={active} className={cn('rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors', active ? 'border-brand bg-brand text-white' : 'border-line bg-white text-ink-soft hover:bg-slate-50')}>{option}</button> })}</div>
}

function EditableTableRow({ row, columns, onEdit, onDuplicate, onDeactivate, somenteLeitura }: { row: DimensionRow; columns: DimensionColumn[]; onEdit: () => void; onDuplicate: () => void; onDeactivate: () => void; somenteLeitura?: boolean }) {
  return <tr className={cn('border-t border-line text-sm transition-colors hover:bg-slate-50', row.ativo === 'false' && 'opacity-50')}>
    {columns.map((column) => <td key={column.key} className={cn('px-3 py-3.5 text-ink-soft', column.key.startsWith('cod_') && 'font-mono text-xs text-ink')}>{row[column.key] || '—'}</td>)}
    <td className="px-3 py-3.5"><span className={cn('rounded-full px-2 py-1 text-[10px] font-bold', row.ativo === 'false' ? 'bg-slate-100 text-slate-600' : 'bg-emerald-50 text-emerald-800')}>{row.ativo === 'false' ? 'Inativo' : 'Ativo'}</span></td>
    {!somenteLeitura && <td className="px-4 py-3.5"><div className="flex justify-end gap-1"><IconBtn size="sm" variant="ghost" aria-label="Editar cadastro" title="Editar" onClick={onEdit}><svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4 11.5-11.5Z" /></svg></IconBtn><IconBtn size="sm" variant="ghost" aria-label="Duplicar cadastro" title="Duplicar" onClick={onDuplicate}><svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0 2 2h2" /></svg></IconBtn><IconBtn size="sm" variant="danger-ghost" aria-label="Desativar cadastro" title="Desativar" onClick={onDeactivate}><svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="12" cy="12" r="9" /><path d="m7 7 10 10" /></svg></IconBtn></div></td>}
  </tr>
}

export function DimensionCrud({ nome, colunas, temAnoExercicio, initialRows = [], somenteLeitura = false }: DimensionCrudProps) {
  const [rows, setRows] = useState<DimensionRow[]>(initialRows)
  const [years, setYears] = useState(['Todos'])
  const [editing, setEditing] = useState<DimensionRow | null>(null)
  const [form, setForm] = useState<Record<string, string>>({})
  const [uniqueError, setUniqueError] = useState<string | undefined>()
  const codeColumn = colunas.find((column) => column.key.startsWith('cod_'))?.key
  const filtered = rows.filter((row) => !temAnoExercicio || years.includes('Todos') || years.includes(row.ano_exercicio))

  const openForm = (row?: DimensionRow) => {
    const next = row ?? Object.fromEntries([...colunas.map((column) => [column.key, '']), ['ano_exercicio', '2026'], ['id', crypto.randomUUID()], ['ativo', 'true']]) as DimensionRow
    setEditing(next)
    setForm(next)
    setUniqueError(undefined)
  }

  const updateField = (key: string, value: string) => {
    const next = { ...form, [key]: value }
    setForm(next)
    if (codeColumn && value && key === codeColumn) {
      const duplicate = rows.some((row) => row.id !== editing?.id && row[codeColumn] === value && (!temAnoExercicio || row.ano_exercicio === next.ano_exercicio))
      setUniqueError(duplicate ? `Já existe um registro com esta chave uq_${nome.toLowerCase().replace(/\s+/g, '_')}.` : undefined)
    }
  }

  const save = () => {
    if (!editing || uniqueError) return
    const next = { ...editing, ...form }
    setRows((current) => current.some((row) => row.id === editing.id) ? current.map((row) => row.id === editing.id ? next : row) : [...current, next])
    setEditing(null)
  }

  const duplicate = (row: DimensionRow) => {
    const code = codeColumn ? `${row[codeColumn]}-CÓPIA` : ''
    openForm({ ...row, id: crypto.randomUUID(), ...(codeColumn ? { [codeColumn]: code } : {}) })
  }

  return <><Card className="overflow-hidden"><div className="flex flex-col gap-4 border-b border-line px-5 py-4 sm:flex-row sm:items-center sm:justify-between"><div><h2 className="font-archivo text-lg font-black text-ink">{nome}</h2><p className="mt-0.5 text-sm text-ink-soft">{somenteLeitura ? 'Dimensão sincronizada pelo ETL.' : 'Cadastros dimensionais e chaves de referência.'}</p></div>{!somenteLeitura && <Btn variant="accent" onClick={() => openForm()}>+ Novo</Btn>}</div>{temAnoExercicio && <div className="border-b border-line bg-slate-50/70 px-5 py-4"><p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-muted">Ano exercício</p><MultiPillGroup options={['Todos', '2026', '2025', '2024', '2023']} selected={years} onChange={setYears} /></div>}<div className="overflow-x-auto"><table className="w-full min-w-[820px] text-left"><thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted"><tr>{colunas.map((column) => <th key={column.key} className="px-3 py-3 first:pl-5">{column.label}</th>)}<th className="px-3 py-3">Situação</th>{!somenteLeitura && <th className="px-4 py-3 text-right">Ações</th>}</tr></thead><tbody>{filtered.map((row) => <EditableTableRow key={row.id} row={row} columns={colunas} somenteLeitura={somenteLeitura} onEdit={() => openForm(row)} onDuplicate={() => duplicate(row)} onDeactivate={() => setRows((current) => current.map((item) => item.id === row.id ? { ...item, ativo: 'false' } : item))} />)}{filtered.length === 0 && <tr><td colSpan={colunas.length + (somenteLeitura ? 1 : 2)} className="p-10 text-center text-sm text-muted">Nenhum registro para os filtros selecionados.</td></tr>}</tbody></table></div></Card>{!somenteLeitura && <ProcessSlideOver open={Boolean(editing)} onClose={() => setEditing(null)} processNumber={`${editing && rows.some((row) => row.id === editing.id) ? 'Editar' : 'Novo'} · ${nome}`} details={editing ? <div className="space-y-4"><p className="text-sm text-ink-soft">Preencha os campos e valide a chave composta antes de salvar.</p>{temAnoExercicio && <TextInput label="Ano exercício" value={form.ano_exercicio ?? ''} onChange={(value) => updateField('ano_exercicio', value)} />}{colunas.map((column) => column.kind === 'foreignKey' ? <label key={column.key} className="flex flex-col gap-1.5 text-[11px] font-bold uppercase tracking-wider text-ink-soft">{column.label}<select value={form[column.key] ?? ''} onChange={(event) => updateField(column.key, event.target.value)} className="rounded-lg border border-line bg-white px-3.5 py-2.5 text-sm font-normal normal-case tracking-normal text-ink outline-none focus:border-brand focus:ring-2 focus:ring-brand/10"><option value="">Selecione…</option>{column.options?.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label> : <TextInput key={column.key} label={column.label} value={form[column.key] ?? ''} onChange={(value) => updateField(column.key, value)} error={column.key === codeColumn ? uniqueError : undefined} />)}<div className="flex justify-end gap-2 pt-3"><Btn variant="ghost" onClick={() => setEditing(null)}>Cancelar</Btn><Btn disabled={Boolean(uniqueError)} onClick={save}>Salvar cadastro</Btn></div></div> : null} history={<p className="text-sm text-ink-soft">Ações deste cadastro serão registradas no histórico de alterações.</p>} />}</>
}

const dimensions: DimensionCrudProps[] = [
  { nome: 'Órgãos', temAnoExercicio: true, colunas: [{ key: 'cod_orgao', label: 'Código' }, { key: 'sigla_orgao', label: 'Sigla' }, { key: 'desc_orgao', label: 'Descrição' }], initialRows: [{ id: '1', ativo: 'true', ano_exercicio: '2026', cod_orgao: '101', sigla_orgao: 'SMDHC', desc_orgao: 'Secretaria Municipal de Direitos Humanos e Cidadania' }] },
  { nome: 'Unidades', temAnoExercicio: true, colunas: [{ key: 'cod_unidade', label: 'Código' }, { key: 'sigla_unidade', label: 'Sigla' }, { key: 'nom_unidade', label: 'Nome' }, { key: 'sk_orgao', label: 'Órgão', kind: 'foreignKey', options: [{ value: '101', label: '101 · SMDHC' }, { value: '102', label: '102 · FUMCAD' }] }], initialRows: [{ id: '2', ativo: 'true', ano_exercicio: '2026', cod_unidade: '0101', sigla_unidade: 'CPM', nom_unidade: 'Coordenadoria de Políticas para Mulheres', sk_orgao: '101' }] },
  { nome: 'Funções', temAnoExercicio: true, colunas: [{ key: 'cod_funcao', label: 'Código' }, { key: 'desc_funcao', label: 'Descrição' }] },
  { nome: 'Subfunções', temAnoExercicio: true, colunas: [{ key: 'cod_subfuncao', label: 'Código' }, { key: 'desc_subfuncao', label: 'Descrição' }] },
  { nome: 'Programas', temAnoExercicio: true, colunas: [{ key: 'cod_programa', label: 'Código' }, { key: 'desc_programa', label: 'Descrição' }] },
  { nome: 'Projetos / Atividades', temAnoExercicio: true, colunas: [{ key: 'cod_projeto_atividade', label: 'Código' }, { key: 'desc_projeto_atividade', label: 'Descrição' }] },
  { nome: 'Despesas', temAnoExercicio: true, colunas: [{ key: 'cod_despesa', label: 'Código' }, { key: 'desc_despesa', label: 'Descrição' }] },
  { nome: 'Categorias', temAnoExercicio: true, colunas: [{ key: 'cod_categoria_despesa', label: 'Código' }, { key: 'desc_categoria_despesa', label: 'Descrição' }] },
  { nome: 'Grupos', temAnoExercicio: true, colunas: [{ key: 'cod_grupo_despesa', label: 'Código' }, { key: 'desc_grupo_despesa', label: 'Descrição' }] },
  { nome: 'Modalidades', temAnoExercicio: true, colunas: [{ key: 'cod_modalidade', label: 'Código' }, { key: 'desc_modalidade', label: 'Descrição' }] },
  { nome: 'Elementos', temAnoExercicio: true, colunas: [{ key: 'cod_elemento', label: 'Código' }, { key: 'desc_elemento', label: 'Descrição' }] },
  { nome: 'Subelementos', temAnoExercicio: true, colunas: [{ key: 'cod_subelemento', label: 'Código' }, { key: 'desc_subelemento', label: 'Descrição' }] },
  { nome: 'Itens', temAnoExercicio: true, colunas: [{ key: 'cod_item_despesa', label: 'Código' }, { key: 'desc_item_despesa', label: 'Descrição' }] },
  { nome: 'Fontes', temAnoExercicio: true, colunas: [{ key: 'cod_fonte', label: 'Código' }, { key: 'desc_fonte', label: 'Descrição' }] },
  { nome: 'Empresas', temAnoExercicio: true, colunas: [{ key: 'cod_empresa', label: 'Código' }, { key: 'nom_empresa', label: 'Nome' }] },
  { nome: 'Tipos Credor Orçamentário', temAnoExercicio: true, colunas: [{ key: 'cod_tipo_credor_orcamentario', label: 'Código' }, { key: 'desc_tipo_credor_orcamentario', label: 'Descrição' }] },
  { nome: 'Tempo', temAnoExercicio: true, somenteLeitura: true, colunas: [{ key: 'cod_tempo', label: 'Código' }, { key: 'desc_tempo', label: 'Descrição' }], initialRows: [{ id: 'tempo-1', ativo: 'true', ano_exercicio: '2026', cod_tempo: '20261001', desc_tempo: '01/10/2026' }] },
]

export function Cadastros() {
  const [selected, setSelected] = useState(0)
  const dimension = dimensions[selected]
  return <div className="mx-auto w-full max-w-[1440px] px-4 pb-10 pt-6 sm:px-6 lg:px-8"><div className="flex flex-col justify-between gap-4 border-l-2 border-brand pl-4 sm:flex-row sm:items-end"><div><p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">Administração</p><h1 className="mt-1 font-archivo text-2xl font-black tracking-tight text-ink">Cadastros</h1><p className="mt-1 text-sm text-ink-soft">Mantenha as dimensões que estruturam a execução orçamentária.</p></div><div className="flex w-full flex-wrap gap-1 rounded-lg border border-line bg-white p-1 sm:max-w-2xl sm:justify-end">{dimensions.map((item, index) => <button key={item.nome} type="button" onClick={() => setSelected(index)} className={cn('rounded-md px-3 py-1.5 text-sm font-semibold transition-colors', selected === index ? 'bg-brand text-white' : 'text-ink-soft hover:bg-slate-50')}>{item.nome}</button>)}</div></div><div className="mt-6"><DimensionCrud {...dimension} /></div></div>
}

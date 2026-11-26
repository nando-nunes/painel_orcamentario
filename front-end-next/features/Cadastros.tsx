'use client'

import { useState } from 'react'
import { ErroApi } from '@/components/ErroApi'
import { useAnoExercicioDisponivel } from '@/hooks/useAnoExercicioDisponivel'
import { useCatalogo, type RecursoCatalogo } from '@/hooks/useCatalogo'
import type { FiltrosView, LinhaView } from '@/lib/api'
import { BaseCard as Card, Btn } from '@/lib/atoms'
import { combinarFiltros, filtroDeSelecao, type SelecaoFiltro } from '@/lib/filtrosView'
import { formatarIntervalo, paginaDoDeslocamento, podeAvancarPagina, podeVoltarPagina } from '@/lib/paginacao'
import { cn } from '@/lib/ui'

type AbaCatalogoConfig = {
  recurso: RecursoCatalogo
  label: string
  temAnoExercicio: boolean
  colunas: { key: string; label: string }[]
}

const LIMITE = 100

const ABAS: AbaCatalogoConfig[] = [
  {
    recurso: 'catalogo_orgao_unidade',
    label: 'Órgãos e Unidades',
    temAnoExercicio: true,
    colunas: [
      { key: 'ano_exercicio', label: 'Exercício' },
      { key: 'cod_orgao', label: 'Cód. órgão' },
      { key: 'sigla_orgao', label: 'Sigla' },
      { key: 'desc_orgao', label: 'Órgão' },
      { key: 'cod_unidade', label: 'Cód. unidade' },
      { key: 'desc_unidade', label: 'Unidade' },
      { key: 'cod_empresa', label: 'Cód. empresa' },
      { key: 'nom_empresa', label: 'Empresa' },
    ],
  },
  {
    recurso: 'catalogo_programatico',
    label: 'Programático',
    temAnoExercicio: true,
    colunas: [
      { key: 'ano_exercicio', label: 'Exercício' },
      { key: 'tipo_classificador', label: 'Classificador' },
      { key: 'codigo', label: 'Código' },
      { key: 'descricao', label: 'Descrição' },
      { key: 'tipo_pa', label: 'Tipo PA' },
    ],
  },
  {
    recurso: 'catalogo_natureza_despesa',
    label: 'Natureza da despesa',
    temAnoExercicio: true,
    colunas: [
      { key: 'ano_exercicio', label: 'Exercício' },
      { key: 'nk_natureza', label: 'Natureza' },
      { key: 'desc_natureza', label: 'Descrição' },
      { key: 'cod_categoria', label: 'Cód. categoria' },
      { key: 'desc_categoria', label: 'Categoria' },
      { key: 'cod_grupo', label: 'Cód. grupo' },
      { key: 'desc_grupo', label: 'Grupo' },
      { key: 'cod_modalidade', label: 'Cód. modalidade' },
      { key: 'desc_modalidade', label: 'Modalidade' },
      { key: 'cod_elemento', label: 'Cód. elemento' },
      { key: 'desc_elemento', label: 'Elemento' },
      { key: 'cod_subelemento', label: 'Cód. subelemento' },
      { key: 'desc_subelemento', label: 'Subelemento' },
      { key: 'cod_item_despesa', label: 'Cód. item' },
      { key: 'desc_item_despesa', label: 'Item' },
    ],
  },
  {
    recurso: 'catalogo_fonte_recurso',
    label: 'Fonte de recurso',
    temAnoExercicio: true,
    colunas: [
      { key: 'ano_exercicio', label: 'Exercício' },
      { key: 'cod_fonte_recurso', label: 'Cód. fonte' },
      { key: 'desc_fonte_recurso', label: 'Fonte' },
      { key: 'cod_exercicio_fonte', label: 'Cód. exercício fonte' },
      { key: 'desc_exercicio_fonte', label: 'Exercício fonte' },
      { key: 'cod_destinacao_recurso', label: 'Cód. destinação' },
      { key: 'desc_destinacao_recurso', label: 'Destinação' },
      { key: 'cod_vinculacao_pmsp', label: 'Cód. vinculação PMSP' },
      { key: 'desc_vinculacao_pmsp', label: 'Vinculação PMSP' },
    ],
  },
  {
    recurso: 'catalogo_conta_receita',
    label: 'Conta de receita',
    temAnoExercicio: true,
    colunas: [
      { key: 'ano_exercicio', label: 'Exercício' },
      { key: 'cod_receita', label: 'Código' },
      { key: 'desc_receita', label: 'Descrição' },
    ],
  },
  {
    recurso: 'catalogo_credor',
    label: 'Credores',
    temAnoExercicio: false,
    colunas: [
      { key: 'credor_exibicao', label: 'Credor' },
      { key: 'cnpj_credor', label: 'CNPJ' },
    ],
  },
]

function exibir(valor: unknown): string {
  return valor === null || valor === undefined || valor === '' ? '—' : String(valor)
}

function AbaCatalogo({ config }: { config: AbaCatalogoConfig }) {
  const { recurso, temAnoExercicio, colunas } = config
  // `null` = o usuário ainda não escolheu; vale o ano mais recente (ou "Todos" se a descoberta falhar).
  const [anoEscolhido, setAnoEscolhido] = useState<SelecaoFiltro>(null)
  const [pagina, setPagina] = useState(1)

  const { anoMaisRecente, anos, pronto } = useAnoExercicioDisponivel(recurso, 'ano_exercicio')
  const anoSelecionado: SelecaoFiltro = anoEscolhido ?? anoMaisRecente ?? 'Todos'

  const filtros = (temAnoExercicio ? combinarFiltros(filtroDeSelecao('ano_exercicio', anoSelecionado)) : {}) as FiltrosView<LinhaView<RecursoCatalogo>>
  const { data, loading, error } = useCatalogo(recurso, filtros, pagina, { limite: LIMITE, habilitado: !temAnoExercicio || pronto })

  const itens = (data?.itens ?? []) as Record<string, unknown>[]
  const estado = { deslocamento: data?.deslocamento ?? (pagina - 1) * LIMITE, limite: LIMITE, total: data?.total ?? null }
  const paginaAtual = paginaDoDeslocamento(estado.deslocamento, LIMITE)

  const escolherAno = (valor: SelecaoFiltro) => {
    setAnoEscolhido(valor)
    setPagina(1)
  }

  return (
    <Card className="overflow-hidden">
      <div className="border-b border-line px-5 py-4">
        <h2 className="font-archivo text-lg font-black text-ink">{config.label}</h2>
        <p className="mt-0.5 text-sm text-ink-soft">Dimensão sincronizada pelo ETL. Somente leitura.</p>
      </div>
      {temAnoExercicio && (
        <div className="border-b border-line bg-slate-50/70 px-5 py-4">
          <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-muted">Ano exercício</p>
          <div className="flex flex-wrap gap-2">
            {(['Todos', ...anos] as SelecaoFiltro[]).map((opcao) => {
              const ativo = opcao === anoSelecionado
              return (
                <button
                  key={String(opcao)}
                  type="button"
                  aria-pressed={ativo}
                  disabled={!pronto}
                  onClick={() => escolherAno(opcao)}
                  className={cn('rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors disabled:opacity-50', ativo ? 'border-brand bg-brand text-white' : 'border-line bg-white text-ink-soft hover:bg-slate-50')}
                >
                  {opcao}
                </button>
              )
            })}
          </div>
        </div>
      )}
      {error ? (
        <div className="p-5"><ErroApi erro={error} /></div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-left">
            <thead className="bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-muted">
              <tr>{colunas.map((coluna) => <th key={coluna.key} className="px-3 py-3 first:pl-5">{coluna.label}</th>)}</tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={colunas.length} className="p-10 text-center text-sm text-muted">Carregando…</td></tr>
              ) : itens.length === 0 ? (
                <tr><td colSpan={colunas.length} className="p-10 text-center text-sm text-muted">Nenhum registro encontrado.</td></tr>
              ) : (
                itens.map((linha, indice) => (
                  <tr key={`${estado.deslocamento}-${indice}`} className="border-t border-line text-sm transition-colors hover:bg-slate-50">
                    {colunas.map((coluna) => (
                      <td key={coluna.key} className={cn('px-3 py-3.5 text-ink-soft first:pl-5', coluna.key.startsWith('cod_') && 'font-mono text-xs text-ink')}>{exibir(linha[coluna.key])}</td>
                    ))}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3 text-sm text-ink-soft">
        <span>{data && !loading ? formatarIntervalo(estado, itens.length) : ''}</span>
        <div className="flex items-center gap-2">
          <Btn variant="ghost" disabled={loading || !podeVoltarPagina(estado)} onClick={() => setPagina((p) => Math.max(1, p - 1))}>Anterior</Btn>
          <span className="text-xs">Página {paginaAtual}</span>
          <Btn variant="ghost" disabled={loading || !podeAvancarPagina(estado) || itens.length === 0} onClick={() => setPagina((p) => p + 1)}>Próxima</Btn>
        </div>
      </div>
    </Card>
  )
}

export function Cadastros() {
  const [selecionada, setSelecionada] = useState(0)
  const aba = ABAS[selecionada]
  return (
    <div className="mx-auto w-full max-w-[1440px] px-4 pb-10 pt-6 sm:px-6 lg:px-8">
      <div className="flex flex-col justify-between gap-4 border-l-2 border-brand pl-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand">Administração</p>
          <h1 className="mt-1 font-archivo text-2xl font-black tracking-tight text-ink">Cadastros</h1>
          <p className="mt-1 text-sm text-ink-soft">Consulte os catálogos que estruturam a execução orçamentária.</p>
        </div>
        <div className="flex w-full flex-wrap gap-1 rounded-lg border border-line bg-white p-1 sm:max-w-2xl sm:justify-end">
          {ABAS.map((item, indice) => (
            <button key={item.recurso} type="button" onClick={() => setSelecionada(indice)} className={cn('rounded-md px-3 py-1.5 text-sm font-semibold transition-colors', selecionada === indice ? 'bg-brand text-white' : 'text-ink-soft hover:bg-slate-50')}>{item.label}</button>
          ))}
        </div>
      </div>
      <div className="mt-6"><AbaCatalogo key={aba.recurso} config={aba} /></div>
    </div>
  )
}

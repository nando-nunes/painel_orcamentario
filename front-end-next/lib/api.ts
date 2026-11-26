import type {
  ControleCarga,
  DCredor,
  ErroRegistroCarga,
  EmendaComDimensoes,
  FatoDotacaoSnapshot,
  FatoEmpenho,
  StgRawJson,
  VwStgJsonFazenda,
  VwExecucaoOrgao,
} from '@/data/schema'
import type { ContratoCadastrado } from '@/data/mock'
import { buildEmendas, buildDotacoesTree, buildKpis, buildProcessos, buildFornecedores } from '@/lib/mappers'

import type { components } from '@/lib/api-types'

type Schemas = components['schemas']

/** Erro de validação estruturado, como vem em `erros` (RFC 9457) ou em `detail` (422 do FastAPI). */
export type ErroCampo = Record<string, unknown>

export class ApiError extends Error {
  /** Resumo curto do problema (RFC 9457 `title`). */
  readonly title: string
  /** Explicação desta ocorrência (RFC 9457 `detail`), ou null. */
  readonly detail: string | null
  /** Detalhes estruturados de erros de validação, ou null. */
  readonly erros: ErroCampo[] | null

  constructor(
    public readonly status: number,
    problema: { title: string; detail: string | null; erros: ErroCampo[] | null },
    public readonly data: unknown = null,
  ) {
    super(problema.detail ?? problema.title)
    this.name = 'ApiError'
    this.title = problema.title
    this.detail = problema.detail
    this.erros = problema.erros
  }
}

export type FiltrosOrcamentarios = Record<string, string | number | boolean | null | undefined>

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? '/api/smdhc'

function lerProblema(
  payload: unknown,
  isJson: boolean,
  fallbackTitulo: string,
): { title: string; detail: string | null; erros: ErroCampo[] | null } {
  if (!isJson || !payload || typeof payload !== 'object') {
    return { title: fallbackTitulo, detail: null, erros: null }
  }
  const campos = payload as Record<string, unknown>
  const title = typeof campos.title === 'string' ? campos.title : fallbackTitulo
  const detail = typeof campos.detail === 'string' ? campos.detail : null
  // O FastAPI devolve a lista de erros de validação no próprio `detail`.
  const bruto = Array.isArray(campos.erros) ? campos.erros : Array.isArray(campos.detail) ? campos.detail : null
  const erros = bruto ? (bruto as ErroCampo[]) : null
  return { title, detail, erros }
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const url = `${API_BASE_URL.replace(/\/$/, '')}/${path.replace(/^\//, '')}`
  const response = await fetch(url, {
    ...init,
    headers: {
      Accept: 'application/json',
      ...init.headers,
    },
  })

  const contentType = response.headers.get('content-type') ?? ''
  const isJson = contentType.includes('application/json') || contentType.includes('application/problem+json')
  const payload = isJson ? await response.json() : await response.text()

  if (!response.ok) {
    const problema = lerProblema(
      payload,
      isJson,
      `Falha na requisição ${init.method ?? 'GET'} ${path} (HTTP ${response.status})`,
    )
    throw new ApiError(response.status, problema, payload)
  }

  return payload as T
}

/* Views /v1 ---------------------------------------------------------------- */

/** Recurso de cada view em /v1/<recurso>, com a linha que ele devolve. */
export type LinhasPorRecurso = {
  catalogo_conta_receita: Schemas['LinhaCatalogoContaReceita']
  catalogo_credor: Schemas['LinhaCatalogoCredor']
  catalogo_fonte_recurso: Schemas['LinhaCatalogoFonteRecurso']
  catalogo_natureza_despesa: Schemas['LinhaCatalogoNaturezaDespesa']
  catalogo_orgao_unidade: Schemas['LinhaCatalogoOrgaoUnidade']
  catalogo_programatico: Schemas['LinhaCatalogoProgramatico']
  compromisso_pagar_atual: Schemas['LinhaCompromissoPagarAtual']
  contrato_atual: Schemas['LinhaContratoAtual']
  contrato_evento: Schemas['LinhaContratoEvento']
  contrato_indice_anual: Schemas['LinhaContratoIndiceAnual']
  contrato_mensal: Schemas['LinhaContratoMensal']
  despesa_credor: Schemas['LinhaDespesaCredor']
  despesa_sof: Schemas['LinhaDespesaSof']
  dotacao_atual: Schemas['LinhaDotacaoAtual']
  empenho_atual: Schemas['LinhaEmpenhoAtual']
  empenho_mensal: Schemas['LinhaEmpenhoMensal']
  execucao_anual: Schemas['LinhaExecucaoAnual']
  execucao_orgao: Schemas['LinhaExecucaoOrgao']
  liquidacao: Schemas['LinhaLiquidacao']
  movimento_receita: Schemas['LinhaMovimentoReceita']
  reconciliacao_painel_api_sof: Schemas['LinhaReconciliacaoPainelApiSof']
  reserva_atual: Schemas['LinhaReservaAtual']
}

export type RecursoView = keyof LinhasPorRecurso
export type LinhaView<R extends RecursoView> = LinhasPorRecurso[R]

/** Filtro por igualdade: uma coluna, um valor. A API não aceita outro tipo de filtro. */
export type FiltrosView<L> = { [K in keyof L]?: string | number | boolean }

export type OpcoesListagem = {
  limite?: number
  deslocamento?: number
  /** Colunas de ordenação; prefixo "-" inverte a ordem. */
  ordenar_por?: string[]
  incluir_total?: boolean
}

export type PaginaView<L> = {
  recurso: string
  limite: number
  deslocamento: number
  total: number | null
  itens: L[]
}

/**
 * Lista uma view de /v1/<recurso> com paginação e filtros por igualdade.
 * Devolve ApiError quando a API recusa o filtro, a coluna ou o limite (422).
 */
export async function listarView<R extends RecursoView>(
  recurso: R,
  filtros: FiltrosView<LinhaView<R>> = {},
  opcoes: OpcoesListagem = {},
): Promise<PaginaView<LinhaView<R>>> {
  const query = new URLSearchParams()
  for (const [coluna, valor] of Object.entries(filtros)) {
    if (valor !== undefined) query.set(coluna, String(valor))
  }
  if (opcoes.limite !== undefined) query.set('limite', String(opcoes.limite))
  if (opcoes.deslocamento !== undefined) query.set('deslocamento', String(opcoes.deslocamento))
  if (opcoes.incluir_total !== undefined) query.set('incluir_total', String(opcoes.incluir_total))
  for (const coluna of opcoes.ordenar_por ?? []) query.append('ordenar_por', coluna)

  const qs = query.toString()
  return request<PaginaView<LinhaView<R>>>(`/v1/${recurso}${qs ? `?${qs}` : ''}`)
}

export const getDotacoesAtuais = async (_filtros: FiltrosOrcamentarios = {}): Promise<FatoDotacaoSnapshot[]> => {
  console.warn('getDotacoesAtuais aguardando integração com a API Python (/v1/dotacao_atual).')
  return []
}

export const getEmpenhosPorAno = async (_ano: number, _filtros: FiltrosOrcamentarios = {}): Promise<FatoEmpenho[]> => {
  console.warn('getEmpenhosPorAno aguardando integração com a API Python (/v1/empenho_atual).')
  return []
}

export const getCredores = async (_query = ''): Promise<DCredor[]> => {
  console.warn('getCredores aguardando integração com a API Python (/v1/catalogo_credor).')
  return []
}

export const getCargas = async (): Promise<ControleCarga[]> => {
  console.warn('getCargas aguardando integração com a API Python (/painel/api/resumo).')
  return []
}

export const getErrosCarga = async (_id: string | number): Promise<ErroRegistroCarga[]> => {
  console.warn('getErrosCarga aguardando integração com a API Python (/painel/api/cargas/{id_carga}).')
  return []
}

export const getErrosCargaFiltrados = async (): Promise<ErroRegistroCarga[]> => {
  console.warn('getErrosCargaFiltrados aguardando integração com a API Python (/painel/api/erros).')
  return []
}

export const getStagingFazenda = async (): Promise<StgRawJson[]> => {
  console.warn('getStagingFazenda aguardando integração com a API Python (/painel/api/staging).')
  return []
}

export const getStagingRawJson = async (): Promise<StgRawJson[]> => {
  console.warn('getStagingRawJson aguardando integração com a API Python (/painel/api/staging).')
  return []
}

export const getVwStgJsonFazenda = async (): Promise<VwStgJsonFazenda[]> => {
  console.warn('getVwStgJsonFazenda aguardando integração com a API Python (/v1/reconciliacao_painel_api_sof).')
  return []
}

export const getSnapshots = async (): Promise<FatoDotacaoSnapshot[]> => {
  console.warn('getSnapshots aguardando integração com a API Python (/v1/dotacao_atual).')
  return []
}

export const getVwExecucaoOrgao = async (): Promise<VwExecucaoOrgao[]> => {
  console.warn('getVwExecucaoOrgao aguardando integração com a API Python (/v1/execucao_orgao).')
  return []
}

export const getDotacoesTree = async () => {
  console.warn('getDotacoesTree aguardando integração com a API Python (/v1/dashboard/dotacoes-arvore).')
  return buildDotacoesTree([])
}

export const getKpis = async () => {
  console.warn('getKpis aguardando integração com a API Python (/v1/dashboard/kpis).')
  return buildKpis([])
}

export const getProcessos = async () => {
  console.warn('getProcessos aguardando integração com a API Python (/v1/dashboard/processos).')
  return buildProcessos([])
}

export const getFornecedoresDashboard = async () => {
  console.warn('getFornecedoresDashboard aguardando integração com a API Python (/v1/dashboard/fornecedores).')
  return buildFornecedores([])
}

export const getEmendas = async (): Promise<EmendaComDimensoes[]> => {
  console.warn('getEmendas aguardando integração com a API Python (/v1/dashboard/emendas).')
  return buildEmendas([]) as EmendaComDimensoes[]
}

export const getContratos = async (): Promise<ContratoCadastrado[]> => {
  console.warn('getContratos aguardando integração com a API Python (/v1/contrato_atual).')
  return []
}

export const createContrato = async (_contrato: ContratoCadastrado): Promise<ContratoCadastrado | null> => {
  console.warn('createContrato aguardando integração com a API Python (/admin/api/contratos).')
  return null
}

export const updateContrato = async (_id: string, _contrato: ContratoCadastrado): Promise<ContratoCadastrado | null> => {
  console.warn('updateContrato aguardando integração com a API Python (/admin/api/contratos).')
  return null
}

export const deleteContrato = async (_id: string): Promise<null> => {
  console.warn('deleteContrato aguardando integração com a API Python (/admin/api/contratos).')
  return null
}

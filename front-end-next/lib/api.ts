import type {
  DetalheCarga,
  FatoDotacaoSnapshot,
  ResumoPainel,
} from '@/data/schema'
import type { ContratoCadastrado } from '@/data/mock'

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

/* Painel de ETL (/painel/api/*), somente leitura ---------------------------- */

/** Resumo das últimas `ultimas` cargas, com KPIs. */
export async function getResumoPainel(ultimas: number): Promise<ResumoPainel> {
  return request<ResumoPainel>(`/painel/api/resumo?ultimas=${ultimas}`)
}

/** Uma carga, com até `limiteItens` requisições e até `limiteItens` rejeições. */
export async function getDetalheCarga(idCarga: number, limiteItens: number): Promise<DetalheCarga> {
  return request<DetalheCarga>(`/painel/api/cargas/${idCarga}?limite_itens=${limiteItens}`)
}

export type TipoExportacaoPainel = 'cargas' | 'requisicoes' | 'erros'

/**
 * URL de download de `/painel/api/exportar/{tipo}`. Sem `idCarga`, o servidor devolve as linhas
 * mais recentes. Com `idCarga`, devolve a carga inteira.
 */
export function urlExportacaoPainel(tipo: TipoExportacaoPainel, formato: 'csv' | 'json', idCarga?: number): string {
  const query = new URLSearchParams({ formato })
  if (idCarga !== undefined) query.set('id_carga', String(idCarga))
  return `${API_BASE_URL.replace(/\/$/, '')}/painel/api/exportar/${tipo}?${query.toString()}`
}

/* Visão Executiva (/v1/dashboard/*), somente leitura ----------------------- */

export type FonteDashboard = Schemas['FonteDashboard']
export type AnoDashboard = Schemas['AnoDashboard']
export type ProjetoAtividadeDashboard = Schemas['ProjetoAtividadeDashboard']
export type RespostaFiltrosDashboard = Schemas['RespostaFiltrosDashboard']
export type CartaoKpi = Schemas['CartaoKpi']
export type MetricasOrgao = Schemas['MetricasOrgao']
export type RespostaKpisDashboard = Schemas['RespostaKpisDashboard']
export type NoProjetoAtividade = Schemas['NoProjetoAtividade']
export type NoNaturezaDespesa = Schemas['NoNaturezaDespesa']
export type RespostaArvoreDotacoes = Schemas['RespostaArvoreDotacoes']

/**
 * Filtros de /kpis e /dotacoes-arvore. Lista vazia é "sem filtro"; cada código vira um
 * parâmetro repetido, que a API trata como IN. O mês só existe na fonte despesa_sof.
 */
export type FiltrosDashboard = {
  ano_execucao: number
  mes_referencia?: number | null
  cod_orgao?: readonly string[]
  cod_projeto_atividade?: readonly string[]
}

/** Query string estável: a mesma seleção em outra ordem gera o mesmo texto. */
export function consultaDashboard(filtros: FiltrosDashboard): string {
  const query = new URLSearchParams()
  query.set('ano_execucao', String(filtros.ano_execucao))
  if (filtros.mes_referencia != null) query.set('mes_referencia', String(filtros.mes_referencia))
  for (const codigo of [...(filtros.cod_orgao ?? [])].sort()) query.append('cod_orgao', codigo)
  for (const codigo of [...(filtros.cod_projeto_atividade ?? [])].sort()) {
    query.append('cod_projeto_atividade', codigo)
  }
  return query.toString()
}

/** Anos, a fonte de cada um e as opções de filtro. */
export async function getFiltrosDashboard(): Promise<RespostaFiltrosDashboard> {
  return request<RespostaFiltrosDashboard>('/v1/dashboard/filtros')
}

/** Os oito cartões e as métricas por órgão ("Ver por órgão"). */
export async function getKpisDashboard(filtros: FiltrosDashboard): Promise<RespostaKpisDashboard> {
  return request<RespostaKpisDashboard>(`/v1/dashboard/kpis?${consultaDashboard(filtros)}`)
}

/** Árvore PA → natureza. Na fonte despesa_sof, vem com disponivel=false e o motivo. */
export async function getArvoreDotacoes(filtros: FiltrosDashboard): Promise<RespostaArvoreDotacoes> {
  return request<RespostaArvoreDotacoes>(`/v1/dashboard/dotacoes-arvore?${consultaDashboard(filtros)}`)
}

/* Processo SEI (/v1/dashboard/processos), somente leitura ------------------- */

export type RespostaBuscaProcessos = Schemas['RespostaBuscaProcessos']
export type ItemBuscaProcesso = Schemas['ItemBuscaProcesso']
export type RespostaProcessoSei = Schemas['RespostaProcessoSei']

export type OpcoesProcessoSei = {
  /** Ano dos empenhos listados; sem ele, o servidor escolhe o mais recente do processo. */
  ano_empenho?: number | null
  limite_empenhos?: number
  deslocamento_empenhos?: number
}

/**
 * Busca processos por número SEI (formatado ou só dígitos), credor ou objeto.
 * A API exige 3 ou mais caracteres; `q` vazio devolve os mais recentes e o total do catálogo.
 */
export async function getBuscaProcessos(q: string, limite = 8): Promise<RespostaBuscaProcessos> {
  const query = new URLSearchParams()
  const termo = q.trim()
  if (termo) query.set('q', termo)
  query.set('limite', String(limite))
  return request<RespostaBuscaProcessos>(`/v1/dashboard/processos?${query.toString()}`)
}

/**
 * Detalhe de um processo. O caminho aceita só os 16 dígitos: o formato com "/" quebra a rota
 * no proxy do Next, então qualquer pontuação do número SEI é removida aqui.
 */
export async function getProcessoSei(
  codProcesso: string,
  opcoes: OpcoesProcessoSei = {},
): Promise<RespostaProcessoSei> {
  const query = new URLSearchParams()
  if (opcoes.ano_empenho != null) query.set('ano_empenho', String(opcoes.ano_empenho))
  if (opcoes.limite_empenhos !== undefined) query.set('limite_empenhos', String(opcoes.limite_empenhos))
  if (opcoes.deslocamento_empenhos !== undefined) {
    query.set('deslocamento_empenhos', String(opcoes.deslocamento_empenhos))
  }
  const digitos = codProcesso.replace(/\D/g, '')
  const qs = query.toString()
  return request<RespostaProcessoSei>(`/v1/dashboard/processos/${digitos}${qs ? `?${qs}` : ''}`)
}

/* Fornecedores (/v1/dashboard/fornecedores), somente leitura ---------------- */

export type RespostaListaFornecedores = Schemas['RespostaListaFornecedores']
export type ItemFornecedor = Schemas['ItemFornecedor']
export type RespostaDetalheFornecedor = Schemas['RespostaDetalheFornecedor']

export type FiltrosFornecedores = {
  /** Ano dos empenhos. `null` ou ausente é "Todos os anos": o parâmetro não é enviado. */
  ano_empenho?: number | null
  /** Um `cod_elemento` por tag selecionada (`-1` é "não informado"). Vazio é "sem filtro". */
  cod_elemento?: readonly string[]
  /** Só `true` é enviado: mantém os fornecedores com valor pago no recorte. */
  apenas_pagos?: boolean
  /** Nome (3 ou mais caracteres) ou CNPJ (3 ou mais dígitos). Vazio não é enviado. */
  q?: string
  limite?: number
  deslocamento?: number
}

export type OpcoesFornecedor = {
  /** Ano dos empenhos do detalhe; sem ele, o servidor usa todo o cache. */
  ano_empenho?: number | null
  limite_empenhos?: number
  deslocamento_empenhos?: number
}

/**
 * Lista de fornecedores agregados por CNPJ, com tags, totais e anos disponíveis.
 * Cada código de `cod_elemento` vira um parâmetro repetido, que a API trata como IN.
 * O limite mínimo da busca (`q`) fica por conta de quem chama: a API devolve 422 abaixo dele.
 */
export async function getFornecedores(filtros: FiltrosFornecedores = {}): Promise<RespostaListaFornecedores> {
  const query = new URLSearchParams()
  const termo = filtros.q?.trim()
  if (termo) query.set('q', termo)
  for (const codigo of filtros.cod_elemento ?? []) query.append('cod_elemento', codigo)
  if (filtros.apenas_pagos) query.set('apenas_pagos', 'true')
  if (filtros.ano_empenho != null) query.set('ano_empenho', String(filtros.ano_empenho))
  if (filtros.limite !== undefined) query.set('limite', String(filtros.limite))
  if (filtros.deslocamento !== undefined) query.set('deslocamento', String(filtros.deslocamento))
  const qs = query.toString()
  return request<RespostaListaFornecedores>(`/v1/dashboard/fornecedores${qs ? `?${qs}` : ''}`)
}

/**
 * Detalhe de um fornecedor. O caminho aceita só os 14 dígitos: o CNPJ pontuado (com "/") quebra a
 * rota no proxy do Next, então toda pontuação é removida aqui. Sem 14 dígitos, a chamada é
 * rejeitada sem enviar requisição, e a mensagem não repete o texto recebido (pode ser um CPF).
 */
export async function getFornecedor(
  cnpj: string,
  opcoes: OpcoesFornecedor = {},
): Promise<RespostaDetalheFornecedor> {
  const digitos = cnpj.replace(/\D/g, '')
  if (!/^\d{14}$/.test(digitos)) {
    throw new Error('CNPJ inválido: informe os 14 dígitos do CNPJ.')
  }
  const query = new URLSearchParams()
  if (opcoes.ano_empenho != null) query.set('ano_empenho', String(opcoes.ano_empenho))
  if (opcoes.limite_empenhos !== undefined) query.set('limite_empenhos', String(opcoes.limite_empenhos))
  if (opcoes.deslocamento_empenhos !== undefined) {
    query.set('deslocamento_empenhos', String(opcoes.deslocamento_empenhos))
  }
  const qs = query.toString()
  return request<RespostaDetalheFornecedor>(`/v1/dashboard/fornecedores/${digitos}${qs ? `?${qs}` : ''}`)
}

/* Emendas (/v1/dashboard/emendas), somente leitura -------------------------- */

export type RespostaEmpenhosEmendas = Schemas['RespostaEmpenhosEmendas']
export type ItemEmpenhoEmenda = Schemas['ItemEmpenhoEmenda']
/** Linha de `dotacao_atual`, a fonte da Lista_Emendas (`listarView('dotacao_atual', …)`). */
export type LinhaDotacaoAtual = Schemas['LinhaDotacaoAtual']

export type FiltrosEmpenhosEmendas = {
  /** Ano dos empenhos. `null` ou ausente consulta todos os anos do cache: o parâmetro não é enviado. */
  ano_empenho?: number | null
  /** PA único. `null` ou ausente devolve as notas de todos os PAs com emenda: o parâmetro não é enviado. */
  cod_projeto_atividade?: string | null
  limite?: number
  deslocamento?: number
}

/**
 * Notas de empenho de emenda parlamentar, mais recentes primeiro, com os totais do recorte inteiro.
 * Só os parâmetros recebidos vão à API; os padrões de `limite` (200) e `deslocamento` (0) são do servidor.
 */
export async function getEmpenhosEmendas(filtros: FiltrosEmpenhosEmendas = {}): Promise<RespostaEmpenhosEmendas> {
  const query = new URLSearchParams()
  if (filtros.ano_empenho != null) query.set('ano_empenho', String(filtros.ano_empenho))
  if (filtros.cod_projeto_atividade != null) query.set('cod_projeto_atividade', filtros.cod_projeto_atividade)
  if (filtros.limite !== undefined) query.set('limite', String(filtros.limite))
  if (filtros.deslocamento !== undefined) query.set('deslocamento', String(filtros.deslocamento))
  const qs = query.toString()
  return request<RespostaEmpenhosEmendas>(`/v1/dashboard/emendas/empenhos${qs ? `?${qs}` : ''}`)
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


export const getSnapshots = async (): Promise<FatoDotacaoSnapshot[]> => {
  console.warn('getSnapshots aguardando integração com a API Python (/v1/dotacao_atual).')
  return []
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

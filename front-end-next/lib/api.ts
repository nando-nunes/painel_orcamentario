import type {
  ControleCarga,
  DCredor,
  ErroRegistroCarga,
  EmendaComDimensoes,
  FatoDotacaoSnapshot,
  FatoEmpenho,
  NeonInvitation,
  NeonMember,
  NeonOrganization,
  NeonSession,
  NeonUser,
  StgRawJson,
  VwStgJsonFazenda,
  VwExecucaoOrgao,
} from '@/data/schema'
import type { ContratoCadastrado } from '@/data/mock'
import { buildEmendas, buildDotacoesTree, buildKpis, buildProcessos, buildFornecedores } from '@/lib/mappers'

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly data: unknown = null,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

export type FiltrosOrcamentarios = Record<string, string | number | boolean | null | undefined>

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? '/api/smdhc'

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
    const message =
      isJson && payload && typeof payload === 'object' && 'detail' in payload && typeof payload.detail === 'string'
        ? payload.detail
        : `Falha na requisição ${init.method ?? 'GET'} ${path} (HTTP ${response.status})`
    throw new ApiError(response.status, message, payload)
  }

  return payload as T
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

export type OrganizationMember = NeonMember & { user: NeonUser }

export const getOrganizationMembers = async (): Promise<OrganizationMember[]> => {
  console.warn('getOrganizationMembers aguardando definição de autenticação (Entra ID).')
  return []
}

export const getOrganizationInvitations = async (): Promise<NeonInvitation[]> => {
  console.warn('getOrganizationInvitations aguardando definição de autenticação (Entra ID).')
  return []
}

export const getOrganization = async (): Promise<NeonOrganization | null> => {
  console.warn('getOrganization aguardando definição de autenticação (Entra ID).')
  return null
}

export const getActiveSessions = async (): Promise<NeonSession[]> => {
  console.warn('getActiveSessions aguardando definição de autenticação (Entra ID).')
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

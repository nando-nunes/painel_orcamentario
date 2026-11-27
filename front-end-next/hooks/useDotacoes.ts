'use client'
import { consultaDashboard, getArvoreDotacoes, type FiltrosDashboard, type RespostaArvoreDotacoes } from '@/lib/api'
import { useApi, type UseApiResult } from './useApi'

/**
 * Árvore de dotações de /v1/dashboard/dotacoes-arvore para os filtros da Visão Executiva.
 * Com `filtros` nulo (filtros ainda não carregados ou seleção sem PA), não faz requisição.
 * A chave de dependência é a query string ordenada, que não muda com a ordem da seleção.
 */
export function useDotacoes(filtros: FiltrosDashboard | null): UseApiResult<RespostaArvoreDotacoes | null> {
  const chave = filtros ? consultaDashboard(filtros) : null
  return useApi(async () => (filtros ? getArvoreDotacoes(filtros) : null), [chave])
}

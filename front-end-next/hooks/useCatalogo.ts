'use client'

import { listarView, type FiltrosView, type LinhaView, type PaginaView, type RecursoView } from '@/lib/api'
import { deslocamentoDaPagina } from '@/lib/paginacao'
import { useApi, type UseApiResult } from './useApi'

export type RecursoCatalogo = Extract<RecursoView, `catalogo_${string}`>

export type OpcoesCatalogo = {
  /** Itens por página (padrão 100). */
  limite?: number
  /** Com `false`, nenhuma requisição é emitida e `loading` permanece verdadeiro. */
  habilitado?: boolean
}

/** Lista uma view `catalogo_*` com filtros de igualdade e paginação no servidor (página 1-based). */
export function useCatalogo<R extends RecursoCatalogo>(
  recurso: R,
  filtros: FiltrosView<LinhaView<R>>,
  pagina: number,
  opcoes: OpcoesCatalogo = {},
): UseApiResult<PaginaView<LinhaView<R>>> {
  const { limite = 100, habilitado = true } = opcoes

  const resultado = useApi<PaginaView<LinhaView<R>> | null>(
    async () => {
      if (!habilitado) return null
      return listarView(recurso, filtros, {
        limite,
        deslocamento: deslocamentoDaPagina(pagina, limite),
        incluir_total: true,
      })
    },
    [recurso, JSON.stringify(filtros), pagina, limite, habilitado],
  )

  // Desabilitado, ou ainda sem resposta nem erro: segue carregando, evitando "Nenhum registro encontrado" prematuro.
  const loading = resultado.loading || !habilitado || (resultado.data === null && resultado.error === null)

  return {
    data: habilitado ? resultado.data : null,
    loading,
    error: habilitado ? resultado.error : null,
    refetch: resultado.refetch,
  }
}

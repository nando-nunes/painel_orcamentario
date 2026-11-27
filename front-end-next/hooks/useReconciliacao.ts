'use client'
import { listarView } from '@/lib/api'
import { deslocamentoDaPagina } from '@/lib/paginacao'
import { useApi } from './useApi'

/** Uma página (1-based) de `vw_reconciliacao_painel_api_sof`, com paginação no servidor. */
export function useReconciliacao(pagina: number, limite: number) {
  return useApi(
    () =>
      listarView('reconciliacao_painel_api_sof', {}, {
        limite,
        deslocamento: deslocamentoDaPagina(pagina, limite),
        incluir_total: true,
      }),
    [pagina, limite],
  )
}

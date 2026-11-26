'use client'

import { listarView } from '@/lib/api'
import type { LinhaView, PaginaView } from '@/lib/api'
import { deslocamentoDaPagina } from '@/lib/paginacao'
import { useApi } from './useApi'
import type { UseApiResult } from './useApi'

export const LIMITE_CONTRATOS = 100

export type FiltrosContratos = { ano_contrato?: number; cod_orgao?: string }

/** Lista paginada (no servidor) de /v1/contrato_atual. `pagina` é 1-based. */
export function useContratos(
  filtros: FiltrosContratos,
  pagina: number,
  limite: number = LIMITE_CONTRATOS,
): UseApiResult<PaginaView<LinhaView<'contrato_atual'>>> {
  return useApi(
    () =>
      listarView('contrato_atual', filtros, {
        limite,
        deslocamento: deslocamentoDaPagina(pagina, limite),
        incluir_total: true,
      }),
    [filtros.ano_contrato, filtros.cod_orgao, pagina, limite],
  )
}

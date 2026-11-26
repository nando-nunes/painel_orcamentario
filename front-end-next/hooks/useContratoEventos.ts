'use client'
import { listarView } from '@/lib/api'
import { useApi } from './useApi'

/** Eventos (aditamentos etc.) de um contrato. Sem contrato aberto (`null`), nenhuma requisição é emitida. */
export function useContratoEventos(nkContrato: string | null) {
  return useApi(
    () => (nkContrato ? listarView('contrato_evento', { nk_contrato: nkContrato }) : Promise.resolve(null)),
    [nkContrato],
  )
}

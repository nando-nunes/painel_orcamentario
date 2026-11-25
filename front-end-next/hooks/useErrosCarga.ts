'use client'

import { useState } from 'react'
import type { ErroRegistroCarga } from '@/data/schema'
import { getErrosCarga } from '@/lib/api'
import { useApi } from './useApi'

export type StatusCorrecao = ErroRegistroCarga['status_correcao']

/**
 * Retorna os erros da carga e permite refletir imediatamente uma correção na lista.
 * A persistência da alteração será conectada ao endpoint de correção quando ele existir.
 */
export function useErrosCarga(idCarga: string | number) {
  const result = useApi(() => getErrosCarga(idCarga), [idCarga])
  const [optimisticStatuses, setOptimisticStatuses] = useState<Record<string, StatusCorrecao>>({})

  const data = result.data?.map((erro, index) => ({
    ...erro,
    status_correcao: optimisticStatuses[`${idCarga}:${index}`] ?? erro.status_correcao,
  })) ?? null

  const mutateStatusCorrecao = (index: number, status: StatusCorrecao) => {
    setOptimisticStatuses((current) => ({ ...current, [`${idCarga}:${index}`]: status }))
  }

  return { ...result, data, mutateStatusCorrecao }
}

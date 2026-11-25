'use client'

import { useEffect } from 'react'
import { getCargas } from '@/lib/api'
import { useApi } from './useApi'

/** Atualiza a lista a cada cinco segundos enquanto existir uma carga em andamento. */
export function useCargas() {
  const result = useApi(getCargas, [])
  const hasPendingLoad = result.data?.some((carga) => carga.status === 'EM ANDAMENTO') ?? false

  useEffect(() => {
    if (!hasPendingLoad) return

    const intervalId = window.setInterval(() => {
      void result.refetch()
    }, 5_000)

    return () => window.clearInterval(intervalId)
  }, [hasPendingLoad])

  return result
}

'use client'

import { useEffect, useState } from 'react'
import type { DCredor } from '@/data/schema'
import { getCredores } from '@/lib/api'
import type { UseApiResult } from './useApi'

/** Pesquisa credores após 300 ms sem alterações na consulta. */
export function useCredores(query = ''): UseApiResult<DCredor[]> {
  const [data, setData] = useState<DCredor[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<Error | null>(null)
  const [refreshVersion, setRefreshVersion] = useState(0)

  const refetch = async () => {
    setRefreshVersion((version) => version + 1)
  }

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)

    const timeoutId = window.setTimeout(async () => {
      try {
        const nextData = await getCredores(query)
        if (active) setData(nextData)
      } catch (caughtError) {
        if (active) setError(caughtError instanceof Error ? caughtError : new Error('Não foi possível carregar os credores.'))
      } finally {
        if (active) setLoading(false)
      }
    }, 300)

    return () => {
      active = false
      window.clearTimeout(timeoutId)
    }
  }, [query, refreshVersion])

  return { data, loading, error, refetch }
}

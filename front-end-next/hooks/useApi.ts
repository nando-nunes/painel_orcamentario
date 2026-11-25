'use client'

import { useEffect, useState } from 'react'

export type UseApiResult<T> = {
  data: T | null
  loading: boolean
  error: Error | null
  refetch: () => Promise<void>
}

/** Executa um fetcher assíncrono quando as dependências informadas mudam. */
export function useApi<T>(fetcher: () => Promise<T>, deps: readonly unknown[]): UseApiResult<T> {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<Error | null>(null)

  const refetch = async () => {
    setLoading(true)
    setError(null)

    try {
      setData(await fetcher())
    } catch (caughtError) {
      setError(caughtError instanceof Error ? caughtError : new Error('Não foi possível carregar os dados.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true

    const load = async () => {
      setLoading(true)
      setError(null)

      try {
        const nextData = await fetcher()
        if (active) setData(nextData)
      } catch (caughtError) {
        if (active) setError(caughtError instanceof Error ? caughtError : new Error('Não foi possível carregar os dados.'))
      } finally {
        if (active) setLoading(false)
      }
    }

    void load()
    return () => {
      active = false
    }
  }, deps)

  return { data, loading, error, refetch }
}

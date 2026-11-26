'use client'
import { useEffect, useRef } from 'react'
import { getResumoPainel } from '@/lib/api'
import { useApi } from './useApi'

/**
 * Resumo das últimas `ultimas` cargas do painel de ETL. Enquanto houver carga em andamento,
 * a lista é atualizada a cada cinco segundos.
 */
export function useCargas(ultimas: number) {
  const resultado = useApi(() => getResumoPainel(ultimas), [ultimas])
  const haCargaEmAndamento = resultado.data?.cargas.some((carga) => carga.status === 'EM_ANDAMENTO') ?? false
  const atualizarRef = useRef(resultado.refetch)

  useEffect(() => {
    atualizarRef.current = resultado.refetch
  })

  useEffect(() => {
    if (!haCargaEmAndamento) return
    const intervalo = window.setInterval(() => {
      void atualizarRef.current()
    }, 5_000)
    return () => window.clearInterval(intervalo)
  }, [haCargaEmAndamento])

  return resultado
}

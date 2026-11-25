'use client'

import { getEmpenhosPorAno, type FiltrosOrcamentarios } from '@/lib/api'
import { resolveEmpenhoPartition } from '@/lib/partitions'
import { useApi } from './useApi'

const filtrosKey = (filtros: FiltrosOrcamentarios) => JSON.stringify(Object.entries(filtros).sort(([a], [b]) => a.localeCompare(b)))

export function useEmpenhos(ano: number, filtros: FiltrosOrcamentarios = {}) {
  const key = filtrosKey(filtros)
  const particao = resolveEmpenhoPartition(ano)

  return useApi(() => getEmpenhosPorAno(ano, { ...filtros, particao }), [ano, particao, key])
}

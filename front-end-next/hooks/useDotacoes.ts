'use client'

import { getDotacoesAtuais, type FiltrosOrcamentarios } from '@/lib/api'
import { useApi } from './useApi'

const filtrosKey = (filtros: FiltrosOrcamentarios) => JSON.stringify(Object.entries(filtros).sort(([a], [b]) => a.localeCompare(b)))

export function useDotacoes(filtros: FiltrosOrcamentarios = {}) {
  const key = filtrosKey(filtros)
  return useApi(() => getDotacoesAtuais(filtros), [key])
}

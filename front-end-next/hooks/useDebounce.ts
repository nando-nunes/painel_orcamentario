'use client'

import { useEffect, useState } from 'react'

/** Devolve `valor` só depois de `atrasoMs` ms sem mudança. O primeiro render devolve o valor inicial sem espera. */
export function useDebounce<T>(valor: T, atrasoMs: number): T {
  const [atrasado, setAtrasado] = useState<T>(valor)

  useEffect(() => {
    const timer = setTimeout(() => setAtrasado(valor), atrasoMs)
    return () => clearTimeout(timer)
  }, [valor, atrasoMs])

  return atrasado
}

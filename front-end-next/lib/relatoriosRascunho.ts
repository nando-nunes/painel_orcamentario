// Rascunho do construtor de relatórios em `localStorage` (Requirement 12).
//
// Guarda somente o `RelatorioSpec`, sem dado devolvido pela API (Requirement 12.9).
// Nenhuma chamada a `localStorage` ocorre fora das funções abaixo, e todas elas
// tratam a ausência de `window` (SSR), o acesso negado e a quota excedida como
// "sem rascunho", sem lançar exceção (Requirement 12.6, 12.8).

import {
  validarLimites,
  validarRelatorioSpec,
  type RelatorioSpec,
} from '@/lib/relatorios'

export const CHAVE_RASCUNHO = 'relatorios:rascunho'

/**
 * Devolve o `localStorage` ou `null` quando indisponível (SSR, bloqueio do navegador).
 * O próprio acesso à propriedade pode lançar `SecurityError`.
 */
function armazenamento(): Storage | null {
  try {
    if (typeof window === 'undefined') return null
    return window.localStorage ?? null
  } catch {
    return null
  }
}

/**
 * Lê o Rascunho. Aplica a Validacao_Estrita e os Limites_Relatorio; se o valor
 * falhar em qualquer um, remove-o de `localStorage` e devolve `null` (Requirement 12.3).
 */
export function lerRascunho(): RelatorioSpec | null {
  const store = armazenamento()
  if (!store) return null

  let bruto: string | null
  try {
    bruto = store.getItem(CHAVE_RASCUNHO)
  } catch {
    return null
  }
  if (bruto === null) return null

  let spec: RelatorioSpec | null = null
  try {
    spec = validarRelatorioSpec(JSON.parse(bruto))
  } catch {
    spec = null
  }
  if (spec !== null && validarLimites(spec).ok) return spec

  limparRascunho()
  return null
}

/** Grava o Rascunho. Devolve `false` se `localStorage` estiver indisponível ou a gravação falhar. */
export function salvarRascunho(spec: RelatorioSpec): boolean {
  const store = armazenamento()
  if (!store) return false
  try {
    store.setItem(CHAVE_RASCUNHO, JSON.stringify(spec))
    return true
  } catch {
    return false
  }
}

/** Remove o Rascunho. Falhas de `localStorage` são ignoradas. */
export function limparRascunho(): void {
  const store = armazenamento()
  if (!store) return
  try {
    store.removeItem(CHAVE_RASCUNHO)
  } catch {
    // Sem armazenamento utilizável: não há rascunho a remover.
  }
}

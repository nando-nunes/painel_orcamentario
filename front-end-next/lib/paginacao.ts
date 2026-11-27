/**
 * Funções puras de paginação no servidor (limite/deslocamento).
 * Sem dependência de React, fetch ou DOM.
 */

export type EstadoPagina = {
  deslocamento: number
  limite: number
  /** `null` quando o total ainda não foi recebido. */
  total: number | null
}

/** Deslocamento para a N-ésima página (1-based). Páginas < 1 são tratadas como 1. */
export function deslocamentoDaPagina(numeroPagina: number, limite: number): number {
  return (Math.max(1, Math.floor(numeroPagina)) - 1) * limite
}

/** Número da página (1-based) correspondente a um deslocamento. */
export function paginaDoDeslocamento(deslocamento: number, limite: number): number {
  if (limite <= 0) return 1
  return Math.floor(Math.max(0, deslocamento) / limite) + 1
}

/** "101–200 de 4964" (ou "101–200" se o total ainda não chegou). */
export function formatarIntervalo(estado: EstadoPagina, itensNaPagina: number): string {
  const { deslocamento, total } = estado
  if (itensNaPagina <= 0) return total === null ? '0' : `0 de ${total}`
  const inicio = deslocamento + 1
  const fim = deslocamento + itensNaPagina
  const intervalo = `${inicio}–${fim}`
  return total === null ? intervalo : `${intervalo} de ${total}`
}

/** Página anterior habilitada apenas quando deslocamento > 0. */
export function podeVoltarPagina(estado: EstadoPagina): boolean {
  return estado.deslocamento > 0
}

/** Página seguinte habilitada apenas quando total é desconhecido ou deslocamento + limite < total. */
export function podeAvancarPagina(estado: EstadoPagina): boolean {
  return estado.total === null || estado.deslocamento + estado.limite < estado.total
}

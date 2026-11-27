/** Seleção de um filtro de UI: valor concreto, "Todos" ou ausente. */
export type SelecaoFiltro = string | number | 'Todos' | null

/**
 * Converte a seleção de um filtro (ano, órgão, exercício) em um objeto de
 * filtros de igualdade para listarView. 'Todos', null e string vazia não geram chave.
 */
export function filtroDeSelecao<K extends string>(
  coluna: K,
  selecao: SelecaoFiltro,
): Record<K, string | number> | Record<string, never> {
  if (selecao === null || selecao === 'Todos' || selecao === '') return {}
  return { [coluna]: selecao } as Record<K, string | number>
}

/** Combina múltiplos filtros de igualdade em um único objeto (chaves posteriores prevalecem). */
export function combinarFiltros(
  ...filtros: Record<string, string | number>[]
): Record<string, string | number> {
  return Object.assign({}, ...filtros) as Record<string, string | number>
}

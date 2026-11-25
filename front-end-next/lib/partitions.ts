/** Resolve a tabela de empenhos compatível com o ano solicitado. */
export function resolveEmpenhoPartition(ano: number): string {
  return ano >= 2021 && ano <= 2026 ? `fato_empenho_${ano}` : 'fato_empenho_default'
}

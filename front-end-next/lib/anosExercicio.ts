/** Quantidade de anos oferecidos no filtro (o mais recente e os anteriores). Fixo, sem nova consulta por ano. */
export const JANELA_ANOS_EXERCICIO = 5

/** Gera [anoMaisRecente, anoMaisRecente - 1, ..., anoMaisRecente - (JANELA_ANOS_EXERCICIO - 1)]. */
export function gerarAnosDisponiveis(anoMaisRecente: number): number[] {
  return Array.from({ length: JANELA_ANOS_EXERCICIO }, (_, i) => anoMaisRecente - i)
}

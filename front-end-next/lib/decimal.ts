/*
 * Formatação de valores que a API devolve como texto.
 *
 * A API envia NUMERIC como string ("1234.50") ou null. Somas e diferenças
 * são feitas no back-end, em Decimal. Aqui só se formata para exibição.
 */

const TRACO = '—'

const moedaBRL = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })

/** Valor monetário em pt-BR: "1234.50" vira "R$ 1.234,50"; null e undefined viram "—". */
export function formatBRL(valor: string | null | undefined): string {
  if (valor == null) return TRACO
  const numero = Number(valor)
  if (valor.trim() === '' || !Number.isFinite(numero)) return TRACO
  // Evita "-R$ 0,00" quando o valor é zero negativo.
  const normalizado = Object.is(numero, -0) ? 0 : numero
  return moedaBRL.format(normalizado).replace('\u00a0', ' ')
}

const formatadorPercent = (casas: number) =>
  new Intl.NumberFormat('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas })

/**
 * Percentual para exibição. Recebe o número já em pontos percentuais:
 * 12.345 vira "12,3%" com uma casa decimal.
 */
export function formatPercent(valor: number | null | undefined, casas = 1): string {
  if (valor == null || !Number.isFinite(valor)) return TRACO
  return `${formatadorPercent(casas).format(valor)}%`
}

/**
 * Converte um NUMERIC textual em número, só para gráficos e percentuais.
 * Não use o resultado para somar dinheiro.
 */
export function paraNumero(valor: string | null | undefined): number | null {
  if (valor == null || valor.trim() === '') return null
  const numero = Number(valor)
  return Number.isFinite(numero) ? numero : null
}

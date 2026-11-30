/*
 * Auxiliares de eixos e de altura dos gráficos cartesianos do módulo de relatórios.
 *
 * Funções puras, sem React e sem ECharts em tempo de execução. Encurtam só o texto dos rótulos dos
 * eixos e escolhem a altura do gráfico. Tooltips e Tabela_Apoio continuam usando `formatBRL`, com o
 * valor completo. Nenhum valor monetário é somado ou subtraído aqui.
 */
const UNIDADES: readonly { divisor: number; sufixo: string }[] = [
  { divisor: 1e9, sufixo: 'bi' },
  { divisor: 1e6, sufixo: 'mi' },
  { divisor: 1e3, sufixo: 'mil' },
]
const umaCasa = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 })
// Abaixo de mil mantém até duas casas, para um tick como 0,65 não virar "R$ 1".
const abaixoDeMil = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 })

/**
 * Rótulo curto de valor em reais, só para os ticks dos eixos: 800000000 vira "R$ 800 mi",
 * 150000 vira "R$ 150 mil" e 500 vira "R$ 500". Valor ausente ou não numérico vira "—".
 */
export function formatBRLCompacto(valor: string | number | null | undefined): string {
  if (valor == null) return '—'
  if (typeof valor === 'string' && valor.trim() === '') return '—'
  const numero = typeof valor === 'number' ? valor : Number(valor)
  if (!Number.isFinite(numero)) return '—'
  const sinal = numero < 0 ? '-' : ''
  const absoluto = Math.abs(numero)
  for (const { divisor, sufixo } of UNIDADES) {
    // Com o arredondamento em uma casa, 999.960 vira "1 mi" em vez de "1.000 mil".
    if (Math.round((absoluto / divisor) * 10) / 10 >= 1) {
      return `${sinal}R$ ${umaCasa.format(absoluto / divisor)} ${sufixo}`
    }
  }
  return `${sinal}R$ ${abaixoDeMil.format(absoluto)}`
}

/** Máximo de itens em que o ranking e os elementos de despesa cabem na altura menor. */
const ITENS_ALTURA_MENOR = 10

/**
 * Classe de altura das barras horizontais: `h-96` até 10 itens e `h-[30rem]` de 11 em diante,
 * para as barras e os rótulos do eixo Y não ficarem espremidos.
 */
export function alturaBarrasHorizontais(itens: number): string {
  return itens <= ITENS_ALTURA_MENOR ? 'h-96 w-full' : 'h-[30rem] w-full'
}

/**
 * Rótulo truncado do eixo de categorias das barras horizontais (~26 caracteres). O nome completo
 * continua nos dados da série, portanto no tooltip, e na Tabela_Apoio.
 */
export const ROTULO_Y_TRUNCADO = { interval: 0, width: 170, overflow: 'truncate' as const }

/**
 * Rótulo do eixo de categorias das barras verticais: inclinação suave e truncamento, com
 * `interval: 0` para nenhum rótulo ser omitido.
 */
export const ROTULO_X_INCLINADO = { interval: 0, rotate: 25, width: 110, overflow: 'truncate' as const }

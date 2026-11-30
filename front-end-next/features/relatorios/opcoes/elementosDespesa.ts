/*
 * Builder do bloco `elementos_despesa` (Requisitos 5.7, 6.20 e 6.21).
 *
 * Função pura, sem React e sem ECharts em tempo de execução: só `import type` de módulos pesados.
 * Os valores são contagens de empenhos (`quantidade_empenhos`), não dinheiro; por isso não passam por
 * `formatBRL`. Nada é somado: os itens seguem a ordem devolvida pela API.
 */
import type { components } from '@/lib/api-types'
import type { EChartOpcao } from '@/components/EChart'
import { ROTULO_Y_TRUNCADO } from './eixos'
import { GRADE_CARTESIANA } from './grade'
import type { TabelaApoioDados } from './execucaoOrcamentaria'

type TagElemento = components['schemas']['TagElemento']

/** Código que a API usa quando o empenho não tem elemento de despesa. */
const COD_ELEMENTO_NAO_INFORMADO = '-1'

/** Quantidade de itens exibidos, na ordem da API (Requisito 6.20). */
export const LIMITE_ELEMENTOS = 20

/** Aviso do Requisito 6.21. */
export const AVISO_ELEMENTO_NAO_INFORMADO =
  'Elemento de despesa não informado nos empenhos deste ano (caso comum em 2021–2025)'

const COR_BARRAS = '#2563eb'

/** Contagem inteira em pt-BR, com separador de milhar. */
const formatadorContagem = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 })

function formatarContagem(valor: number | null | undefined): string {
  return valor == null || !Number.isFinite(valor) ? '—' : formatadorContagem.format(valor)
}

/**
 * Verdadeiro quando a lista não é vazia e todo item tem `cod_elemento` igual a "-1" (Requisito 6.21).
 * Considera a lista inteira, não só os 20 itens exibidos.
 */
export function todosSemElemento(tags: readonly Pick<TagElemento, 'cod_elemento'>[]): boolean {
  return tags.length > 0 && tags.every((tag) => tag.cod_elemento === COD_ELEMENTO_NAO_INFORMADO)
}

export type ResultadoElementosDespesa = {
  option: EChartOpcao
  tabela: TabelaApoioDados
  /** Verdadeiro quando `tags` é vazia: o bloco mostra "Sem dados para exibir". */
  semDados: boolean
  /** Aviso do Requisito 6.21, ou `null` quando não se aplica. */
  aviso: string | null
}

/**
 * Opção do gráfico de barras horizontais com os 20 primeiros elementos, na ordem da API, de cima para
 * baixo. O rótulo é `desc_elemento`, ou `cod_elemento` quando a descrição está vazia.
 */
export function montarOpcaoElementosDespesa(tags: readonly TagElemento[]): ResultadoElementosDespesa {
  const itens = tags.slice(0, LIMITE_ELEMENTOS)
  const rotulos = itens.map((tag) => tag.desc_elemento.trim() || tag.cod_elemento)
  const valores = itens.map((tag) => tag.quantidade_empenhos)

  const option: EChartOpcao = {
    grid: GRADE_CARTESIANA,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      valueFormatter: (valor) => formatarContagem(valor == null ? null : Number(valor)),
    },
    xAxis: {
      type: 'value',
      axisLabel: { formatter: (valor: string | number) => formatarContagem(Number(valor)) },
    },
    yAxis: { type: 'category', data: rotulos, inverse: true, axisLabel: ROTULO_Y_TRUNCADO },
    series: [{ type: 'bar', name: 'Empenhos', data: valores, itemStyle: { color: COR_BARRAS } }],
  }

  return {
    option,
    tabela: {
      colunas: ['Elemento de despesa', 'Empenhos'],
      linhas: itens.map((tag, i) => [rotulos[i], formatarContagem(tag.quantidade_empenhos)]),
    },
    semDados: itens.length === 0,
    aviso: todosSemElemento(tags) ? AVISO_ELEMENTO_NAO_INFORMADO : null,
  }
}

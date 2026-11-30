/*
 * Builder do bloco `ranking_fornecedores` (Requisitos 5.5, 5.6 e 6.17 a 6.19).
 *
 * Função pura, sem React e sem ECharts em tempo de execução: só `import type` de módulos pesados.
 * Os valores chegam da API como texto decimal; aqui só se converte para número, para ordenar e
 * desenhar as barras (`paraNumero`), e se formata para exibição (`formatBRL`). Nenhum valor monetário
 * é somado nem subtraído.
 *
 * LGPD: o CPF nunca é exibido nem montado. Para `pessoa_fisica` vale só o `nome` devolvido pela API
 * (o grupo único "CPF protegido (LGPD)") e o CNPJ é omitido. Este módulo nem lê o campo `cnpj`.
 */
import type { ItemFornecedor } from '@/lib/api'
import type { EChartOpcao } from '@/components/EChart'
import { formatBRL, paraNumero } from '@/lib/decimal'
import { formatBRLCompacto, ROTULO_Y_TRUNCADO } from './eixos'
import { GRADE_CARTESIANA } from './grade'
import type { TabelaApoioDados } from './execucaoOrcamentaria'

export type MetricaRanking = 'empenhado' | 'liquidado' | 'pago'

/** Selo exibido junto do nome quando `folha_pagamento` é verdadeiro (Requisito 6.18). */
export const SELO_FOLHA_PAGAMENTO = 'Folha de pagamento'

/** Nome do grupo único de pessoa física, usado só se a API não trouxer `nome` (Requisito 6.19). */
export const GRUPO_CPF_PROTEGIDO = 'CPF protegido (LGPD)'

const ROTULO_METRICA: Readonly<Record<MetricaRanking, string>> = {
  empenhado: 'Empenhado',
  liquidado: 'Liquidado',
  pago: 'Pago',
}

const COR_BARRAS = '#2563eb'

/** Campos de `ItemFornecedor` que a ordenação lê. */
type ItemOrdenavel = Pick<ItemFornecedor, 'empenhado' | 'liquidado' | 'pago'>

/**
 * Ranking do bloco. Para `liquidado` e `pago`, ordena de forma decrescente pelo valor da Metrica
 * (`paraNumero`; valores não numéricos vão ao fim, e empates mantêm a ordem da API) e corta no
 * `limite`. Para `empenhado`, a API já devolve a ordem certa e ela é preservada; só corta no `limite`.
 * Não altera a lista recebida.
 */
export function ordenarRanking<T extends ItemOrdenavel>(
  itens: readonly T[],
  metrica: MetricaRanking,
  limite: number,
): T[] {
  const corte = Math.max(0, Math.floor(limite))
  if (metrica === 'empenhado') return itens.slice(0, corte)

  const comValor = itens.map((item, posicao) => ({ item, posicao, valor: paraNumero(item[metrica]) }))
  comValor.sort((a, b) => {
    if (a.valor === null && b.valor === null) return a.posicao - b.posicao
    if (a.valor === null) return 1
    if (b.valor === null) return -1
    if (a.valor !== b.valor) return b.valor - a.valor
    return a.posicao - b.posicao
  })
  return comValor.slice(0, corte).map((entrada) => entrada.item)
}

export type LinhaRanking = {
  /** Nome devolvido pela API (ou o grupo "CPF protegido (LGPD)" se vier vazio em pessoa física). */
  nome: string
  /** Verdadeiro quando o item deve mostrar o selo "Folha de pagamento". */
  folhaPagamento: boolean
  /** Valor da Metrica como veio da API. */
  valor: string
}

export type ResultadoRankingFornecedores = {
  option: EChartOpcao
  tabela: TabelaApoioDados
  /** Itens exibidos, na ordem do gráfico (de cima para baixo). */
  linhas: readonly LinhaRanking[]
  /** Verdadeiro quando não há fornecedor: o bloco mostra "Sem fornecedores no recorte". */
  semDados: boolean
}

function nomeExibido(item: ItemFornecedor): string {
  const nome = item.nome?.trim() ?? ''
  if (nome !== '') return nome
  return item.pessoa_fisica ? GRUPO_CPF_PROTEGIDO : '—'
}

/**
 * Opção do gráfico de barras horizontais (maior valor no topo) e dados da Tabela_Apoio.
 * `itens` é a lista de `/v1/dashboard/fornecedores`; a ordenação e o corte ficam aqui.
 */
export function montarOpcaoRankingFornecedores(
  itens: readonly ItemFornecedor[],
  metrica: MetricaRanking,
  limite: number,
): ResultadoRankingFornecedores {
  const escolhidos = ordenarRanking(itens, metrica, limite)
  const linhas: LinhaRanking[] = escolhidos.map((item) => ({
    nome: nomeExibido(item),
    folhaPagamento: item.folha_pagamento === true,
    valor: item[metrica],
  }))

  const rotulo = ROTULO_METRICA[metrica]

  const option: EChartOpcao = {
    grid: GRADE_CARTESIANA,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      valueFormatter: (valor) => formatBRL(valor == null ? null : String(valor)),
    },
    // Rótulo compacto só nos ticks; tooltip e tabela mantêm `formatBRL` completo.
    xAxis: { type: 'value', axisLabel: { formatter: formatBRLCompacto } },
    yAxis: {
      type: 'category',
      inverse: true,
      data: linhas.map((linha) =>
        linha.folhaPagamento ? `${linha.nome} (${SELO_FOLHA_PAGAMENTO})` : linha.nome,
      ),
      axisLabel: ROTULO_Y_TRUNCADO,
    },
    series: [
      {
        type: 'bar',
        name: rotulo,
        data: linhas.map((linha) => paraNumero(linha.valor)),
        itemStyle: { color: COR_BARRAS },
      },
    ],
  }

  return {
    option,
    tabela: {
      colunas: ['Fornecedor', rotulo],
      linhas: linhas.map((linha) => [
        linha.folhaPagamento ? `${linha.nome} · ${SELO_FOLHA_PAGAMENTO}` : linha.nome,
        formatBRL(linha.valor),
      ]),
    },
    linhas,
    semDados: linhas.length === 0,
  }
}

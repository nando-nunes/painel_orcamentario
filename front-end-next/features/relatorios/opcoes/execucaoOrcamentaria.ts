/*
 * Builder do bloco `execucao_orcamentaria` (Requisitos 6.4 a 6.8).
 *
 * Função pura, sem React e sem ECharts em tempo de execução: só `import type` de módulos pesados.
 * Os totais chegam da API como texto decimal; aqui só se converte para número, para desenhar as
 * barras (`paraNumero`), e se formata para exibição (`formatBRL`). Nenhum valor monetário é somado
 * nem subtraído.
 */
import type { CartaoKpi, FonteDashboard } from '@/lib/api'
import type { EChartOpcao } from '@/components/EChart'
import { formatBRL, paraNumero } from '@/lib/decimal'
import { formatBRLCompacto, ROTULO_X_INCLINADO } from './eixos'
import { GRADE_BARRAS_VERTICAIS, GRADE_CARTESIANA } from './grade'

type ChaveCartao = CartaoKpi['chave']

/** Etapas na ordem fixa do Requisito 6.4, com o rótulo exibido em cada uma. */
const ETAPAS: readonly { chave: ChaveCartao; rotulo: string }[] = [
  { chave: 'orcamento_inicial', rotulo: 'Orçado Inicial' },
  { chave: 'atualizado', rotulo: 'Atualizado' },
  { chave: 'congelado', rotulo: 'Congelado' },
  { chave: 'disponivel', rotulo: 'Disponível' },
  { chave: 'empenhado', rotulo: 'Empenhado' },
  { chave: 'liquidado', rotulo: 'Liquidado' },
  { chave: 'pago', rotulo: 'Pago' },
  { chave: 'saldo', rotulo: 'Saldo' },
]

const COR_BARRAS = '#2563eb'

export type EtapaExecucao = {
  chave: ChaveCartao
  rotulo: string
  /** Total textual da API (nunca `null` em `etapas`). */
  total: string
}

export type NotaEtapaIndisponivel = {
  chave: ChaveCartao
  /** Título da etapa. */
  titulo: string
  /** `motivo_indisponivel` do Cartao_Kpi, quando existir. */
  motivo: string | null
}

/** Dados da Tabela_Apoio, já formatados para exibição. */
export type TabelaApoioDados = {
  colunas: readonly string[]
  linhas: readonly (readonly string[])[]
}

export type ResultadoExecucaoOrcamentaria = {
  option: EChartOpcao
  tabela: TabelaApoioDados
  /** Verdadeiro quando nenhuma etapa tem valor numérico: o bloco mostra "Sem dados para exibir". */
  semDados: boolean
  notas: readonly NotaEtapaIndisponivel[]
}

/**
 * Etapas visíveis na ordem fixa, sem duplicatas e sem chaves fora das oito. Etapas com `total` `null`
 * ficam fora do gráfico e viram nota com o título e o `motivo_indisponivel` (Requisitos 6.5 e 6.6).
 * Com a fonte `despesa_sof`, Congelado e Saldo seguem a mesma regra: saem quando o total é `null`.
 * Se a lista tiver cartões repetidos para a mesma chave, vale o primeiro.
 */
export function etapasVisiveis(
  cartoes: readonly CartaoKpi[],
  fonte: FonteDashboard,
): { etapas: EtapaExecucao[]; notas: NotaEtapaIndisponivel[] } {
  void fonte // a regra de omissão é a mesma nas duas fontes: total `null` sai do gráfico
  const etapas: EtapaExecucao[] = []
  const notas: NotaEtapaIndisponivel[] = []
  for (const { chave, rotulo } of ETAPAS) {
    const cartao = cartoes.find((c) => c.chave === chave)
    if (!cartao) continue
    if (cartao.total === null) {
      notas.push({ chave, titulo: cartao.titulo || rotulo, motivo: cartao.motivo_indisponivel ?? null })
    } else {
      etapas.push({ chave, rotulo, total: cartao.total })
    }
  }
  return { etapas, notas }
}

/**
 * Opção do gráfico das etapas. `barras`: colunas lado a lado. `funil`: barras horizontais de cima para
 * baixo na mesma ordem, desenhadas só com `BarChart` (Requisito 6.8).
 */
export function montarOpcaoExecucaoOrcamentaria(
  cartoes: readonly CartaoKpi[],
  fonte: FonteDashboard,
  visual: 'barras' | 'funil',
): ResultadoExecucaoOrcamentaria {
  const { etapas, notas } = etapasVisiveis(cartoes, fonte)
  const rotulos = etapas.map((e) => e.rotulo)
  const valores = etapas.map((e) => paraNumero(e.total))
  const semDados = valores.every((v) => v === null)

  // Rótulos dos eixos usam o formato compacto; tooltip e tabela mantêm `formatBRL` completo.
  const eixoValores = { type: 'value' as const, axisLabel: { formatter: formatBRLCompacto } }
  // Colunas: rótulos inclinados para os oito nomes não se sobreporem. Funil: rótulos horizontais.
  const eixoCategorias = {
    type: 'category' as const,
    data: rotulos,
    axisLabel: visual === 'funil' ? { interval: 0 } : ROTULO_X_INCLINADO,
  }

  const option: EChartOpcao = {
    grid: visual === 'funil' ? GRADE_CARTESIANA : GRADE_BARRAS_VERTICAIS,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      valueFormatter: (valor) => formatBRL(valor == null ? null : String(valor)),
    },
    ...(visual === 'funil'
      ? { xAxis: eixoValores, yAxis: { ...eixoCategorias, inverse: true } }
      : { xAxis: eixoCategorias, yAxis: eixoValores }),
    series: [{ type: 'bar', name: 'Valor', data: valores, itemStyle: { color: COR_BARRAS } }],
  }

  return {
    option,
    tabela: {
      colunas: ['Etapa', 'Valor'],
      linhas: etapas.map((e) => [e.rotulo, formatBRL(e.total)]),
    },
    semDados,
    notas,
  }
}

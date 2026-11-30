/*
 * Builder do bloco `execucao_orgao` (Requisito 6.11).
 *
 * Função pura, sem React e sem ECharts em tempo de execução: só `import type` de módulos pesados.
 * Barras agrupadas de Atualizado, Empenhado e Pago por item de `por_orgao`. Os valores chegam da API
 * como texto decimal; aqui só se converte para número, para desenhar as barras (`paraNumero`), e se
 * formata para exibição (`formatBRL`). Nenhum valor monetário é somado nem subtraído.
 */
import type { MetricasOrgao } from '@/lib/api'
import type { EChartOpcao } from '@/components/EChart'
import { formatBRL, paraNumero } from '@/lib/decimal'
import type { TabelaApoioDados } from './execucaoOrcamentaria'
import { formatBRLCompacto, ROTULO_X_INCLINADO } from './eixos'
import { GRADE_COM_LEGENDA } from './grade'

type ChaveSerie = 'atualizado' | 'empenhado' | 'pago'

const SERIES: readonly { chave: ChaveSerie; nome: string; cor: string }[] = [
  { chave: 'atualizado', nome: 'Atualizado', cor: '#2563eb' },
  { chave: 'empenhado', nome: 'Empenhado', cor: '#f59e0b' },
  { chave: 'pago', nome: 'Pago', cor: '#10b981' },
]

export type ResultadoExecucaoOrgao = {
  option: EChartOpcao
  tabela: TabelaApoioDados
  /** Verdadeiro sem itens em `por_orgao` ou sem nenhum valor numérico: o bloco mostra "Sem dados para exibir". */
  semDados: boolean
}

/** Rótulo do órgão: `desc_orgao` ou, na ausência, `cod_orgao`; "—" se nenhum dos dois existir. */
export function rotuloOrgao(item: MetricasOrgao): string {
  const desc = item.desc_orgao?.trim()
  if (desc) return desc
  const cod = item.cod_orgao?.trim()
  return cod || '—'
}

/**
 * Opção do gráfico de barras agrupadas por órgão, na ordem de `por_orgao` da API. Valor `null` ou não
 * numérico fica sem barra e vira "—" na tabela.
 */
export function montarOpcaoExecucaoOrgao(porOrgao: readonly MetricasOrgao[]): ResultadoExecucaoOrgao {
  const rotulos = porOrgao.map(rotuloOrgao)
  const valoresPorSerie = SERIES.map(({ chave }) => porOrgao.map((item) => paraNumero(item[chave])))
  const semDados = valoresPorSerie.every((valores) => valores.every((v) => v === null))

  const option: EChartOpcao = {
    grid: GRADE_COM_LEGENDA,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      valueFormatter: (valor) => formatBRL(valor == null ? null : String(valor)),
    },
    legend: { top: 0 },
    xAxis: { type: 'category', data: rotulos, axisLabel: ROTULO_X_INCLINADO },
    // Rótulo compacto só nos ticks; tooltip e tabela mantêm `formatBRL` completo.
    yAxis: { type: 'value', axisLabel: { formatter: formatBRLCompacto } },
    series: SERIES.map(({ nome, cor }, indice) => ({
      type: 'bar' as const,
      name: nome,
      data: valoresPorSerie[indice],
      itemStyle: { color: cor },
    })),
  }

  return {
    option,
    tabela: {
      colunas: ['Órgão', ...SERIES.map((s) => s.nome)],
      linhas: porOrgao.map((item, i) => [rotulos[i], ...SERIES.map(({ chave }) => formatBRL(item[chave]))]),
    },
    semDados,
  }
}

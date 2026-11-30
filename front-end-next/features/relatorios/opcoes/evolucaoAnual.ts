/*
 * Builder do bloco `evolucao_anual` (Requisitos 6.22 a 6.26).
 *
 * Função pura, sem React e sem ECharts em tempo de execução: só `import type` de módulos pesados
 * (inclusive de `useDadosRelatorio.ts`, que é 'use client'), para o Node carregar o módulo nos
 * scripts de verificação.
 *
 * Dinheiro: nenhum valor monetário é somado nem subtraído. Os totais `atualizado` e `empenhado` de
 * cada ano chegam prontos da API; `paraNumero` só os converte para desenhar as barras e `formatBRL`
 * os exibe. A linha de percentual de execução é a exceção documentada no design: `percentual()` de
 * `lib/mappers.ts` divide dois totais já somados pela API, só para exibição (Requisito 6.23).
 */
import type { EChartOpcao } from '@/components/EChart'
import type { CartaoKpi, FonteDashboard, RespostaKpisDashboard } from '@/lib/api'
import { formatBRL, formatPercent, paraNumero } from '@/lib/decimal'
import { percentual } from '@/lib/mappers'
import type { PontoEvolucaoAnual } from '../dados/useDadosRelatorio'
import type { TabelaApoioDados } from './execucaoOrcamentaria'
import { formatBRLCompacto } from './eixos'
import { GRADE_COM_LEGENDA } from './grade'

/** Aviso do Requisito 6.24, exibido quando há anos das duas Fontes_Dados. */
export const AVISO_MUDANCA_FONTE =
  'A fonte muda de despesa_sof (2021–2025) para dotacao (2026): os valores podem não ser diretamente comparáveis'

const TRACO = '—'

const COR_ATUALIZADO = '#2563eb'
const COR_EMPENHADO = '#10b981'
const COR_EXECUCAO = '#f59e0b'

const NOME_ATUALIZADO = 'Atualizado'
const NOME_EMPENHADO = 'Empenhado'
const NOME_EXECUCAO = 'Execução (%)'

export type ResultadoEvolucaoAnual = {
  option: EChartOpcao
  tabela: TabelaApoioDados
  /** Verdadeiro quando nenhum ano tem barra para desenhar: o bloco mostra "Sem dados para exibir". */
  semDados: boolean
  /** Aviso de mudança de fonte, ou `null` quando todos os anos usam a mesma Fonte_Dados. */
  aviso: string | null
  ariaLabel: string
}

/** Um ano já preparado para o gráfico, a tabela e a dica. */
type LinhaAno = {
  ano: number
  fonte: FonteDashboard
  /** Competência `MM/AAAA` do ano. */
  competencia: string
  atualizado: string | null
  empenhado: string | null
  /** Barras e linha existem só quando os dois totais são numéricos (Requisito 6.26). */
  completo: boolean
  barraAtualizado: number | null
  barraEmpenhado: number | null
  /** Percentual de exibição: `percentual(empenhado, atualizado)`; `null` quando não calculável. */
  execucao: number | null
}

function totalDoCartao(resposta: RespostaKpisDashboard, chave: CartaoKpi['chave']): string | null {
  return resposta.cartoes.find((cartao) => cartao.chave === chave)?.total ?? null
}

/** Competência (mês e ano) do ano, no formato `MM/AAAA`, como nas demais telas. */
function competenciaTexto(resposta: RespostaKpisDashboard): string {
  const competencia = resposta.competencia
  if (!competencia) return TRACO
  return `${String(competencia.mes_referencia).padStart(2, '0')}/${competencia.ano_execucao}`
}

function prepararAno({ ano, resposta }: PontoEvolucaoAnual): LinhaAno {
  const atualizado = totalDoCartao(resposta, 'atualizado')
  const empenhado = totalDoCartao(resposta, 'empenhado')
  const valorAtualizado = paraNumero(atualizado)
  const valorEmpenhado = paraNumero(empenhado)
  const completo = valorAtualizado !== null && valorEmpenhado !== null
  return {
    ano: ano.ano_execucao,
    fonte: resposta.fonte,
    competencia: competenciaTexto(resposta),
    atualizado,
    empenhado,
    completo,
    barraAtualizado: completo ? valorAtualizado : null,
    barraEmpenhado: completo ? valorEmpenhado : null,
    // Cálculo de exibição, não soma dinheiro.
    execucao: completo ? percentual(empenhado, atualizado) : null,
  }
}

/**
 * Aviso da mudança de fonte (Requisito 6.24): o texto fixo quando os pontos incluem anos
 * `despesa_sof` e anos `dotacao`; `null` caso contrário.
 */
export function avisoMudancaFonte(pontos: readonly PontoEvolucaoAnual[]): string | null {
  const fontes = new Set(pontos.map((ponto) => ponto.resposta.fonte))
  return fontes.has('despesa_sof') && fontes.has('dotacao') ? AVISO_MUDANCA_FONTE : null
}

/** Posição do item em um callback do ECharts (que pode receber um item ou uma lista deles). */
function indiceDoItem(params: unknown): number {
  const item = Array.isArray(params) ? params[0] : params
  const indice = (item as { dataIndex?: unknown } | null | undefined)?.dataIndex
  return typeof indice === 'number' ? indice : -1
}

/**
 * Monta o gráfico do bloco `evolucao_anual`: barras de Atualizado e Empenhado por ano (ordem
 * crescente) e linha de percentual de execução no eixo secundário. Anos com `atualizado` ou
 * `empenhado` sem valor numérico ficam sem barra e sem linha, e a tabela mostra "—" nos valores.
 */
export function montarOpcaoEvolucaoAnual(pontos: readonly PontoEvolucaoAnual[]): ResultadoEvolucaoAnual {
  const linhas = pontos
    .map(prepararAno)
    .sort((a, b) => a.ano - b.ano)

  const formatarPercentual = (valor: string | number): string => formatPercent(Number(valor))

  const option: EChartOpcao = {
    grid: GRADE_COM_LEGENDA,
    legend: { top: 0 },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params: unknown) => {
        const linha = linhas[indiceDoItem(params)]
        if (!linha) return ''
        return [
          String(linha.ano),
          `Fonte: ${linha.fonte} · Competência: ${linha.competencia}`,
          `${NOME_ATUALIZADO}: ${linha.completo ? formatBRL(linha.atualizado) : TRACO}`,
          `${NOME_EMPENHADO}: ${linha.completo ? formatBRL(linha.empenhado) : TRACO}`,
          `${NOME_EXECUCAO}: ${formatPercent(linha.execucao)}`,
        ].join('<br/>')
      },
    },
    xAxis: { type: 'category', data: linhas.map((linha) => String(linha.ano)) },
    yAxis: [
      // Rótulo compacto só nos ticks; tooltip e tabela mantêm `formatBRL` completo.
      { type: 'value', axisLabel: { formatter: formatBRLCompacto } },
      { type: 'value', axisLabel: { formatter: formatarPercentual }, splitLine: { show: false } },
    ],
    series: [
      {
        type: 'bar',
        name: NOME_ATUALIZADO,
        yAxisIndex: 0,
        data: linhas.map((linha) => linha.barraAtualizado),
        itemStyle: { color: COR_ATUALIZADO },
      },
      {
        type: 'bar',
        name: NOME_EMPENHADO,
        yAxisIndex: 0,
        data: linhas.map((linha) => linha.barraEmpenhado),
        itemStyle: { color: COR_EMPENHADO },
      },
      {
        type: 'line',
        name: NOME_EXECUCAO,
        yAxisIndex: 1,
        data: linhas.map((linha) => linha.execucao),
        itemStyle: { color: COR_EXECUCAO },
        lineStyle: { color: COR_EXECUCAO },
      },
    ],
  }

  const intervalo =
    linhas.length > 0 ? ` de ${linhas[0].ano} a ${linhas[linhas.length - 1].ano}` : ''

  return {
    option,
    tabela: {
      colunas: ['Ano', 'Fonte', 'Competência', NOME_ATUALIZADO, NOME_EMPENHADO, NOME_EXECUCAO],
      linhas: linhas.map((linha) => [
        String(linha.ano),
        linha.fonte,
        linha.competencia,
        linha.completo ? formatBRL(linha.atualizado) : TRACO,
        linha.completo ? formatBRL(linha.empenhado) : TRACO,
        formatPercent(linha.execucao),
      ]),
    },
    semDados: !linhas.some((linha) => linha.completo),
    aviso: avisoMudancaFonte(pontos),
    ariaLabel: `Gráfico de barras e linha da evolução anual de Atualizado, Empenhado e percentual de execução${intervalo}`,
  }
}

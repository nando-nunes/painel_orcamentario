'use client'

import { useEffect, useRef } from 'react'
import type { ComposeOption, EChartsType } from 'echarts/core'
import type { BarSeriesOption, LineSeriesOption, PieSeriesOption, TreemapSeriesOption } from 'echarts/charts'
import type { GridComponentOption, LegendComponentOption, TitleComponentOption, TooltipComponentOption } from 'echarts/components'

/** Opção aceita pelo wrapper: só as séries e os componentes registrados abaixo. */
export type EChartOpcao = ComposeOption<
  | BarSeriesOption
  | PieSeriesOption
  | LineSeriesOption
  | TreemapSeriesOption
  | TooltipComponentOption
  | LegendComponentOption
  | GridComponentOption
  | TitleComponentOption
>

export type EChartHandle = { baixarPng: (nomeArquivo: string) => void }

type EChartProps = {
  option: EChartOpcao
  ariaLabel: string
  className?: string
  /** Chamado uma vez, depois que a instância existe. Quem não passa `onReady` não oferece "Baixar PNG". */
  onReady?: (handle: EChartHandle) => void
  /** Chamado uma vez se o carregamento do ECharts ou a criação da instância falhar. Opcional. */
  onErro?: (erro: Error) => void
}

type Echarts = typeof import('echarts/core')

let carregamento: Promise<Echarts> | null = null
let registrado = false

/**
 * Carrega o ECharts modular uma única vez, sempre via `import()` e nunca no topo do arquivo, para que
 * o código do ECharts fique em um chunk próprio, usado somente por quem monta um EChart.
 * Nunca importa o pacote `echarts` completo (Requisito 8.2).
 */
function carregarEcharts(): Promise<Echarts> {
  if (!carregamento) {
    carregamento = (async () => {
      const [core, charts, components, renderers, features] = await Promise.all([
        import('echarts/core'),
        import('echarts/charts'),
        import('echarts/components'),
        import('echarts/renderers'),
        import('echarts/features'),
      ])
      if (!registrado) {
        core.use([
          charts.BarChart,
          charts.PieChart,
          charts.LineChart,
          charts.TreemapChart,
          components.TooltipComponent,
          components.LegendComponent,
          components.GridComponent,
          components.TitleComponent,
          renderers.CanvasRenderer,
          // ECharts 6: `grid.containLabel` é recurso legado e só funciona com este módulo registrado
          // (Requisito 8.2 e 8.18). Sem ele os rótulos de eixo formatados por formatBRL são cortados.
          features.LegacyGridContainLabel,
        ])
        registrado = true
      }
      return core
    })().catch((erro) => {
      carregamento = null
      throw erro
    })
  }
  return carregamento
}

function reduzirMovimento(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function aplicarOpcao(chart: EChartsType, option: EChartOpcao): void {
  const final: EChartOpcao = reduzirMovimento() ? { ...option, animation: false } : option
  chart.setOption(final, { notMerge: true })
}

/** Wrapper fino sobre o Apache ECharts modular. A instância só é criada no navegador, depois da montagem. */
export function EChart({ option, ariaLabel, className = 'h-80 w-full', onReady, onErro }: EChartProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<EChartsType | null>(null)
  const optionRef = useRef<EChartOpcao>(option)
  const onReadyRef = useRef(onReady)
  const onErroRef = useRef(onErro)

  useEffect(() => {
    onReadyRef.current = onReady
    onErroRef.current = onErro
  }, [onReady, onErro])

  // Mudança de opção: reaproveita a instância existente (Requisito 8.5). Se ela ainda não foi criada,
  // o efeito de montagem aplica `optionRef.current` assim que o ECharts carregar.
  useEffect(() => {
    optionRef.current = option
    if (chartRef.current) aplicarOpcao(chartRef.current, option)
  }, [option])

  // Montagem: carrega o ECharts, cria a instância e observa o tamanho do contêiner.
  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    let cancelado = false
    let observer: ResizeObserver | null = null

    carregarEcharts()
      .then((echarts) => {
        if (cancelado) return
        const chart = echarts.init(container, undefined, { renderer: 'canvas' })
        chartRef.current = chart
        aplicarOpcao(chart, optionRef.current)

        observer = new ResizeObserver(() => chart.resize())
        observer.observe(container)

        onReadyRef.current?.({
          baixarPng(nomeArquivo) {
            const url = chart.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#fff' })
            const link = document.createElement('a')
            link.href = url
            link.download = nomeArquivo.toLowerCase().endsWith('.png') ? nomeArquivo : `${nomeArquivo}.png`
            document.body.appendChild(link)
            link.click()
            link.remove()
          },
        })
      })
      .catch((erro: unknown) => {
        // Falha de carregamento do chunk (ou de criação da instância): o contêiner fica vazio e o bloco
        // continua com a Tabela_Apoio. Quem passa `onErro` pode exibir a mensagem.
        if (cancelado) return
        onErroRef.current?.(erro instanceof Error ? erro : new Error('Não foi possível carregar o gráfico.'))
      })

    return () => {
      cancelado = true
      observer?.disconnect()
      observer = null
      chartRef.current?.dispose()
      chartRef.current = null
    }
  }, [])

  return <div ref={containerRef} role="img" aria-label={ariaLabel} className={className} />
}

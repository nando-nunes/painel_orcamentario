// Builder do bloco `composicao_grupo`: rosca com Atividades, Folha e Emendas.
//
// Função pura, sem React. Só usa `import type` para tipos (o ECharts e o EChart.tsx não são
// carregados em tempo de execução), para o Node carregar o módulo nos scripts de verificação.
//
// Dinheiro: nenhum valor é somado nem subtraído aqui. Os três valores da fatia e o `total` vêm
// prontos da API (`quebra` soma exatamente o `total` do cartão). `paraNumero` serve só para
// posicionar a fatia no gráfico, e as dicas mostram o texto original da API por `formatBRL`.

import type { EChartOpcao } from '@/components/EChart'
import type { CartaoKpi, RespostaKpisDashboard } from '@/lib/api'
import { formatBRL, formatPercent, paraNumero } from '@/lib/decimal'
import { percentual } from '@/lib/mappers'
import type { Metrica } from '@/lib/relatorios'

export const TEXTO_SEM_DADOS = 'Sem dados para exibir'

const TEXTO_SEM_QUEBRA_PADRAO = 'Este ano não tem a quebra por Atividades, Folha e Emendas.'

/** Nome exibido de cada Metrica, usado só quando o cartão não vem na resposta. */
const ROTULO_METRICA: Readonly<Record<Metrica, string>> = {
  orcamento_inicial: 'Orçado Inicial',
  congelado: 'Congelado',
  disponivel: 'Disponível',
  atualizado: 'Atualizado',
  empenhado: 'Empenhado',
  liquidado: 'Liquidado',
  pago: 'Pago',
  saldo: 'Saldo',
}

type ChaveGrupo = 'atividades' | 'folha' | 'emendas'

const GRUPOS: readonly { chave: ChaveGrupo; nome: string; cor: string }[] = [
  { chave: 'atividades', nome: 'Atividades', cor: '#2563eb' },
  { chave: 'folha', nome: 'Folha', cor: '#f59e0b' },
  { chave: 'emendas', nome: 'Emendas', cor: '#10b981' },
]

export type FatiaComposicao = {
  chave: ChaveGrupo
  nome: string
  /** Valor original da API (texto decimal), sem conversão. */
  valor: string
  /** Percentual de exibição: `percentual(valor, total)`; `null` quando não calculável. */
  percentual: number | null
}

export type TabelaComposicao = {
  colunas: readonly string[]
  linhas: readonly (readonly string[])[]
}

export type ResultadoComposicaoGrupo =
  /** Fonte `despesa_sof`: sem gráfico, mostra `motivo_sem_quebra` no lugar (Requisito 6.10). */
  | { estado: 'sem_quebra'; motivo: string }
  /** Cartão ou quebra ausente, ou nenhuma fatia numérica (Requisito 8.16). */
  | { estado: 'sem_dados'; mensagem: string }
  | {
      estado: 'ok'
      /** Título do cartão da métrica (ou o rótulo da Metrica na ausência). */
      titulo: string
      /** `total` do cartão como veio da API. */
      total: string | null
      fatias: readonly FatiaComposicao[]
      option: EChartOpcao
      ariaLabel: string
      tabela: TabelaComposicao
    }

function cartaoDaMetrica(resposta: RespostaKpisDashboard, metrica: Metrica): CartaoKpi | undefined {
  return resposta.cartoes.find((cartao) => cartao.chave === metrica)
}

/** Posição do item em um callback do ECharts (que pode receber um item ou uma lista deles). */
function indiceDoItem(params: unknown): number {
  const item = Array.isArray(params) ? params[0] : params
  const indice = (item as { dataIndex?: unknown } | null | undefined)?.dataIndex
  return typeof indice === 'number' ? indice : -1
}

/**
 * Monta a rosca do bloco `composicao_grupo` a partir da resposta de `/v1/dashboard/kpis`.
 * Na fonte `despesa_sof` não há quebra e o resultado traz o `motivo_sem_quebra` no lugar do gráfico.
 */
export function construirComposicaoGrupo(
  resposta: RespostaKpisDashboard,
  metrica: Metrica,
): ResultadoComposicaoGrupo {
  if (resposta.fonte === 'despesa_sof') {
    return { estado: 'sem_quebra', motivo: resposta.motivo_sem_quebra ?? TEXTO_SEM_QUEBRA_PADRAO }
  }

  const cartao = cartaoDaMetrica(resposta, metrica)
  const quebra = cartao?.quebra
  if (!cartao || !quebra) return { estado: 'sem_dados', mensagem: TEXTO_SEM_DADOS }

  const fatias: FatiaComposicao[] = GRUPOS.map(({ chave, nome }) => ({
    chave,
    nome,
    valor: quebra[chave],
    // Cálculo de exibição, não soma dinheiro.
    percentual: percentual(quebra[chave], cartao.total),
  }))

  // Fatias sem valor numérico ficam fora do gráfico e aparecem como "—" na tabela.
  const noGrafico = fatias.filter((fatia) => paraNumero(fatia.valor) !== null)
  if (noGrafico.length === 0) return { estado: 'sem_dados', mensagem: TEXTO_SEM_DADOS }

  const titulo = cartao.titulo || ROTULO_METRICA[metrica]
  const corDe = (chave: ChaveGrupo) => GRUPOS.find((grupo) => grupo.chave === chave)?.cor

  const option: EChartOpcao = {
    tooltip: {
      trigger: 'item',
      formatter: (params: unknown) => {
        const fatia = noGrafico[indiceDoItem(params)]
        if (!fatia) return ''
        return `${fatia.nome}<br/>${formatBRL(fatia.valor)} (${formatPercent(fatia.percentual)})`
      },
    },
    legend: { bottom: 0 },
    series: [
      {
        type: 'pie',
        radius: ['45%', '70%'],
        center: ['50%', '45%'],
        data: noGrafico.map((fatia) => ({
          name: fatia.nome,
          value: paraNumero(fatia.valor) ?? 0,
          itemStyle: { color: corDe(fatia.chave) },
        })),
        label: {
          formatter: (params: unknown) => {
            const fatia = noGrafico[indiceDoItem(params)]
            if (!fatia) return ''
            return fatia.percentual === null ? fatia.nome : `${fatia.nome}: ${formatPercent(fatia.percentual)}`
          },
        },
      },
    ],
  }

  return {
    estado: 'ok',
    titulo,
    total: cartao.total,
    fatias,
    option,
    ariaLabel: `Gráfico de rosca da composição de ${titulo} por Atividades, Folha e Emendas`,
    tabela: {
      colunas: ['Grupo', 'Valor', '% do total'],
      linhas: fatias.map((fatia) => [fatia.nome, formatBRL(fatia.valor), formatPercent(fatia.percentual)]),
    },
  }
}

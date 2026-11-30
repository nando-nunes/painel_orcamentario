// Builder do bloco `mapa_pas`: treemap dos projetos/atividades (PAs) de `/v1/dashboard/dotacoes-arvore`.
//
// Função pura, sem React. Só usa `import type` para tipos (o ECharts e o EChart.tsx não são
// carregados em tempo de execução), para o Node carregar o módulo nos scripts de verificação.
//
// Dinheiro: nenhum valor é somado nem subtraído aqui. `paraNumero` só define a área de cada
// retângulo; dicas e tabela mostram o texto original da API por `formatBRL`, e o percentual de
// execução vem pronto da API (`percentual_execucao`), só formatado por `formatPercent`.
//
// Temática: não existe no banco. Vem de `pautaDe` (heurística provisória), por isso a legenda
// carrega o rótulo "classificação provisória".

import type { EChartOpcao } from '@/components/EChart'
import type { NoProjetoAtividade, RespostaArvoreDotacoes } from '@/lib/api'
import { formatBRL, formatPercent, paraNumero } from '@/lib/decimal'
import { pautaDe } from '@/lib/mappers'

export const TEXTO_SEM_DADOS = 'Sem dados para exibir'

/** Rótulo exibido junto da legenda de temáticas (Requisito 6.13). */
export const ROTULO_CLASSIFICACAO_PROVISORIA = 'classificação provisória'

/** Aviso do Requisito 6.16, exibido com o `motivo` da API no lugar do treemap. */
export const AVISO_SEM_DOTACAO_DETALHADA = 'O ano selecionado não tem dotação detalhada'

const COR_TEMA_PADRAO = '#64748b'

/** Cor de cada temática produzida por `pautaDe`; temática fora da lista usa a cor padrão. */
const CORES_TEMA: Readonly<Record<string, string>> = {
  'Conselhos Tutelares': '#1d4ed8',
  'Educação em Direitos Humanos': '#7c3aed',
  'Ouvidoria e Observatório': '#0e7490',
  'Povos Indígenas': '#b45309',
  'Igualdade Racial': '#be123c',
  LGBTI: '#c026d3',
  Juventude: '#0891b2',
  'População em Situação de Rua': '#475569',
  'Segurança Alimentar e Nutricional': '#15803d',
  'Direitos Humanos e Cidadania': '#2563eb',
  'Pessoa Idosa': '#9a3412',
  'Criança e Adolescente': '#ca8a04',
  Mulheres: '#db2777',
  'Gestão e Suporte Administrativo': '#334155',
  Outras: COR_TEMA_PADRAO,
}

export function corDaTematica(tema: string): string {
  return CORES_TEMA[tema] ?? COR_TEMA_PADRAO
}

export type TabelaMapaPas = {
  colunas: readonly string[]
  linhas: readonly (readonly string[])[]
}

export type ItemLegendaTema = { tema: string; cor: string }

export type PaMapa = {
  /** Código do PA, ou `null` quando a API não informa. */
  codigo: string | null
  /** `desc_projeto_atividade` da API, ou o código na ausência. */
  nome: string
  tema: string
  cor: string
  /** Campos originais da API (texto decimal), sem conversão. */
  orcadoAtualizado: string
  empenhado: string
  liquidado: string
  pago: string
  percentualExecucao: string | null
}

export type ResultadoMapaPas =
  /** `disponivel` falso: aviso e `motivo` da API no lugar do treemap (Requisito 6.16). */
  | { estado: 'indisponivel'; aviso: string; motivo: string | null }
  /** Nenhum PA com área positiva para desenhar (Requisito 8.16). */
  | { estado: 'sem_dados'; mensagem: string }
  | {
      estado: 'ok'
      /** Todos os PAs da resposta, na ordem da API (a tabela mostra todos). */
      pas: readonly PaMapa[]
      /** Temáticas presentes no treemap, em ordem alfabética, com "Outras" por último. */
      legenda: readonly ItemLegendaTema[]
      /** Rótulo "classificação provisória" para a legenda. */
      rotuloLegenda: string
      option: EChartOpcao
      ariaLabel: string
      tabela: TabelaMapaPas
    }

function escaparHtml(texto: string): string {
  return texto
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

/** Folha do treemap. `indice` aponta para `pas`, usado pela dica para ler os textos originais. */
type FolhaTreemap = {
  name: string
  value: number
  indice: number
  itemStyle: { color: string }
}

/** Posição da folha no callback de dica do ECharts (o item vem em `params.data`). */
function indiceDaFolha(params: unknown): number {
  const data = (params as { data?: { indice?: unknown } } | null | undefined)?.data
  return typeof data?.indice === 'number' ? data.indice : -1
}

function compararTemas(a: string, b: string): number {
  if (a === 'Outras' && b !== 'Outras') return 1
  if (b === 'Outras' && a !== 'Outras') return -1
  return a.localeCompare(b, 'pt-BR')
}

function montarPa(no: NoProjetoAtividade, codOrgao: string | null): PaMapa {
  const codigo = no.cod_projeto_atividade
  const tema = pautaDe(
    { cod_projeto_atividade: codigo ?? '', desc_projeto_atividade: no.desc_projeto_atividade },
    codOrgao,
  )
  return {
    codigo,
    nome: no.desc_projeto_atividade?.trim() || codigo || 'Projeto/atividade não informado',
    tema,
    cor: corDaTematica(tema),
    orcadoAtualizado: no.orcado_atualizado,
    empenhado: no.empenhado,
    liquidado: no.liquidado,
    pago: no.pago,
    percentualExecucao: no.percentual_execucao,
  }
}

function textoDica(pa: PaMapa): string {
  const linha = (rotulo: string, valor: string) => `${rotulo}: ${escaparHtml(valor)}`
  return [
    `<strong>${escaparHtml(pa.nome)}</strong>`,
    linha(`Temática (${ROTULO_CLASSIFICACAO_PROVISORIA})`, pa.tema),
    linha('Orçado atualizado', formatBRL(pa.orcadoAtualizado)),
    linha('Empenhado', formatBRL(pa.empenhado)),
    linha('Liquidado', formatBRL(pa.liquidado)),
    linha('Pago', formatBRL(pa.pago)),
    linha('% de execução', formatPercent(paraNumero(pa.percentualExecucao))),
  ].join('<br/>')
}

/**
 * Monta o treemap do bloco `mapa_pas` a partir da resposta de `/v1/dashboard/dotacoes-arvore`.
 *
 * `orgaos` é o recorte global: com exatamente um código, ele vai a `pautaDe`; com zero ou vários,
 * vai `null` (Requisito 6.15). A área de cada PA é o `orcado_atualizado`; PAs sem valor numérico
 * positivo ficam fora do desenho e continuam na tabela.
 */
export function construirMapaPas(
  resposta: RespostaArvoreDotacoes,
  orgaos: readonly string[],
): ResultadoMapaPas {
  if (!resposta.disponivel) {
    return { estado: 'indisponivel', aviso: AVISO_SEM_DOTACAO_DETALHADA, motivo: resposta.motivo ?? null }
  }

  const codOrgao = orgaos.length === 1 ? orgaos[0] : null
  const pas = resposta.projetos_atividades.map((no) => montarPa(no, codOrgao))

  const folhas: FolhaTreemap[] = []
  pas.forEach((pa, indice) => {
    const area = paraNumero(pa.orcadoAtualizado)
    if (area !== null && area > 0) {
      folhas.push({ name: pa.nome, value: area, indice, itemStyle: { color: pa.cor } })
    }
  })
  if (folhas.length === 0) return { estado: 'sem_dados', mensagem: TEXTO_SEM_DADOS }

  const temasNoGrafico = Array.from(new Set(folhas.map((folha) => pas[folha.indice].tema))).sort(compararTemas)
  const legenda = temasNoGrafico.map((tema) => ({ tema, cor: corDaTematica(tema) }))

  const option: EChartOpcao = {
    tooltip: {
      trigger: 'item',
      confine: true,
      formatter: (params: unknown) => {
        const pa = pas[indiceDaFolha(params)]
        return pa ? textoDica(pa) : ''
      },
    },
    series: [
      {
        type: 'treemap',
        data: folhas,
        // Zoom (scroll) e arraste nativos; clique em um PA o amplia e a trilha (breadcrumb) volta à visão geral.
        // A área continua proporcional ao `orcado_atualizado` (Requisito 6.12); o zoom só muda a escala da vista.
        roam: true,
        scaleLimit: { min: 1, max: 200 },
        nodeClick: 'zoomToNode',
        breadcrumb: { show: true, height: 24, bottom: 0 },
        left: 0,
        right: 0,
        top: 0,
        bottom: 0,
        label: { show: true, formatter: '{b}', color: '#fff', overflow: 'truncate' },
        itemStyle: { borderColor: '#fff', borderWidth: 1, gapWidth: 1 },
        emphasis: { itemStyle: { borderColor: '#0f172a', borderWidth: 2 } },
      },
    ],
  }

  return {
    estado: 'ok',
    pas,
    legenda,
    rotuloLegenda: ROTULO_CLASSIFICACAO_PROVISORIA,
    option,
    ariaLabel:
      'Gráfico treemap dos projetos e atividades por orçado atualizado, colorido por temática (classificação provisória)',
    tabela: {
      colunas: [
        'Projeto/atividade',
        `Temática (${ROTULO_CLASSIFICACAO_PROVISORIA})`,
        'Orçado atualizado',
        'Empenhado',
        'Liquidado',
        'Pago',
        '% de execução',
      ],
      linhas: pas.map((pa) => [
        pa.codigo && pa.codigo !== pa.nome ? `${pa.codigo} — ${pa.nome}` : pa.nome,
        pa.tema,
        formatBRL(pa.orcadoAtualizado),
        formatBRL(pa.empenhado),
        formatBRL(pa.liquidado),
        formatBRL(pa.pago),
        formatPercent(paraNumero(pa.percentualExecucao)),
      ]),
    },
  }
}

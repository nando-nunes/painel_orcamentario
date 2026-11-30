'use client'

import { getEmpenhosEmendas, getKpisDashboard, listarView } from '@/lib/api'
import type { LinhaDotacaoAtual, PaginaView, RespostaEmpenhosEmendas, RespostaKpisDashboard } from '@/lib/api'
import { useApi } from './useApi'
import type { UseApiResult } from './useApi'

/**
 * Máximo de emendas que a tela pede à API de uma vez (`limite` de `GET /v1/dotacao_atual`).
 * Quando a lista chega com exatamente este número de itens, pode haver mais emendas no banco
 * do que as exibidas: a tela avisa o truncamento.
 */
export const LIMITE_LISTA_EMENDAS = 1000

/**
 * KPIs do grupo Emendas (`GET /v1/dashboard/kpis`), só com `ano_execucao`: sem órgão nem PA.
 *
 * Retorno: `UseApiResult<RespostaKpisDashboard | null>`. `data` é `null` até a primeira resposta
 * e enquanto `anoExecucao` é `null` (ano ainda não conhecido), caso em que nenhuma requisição
 * sai. A tela lê `quebra.emendas` de cada cartão. Respostas de requisições antigas são
 * descartadas por `useApi`, que mantém o `data` anterior enquanto a próxima resposta carrega (só
 * `loading` muda). Um erro da API chega em `error` como `ApiError` (`title` e `detail` do problema).
 */
export function useKpisEmendas(anoExecucao: number | null): UseApiResult<RespostaKpisDashboard | null> {
  return useApi<RespostaKpisDashboard | null>(
    () => (anoExecucao == null ? Promise.resolve(null) : getKpisDashboard({ ano_execucao: anoExecucao })),
    [anoExecucao],
  )
}

/**
 * Lista de emendas: linhas de `dotacao_atual` com `is_emenda_parlamentar` verdadeiro no ano
 * (`GET /v1/dotacao_atual`), ordenadas por `cod_projeto_atividade` e limitadas a
 * `LIMITE_LISTA_EMENDAS`, com o total do filtro em `total`.
 *
 * Retorno: `UseApiResult<PaginaView<LinhaDotacaoAtual> | null>`. `data` é `null` até a primeira
 * resposta e enquanto `anoExecucao` é `null`, sem requisição. Respostas antigas são descartadas
 * por `useApi`, e um erro da API chega em `error` como `ApiError` (`title` e `detail`).
 */
export function useListaEmendas(anoExecucao: number | null): UseApiResult<PaginaView<LinhaDotacaoAtual> | null> {
  return useApi<PaginaView<LinhaDotacaoAtual> | null>(
    () =>
      anoExecucao == null
        ? Promise.resolve(null)
        : listarView(
            'dotacao_atual',
            { is_emenda_parlamentar: true, ano_execucao: anoExecucao },
            { limite: LIMITE_LISTA_EMENDAS, ordenar_por: ['cod_projeto_atividade'], incluir_total: true },
          ),
    [anoExecucao],
  )
}

/**
 * Notas de empenho de uma emenda (`GET /v1/dashboard/emendas/empenhos`), com os totais do recorte
 * inteiro. A emenda é o PA (`cod_projeto_atividade`) da linha aberta no Detalhe.
 *
 * Retorno: `UseApiResult<RespostaEmpenhosEmendas | null>`. `data` é `null` até a primeira resposta
 * e quando `codProjetoAtividade` é `null` (nenhuma emenda selecionada), sem requisição. Com
 * `anoEmpenho = null`, a consulta cobre todos os anos do cache. Respostas antigas são descartadas
 * por `useApi`, e um erro da API chega em `error` como `ApiError` (`title` e `detail`).
 *
 * Ao trocar de emenda, `useApi` mantém o `data` da anterior até a nova resposta chegar; a resposta
 * ecoa `cod_projeto_atividade` e `ano_empenho`, para a tela conferir a que emenda ela pertence.
 */
export function useEmpenhosEmendas(
  anoEmpenho: number | null,
  codProjetoAtividade: string | null,
): UseApiResult<RespostaEmpenhosEmendas | null> {
  return useApi<RespostaEmpenhosEmendas | null>(
    () =>
      codProjetoAtividade == null
        ? Promise.resolve(null)
        : getEmpenhosEmendas({ ano_empenho: anoEmpenho, cod_projeto_atividade: codProjetoAtividade }),
    [anoEmpenho, codProjetoAtividade],
  )
}

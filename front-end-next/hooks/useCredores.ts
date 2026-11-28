'use client'

import { getFornecedor, getFornecedores } from '@/lib/api'
import type { FiltrosFornecedores, RespostaDetalheFornecedor, RespostaListaFornecedores } from '@/lib/api'
import { useApi } from './useApi'
import type { UseApiResult } from './useApi'
import { useDebounce } from './useDebounce'
import { termoBuscaValido } from './useEmpenhos'

/** Pausa, em ms, sem digitação antes de a busca `q` seguir para a API. */
export const ATRASO_BUSCA_FORNECEDORES_MS = 300

/**
 * Lista de fornecedores agregados por CNPJ (`GET /v1/dashboard/fornecedores`).
 *
 * Retorno: `UseApiResult<RespostaListaFornecedores | null>`. `data` fica `null` até a primeira
 * resposta. Respostas de requisições antigas são descartadas por `useApi`, e um erro da API chega
 * em `error` como `ApiError` (`title` e `detail` do problema).
 *
 * `q` passa por debounce de 300 ms e só segue para a API com 3 caracteres ou mais (ou 3 dígitos
 * ou mais, quando só tem dígitos e separadores, a mesma regra de `termoBuscaValido`). Abaixo
 * disso a lista é consultada sem `q`, em vez de arriscar um 422. `ano_empenho` `null` é "Todos os
 * anos". `cod_elemento` vazio é "sem filtro de tag".
 */
export function useCredores(filtros: FiltrosFornecedores = {}): UseApiResult<RespostaListaFornecedores | null> {
  const { ano_empenho, cod_elemento, apenas_pagos, limite, deslocamento } = filtros

  const qAtrasado = useDebounce(filtros.q ?? '', ATRASO_BUSCA_FORNECEDORES_MS).trim()
  const q = termoBuscaValido(qAtrasado) ? qAtrasado : undefined

  const ano = ano_empenho ?? null
  const apenasPagos = apenas_pagos === true
  // O conjunto de tags é o que importa: a mesma seleção em outra ordem não refaz a consulta.
  const chaveElementos = [...(cod_elemento ?? [])].sort().join(',')

  return useApi<RespostaListaFornecedores | null>(
    () =>
      getFornecedores({
        ano_empenho: ano,
        cod_elemento,
        apenas_pagos: apenasPagos,
        q,
        limite,
        deslocamento,
      }),
    [ano, chaveElementos, apenasPagos, q, limite, deslocamento],
  )
}

export type OpcoesPaginacaoEmpenhos = {
  /** Tamanho da página de empenhos do fornecedor (1 a 500). Sem valor, o servidor usa 50. */
  limiteEmpenhos?: number
  /** Deslocamento da página de empenhos. Sem valor, o servidor usa 0. */
  deslocamentoEmpenhos?: number
}

/**
 * Detalhe de um fornecedor (`GET /v1/dashboard/fornecedores/{cnpj}`).
 *
 * Retorno: `UseApiResult<RespostaDetalheFornecedor | null>`. `data` é `null` enquanto não há
 * resposta ou quando `cnpj` é `null` (nenhuma requisição sai). `ano = null` consulta todos os
 * anos. `cnpj` pode vir pontuado: `getFornecedor` envia só os 14 dígitos e rejeita, sem requisição,
 * o que não tiver 14. Respostas antigas são descartadas por `useApi`, e um erro da API (inclusive
 * 404) chega em `error` como `ApiError` (`title` e `detail` do problema).
 */
export function useCredor(
  cnpj: string | null,
  ano: number | null,
  opcoes: OpcoesPaginacaoEmpenhos = {},
): UseApiResult<RespostaDetalheFornecedor | null> {
  const { limiteEmpenhos, deslocamentoEmpenhos } = opcoes

  return useApi<RespostaDetalheFornecedor | null>(
    () =>
      cnpj
        ? getFornecedor(cnpj, {
            ano_empenho: ano,
            limite_empenhos: limiteEmpenhos,
            deslocamento_empenhos: deslocamentoEmpenhos,
          })
        : Promise.resolve(null),
    [cnpj, ano, limiteEmpenhos, deslocamentoEmpenhos],
  )
}

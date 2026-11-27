'use client'

import { getBuscaProcessos, getProcessoSei } from '@/lib/api'
import type { RespostaBuscaProcessos, RespostaProcessoSei } from '@/lib/api'
import { useApi } from './useApi'
import type { UseApiResult } from './useApi'

/** Mínimo de dígitos (busca por número) ou caracteres (busca por texto) que a API aceita em `q`. */
export const MIN_CARACTERES_BUSCA = 3

export const LIMITE_BUSCA_PADRAO = 8

export type OpcoesBuscaProcessos = {
  /** Quantidade máxima de itens devolvidos (1 a 50). Padrão: 8. */
  limite?: number
  /** `false` desliga a consulta (o hook devolve `data = null`). Padrão: `true`. */
  ativo?: boolean
  /**
   * Permite `termo` vazio. A API devolve então os processos mais recentes e o `catalogo`
   * (total de processos). Serve para a chamada inicial da tela, com `limite = 1`. Padrão: `false`.
   */
  permitirVazio?: boolean
}

/** Só dígitos e separadores de número SEI (`. - /` e espaço). */
const SOMENTE_NUMERO_SEI = /^[\d.\-/\s]+$/

/** Mesma regra da API: número exige 3 dígitos; texto exige 3 caracteres (espaços colapsados). */
export function termoBuscaValido(termo: string): boolean {
  const limpo = termo.trim().replace(/\s+/g, ' ')
  if (SOMENTE_NUMERO_SEI.test(limpo)) return limpo.replace(/\D/g, '').length >= MIN_CARACTERES_BUSCA
  return limpo.length >= MIN_CARACTERES_BUSCA
}

/**
 * Busca processos por número SEI, credor ou objeto (`GET /v1/dashboard/processos`).
 *
 * Retorno: `UseApiResult<RespostaBuscaProcessos | null>`. `data` é `null` enquanto não há
 * resposta ou quando a consulta não é feita (termo curto, ou vazio sem `permitirVazio`, ou
 * `ativo = false`). Nesses casos nenhuma requisição sai. O debounce fica por conta de quem chama
 * (ver `useDebounce`); respostas de requisições antigas são descartadas por `useApi`.
 */
export function useBuscaProcessos(
  termo: string,
  opcoes: OpcoesBuscaProcessos = {},
): UseApiResult<RespostaBuscaProcessos | null> {
  const { limite = LIMITE_BUSCA_PADRAO, ativo = true, permitirVazio = false } = opcoes
  const consulta = termo.trim()
  const consultar = ativo && (consulta === '' ? permitirVazio : termoBuscaValido(consulta))

  return useApi<RespostaBuscaProcessos | null>(
    () => (consultar ? getBuscaProcessos(consulta, limite) : Promise.resolve(null)),
    [consultar, consulta, limite],
  )
}

export type OpcoesDetalheProcesso = {
  /** Tamanho da página de empenhos (1 a 500). Sem valor, o servidor usa 200. */
  limiteEmpenhos?: number
  /** Deslocamento da página de empenhos. Sem valor, o servidor usa 0. */
  deslocamentoEmpenhos?: number
}

/**
 * Detalhe de um processo (`GET /v1/dashboard/processos/{cod}`).
 *
 * Retorno: `UseApiResult<RespostaProcessoSei | null>`. `data` é `null` enquanto não há resposta
 * ou quando `cod` é `null` (nenhuma requisição). `ano = null` deixa o servidor escolher o ano
 * mais recente do processo (veja `ano_selecionado` na resposta). `cod` pode vir com pontuação;
 * `getProcessoSei` envia só os dígitos.
 */
export function useDetalheProcesso(
  cod: string | null,
  ano: number | null,
  opcoes: OpcoesDetalheProcesso = {},
): UseApiResult<RespostaProcessoSei | null> {
  const { limiteEmpenhos, deslocamentoEmpenhos } = opcoes

  return useApi<RespostaProcessoSei | null>(
    () =>
      cod
        ? getProcessoSei(cod, {
            ano_empenho: ano,
            limite_empenhos: limiteEmpenhos,
            deslocamento_empenhos: deslocamentoEmpenhos,
          })
        : Promise.resolve(null),
    [cod, ano, limiteEmpenhos, deslocamentoEmpenhos],
  )
}

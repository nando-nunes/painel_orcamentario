'use client'

// Consulta de dados dos blocos do relatório (Requisito 5).
//
// Um único cache de promessas em escopo de módulo, indexado por `chaveDaChamada`, deduplica as
// requisições: dois blocos com a mesma chamada, enquanto a entrada está pendente ou resolvida há
// menos de 5 minutos, emitem uma só requisição e recebem o mesmo resultado ou o mesmo erro.
// Cada bloco consome o cache por meio de um único `useApi` (nunca hooks em laço).
//
// Somente GET, por meio dos helpers de `lib/api.ts`, e somente /v1/dashboard/filtros, /kpis,
// /dotacoes-arvore e /fornecedores. Nunca vw_empenho_mensal nem vw_despesa_credor.

import {
  getArvoreDotacoes,
  getFiltrosDashboard,
  getFornecedores,
  getKpisDashboard,
} from '@/lib/api'
import type {
  AnoDashboard,
  FiltrosDashboard,
  RespostaFiltrosDashboard,
  RespostaKpisDashboard,
} from '@/lib/api'
import { useApi } from '@/hooks/useApi'
import type { UseApiResult } from '@/hooks/useApi'
import { criarCachePromessas } from './cachePromessas'
import { filtrosDaEvolucaoAnual } from './filtrosDoRecorte'

/**
 * Filtros de fornecedores usados pelo módulo: só `ano_empenho` (o filtro de órgão e o mês não
 * se aplicam a esses blocos, Req 5.16 e 5.17) e `limite`.
 */
export type FiltrosFornecedoresRelatorio = { ano_empenho: number; limite: number }

export type ChamadaDados =
  | { endpoint: 'kpis'; filtros: FiltrosDashboard }
  | { endpoint: 'arvore'; filtros: FiltrosDashboard }
  | { endpoint: 'fornecedores'; filtros: FiltrosFornecedoresRelatorio }
  | { endpoint: 'filtros' }

/** Resultado da chamada composta da Evolução Anual: um item por ano, na ordem de /filtros. */
export type PontoEvolucaoAnual = { ano: AnoDashboard; resposta: RespostaKpisDashboard }

/**
 * Forma canônica de um valor, para a chave não depender da ordem das chaves nem das listas.
 * Descarta `undefined`, `null` e listas vazias, porque a API trata todos como "sem filtro"
 * (`consultaDashboard` omite esses parâmetros).
 */
function canonico(valor: unknown): unknown {
  if (Array.isArray(valor)) {
    return valor
      .map(canonico)
      .sort((a, b) => {
        const sa = JSON.stringify(a)
        const sb = JSON.stringify(b)
        return sa < sb ? -1 : sa > sb ? 1 : 0
      })
  }
  if (valor !== null && typeof valor === 'object') {
    const origem = valor as Record<string, unknown>
    const saida: Record<string, unknown> = {}
    for (const chave of Object.keys(origem).sort()) {
      const item = origem[chave]
      if (item === undefined || item === null) continue
      if (Array.isArray(item) && item.length === 0) continue
      saida[chave] = canonico(item)
    }
    return saida
  }
  return valor
}

/** Chave estável: a mesma chamada em outra ordem de chaves ou de listas gera o mesmo texto. */
export function chaveDaChamada(chamada: ChamadaDados): string {
  return JSON.stringify(canonico(chamada))
}

/** O único cache do módulo; `useDadosRelatorio.ts` é o único ponto que chama `obter`. */
const cache = criarCachePromessas()

function buscarNaApi(chamada: ChamadaDados): Promise<unknown> {
  switch (chamada.endpoint) {
    case 'kpis':
      return getKpisDashboard(chamada.filtros)
    case 'arvore':
      return getArvoreDotacoes(chamada.filtros)
    case 'fornecedores':
      // Só `ano_empenho` e `limite`: nenhum outro filtro é repassado à API.
      return getFornecedores({
        ano_empenho: chamada.filtros.ano_empenho,
        limite: chamada.filtros.limite,
      })
    case 'filtros':
      return getFiltrosDashboard()
  }
}

function obterDados<T>(chamada: ChamadaDados): Promise<T> {
  return cache.obter(chaveDaChamada(chamada), () => buscarNaApi(chamada)) as Promise<T>
}

/**
 * Serve uma chamada pelo cache de promessas. Com `chamada` igual a `null` (recorte
 * indisponível, por exemplo), não faz requisição e devolve `data` nulo.
 * Use um hook por bloco: `useDadosRelatorio<RespostaKpisDashboard>({ endpoint: 'kpis', ... })`.
 */
export function useDadosRelatorio<T>(chamada: ChamadaDados | null): UseApiResult<T | null> {
  const chave = chamada ? chaveDaChamada(chamada) : null
  const buscar = (): Promise<T | null> => (chamada ? obterDados<T>(chamada) : Promise.resolve(null))
  return useApi<T | null>(buscar, [chave])
}

/**
 * Chamada composta da Evolução Anual (Req 5.10 a 5.13): um `getKpisDashboard` por ano de
 * /v1/dashboard/filtros, com `cod_orgao` igual a `orgaos` e sem usar `ano` nem `mes` do recorte.
 * Cada chamada passa pelo cache com a sua chave. Se qualquer ano falha, a chamada inteira
 * rejeita (Promise.all), sem pontos parciais (Req 7.2).
 */
export async function carregarEvolucaoAnual(orgaos: readonly string[]): Promise<PontoEvolucaoAnual[]> {
  const { anos } = await obterDados<RespostaFiltrosDashboard>({ endpoint: 'filtros' })
  const filtros = filtrosDaEvolucaoAnual(anos, orgaos)
  return Promise.all(
    anos.map(async (ano, indice) => ({
      ano,
      resposta: await obterDados<RespostaKpisDashboard>({ endpoint: 'kpis', filtros: filtros[indice] }),
    })),
  )
}

/** Hook da Evolução Anual: um `useApi` sobre `carregarEvolucaoAnual`. */
export function useDadosEvolucaoAnual(orgaos: readonly string[]): UseApiResult<PontoEvolucaoAnual[]> {
  const chave = JSON.stringify([...orgaos].sort())
  return useApi<PontoEvolucaoAnual[]>(() => carregarEvolucaoAnual(orgaos), [chave])
}

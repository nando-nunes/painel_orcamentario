// Mapeamento puro do Recorte_Global para os filtros de /v1/dashboard/kpis e
// /v1/dashboard/dotacoes-arvore. Concentra a regra de fonte de dados:
//   - fonte `despesa_sof`: exige `mes_referencia`, que precisa estar em `meses_disponiveis`;
//   - fonte `dotacao`: recusa `mes_referencia` (422), então o parâmetro é omitido.
//
// Sem React, sem fetch e só com `import type` (nem enum), para o Node carregar o arquivo
// nos scripts de verificação.

import type { AnoDashboard, FiltrosDashboard } from '@/lib/api'
import type { RecorteGlobal } from '@/lib/relatorios'

/** Recorte que não pode ser consultado: ano fora de /filtros (2.15) ou mês inválido (2.16). */
export type RecorteIndisponivel = { indisponivel: 'ano' | 'mes' }

/** Último mês de `meses_disponiveis` (o maior valor, mesmo se a lista vier desordenada). */
function ultimoMes(meses: readonly number[] | null | undefined): number | null {
  if (!meses || meses.length === 0) return null
  return Math.max(...meses)
}

/**
 * Mapeia o Recorte_Global para `FiltrosDashboard`.
 *
 * - `cod_orgao` é igual a `recorte.orgaos` (lista vazia é "sem filtro"; a API recebe cada
 *   código como parâmetro repetido, tratado como IN).
 * - `mes_referencia` só existe quando a fonte do ano é `despesa_sof`.
 * - Devolve `{ indisponivel: 'ano' }` quando o ano não consta em `anos` e
 *   `{ indisponivel: 'mes' }` quando a fonte é `despesa_sof` e o mês é `null` ou não está
 *   em `meses_disponiveis`.
 */
export function filtrosDoRecorte(
  recorte: RecorteGlobal,
  anos: readonly AnoDashboard[],
): FiltrosDashboard | RecorteIndisponivel {
  const ano = anos.find((a) => a.ano_execucao === recorte.ano)
  if (!ano) return { indisponivel: 'ano' }

  const filtros: FiltrosDashboard = {
    ano_execucao: recorte.ano,
    cod_orgao: [...recorte.orgaos],
  }

  if (ano.fonte === 'despesa_sof') {
    const mes = recorte.mes
    if (mes === null || !(ano.meses_disponiveis ?? []).includes(mes)) {
      return { indisponivel: 'mes' }
    }
    return { ...filtros, mes_referencia: mes }
  }

  // Fonte `dotacao`: o mês do recorte é ignorado e `mes_referencia` nem entra no objeto.
  return filtros
}

/**
 * Um filtro por ano de /v1/dashboard/filtros, na ordem recebida, para a Evolução Anual.
 * Ignora `ano` e `mes` do recorte: `despesa_sof` usa o último mês de `meses_disponiveis`
 * e `dotacao` não envia mês. Se um ano `despesa_sof` vier sem meses, `mes_referencia`
 * também é omitido (não há mês a enviar).
 */
export function filtrosDaEvolucaoAnual(
  anos: readonly AnoDashboard[],
  orgaos: readonly string[],
): FiltrosDashboard[] {
  return anos.map((ano) => {
    const filtros: FiltrosDashboard = {
      ano_execucao: ano.ano_execucao,
      cod_orgao: [...orgaos],
    }
    if (ano.fonte === 'despesa_sof') {
      const mes = ultimoMes(ano.meses_disponiveis)
      if (mes !== null) return { ...filtros, mes_referencia: mes }
    }
    return filtros
  })
}
